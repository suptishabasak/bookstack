from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import Role, User

hasher = PasswordHash.recommended()  # Argon2id
# verified against when the email is unknown, so both failures take similar time
DUMMY_HASH = hasher.hash("not-a-real-password")
oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")
Db = Annotated[Session, Depends(get_db)]


def create_token(user_id: int) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(claims, s.jwt_secret, algorithm="HS256")


def current_user(token: Annotated[str, Depends(oauth2)], db: Db) -> User:
    invalid = AppError(401, "unauthorized", "Invalid or expired token")
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise invalid
    # the role is read from the database, so a role change applies immediately
    user = db.get(User, user_id)
    if user is None:
        raise invalid
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(role: Role):
    def check(user: CurrentUser) -> User:
        if user.role != role:
            raise AppError(403, "forbidden", f"{role.value.title()} access required")
        return user

    return check


Staff = Annotated[User, Depends(require(Role.STAFF))]
Student = Annotated[User, Depends(require(Role.STUDENT))]
