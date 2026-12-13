STATUS: READY

## What was built
Round 3 fixes only. The review assigned no required backend change. I made two small fixes.
- `backend/infrastructure/sqlite/store.py`: the migration rollback is now guarded by `conn.in_transaction`. This stops a "no transaction is active" error from hiding the original one.
- `CLAUDE.md`: removed the stale lifecycle wording (table row and DetailsPanel description).

## Where each invariant and failure mode is handled
Unchanged from round 2. FM-1 and FM-2 (migration) are in `backend/infrastructure/sqlite/store.py:73-100`.

## Decisions and trade-offs
I left the other review nits alone to keep the change surgical: the duplicated stage-overlay rule, the redundant `is not None` check, and the `_SCHEMA` format trick.

## Local check results
`uv run pytest -q`: 328 passed.
