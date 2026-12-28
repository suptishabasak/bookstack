from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from app.errors import AppError, not_found
from app.models import Book, BookCopy, CopyStatus
from app.pagination import PageParams, RowId, paginate
from app.schemas import BookIn, BookOut, BookPatch, CopyIn, CopyOut, CopyPatch, Page
from app.security import CurrentUser, Db, Staff

router = APIRouter(tags=["books"])

# copies are counted in SQL; retired copies are not part of the collection
total_copies = (
    select(func.count()).where(BookCopy.book_id == Book.id, BookCopy.status != CopyStatus.RETIRED)
    .correlate(Book).scalar_subquery()
)
available_copies = (
    select(func.count()).where(BookCopy.book_id == Book.id, BookCopy.status == CopyStatus.AVAILABLE)
    .correlate(Book).scalar_subquery()
)


def book_query():
    return select(Book, total_copies, available_copies).where(Book.archived.is_(False))


def to_out(row) -> BookOut:
    book, total, available = row
    fields = {k: getattr(book, k) for k in ("id", "isbn", "title", "author", "category", "description")}
    return BookOut(**fields, total_copies=total, available_copies=available)


def get_out(db, book_id: int) -> BookOut:
    row = db.execute(book_query().where(Book.id == book_id)).first()
    if row is None:
        raise not_found("Book")
    return to_out(row)


def locked_book(db, book_id: int) -> Book:
    book = db.get(Book, book_id, with_for_update=True)
    if book is None or book.archived:
        raise not_found("Book")
    return book


@router.get("/books", response_model=Page[BookOut])
def list_books(
    db: Db, _: CurrentUser, p: PageParams,
    q: str | None = Query(None, max_length=200, description="Matches title, author or ISBN"),
    title: str | None = Query(None, max_length=300),
    author: str | None = Query(None, max_length=200),
    isbn: str | None = Query(None, max_length=20),
    category: str | None = Query(None, max_length=100),
    available: bool | None = None,
):
    query = book_query().order_by(Book.title, Book.id)
    if q:
        query = query.where(or_(*(c.icontains(q, autoescape=True) for c in (Book.title, Book.author, Book.isbn))))
    if title:
        query = query.where(Book.title.icontains(title, autoescape=True))
    if author:
        query = query.where(Book.author.icontains(author, autoescape=True))
    if isbn:
        query = query.where(Book.isbn == isbn.replace("-", "").replace(" ", "").upper())
    if category:
        query = query.where(func.lower(Book.category) == category.lower())
    if available is not None:
        query = query.where(available_copies > 0 if available else available_copies == 0)
    rows, total = paginate(db, query, p)
    return Page(items=[to_out(r) for r in rows], total=total, page=p.page, size=p.size)


@router.get("/books/{book_id}", response_model=BookOut)
def get_book(db: Db, _: CurrentUser, book_id: RowId):
    return get_out(db, book_id)


@router.post("/books", response_model=BookOut, status_code=201)
def add_book(data: BookIn, db: Db, _: Staff):
    existing = db.scalar(select(Book).where(Book.isbn == data.isbn).with_for_update())
    if existing and not existing.archived:
        raise AppError(409, "isbn_exists", "A book with that ISBN already exists")
    if existing:  # re-adding a removed title restores it and keeps its history
        book, existing.archived = existing, False
        for key, value in data.model_dump().items():
            setattr(book, key, value)
    else:
        book = Book(**data.model_dump())
        db.add(book)
    db.commit()
    return get_out(db, book.id)


@router.patch("/books/{book_id}", response_model=BookOut)
def update_book(data: BookPatch, db: Db, _: Staff, book_id: RowId):
    book = locked_book(db, book_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(book, key, value)
    db.commit()
    return get_out(db, book_id)


@router.delete("/books/{book_id}", status_code=204)
def remove_book(db: Db, _: Staff, book_id: RowId):
    """Archive a book and retire its copies. Borrowing history is kept."""
    book = locked_book(db, book_id)
    copies = db.scalars(select(BookCopy).where(BookCopy.book_id == book_id).order_by(BookCopy.id).with_for_update()).all()
    if any(c.status == CopyStatus.BORROWED for c in copies):
        raise AppError(409, "copies_on_loan", "Cannot remove a book while copies are on loan")
    for copy in copies:
        copy.status = CopyStatus.RETIRED
    book.archived = True
    db.commit()


@router.get("/books/{book_id}/copies", response_model=list[CopyOut])
def list_copies(db: Db, _: Staff, book_id: RowId):
    get_out(db, book_id)
    return db.scalars(select(BookCopy).where(BookCopy.book_id == book_id).order_by(BookCopy.id)).all()


@router.post("/books/{book_id}/copies", response_model=CopyOut, status_code=201)
def add_copy(data: CopyIn, db: Db, _: Staff, book_id: RowId):
    locked_book(db, book_id)
    if db.scalar(select(BookCopy.id).where(BookCopy.barcode == data.barcode)):
        raise AppError(409, "barcode_exists", "That barcode is already in use")
    copy = BookCopy(book_id=book_id, barcode=data.barcode)
    db.add(copy)
    db.commit()
    return copy


@router.patch("/copies/{copy_id}", response_model=CopyOut)
def set_copy_status(data: CopyPatch, db: Db, _: Staff, copy_id: RowId):
    """Set AVAILABLE, MAINTENANCE or RETIRED. BORROWED is only set by borrowing."""
    copy = db.get(BookCopy, copy_id, with_for_update=True)
    if copy is None:
        raise not_found("Copy")
    if data.status == CopyStatus.BORROWED or copy.status == CopyStatus.BORROWED:
        raise AppError(409, "invalid_transition", "Loan status changes only through borrowing and returning")
    if db.get(Book, copy.book_id).archived:
        raise AppError(409, "book_removed", "This copy belongs to a removed book")
    copy.status = data.status
    db.commit()
    return copy
