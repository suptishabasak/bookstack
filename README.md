# BookStack

Backend for VIT Vellore's Central Library: students borrow and return physical copies; staff manage the collection.

## Features
- Student registration, JWT login, STUDENT/STAFF roles
- Search and filter by title, author, ISBN, category and availability, with pagination
- Copy-level tracking, borrowing history, due dates, returns
- Staff: books, copies, all borrowings, returns, statistics

## Stack
Python 3.12, FastAPI, PostgreSQL 16, SQLAlchemy 2.0, Alembic, Pydantic v2, PyJWT, Argon2, pytest.

## Setup
With PostgreSQL running:

```bash
psql -U postgres -c "CREATE ROLE bookstack LOGIN PASSWORD 'bookstack'"
psql -U postgres -c "CREATE DATABASE bookstack OWNER bookstack"
psql -U postgres -c "CREATE DATABASE bookstack_test OWNER bookstack"

python3.12 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then set JWT_SECRET
alembic upgrade head
python -m app.create_staff librarian@vit.ac.in "Head Librarian"
uvicorn app.main:app --reload
```

Swagger UI: http://localhost:8000/docs (click **Authorize**; the username is your email).

## Environment variables
| Name | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | required | `postgresql+psycopg://user:pass@host:5432/db` |
| `JWT_SECRET` | required, 32+ characters | Signs tokens |
| `ACCESS_TOKEN_MINUTES` | 60 | Token lifetime |
| `LOAN_DAYS` | 14 | Loan period |
| `MAX_ACTIVE_LOANS` | 3 | Books per student |
| `TEST_DATABASE_URL` | local `bookstack_test` | Set in the shell, not `.env`. **Wiped by tests** |

## Tests
```bash
pytest
```

## Docker
Put `JWT_SECRET` in `.env`, then:

```bash
docker compose up --build
docker compose exec api python -m app.create_staff librarian@vit.ac.in "Head Librarian"
```

On a hosting platform, deploy the Dockerfile with a managed PostgreSQL, set the two required variables and terminate TLS in front of the app. The URL must start with `postgresql+psycopg://`.
