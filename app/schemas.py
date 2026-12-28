import re
from datetime import datetime
from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.models import CopyStatus, Role

T = TypeVar("T")


def text_field(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


def clean_isbn(value: str) -> str:
    isbn = re.sub(r"[\s-]", "", value).upper()
    if not re.fullmatch(r"[0-9]{9}[0-9X]|[0-9]{13}", isbn):
        raise ValueError("ISBN must have 10 or 13 digits")
    return isbn


Isbn = Annotated[str, AfterValidator(clean_isbn)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int


class RegisterIn(In):
    email: EmailStr
    name: text_field(100)
    password: str = Field(min_length=8, max_length=128)


class UserOut(Out):
    id: int
    email: str
    name: str
    role: Role


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class BookIn(In):
    isbn: Isbn
    title: text_field(300)
    author: text_field(200)
    category: text_field(100)
    description: str = Field("", max_length=5000)


class BookPatch(In):
    isbn: Isbn | None = None
    title: text_field(300) | None = None
    author: text_field(200) | None = None
    category: text_field(100) | None = None
    description: str | None = Field(None, max_length=5000)

    @model_validator(mode="after")
    def no_nulls(self):
        if not self.model_fields_set or any(getattr(self, f) is None for f in self.model_fields_set):
            raise ValueError("Send at least one field, and no null values")
        return self


class BookOut(Out):
    id: int
    isbn: str
    title: str
    author: str
    category: str
    description: str
    total_copies: int
    available_copies: int


class CopyIn(In):
    barcode: text_field(50)


class CopyPatch(In):
    status: CopyStatus


class CopyOut(Out):
    id: int
    book_id: int
    barcode: str
    status: CopyStatus


class BorrowIn(In):
    book_id: int = Field(gt=0, le=2_147_483_647)


class BorrowingOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    book_id: int
    title: str
    copy_id: int
    barcode: str
    borrowed_at: datetime
    due_at: datetime
    returned_at: datetime | None
    overdue: bool


class StatsOut(BaseModel):
    books: int
    students: int
    copies: dict[CopyStatus, int]
    active_borrowings: int
    overdue_borrowings: int
