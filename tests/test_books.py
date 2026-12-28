import pytest


def test_search_filter_paginate(client, student, make_book):
    make_book(1, title="Algorithms", author="Cormen")
    make_book(2, title="Databases", author="Korth", category="DB", copies=0)
    make_book(3, title="100% Python", author="Ramalho")

    def titles(query):
        return [b["title"] for b in client.get(f"/books?{query}", headers=student).json()["items"]]

    assert titles("q=corm") == ["Algorithms"]
    assert titles("title=data") == ["Databases"]
    assert titles("author=korth") == ["Databases"]
    assert titles("isbn=978-000000-0001") == ["Algorithms"]
    assert titles("category=db") == ["Databases"]
    assert titles("available=false") == ["Databases"]
    assert titles("q=%25") == ["100% Python"]  # wildcard is literal
    page = client.get("/books?size=2&page=2", headers=student).json()
    assert (page["total"], len(page["items"])) == (3, 1)


@pytest.mark.parametrize("path", ["/books?size=101", "/books?page=0", "/books/0", "/books/99999999999", "/books?q=a%00b"])
def test_invalid_requests_are_422(client, student, path):
    response = client.get(path, headers=student)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"


def test_unknown_routes_use_error_shape(client):
    assert client.get("/nope").json()["error"]["code"] == "not_found"


def test_manage_books_and_copies(client, staff, student, make_book):
    book = make_book(1)
    duplicate = {"isbn": "9780000000001", "title": "x", "author": "y", "category": "z"}
    assert client.post("/books", json=duplicate, headers=staff).status_code == 409
    assert client.post(f"/books/{book}/copies", json={"barcode": "1-0"}, headers=staff).status_code == 409
    assert client.patch(f"/books/{book}", json={"title": "New"}, headers=staff).json()["title"] == "New"
    assert client.patch(f"/books/{book}", json={"title": None}, headers=staff).status_code == 422
    assert client.patch("/copies/1", json={"status": "MAINTENANCE"}, headers=staff).status_code == 200
    assert client.get(f"/books/{book}", headers=student).json()["available_copies"] == 0
    assert client.patch("/copies/1", json={"status": "BORROWED"}, headers=staff).status_code == 409
    assert client.delete(f"/books/{book}", headers=staff).status_code == 204
    assert client.get(f"/books/{book}", headers=student).status_code == 404
    assert client.patch("/copies/1", json={"status": "AVAILABLE"}, headers=staff).status_code == 409
    assert client.post("/books", json=duplicate, headers=staff).json()["id"] == book
