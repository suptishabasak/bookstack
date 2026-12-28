# Design

## Architecture
`routers` (HTTP, queries) → `services/loans.py` (borrowing transactions) → `models` (SQLAlchemy). Simple CRUD stays in routers; there is no repository layer. Endpoints are synchronous and run in FastAPI's thread pool.

## Schema
- `users`: unique email, Argon2 hash, role.
- `books`: title-level data, unique ISBN, `archived` flag.
- `book_copies`: one row per physical copy, unique barcode, status AVAILABLE / BORROWED / MAINTENANCE / RETIRED.
- `borrowings`: user, copy, borrowed/due/returned timestamps. `returned_at IS NULL` means active.

`books 1—n book_copies 1—n borrowings n—1 users`. A loan references the copy only; the book follows from it. Copy `status` partly mirrors active loans; both change in one transaction.

## Concurrency (READ COMMITTED)
1. Borrow locks the student row, so one student's borrows run one at a time and the limit, duplicate-title and overdue checks cannot be raced.
2. It then takes a free copy with `FOR UPDATE SKIP LOCKED`, so parallel students never get the same one.
3. A partial unique index on `borrowings(copy_id) WHERE returned_at IS NULL` is the database backstop.
4. Return locks the loan, then the copy. Removal locks the book, then its copies.

With `SKIP LOCKED`, a student can get "unavailable" while staff are editing the last copy; retrying works.

## API
| Method and path | Access |
|---|---|
| POST `/auth/register`, `/auth/login` | public |
| GET `/auth/me` | any user |
| GET `/books`, `/books/{id}` | any user |
| POST `/books`; PATCH, DELETE `/books/{id}` | staff |
| GET, POST `/books/{id}/copies`; PATCH `/copies/{id}` | staff |
| POST `/borrowings`; GET `/borrowings/me` | student |
| GET `/borrowings`; GET `/stats` | staff |
| POST `/borrowings/{id}/return` | owner or staff |
| GET `/health` | public |

Lists take `page` and `size` (max 100) and return `{items,total,page,size}`; a book's copy list is not paginated. Errors are `{"error":{"code","message","details?"}}`. Status codes: 401, 403, 404, 409 (rule conflicts), 422, 500.

## Assumptions and decisions
- Anyone can self-register as a student; there is no institutional email verification. Staff are created by CLI.
- 3 active loans, 14 days, one copy per title, no borrowing while anything is overdue. No fines, renewals or reservations.
- Students borrow for themselves; there is no staff checkout on a student's behalf.
- Students can read the catalogue only when signed in.
- Removing a book archives it and retires its copies, preserving history. Re-adding the ISBN restores it; copies stay retired until staff reactivate them.
- ISBNs are checked for shape, not checksum. ISBN-10 and ISBN-13 are not converted into each other.
- Timestamps are UTC.
- Tokens are stateless access tokens with no refresh or revocation. The role is re-read on each request.

## Not done
Login rate limiting (required before public exposure; a reverse proxy can do it), audit log of staff actions, trigram indexes (substring search scans the table, fine at small scale).
