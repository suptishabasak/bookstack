from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from sqlalchemy import update

from app.db import SessionLocal
from app.models import Borrowing
from tests.conftest import make_user


def borrow(client, who, book):
    return client.post("/borrowings", json={"book_id": book}, headers=who)


def code(response):
    return response.json()["error"]["code"]


def test_borrow_return_lifecycle(client, student, other, staff, make_book):
    book = make_book()
    loan = borrow(client, student, book)
    assert loan.status_code == 201
    data = loan.json()
    due = datetime.fromisoformat(data["due_at"]) - datetime.fromisoformat(data["borrowed_at"])
    assert due == timedelta(days=14)
    assert code(borrow(client, other, book)) == "unavailable"
    assert client.get(f"/books/{book}", headers=student).json()["available_copies"] == 0
    assert client.get("/borrowings/me?state=active", headers=student).json()["total"] == 1
    assert client.get("/borrowings/me", headers=other).json()["total"] == 0
    assert client.delete(f"/books/{book}", headers=staff).status_code == 409
    assert client.patch("/copies/1", json={"status": "AVAILABLE"}, headers=staff).status_code == 409

    url = f"/borrowings/{data['id']}/return"
    assert client.post(url, headers=other).status_code == 404
    assert client.post(url, headers=student).json()["returned_at"]
    assert code(client.post(url, headers=student)) == "already_returned"
    assert client.get("/borrowings/me?state=returned", headers=student).json()["total"] == 1
    assert borrow(client, other, book).status_code == 201


def test_staff_records_return_and_stats(client, student, staff, make_book):
    loan = borrow(client, student, make_book(copies=2)).json()
    stats = client.get("/stats", headers=staff).json()
    assert (stats["active_borrowings"], stats["copies"]["BORROWED"], stats["copies"]["AVAILABLE"]) == (1, 1, 1)
    assert client.get("/borrowings?state=active", headers=staff).json()["total"] == 1
    assert client.post(f"/borrowings/{loan['id']}/return", headers=staff).status_code == 200


def test_rules(client, student, make_book):
    books = [make_book(n, copies=2) for n in range(1, 5)]
    assert borrow(client, student, books[0]).status_code == 201
    assert code(borrow(client, student, books[0])) == "already_borrowed"
    assert borrow(client, student, books[1]).status_code == 201
    assert borrow(client, student, books[2]).status_code == 201
    assert code(borrow(client, student, books[3])) == "loan_limit"
    assert borrow(client, student, 999).status_code == 404
    assert client.post("/borrowings", json={}, headers=student).status_code == 422
    assert client.post("/borrowings/999/return", headers=student).status_code == 404


def test_overdue_blocks_borrowing(client, student, staff, make_book):
    first, second = make_book(1), make_book(2)
    borrow(client, student, first)
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.execute(update(Borrowing).values(borrowed_at=now - timedelta(days=20), due_at=now - timedelta(days=6)))
        db.commit()
    assert code(borrow(client, student, second)) == "overdue_loans"
    assert client.get("/borrowings?state=overdue", headers=staff).json()["items"][0]["overdue"] is True
    assert client.get("/stats", headers=staff).json()["overdue_borrowings"] == 1


def together(calls):
    barrier = Barrier(len(calls))

    def run(call):
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return sorted(r.status_code for r in pool.map(run, calls))


def test_race_for_last_copy(client, make_book):
    book = make_book()
    users = [make_user(f"r{i}@x.com") for i in range(8)]
    assert together([lambda u=u: borrow(client, u, book) for u in users]) == [201] + [409] * 7


def test_race_two_copies_same_student(client, student, make_book):
    book = make_book(copies=5)
    assert together([lambda: borrow(client, student, book)] * 5) == [201] + [409] * 4


def test_race_loan_limit(client, student, make_book):
    books = [make_book(n) for n in range(1, 7)]
    assert together([lambda b=b: borrow(client, student, b) for b in books]) == [201] * 3 + [409] * 3


def test_race_double_return(client, student, staff, make_book):
    loan = borrow(client, student, make_book()).json()
    url = f"/borrowings/{loan['id']}/return"
    assert together([lambda h=h: client.post(url, headers=h) for h in (student, staff)]) == [200, 409]


def test_race_archive_versus_borrow(client, student, staff, make_book):
    book = make_book()
    result = together([lambda: borrow(client, student, book), lambda: client.delete(f"/books/{book}", headers=staff)])
    # exactly one wins: borrowed then removal refused, or removed then borrow refused
    assert result in ([201, 409], [204, 404], [204, 409])
