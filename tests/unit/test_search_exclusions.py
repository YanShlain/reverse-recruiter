"""SearchService with a real SqliteStore: positions upsert and exclusion filtering.

Design: docs/jobs-table-sqlite/design.md (scenario 22, Assumptions 4-5, Invariant 38; FM-3, FM-12).
"""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from backend.domain.entities import Job, ProfileSnapshot
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore
from backend.services.pipeline_service import PipelineService
from backend.services.search_service import SearchService
from tests.unit.test_pipeline_service import InMemoryJobStore

ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "max_days_old": None,
    "min_match_score": None,
    "work_type": [],
}


class _Store(InMemoryJobStore):
    async def merge_search_snapshot(self, jobs: list[Job], search_run_id: str) -> list[Job]:
        return jobs


class _Scorer:
    async def score(self, profile: ProfileSnapshot, job: Job) -> float:
        return 80.0


class _Gateway:
    """Fixed search ids; company per call comes from `companies` (cycled per search)."""

    def __init__(self, ids: list[str], companies: list[str] | None = None) -> None:
        self.ids = ids
        self.companies = companies or ["Acme Corp"]
        self.searches = 0
        self.fetched: list[str] = []

    async def ensure_session(self) -> None:
        return None

    async def get_my_profile(self) -> ProfileSnapshot:
        return ProfileSnapshot(headline="Engineer")

    async def search_jobs(self, filters: dict[str, Any]) -> list[str]:
        self.searches += 1
        return list(self.ids)

    async def get_job_details(self, job_id: str) -> Job:
        self.fetched.append(job_id)
        company = self.companies[min(self.searches, len(self.companies)) - 1]
        # No Premium insights block: a stored copy is never reused, every search refetches.
        return Job(
            job_id=job_id,
            company=company,
            position=f"Engineer {job_id}",
            published="1 day ago",
            work_type="Hybrid",
            description="plain posting",
        )

    async def ping(self) -> bool:
        return True


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / DB_FILE


def _service(gateway: Any, db_path: Path) -> tuple[SearchService, SqliteStore, _Store]:
    store = _Store()
    sqlite = SqliteStore(db_path)
    svc = SearchService(store, sqlite, gateway, _Scorer(), PipelineService(store, sqlite))
    return svc, sqlite, store


def _positions(db_path: Path) -> list[tuple[str, str, str, str]]:
    with closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT position_id, company, position, description FROM positions"
        ).fetchall()
    return sorted(rows)


async def test_example_mock_search_upserts_every_job(db_path: Path) -> None:
    # Given the mock gateway, When an all-five search runs, Then positions has 5 rows (FR-7)
    svc, _, _ = _service(MockLinkedInGateway(), db_path)
    shown = await svc.run_search(dict(ALL_FIVE))
    assert len(shown) == 5
    rows = _positions(db_path)
    assert [r[0] for r in rows] == ["1001", "1002", "1003", "1004", "1005"]
    assert rows[0] == ("1001", "Acme Corp", "Engineer — Role 1001", "Engineer — Role 1001")


async def test_edge_everything_filtered_out_still_upserts_retrieved_jobs(db_path: Path) -> None:
    # Given min score 100, When the search runs, Then [] is returned and all 5 are stored
    svc, _, _ = _service(MockLinkedInGateway(), db_path)
    shown = await svc.run_search({**ALL_FIVE, "min_match_score": 100})
    assert shown == []
    assert len(_positions(db_path)) == 5


async def test_edge_no_ids_upserts_nothing(db_path: Path) -> None:
    svc, _, _ = _service(_Gateway([]), db_path)
    assert await svc.run_search(dict(ALL_FIVE)) == []
    assert _positions(db_path) == []


async def test_edge_excluded_position_id_dropped_before_fetch(db_path: Path) -> None:
    # Given 2 excluded, When a search returns 1, 2, 3, Then 2 is never fetched, stored or shown
    gateway = _Gateway(["1", "2", "3"])
    svc, sqlite, store = _service(gateway, db_path)
    await sqlite.exclude_position("2", "Acme Corp", "Engineer 2")
    run = await svc.start(dict(ALL_FIVE))
    assert run.job_ids == ["1", "3"]
    shown = [j.job_id async for chunk in svc.iter_chunks(run) for j in chunk.jobs]
    assert shown == ["1", "3"]
    assert "2" not in gateway.fetched
    assert await store.get_by_job_id("2") is None
    assert [r[0] for r in _positions(db_path)] == ["1", "3"]


async def test_edge_excluded_company_stored_but_not_shown(db_path: Path) -> None:
    # Assumption 5: fetched, in the pipeline and in positions, never returned
    gateway = _Gateway(["1"], companies=["  BIGCO "])
    svc, sqlite, store = _service(gateway, db_path)
    await sqlite.exclude_company("BigCo")
    assert await svc.run_search(dict(ALL_FIVE)) == []
    assert gateway.fetched == ["1"]
    assert await store.get_by_job_id("1") is not None
    assert [r[0] for r in _positions(db_path)] == ["1"]


async def test_risk_fm3_same_id_twice_one_row(db_path: Path) -> None:
    """FM-3: 1001 twice in one search's pages, then again with a new company: one row, New Co."""
    gateway = _Gateway(["1001", "1001"], companies=["Old Co", "New Co"])
    svc, _, _ = _service(gateway, db_path)

    await svc.run_search(dict(ALL_FIVE))
    rows = _positions(db_path)
    assert rows == [("1001", "Old Co", "Engineer 1001", "Engineer 1001")]

    await svc.run_search(dict(ALL_FIVE))
    rows = _positions(db_path)
    assert rows == [("1001", "New Co", "Engineer 1001", "Engineer 1001")]

    # And the mock search run twice also keeps one row per id
    mock_svc, _, _ = _service(MockLinkedInGateway(), db_path)
    await mock_svc.run_search(dict(ALL_FIVE))
    await mock_svc.run_search(dict(ALL_FIVE))
    ids = [r[0] for r in _positions(db_path)]
    assert sorted(ids) == sorted(set(ids))
    assert sorted(ids) == ["1001", "1002", "1003", "1004", "1005"]


async def test_risk_fm12_exclusion_during_stream(db_path: Path) -> None:
    """FM-12: BigCo excluded after the first chunk; job 1003 never arrives but is upserted."""
    svc, sqlite, _ = _service(MockLinkedInGateway(), db_path)
    run = await svc.start(dict(ALL_FIVE))
    assert run.job_ids == ["1001", "1002", "1003", "1004", "1005"]

    received: list[list[str]] = []
    async for chunk in svc.iter_chunks(run, chunk_size=1):
        received.append([j.job_id for j in chunk.jobs])
        if len(received) == 1:
            await sqlite.exclude_company("BigCo")

    assert received[0] == ["1001"]
    later = [job_id for ids in received[1:] for job_id in ids]
    assert "1003" not in later
    assert sorted(later) == ["1002", "1004", "1005"]
    assert ("1003", "BigCo") in {(r[0], r[1]) for r in _positions(db_path)}
