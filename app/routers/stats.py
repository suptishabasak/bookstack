from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import func, select

from app.models import Book, BookCopy, Borrowing, CopyStatus, Role, User
from app.schemas import StatsOut
from app.security import Db, Staff

router = APIRouter(tags=["statistics"])


@router.get("/stats", response_model=StatsOut)
def stats(db: Db, _: Staff):
    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where))

    by_status = dict(db.execute(select(BookCopy.status, func.count()).group_by(BookCopy.status)).all())
    active = Borrowing.returned_at.is_(None)
    return StatsOut(
        books=count(Book, Book.archived.is_(False)),
        students=count(User, User.role == Role.STUDENT),
        copies={s: by_status.get(s, 0) for s in CopyStatus},
        active_borrowings=count(Borrowing, active),
        overdue_borrowings=count(Borrowing, active, Borrowing.due_at < datetime.now(timezone.utc)),
    )
