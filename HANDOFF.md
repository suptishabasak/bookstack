# Handoff

## Completed
- Phase 1: models, config, migration 0001 (upgrade, downgrade, `alembic check` verified).
- Phase 2: auth, books, copies, borrowing, returns, stats, staff CLI.
- Phase 3: tests (35 passing, includes concurrency), docs, Docker files.

## Decisions
See DESIGN.md. Lock order: user then copy; book then copies.

## Failing tests
None.

## Next steps
1. `docker compose up --build` (not yet run).
2. Fill in the review section of AI_USE.md.
3. Commit to Git; add login rate limiting before any public deployment.
