"""Borrowing rules. Lock order is always user, then copy, to avoid deadlocks."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError, not_found
from app.models import Book, BookCopy, Borrowing, CopyStatus, Role, User


def borrow(db: Session, user: User, book_id: int) -> Borrowing:
    settings = get_settings()
    # One borrow at a time per student, so two parallel requests cannot both pass the checks below.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())

    book = db.get(Book, book_id)
    if book is None or book.archived:
        raise not_found("Book")

    now = datetime.now(timezone.utc)
    active = db.execute(
        select(Borrowing.due_at, BookCopy.book_id)
        .join(BookCopy)
        .where(Borrowing.user_id == user.id, Borrowing.returned_at.is_(None))
    ).all()
    if any(loan.due_at < now for loan in active):
        raise AppError(409, "overdue_loans", "Return your overdue books before borrowing")
    if any(loan.book_id == book_id for loan in active):
        raise AppError(409, "already_borrowed", "You already have a copy of this book")
    if len(active) >= settings.max_active_loans:
        raise AppError(409, "loan_limit", f"You can borrow at most {settings.max_active_loans} books at a time")

    # SKIP LOCKED lets concurrent students claim different copies without waiting.
    copy = db.scalar(
        select(BookCopy)
        .where(BookCopy.book_id == book_id, BookCopy.status == CopyStatus.AVAILABLE)
        .order_by(BookCopy.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if copy is None:
        raise AppError(409, "unavailable", "No copy is available right now")

    copy.status = CopyStatus.BORROWED
    loan = Borrowing(user=user, copy=copy, borrowed_at=now, due_at=now + timedelta(days=settings.loan_days))
    db.add(loan)
    db.commit()
    return loan


def return_loan(db: Session, user: User, borrowing_id: int) -> Borrowing:
    loan = db.scalar(select(Borrowing).where(Borrowing.id == borrowing_id).with_for_update())
    # other students' loans look the same as missing ones
    if loan is None or (user.role == Role.STUDENT and loan.user_id != user.id):
        raise not_found("Borrowing")
    if loan.returned_at is not None:
        raise AppError(409, "already_returned", "This book has already been returned")
    copy = db.get(BookCopy, loan.copy_id, with_for_update=True)
    loan.returned_at = datetime.now(timezone.utc)
    copy.status = CopyStatus.AVAILABLE
    db.commit()
    return loan
