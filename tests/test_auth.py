from datetime import datetime, timedelta, timezone

import jwt
import pytest

from tests.conftest import PASSWORD

NEW = {"email": "New@VITstudent.ac.in", "name": "New", "password": PASSWORD}


def test_register_login_me_never_exposes_hash(client):
    created = client.post("/auth/register", json=NEW)
    assert created.status_code == 201
    assert set(created.json()) == {"id", "email", "name", "role"}
    assert created.json()["role"] == "STUDENT"
    token = client.post("/auth/login", data={"username": NEW["email"], "password": PASSWORD}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "new@vitstudent.ac.in"
    assert "password" not in me.text


def test_duplicate_email_any_case(client):
    client.post("/auth/register", json=NEW)
    again = client.post("/auth/register", json={**NEW, "email": "new@vitstudent.ac.in"})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "email_taken")


@pytest.mark.parametrize("change", [{"role": "STAFF"}, {"password": "short"}, {"email": "nope"}, {"name": "  "}])
def test_register_rejects_bad_input_without_echoing_it(client, change):
    response = client.post("/auth/register", json={**NEW, **change})
    assert response.status_code == 422
    assert PASSWORD not in response.text
    assert all(set(d) == {"field", "message"} for d in response.json()["error"]["details"])


@pytest.mark.parametrize("email,password", [("a@vitstudent.ac.in", "wrong-password"), ("ghost@x.com", PASSWORD)])
def test_bad_login(client, student, email, password):
    response = client.post("/auth/login", data={"username": email, "password": password})
    assert (response.status_code, response.json()["error"]["code"]) == (401, "invalid_credentials")


def test_token_problems(client, student):
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    bad = [
        "garbage",
        jwt.encode({"sub": "1", "exp": past}, "test-secret-" * 4, algorithm="HS256"),
        jwt.encode({"sub": "1", "exp": past + timedelta(hours=1)}, "x" * 48, algorithm="HS256"),
        jwt.encode({"sub": "1"}, "test-secret-" * 4, algorithm="HS256"),
    ]
    assert client.get("/books").status_code == 401
    for token in bad:
        assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.parametrize("method,path", [
    ("post", "/books"), ("patch", "/books/1"), ("delete", "/books/1"), ("get", "/books/1/copies"),
    ("post", "/books/1/copies"), ("patch", "/copies/1"), ("get", "/borrowings"), ("get", "/stats"),
])
def test_student_cannot_use_staff_routes(client, student, method, path):
    valid = {"isbn": "9780000000001", "title": "t", "author": "a", "category": "c", "barcode": "x", "status": "RETIRED"}
    keys = {"/books": ["isbn", "title", "author", "category"], "/books/1": ["title"], "/books/1/copies": ["barcode"], "/copies/1": ["status"]}
    kwargs = {"json": {k: valid[k] for k in keys[path]}} if method in ("post", "patch") else {}
    assert client.request(method, path, headers=student, **kwargs).status_code == 403


def test_staff_cannot_borrow(client, staff, make_book):
    assert client.post("/borrowings", json={"book_id": make_book()}, headers=staff).status_code == 403
