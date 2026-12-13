"""SearchService with a real SqliteStore: a position rejected while a search streams.

Design: docs/progress-status-column/design.md (Data Model: Services; Invariant 34; FM-9).
Mock data: job ids 1001-1005; with all-five filters every one of them is shown.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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


async def test_risk_fm9_rejected_during_stream(tmp_path: Path) -> None:
    """FM-9: a position is set to rejected while a search is streaming."""
    store = _Store()
    sqlite = SqliteStore(tmp_path / DB_FILE)
    gateway = MockLinkedInGateway()
    svc = SearchService(store, sqlite, gateway, _Scorer(), PipelineService(store, sqlite))
    run = await svc.start(dict(ALL_FIVE))
    assert sorted(run.job_ids) == ["1001", "1002", "1003", "1004", "1005"]
    assert run.job_ids[0] != "1005", "1005 must come after the first chunk"

    chunks: list[list[str]] = []
    async for chunk in svc.iter_chunks(run, chunk_size=1):
        if not chunks:
            # After the first chunk, 1005 becomes rejected (as a PATCH would record it)
            await sqlite.record_status(
                "1005", "CloudNine", "Engineer — Role 1005", "rejected", datetime.now(UTC)
            )
        chunks.append([j.job_id for j in chunk.jobs])

    shown = [job_id for ids in chunks for job_id in ids]
    assert "1005" not in shown
    assert sorted(shown) == ["1001", "1002", "1003", "1004"]
