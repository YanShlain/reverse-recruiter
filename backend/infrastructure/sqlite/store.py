import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.domain.entities import Job
from backend.domain.exclusions import company_key

DB_FILE = "reverse_recruiter.db"
BUSY_TIMEOUT_S = 5.0

_APPLICATIONS = """CREATE TABLE {name} (
  position_id       TEXT NOT NULL CHECK (position_id <> ''),
  company           TEXT NOT NULL,
  position_name     TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN
                      ('applied','screening','interview','offer','hired','withdrawn','rejected')),
  status_changed_at TEXT NOT NULL,
  PRIMARY KEY (position_id, status)
)"""

# Constraints enforce the invariants: the database decides conflicts, never a prior SELECT.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS positions (
  position_id TEXT NOT NULL PRIMARY KEY CHECK (position_id <> ''),
  company     TEXT NOT NULL,
  position    TEXT NOT NULL,
  description TEXT NOT NULL
);
{applications}
CREATE TABLE IF NOT EXISTS excluded_companies (
  company_key TEXT NOT NULL PRIMARY KEY CHECK (company_key <> ''),
  company     TEXT NOT NULL,
  excluded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS excluded_positions (
  position_id TEXT NOT NULL PRIMARY KEY CHECK (position_id <> ''),
  company     TEXT NOT NULL,
  position    TEXT NOT NULL,
  excluded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS last_search (
  id       INTEGER PRIMARY KEY CHECK (id = 1),
  filters  TEXT NOT NULL,
  saved_at TEXT NOT NULL
);
""".replace(
    "{applications}", _APPLICATIONS.format(name="IF NOT EXISTS applications") + ";"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SqliteStore:
    """Positions, applications, exclusions and the last search.

    One short-lived connection per operation (safe under concurrent requests and threads);
    `with conn` commits before the call returns. Synchronous sqlite3 inside async methods,
    like the JSON stores.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.executescript(_SCHEMA)
        self._migrate_applications()

    def _migrate_applications(self) -> None:
        """Rebuild `applications` when its CHECK predates 'rejected' (SQLite cannot alter a CHECK).

        BEGIN IMMEDIATE takes the write lock first, so concurrent starts migrate one at a time;
        the "already migrated?" test runs inside the lock. Any error rolls everything back.
        """
        conn = sqlite3.connect(self._path, timeout=BUSY_TIMEOUT_S, isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='applications'"
                ).fetchone()
                if row is not None and "'rejected'" not in row[0]:
                    conn.execute(_APPLICATIONS.format(name="applications_new"))
                    conn.execute(
                        "INSERT INTO applications_new(position_id, company, position_name, "
                        "status, status_changed_at) SELECT position_id, company, position_name, "
                        "status, status_changed_at FROM applications ORDER BY rowid"
                    )
                    conn.execute("DROP TABLE applications")
                    conn.execute("ALTER TABLE applications_new RENAME TO applications")
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:  # SQLite may already have rolled back on its own
                    conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        # Module global read at call time so tests can change the timeout.
        return sqlite3.connect(self._path, timeout=BUSY_TIMEOUT_S)

    async def upsert_positions(self, jobs: list[Job]) -> None:
        if not jobs:
            return
        rows = [(j.job_id, j.company, j.position, j.position) for j in jobs]
        with closing(self._connect()) as conn, conn:
            conn.executemany(
                "INSERT INTO positions(position_id, company, position, description) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(position_id) DO UPDATE SET "
                "company=excluded.company, position=excluded.position, "
                "description=excluded.description",
                rows,
            )

    async def excluded_company_keys(self) -> set[str]:
        with closing(self._connect()) as conn:
            return {r[0] for r in conn.execute("SELECT company_key FROM excluded_companies")}

    async def excluded_position_ids(self) -> set[str]:
        with closing(self._connect()) as conn:
            return {r[0] for r in conn.execute("SELECT position_id FROM excluded_positions")}

    async def exclude_company(self, company: str) -> bool:
        """True when newly excluded, False when the key was already there."""
        company = company.strip()
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO excluded_companies(company_key, company, excluded_at) "
                "VALUES (?, ?, ?) ON CONFLICT(company_key) DO NOTHING",
                (company_key(company), company, _now()),
            )
            return cur.rowcount == 1

    async def exclude_position(self, position_id: str, company: str, position: str) -> bool:
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO excluded_positions(position_id, company, position, excluded_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(position_id) DO NOTHING",
                (position_id, company, position, _now()),
            )
            return cur.rowcount == 1

    async def record_status(
        self, position_id: str, company: str, position_name: str, status: str, changed_at: datetime
    ) -> None:
        # A repeated status keeps its first company/position_name; only the date changes.
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO applications"
                "(position_id, company, position_name, status, status_changed_at) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(position_id, status) DO UPDATE SET "
                "status_changed_at=excluded.status_changed_at",
                (position_id, company, position_name, status, changed_at.isoformat()),
            )

    async def latest_stages(self) -> dict[str, str]:
        """position_id -> status of its latest row (newest status_changed_at, then rowid)."""
        with closing(self._connect()) as conn:
            return dict(
                conn.execute(
                    "SELECT position_id, status FROM ("
                    "SELECT position_id, status, ROW_NUMBER() OVER ("
                    "PARTITION BY position_id ORDER BY status_changed_at DESC, rowid DESC) AS rn "
                    "FROM applications) WHERE rn = 1"
                ).fetchall()
            )

    async def latest_status_dates(self) -> dict[str, str]:
        """position_id -> status_changed_at of the same latest row latest_stages() picks."""
        with closing(self._connect()) as conn:
            return dict(
                conn.execute(
                    "SELECT position_id, status_changed_at FROM ("
                    "SELECT position_id, status_changed_at, ROW_NUMBER() OVER ("
                    "PARTITION BY position_id ORDER BY status_changed_at DESC, rowid DESC) AS rn "
                    "FROM applications) WHERE rn = 1"
                ).fetchall()
            )

    async def save_last_search(self, filters: dict[str, Any]) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO last_search(id, filters, saved_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET filters=excluded.filters, "
                "saved_at=excluded.saved_at",
                (json.dumps(filters), _now()),
            )

    async def get_last_search(self) -> dict[str, Any] | None:
        """Raw stored JSON, unvalidated; None when absent or not a JSON object."""
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT filters FROM last_search WHERE id = 1").fetchone()
        if row is None:
            return None
        try:
            value = json.loads(row[0])
        except ValueError:
            return None
        return value if isinstance(value, dict) else None
