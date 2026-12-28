from datetime import datetime, timezone
from enum import StrEnum

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.models import Book, BookCopy, Borrowing, User
from app.pagination import PageParams, Paging, RowId, paginate
from app.schemas import BorrowingOut, BorrowIn, Page
from app.security import CurrentUser, Db, Staff, Student
from app.services import loans

router = APIRouter(prefix="/borrowings", tags=["borrowings"])


class State(StrEnum):
    active = "active"
    returned = "returned"
    overdue = "overdue"


def base_query():
    return (
        select(Borrowing, User.name, Book.id, Book.title, BookCopy.barcode)
        .join(User, Borrowing.user_id == User.id)
        .join(BookCopy, Borrowing.copy_id == BookCopy.id)
        .join(Book, BookCopy.book_id == Book.id)
    )


def to_out(row) -> BorrowingOut:
    loan, user_name, book_id, title, barcode = row
    overdue = loan.returned_at is None and loan.due_at < datetime.now(timezone.utc)
    return BorrowingOut(
        id=loan.id, user_id=loan.user_id, user_name=user_name, book_id=book_id, title=title,
        copy_id=loan.copy_id, barcode=barcode, borrowed_at=loan.borrowed_at, due_at=loan.due_at,
        returned_at=loan.returned_at, overdue=overdue,
    )


def one(db, borrowing_id: int) -> BorrowingOut:
    return to_out(db.execute(base_query().where(Borrowing.id == borrowing_id)).one())


def listing(db, p: Paging, state: State | None, user_id: int | None) -> Page[BorrowingOut]:
    query = base_query().order_by(Borrowing.borrowed_at.desc(), Borrowing.id.desc())
    if user_id is not None:
        query = query.where(Borrowing.user_id == user_id)
    if state == State.returned:
        query = query.where(Borrowing.returned_at.is_not(None))
    elif state:
        query = query.where(Borrowing.returned_at.is_(None))
        if state == State.overdue:
            query = query.where(Borrowing.due_at < datetime.now(timezone.utc))
    rows, total = paginate(db, query, p)
    return Page(items=[to_out(r) for r in rows], total=total, page=p.page, size=p.size)


@router.post("", response_model=BorrowingOut, status_code=201)
def borrow(data: BorrowIn, db: Db, user: Student):
    return one(db, loans.borrow(db, user, data.book_id).id)


@router.get("/me", response_model=Page[BorrowingOut])
def mine(db: Db, user: Student, p: PageParams, state: State | None = None):
    """Your history. Use `state=active` for current loans and due dates."""
    return listing(db, p, state, user.id)


@router.get("", response_model=Page[BorrowingOut])
def all_borrowings(
    db: Db, _: Staff, p: PageParams, state: State | None = None,
    user_id: int | None = Query(None, gt=0, le=2_147_483_647),
):
    return listing(db, p, state, user_id)


@router.post("/{borrowing_id}/return", response_model=BorrowingOut)
def return_book(db: Db, user: CurrentUser, borrowing_id: RowId):
    """Students return their own loans; staff can record any return."""
    return one(db, loans.return_loan(db, user, borrowing_id).id)
