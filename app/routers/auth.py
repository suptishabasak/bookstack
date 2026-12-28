from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.errors import AppError
from app.models import Role, User
from app.schemas import RegisterIn, TokenOut, UserOut
from app.security import DUMMY_HASH, CurrentUser, Db, create_token, hasher

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(data: RegisterIn, db: Db):
    """Create a student account. Staff accounts are created from the command line."""
    email = data.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise AppError(409, "email_taken", "That email is already registered")
    user = User(email=email, name=data.name, password_hash=hasher.hash(data.password), role=Role.STUDENT)
    db.add(user)
    db.commit()
    return user


@router.post("/login", response_model=TokenOut)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: Db):
    """Put the email address in the `username` field."""
    user = db.scalar(select(User).where(User.email == form.username.strip().lower()))
    valid = len(form.password) <= 128 and hasher.verify(form.password, user.password_hash if user else DUMMY_HASH)
    if not (user and valid):
        raise AppError(401, "invalid_credentials", "Incorrect email or password")
    return TokenOut(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
