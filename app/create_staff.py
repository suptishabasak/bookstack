"""Usage: python -m app.create_staff EMAIL "Full Name"  (prompts for the password)"""
import getpass
import sys

from pydantic import ValidationError
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Role, User
from app.schemas import RegisterIn
from app.security import hasher


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        data = RegisterIn(email=sys.argv[1], name=sys.argv[2], password=getpass.getpass())
    except ValidationError as e:
        sys.exit("; ".join(f"{x['loc'][0]}: {x['msg']}" for x in e.errors()))
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == data.email.lower())):
            sys.exit("That email is already registered")
        db.add(User(email=data.email.lower(), name=data.name, password_hash=hasher.hash(data.password), role=Role.STAFF))
        db.commit()
    print("Staff account created")


if __name__ == "__main__":
    main()
