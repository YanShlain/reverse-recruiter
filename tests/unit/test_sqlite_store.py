"""SqliteStore: schema, upserts, uniqueness, composite key, persistence, concurrency, perf.

Design: docs/jobs-table-sqlite/design.md (Data Model; scenarios 1, 23, 25-27, 37, 39, 40;
FM-4, FM-8; Performance SLA: positions storage).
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
    for status in ("in_progress", "submitted", "skipped", "rejected", ""):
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
