from typing import Annotated

from fastapi import Depends, Query
from fastapi import Path
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


# annotated type: each route gets its own parameter object
RowId = Annotated[int, Path(gt=0, le=2_147_483_647)]


class Paging:
    def __init__(self, page: int = Query(1, ge=1, le=10000), size: int = Query(20, ge=1, le=100)):
        self.page, self.size = page, size


PageParams = Annotated[Paging, Depends()]


def paginate(db: Session, query: Select, p: Paging) -> tuple[list, int]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.execute(query.limit(p.size).offset((p.page - 1) * p.size)).all()
    return rows, total
