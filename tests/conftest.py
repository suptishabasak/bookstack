import os

# must be set before the app is imported
URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://bookstack:bookstack@localhost:5432/bookstack_test")
assert URL.rsplit("/", 1)[-1].endswith("_test"), "refusing to wipe a database whose name does not end in _test"
os.environ.update(DATABASE_URL=URL, JWT_SECRET="test-secret-" * 4, ACCESS_TOKEN_MINUTES="60", LOAN_DAYS="14", MAX_ACTIVE_LOANS="3")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import create_token, hasher  # noqa: E402

PASSWORD = "correct-horse"
HASH = hasher.hash(PASSWORD)


@pytest.fixture(scope="session", autouse=True)
def schema():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean():
    with SessionLocal() as db:
        db.execute(text("TRUNCATE borrowings, book_copies, books, users RESTART IDENTITY CASCADE"))
        db.commit()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_user(email: str, role: Role = Role.STUDENT) -> dict:
    with SessionLocal() as db:
        user = User(email=email, name=email.split("@")[0], password_hash=HASH, role=role)
        db.add(user)
        db.commit()
        return {"Authorization": f"Bearer {create_token(user.id)}"}


@pytest.fixture
def staff():
    return make_user("staff@vit.ac.in", Role.STAFF)


@pytest.fixture
def student():
    return make_user("a@vitstudent.ac.in")


@pytest.fixture
def other():
    return make_user("b@vitstudent.ac.in")


@pytest.fixture
def make_book(client, staff):
    def make(n: int = 1, copies: int = 1, **fields) -> int:
        data = {"isbn": f"978000000{n:04d}", "title": f"Book {n}", "author": "Author", "category": "CS", **fields}
        response = client.post("/books", json=data, headers=staff)
        assert response.status_code == 201, response.text
        book_id = response.json()["id"]
        for i in range(copies):
            assert client.post(f"/books/{book_id}/copies", json={"barcode": f"{n}-{i}"}, headers=staff).status_code == 201
        return book_id

    return make
