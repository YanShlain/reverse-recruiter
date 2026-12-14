"""SqliteStore: schema, upserts, uniqueness, composite key, persistence, concurrency, perf.

Design: docs/jobs-table-sqlite/design.md (Data Model; scenarios 1, 23, 25-27, 37, 39, 40;
FM-4, FM-8; Performance SLA: positions storage).
The `rejected` stage, the CHECK migration and `latest_stages()` (tests from
`test_edge_applications_check_accepts_rejected` down): docs/progress-status-column/design.md
(Data Model; scenarios 17, 24, 25; FM-1, FM-2, FM-5; Performance SLA: latest_stages).
"""

import asyncio
import sqlite3
import threading
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from backend.domain.entities import Job
from backend.domain.exclusions import company_key
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore

TABLES = {"positions", "applications", "excluded_companies", "excluded_positions", "last_search"}


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / DB_FILE


@pytest.fixture
def store(db_path: Path) -> SqliteStore:
    return SqliteStore(db_path)


def _rows(path: Path, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(path)) as conn:
        return list(conn.execute(sql, params).fetchall())


def _job(job_id: str, company: str = "Acme Corp", position: str = "Backend developer") -> Job:
    return Job(job_id=job_id, company=company, position=position, description="posting text")


def test_example_db_file_name_is_the_documented_one() -> None:
    assert DB_FILE == "reverse_recruiter.db"


def test_example_schema_has_the_five_tables(store: SqliteStore, db_path: Path) -> None:
    # Given a new store, Then the five tables exist with the documented columns
    names = {r[0] for r in _rows(db_path, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert names >= TABLES
    cols = {t: {r[1] for r in _rows(db_path, f"PRAGMA table_info({t})")} for t in TABLES}
    assert cols["positions"] == {"position_id", "company", "position", "description"}
    assert cols["applications"] == {
        "position_id",
        "company",
        "position_name",
        "status",
        "status_changed_at",
    }
    assert {"company_key", "company", "excluded_at"} <= cols["excluded_companies"]
    assert {"position_id", "company", "position", "excluded_at"} <= cols["excluded_positions"]
    assert {"id", "filters", "saved_at"} <= cols["last_search"]


async def test_example_upsert_positions_stores_position_name_as_description(
    store: SqliteStore, db_path: Path
) -> None:
    # Given a job, When it is upserted, Then description holds the position name (FR-7)
    await store.upsert_positions([_job("1001", "Acme Corp", "Engineer — Role 1001")])
    assert _rows(db_path, "SELECT position_id, company, position, description FROM positions") == [
        ("1001", "Acme Corp", "Engineer — Role 1001", "Engineer — Role 1001")
    ]


async def test_edge_same_position_twice_keeps_one_row_with_latest_values(
    store: SqliteStore, db_path: Path
) -> None:
    await store.upsert_positions([_job("1001", "Old Co", "Old title")])
    await store.upsert_positions([_job("1001", "New Co", "New title"), _job("1002")])
    rows = _rows(db_path, "SELECT position_id, company, position, description FROM positions")
    assert sorted(rows) == [
        ("1001", "New Co", "New title", "New title"),
        ("1002", "Acme Corp", "Backend developer", "Backend developer"),
    ]


async def test_edge_upsert_empty_list_writes_nothing(store: SqliteStore, db_path: Path) -> None:
    await store.upsert_positions([])
    assert _rows(db_path, "SELECT COUNT(*) FROM positions") == [(0,)]


def test_edge_company_key_is_trimmed_lowercase() -> None:
    assert company_key("  ACME corp ") == "acme corp"
    assert company_key("Acme Corp") == company_key("acme corp")


async def test_edge_exclude_company_is_unique_by_key(store: SqliteStore, db_path: Path) -> None:
    # Given "Acme Corp" excluded, When "  ACME corp " is excluded, Then no second row (FM-2)
    assert await store.exclude_company("Acme Corp") is True
    assert await store.exclude_company("  ACME corp ") is False
    rows = _rows(db_path, "SELECT company_key, company FROM excluded_companies")
    assert rows == [("acme corp", "Acme Corp")]
    assert await store.excluded_company_keys() == {"acme corp"}


async def test_edge_exclude_position_is_unique_by_id(store: SqliteStore, db_path: Path) -> None:
    assert await store.exclude_position("1001", "Acme Corp", "Engineer") is True
    assert await store.exclude_position("1001", "Other", "Other title") is False
    rows = _rows(db_path, "SELECT position_id, company, position FROM excluded_positions")
    assert rows == [("1001", "Acme Corp", "Engineer")]
    assert await store.excluded_position_ids() == {"1001"}


async def test_edge_applications_composite_key_repeat_updates_date(
    store: SqliteStore, db_path: Path
) -> None:
    # Given an applied and a screening row, When screening is recorded again later,
    # Then still one row per (id, status), only the screening date changed (FR-8)
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    await store.record_status("1001", "Acme Corp", "Engineer", "applied", t0)
    await store.record_status("1001", "Acme Corp", "Engineer", "screening", t0)
    await store.record_status("1001", "Renamed", "Renamed title", "screening", t0 + timedelta(1))
    rows = _rows(
        db_path,
        "SELECT position_id, company, position_name, status, status_changed_at "
        "FROM applications ORDER BY status",
    )
    assert len(rows) == 2
    applied, screening = rows
    assert applied[:4] == ("1001", "Acme Corp", "Engineer", "applied")
    assert datetime.fromisoformat(applied[4]) == t0
    # Assumption 12: a repeat keeps its first company and position name
    assert screening[:4] == ("1001", "Acme Corp", "Engineer", "screening")
    assert datetime.fromisoformat(screening[4]) == t0 + timedelta(1)


def test_edge_applications_status_check_rejects_lifecycle_states(
    store: SqliteStore, db_path: Path
) -> None:
    for status in ("in_progress", "submitted", "skipped", "Rejected", ""):
        with closing(sqlite3.connect(db_path)) as conn, pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO applications VALUES (?, ?, ?, ?, ?)",
                ("1001", "Acme", "Eng", status, "2026-01-01T00:00:00+00:00"),
            )


def test_edge_empty_ids_rejected_by_check(store: SqliteStore, db_path: Path) -> None:
    statements = [
        ("INSERT INTO positions VALUES (?, ?, ?, ?)", ("", "c", "p", "p")),
        ("INSERT INTO excluded_companies VALUES (?, ?, ?)", ("", "c", "t")),
        ("INSERT INTO excluded_positions VALUES (?, ?, ?, ?)", ("", "c", "p", "t")),
        ("INSERT INTO last_search VALUES (?, ?, ?)", (2, "{}", "t")),
    ]
    for sql, params in statements:
        with closing(sqlite3.connect(db_path)) as conn, pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql, params)


async def test_edge_last_search_is_one_row(store: SqliteStore, db_path: Path) -> None:
    assert await store.get_last_search() is None
    await store.save_last_search({"keywords": "first"})
    await store.save_last_search({"keywords": "second", "max_pages": 2})
    assert await store.get_last_search() == {"keywords": "second", "max_pages": 2}
    assert _rows(db_path, "SELECT COUNT(*) FROM last_search") == [(1,)]


async def test_edge_second_store_on_same_file_sees_everything(db_path: Path) -> None:
    # Given writes through one store, When a new store opens the same file (restart),
    # Then every write is there (NFR-1)
    first = SqliteStore(db_path)
    await first.upsert_positions([_job("1001")])
    await first.exclude_company("BigCo")
    await first.exclude_position("1002", "TechStart", "Eng")
    await first.record_status("1001", "Acme Corp", "Eng", "applied", datetime.now(UTC))
    await first.save_last_search({"keywords": "x"})

    second = SqliteStore(db_path)
    assert await second.excluded_company_keys() == {"bigco"}
    assert await second.excluded_position_ids() == {"1002"}
    assert await second.get_last_search() == {"keywords": "x"}
    assert _rows(db_path, "SELECT position_id FROM positions") == [("1001",)]
    assert _rows(db_path, "SELECT position_id, status FROM applications") == [("1001", "applied")]


def test_risk_fm4_concurrent_upserts_same_key(store: SqliteStore, db_path: Path) -> None:
    """FM-4: 8 threads upsert position 1001 and exclude 1001, 25 times each, on one file."""
    errors: list[Exception] = []
    barrier = threading.Barrier(8)

    def worker(i: int) -> None:
        try:
            barrier.wait()
            for _ in range(25):
                job = Job(job_id="1001", company=f"C{i}", position=f"P{i}", description="d")
                asyncio.run(store.upsert_positions([job]))
                asyncio.run(store.exclude_position("1001", f"C{i}", f"P{i}"))
        except Exception as e:  # collected so the main thread can assert on it
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    positions = _rows(db_path, "SELECT position_id, company FROM positions")
    assert len(positions) == 1
    assert positions[0][0] == "1001"
    assert positions[0][1] in {f"C{i}" for i in range(8)}
    assert _rows(db_path, "SELECT COUNT(*) FROM excluded_positions") == [(1,)]


async def test_edge_hostile_text_stored_verbatim(store: SqliteStore, db_path: Path) -> None:
    # FM-8 at store level (the risk test is test_api_exclusions.py::test_risk_fm8_*)
    sql_like = "Robert'); DROP TABLE positions;--"
    html = "<img src=x onerror=alert(1)>"
    quoted = 'O\'Brien "Lead"'
    assert await store.exclude_company(sql_like) is True
    assert await store.exclude_position("2001", html, quoted) is True
    await store.upsert_positions([_job("2001", html, quoted)])

    assert _rows(db_path, "SELECT company FROM excluded_companies") == [(sql_like,)]
    assert _rows(db_path, "SELECT company, position FROM excluded_positions") == [(html, quoted)]
    assert _rows(db_path, "SELECT company, position FROM positions") == [(html, quoted)]
    await store.upsert_positions([_job("2002")])
    assert _rows(db_path, "SELECT COUNT(*) FROM positions") == [(2,)]


async def test_perf_upsert_100_positions_into_50k(store: SqliteStore, db_path: Path) -> None:
    # Given positions pre-filled with 50,000 rows and 20 chunks of 5 jobs built up front
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.executemany(
            "INSERT INTO positions VALUES (?, ?, ?, ?)",
            ((f"pre-{i}", f"Co {i}", f"Pos {i}", f"Pos {i}") for i in range(50_000)),
        )
    chunks = [
        [_job(f"new-{c}-{i}", f"Co {c}", f"Pos {c}-{i}") for i in range(5)] for c in range(20)
    ]
    await store.upsert_positions([_job("warm-up")])

    # When the 20 chunks are upserted
    start = time.perf_counter()
    for chunk in chunks:
        await store.upsert_positions(chunk)
    elapsed = time.perf_counter() - start

    # Then 100 jobs take under 1 s (NFR-3)
    assert elapsed < 1.0, f"{elapsed:.3f}s for 100 jobs"
    assert _rows(db_path, "SELECT COUNT(*) FROM positions") == [(50_000 + 1 + 100,)]


# ---------- progress-status-column: rejected stage, migration, latest_stages ----------

STAGES = ("applied", "screening", "interview", "offer", "hired", "withdrawn", "rejected")

# The applications table as it was before this job: the CHECK has no 'rejected'.
_OLD_SCHEMA = """
CREATE TABLE positions (
  position_id TEXT NOT NULL PRIMARY KEY CHECK (position_id <> ''),
  company     TEXT NOT NULL,
  position    TEXT NOT NULL,
  description TEXT NOT NULL
);
CREATE TABLE applications (
  position_id       TEXT NOT NULL CHECK (position_id <> ''),
  company           TEXT NOT NULL,
  position_name     TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN
                      ('applied','screening','interview','offer','hired','withdrawn')),
  status_changed_at TEXT NOT NULL,
  PRIMARY KEY (position_id, status)
);
CREATE TABLE excluded_companies (
  company_key TEXT NOT NULL PRIMARY KEY CHECK (company_key <> ''),
  company     TEXT NOT NULL,
  excluded_at TEXT NOT NULL
);
CREATE TABLE excluded_positions (
  position_id TEXT NOT NULL PRIMARY KEY CHECK (position_id <> ''),
  company     TEXT NOT NULL,
  position    TEXT NOT NULL,
  excluded_at TEXT NOT NULL
);
CREATE TABLE last_search (
  id       INTEGER PRIMARY KEY CHECK (id = 1),
  filters  TEXT NOT NULL,
  saved_at TEXT NOT NULL
);
"""
_OLD_ROWS = [
    ("9001", "Legacy One", "Engineer 9001", "screening", "2026-10-01T09:00:00+00:00"),
    ("9002", "Legacy Two", "Engineer 9002", "withdrawn", "2026-10-02T09:00:00+00:00"),
    ("9003", "Legacy Three", "Engineer 9003", "withdrawn", "2026-10-03T09:00:00+00:00"),
]
_APP_COLUMNS = "position_id, company, position_name, status, status_changed_at"


def _write_old_db(path: Path) -> None:
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(_OLD_SCHEMA)
        conn.executemany(
            f"INSERT INTO applications({_APP_COLUMNS}) VALUES (?, ?, ?, ?, ?)", _OLD_ROWS
        )
        conn.execute("INSERT INTO positions VALUES ('9001', 'Legacy One', 'Engineer 9001', 'x')")


def _applications_sql(path: Path) -> str:
    rows = _rows(path, "SELECT sql FROM sqlite_master WHERE type='table' AND name='applications'")
    assert len(rows) == 1
    return str(rows[0][0])


def _table_names(path: Path) -> set[str]:
    return {r[0] for r in _rows(path, "SELECT name FROM sqlite_master WHERE type='table'")}


def _insert_status(path: Path, position_id: str, status: str) -> None:
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            f"INSERT INTO applications({_APP_COLUMNS}) VALUES (?, ?, ?, ?, ?)",
            (position_id, "Acme", "Eng", status, "2026-11-01T00:00:00+00:00"),
        )


async def test_edge_applications_check_accepts_rejected(
    store: SqliteStore, db_path: Path
) -> None:
    # Given a new store, When every one of the 7 stages is written, Then all are stored (FR-2)
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    for i, stage in enumerate(STAGES):
        await store.record_status("1001", "Acme Corp", "Engineer", stage, t0 + timedelta(i))
    stored = {r[0] for r in _rows(db_path, "SELECT status FROM applications")}
    assert stored == set(STAGES)
    _insert_status(db_path, "1002", "rejected")
    assert "'rejected'" in _applications_sql(db_path)


async def test_edge_latest_stages_empty_table_is_empty_dict(store: SqliteStore) -> None:
    assert await store.latest_stages() == {}


async def test_edge_latest_stages_reset_earlier_stage_is_latest(store: SqliteStore) -> None:
    # Scenario 24 at store level: screening -> interview -> screening again = screening
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    await store.record_status("1001", "Acme Corp", "Engineer", "screening", t0)
    await store.record_status("1001", "Acme Corp", "Engineer", "interview", t0 + timedelta(1))
    await store.record_status("1001", "Acme Corp", "Engineer", "screening", t0 + timedelta(2))
    await store.record_status("1003", "BigCo", "Engineer", "applied", t0)
    await store.record_status("1003", "BigCo", "Engineer", "interview", t0 + timedelta(1))
    assert await store.latest_stages() == {"1001": "screening", "1003": "interview"}


async def test_edge_latest_stages_go_by_time_not_by_insert_order(store: SqliteStore) -> None:
    # Assumption 1: greatest status_changed_at wins, even when written before an older row
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    await store.record_status("1001", "Acme Corp", "Engineer", "interview", t0 + timedelta(1))
    await store.record_status("1001", "Acme Corp", "Engineer", "applied", t0)
    assert await store.latest_stages() == {"1001": "interview"}


def test_risk_fm1_old_check_migrated_rows_kept(db_path: Path) -> None:
    """FM-1: an existing database with the old applications CHECK (no 'rejected')."""
    _write_old_db(db_path)
    before = _rows(db_path, f"SELECT {_APP_COLUMNS} FROM applications ORDER BY rowid")
    assert "'rejected'" not in _applications_sql(db_path)

    store = SqliteStore(db_path)

    # The 3 rows are exactly the same, the CHECK now has 'rejected', no leftover table
    assert _rows(db_path, f"SELECT {_APP_COLUMNS} FROM applications ORDER BY rowid") == before
    assert "'rejected'" in _applications_sql(db_path)
    assert "applications_new" not in _table_names(db_path)
    assert _rows(db_path, "SELECT position_id FROM positions") == [("9001",)]
    # A rejected row is accepted; values outside the 7 stages are still refused
    changed_at = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
    asyncio.run(store.record_status("9001", "Legacy One", "Engineer 9001", "rejected", changed_at))
    with closing(sqlite3.connect(db_path)) as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            f"INSERT INTO applications({_APP_COLUMNS}) VALUES (?, ?, ?, ?, ?)",
            ("9002", "x", "y", "in_progress", "2026-12-02T00:00:00+00:00"),
        )
    assert asyncio.run(store.latest_stages()) == {
        "9001": "rejected",
        "9002": "withdrawn",
        "9003": "withdrawn",
    }

    # A second store on the migrated file changes nothing
    after_patch = _rows(db_path, f"SELECT {_APP_COLUMNS} FROM applications ORDER BY rowid")
    assert len(after_patch) == 4
    SqliteStore(db_path)
    assert _rows(db_path, f"SELECT {_APP_COLUMNS} FROM applications ORDER BY rowid") == after_patch
    assert "applications_new" not in _table_names(db_path)


def test_risk_fm2_concurrent_migration(db_path: Path) -> None:
    """FM-2: two or more stores migrate the same old file at once (4 threads, one barrier)."""
    _write_old_db(db_path)
    before = sorted(_rows(db_path, f"SELECT {_APP_COLUMNS} FROM applications"))
    errors: list[BaseException] = []
    barrier = threading.Barrier(4)

    def worker() -> None:
        try:
            barrier.wait()
            SqliteStore(db_path)
        except BaseException as e:  # collected so the main thread can assert on it
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert sorted(_rows(db_path, f"SELECT {_APP_COLUMNS} FROM applications")) == before
    assert len(before) == 3
    assert "applications_new" not in _table_names(db_path)
    _insert_status(db_path, "9001", "rejected")
    assert _rows(db_path, "SELECT COUNT(*) FROM applications") == [(4,)]


async def test_risk_fm5_equal_timestamps_latest_is_last_inserted(store: SqliteStore) -> None:
    """FM-5: two stages of one position with the same timestamp give a random latest stage."""
    t = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    await store.record_status("1001", "Acme Corp", "Engineer", "applied", t)
    await store.record_status("1001", "Acme Corp", "Engineer", "screening", t)
    # The reverse insert order on another position: the tie is broken by insertion, not by name
    await store.record_status("1002", "TechStart", "Engineer", "screening", t)
    await store.record_status("1002", "TechStart", "Engineer", "applied", t)
    for _ in range(10):
        assert await store.latest_stages() == {"1001": "screening", "1002": "applied"}


async def test_perf_latest_stages_5000_rows(store: SqliteStore, db_path: Path) -> None:
    # Given 5,000 applications rows over 2,000 positions, inserted outside the timed region:
    # position n % 2000 gets stage STAGES[n // 2000], one second later than the previous row
    base = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        (f"p{n % 2000}", "Co", "Pos", STAGES[n // 2000], (base + timedelta(seconds=n)).isoformat())
        for n in range(5000)
    ]
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.executemany(f"INSERT INTO applications({_APP_COLUMNS}) VALUES (?, ?, ?, ?, ?)", rows)
    warm = await store.latest_stages()

    # When latest_stages() is called 20 times
    timings: list[float] = []
    for _ in range(20):
        start = time.perf_counter()
        await store.latest_stages()
        timings.append(time.perf_counter() - start)

    # Then every call is under 50 ms and the answer is right
    assert max(timings) < 0.05, f"slowest call {max(timings) * 1000:.1f} ms"
    assert len(warm) == 2000
    assert warm["p0"] == "interview"  # rows 0, 2000, 4000
    assert warm["p1999"] == "screening"  # rows 1999, 3999


# ---------- status-date-row-numbers: latest_status_dates() ----------
# docs/status-date-row-numbers/design.md (Data Model; scenarios 17, 18, 24, 25; FM-1, FM-3)


async def test_example_latest_status_dates_empty_without_rows(store: SqliteStore) -> None:
    assert await store.latest_status_dates() == {}


async def test_example_latest_status_dates_is_the_date_of_the_latest_row(
    store: SqliteStore,
) -> None:
    # Given applied (12-10) and screening (12-14) for 1001, and one row for 1002
    await store.record_status(
        "1001", "Acme", "Eng", "applied", datetime(2026, 12, 10, 9, tzinfo=UTC)
    )
    await store.record_status(
        "1001", "Acme", "Eng", "screening", datetime(2026, 12, 14, 10, tzinfo=UTC)
    )
    await store.record_status(
        "1002", "Tech", "Eng", "applied", datetime(2026, 12, 11, 8, tzinfo=UTC)
    )
    # Then each position maps to the stored text of its latest row
    assert await store.latest_status_dates() == {
        "1001": "2026-12-14T10:00:00+00:00",
        "1002": "2026-12-11T08:00:00+00:00",
    }


async def test_edge_latest_status_dates_tie_goes_to_the_later_rowid(store: SqliteStore) -> None:
    t = datetime(2026, 12, 14, 10, tzinfo=UTC)
    await store.record_status("1001", "Acme", "Eng", "applied", t)
    await store.record_status("1001", "Acme", "Eng", "screening", t)
    assert await store.latest_stages() == {"1001": "screening"}
    assert await store.latest_status_dates() == {"1001": t.isoformat()}


async def test_risk_fm1_stage_and_date_come_from_the_same_row(store: SqliteStore) -> None:
    """FM-1: screening on 12-14, then applied (inserted later) dated 12-10 for one position."""
    await store.record_status(
        "1001", "Acme", "Eng", "screening", datetime(2026, 12, 14, tzinfo=UTC)
    )
    await store.record_status("1001", "Acme", "Eng", "applied", datetime(2026, 12, 10, tzinfo=UTC))
    assert await store.latest_stages() == {"1001": "screening"}
    assert await store.latest_status_dates() == {"1001": "2026-12-14T00:00:00+00:00"}


async def test_risk_fm3_re_set_stage_moves_the_date_to_the_third_write(
    store: SqliteStore,
) -> None:
    """FM-3: applied, screening, applied again: the latest row is applied with the third time."""
    await store.record_status("1001", "Acme", "Eng", "applied", datetime(2026, 12, 1, tzinfo=UTC))
    await store.record_status("1001", "Acme", "Eng", "screening", datetime(2026, 12, 2, tzinfo=UTC))
    await store.record_status("1001", "Acme", "Eng", "applied", datetime(2026, 12, 3, tzinfo=UTC))
    assert await store.latest_stages() == {"1001": "applied"}
    assert await store.latest_status_dates() == {"1001": "2026-12-03T00:00:00+00:00"}
