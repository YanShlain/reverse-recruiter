"""FR-12: stored jobs without the Premium insights block are refetched; pipeline state survives.

Design: docs/company-growth/design.md (scenarios 25-26; FM-9, FM-10).
"""

from datetime import UTC, datetime
from typing import Any

from backend.domain.entities import InterviewEvent, Job, PipelineJob, ProfileSnapshot
from backend.config import settings
from backend.domain.enums import InterviewType, LifecycleState, ProgressStage
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore
from backend.services.pipeline_service import PipelineService
from backend.services.search_service import SearchService
from tests.unit.test_pipeline_service import InMemoryJobStore

BLOCK_88 = (
    "Exclusive Job Seeker Insights about Acme Corp\n\n"
    "Hiring & headcount\nThe company grew with 63% employee percentage difference\n\n"
    "Total employees\n\n88%\n\nCompany-wide\n\n2 year growth\n\n"
    "69%\n\nEngineering\n\n2 year growth"
)


class _Gateway:
    """Fake LinkedIn gateway: fixed search ids, counted detail fetches."""

    def __init__(self, ids: list[str], details: dict[str, Job] | None = None) -> None:
        self.ids = ids
        self.details = details or {}
        self.fetched: list[str] = []

    async def ensure_session(self) -> None:
        return None

    async def get_my_profile(self) -> ProfileSnapshot:
        return ProfileSnapshot(headline="Engineer")

    async def search_jobs(self, filters: dict[str, Any]) -> list[str]:
        return self.ids

    async def get_job_details(self, job_id: str) -> Job:
        self.fetched.append(job_id)
        default = Job(job_id=job_id, position="Engineer", description="fresh")
        return self.details.get(job_id, default)

    async def ping(self) -> bool:
        return True


class _Store(InMemoryJobStore):
    async def merge_search_snapshot(self, jobs: list[Job], search_run_id: str) -> list[Job]:
        return jobs


class _Scorer:
    async def score(self, profile: ProfileSnapshot, job: Job) -> float:
        return 1.0


_NO_FILTERS: dict[str, Any] = {"keywords": "x", "max_days_old": None, "min_match_score": None}


def _service(store: _Store, gateway: _Gateway) -> SearchService:
    sqlite = SqliteStore(settings.data_dir / DB_FILE)
    return SearchService(store, sqlite, gateway, _Scorer(), PipelineService(store, sqlite))


def _stored_with_state(description: str) -> PipelineJob:
    return PipelineJob(
        job_id="1001",
        position="Engineer",
        description=description,
        lifecycle_status=LifecycleState.SUBMITTED,
        progress_stage=ProgressStage.INTERVIEW,
        submitted_at=datetime(2026, 11, 1, 10, 0, tzinfo=UTC),
        interviews=[
            InterviewEvent(
                id="ev1",
                datetime=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
                with_whom="CTO",
                interview_type=InterviewType.VIDEO,
            )
        ],
    )


async def test_example_refetch_updates_growth_and_keeps_state() -> None:
    # Given a submitted job in the interview stage, stored without the insights block
    store = _Store()
    await store.upsert_pipeline(_stored_with_state("Looking for an engineer."))
    text = "Looking for an engineer.\n\n" + BLOCK_88
    fresh = Job(job_id="1001", position="Engineer", description=text)
    gateway = _Gateway(["1001"], {"1001": fresh})
    # When a search returns it
    results = await _service(store, gateway).run_search(dict(_NO_FILTERS))
    # Then it is refetched, its growth is stored, and its pipeline state is unchanged
    assert gateway.fetched == ["1001"]
    assert [j.headcount_growth_pct for j in results] == [88.0]
    stored = await store.get_by_job_id("1001")
    assert stored is not None
    assert stored.headcount_growth_pct == 88.0
    assert "Company-wide" in stored.description
    assert stored.lifecycle_status == LifecycleState.SUBMITTED
    assert stored.progress_stage == ProgressStage.INTERVIEW
    assert stored.submitted_at == datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
    assert [e.id for e in stored.interviews] == ["ev1"]


async def test_edge_job_with_block_is_never_refetched() -> None:
    # Given a stored job whose description holds the insights block
    store = _Store()
    await store.upsert_pipeline(PipelineJob(job_id="a", position="Engineer", description=BLOCK_88))
    gateway = _Gateway(["a"])
    # When two searches return it
    svc = _service(store, gateway)
    await svc.run_search(dict(_NO_FILTERS))
    await svc.run_search(dict(_NO_FILTERS))
    # Then it is never fetched
    assert gateway.fetched == []


async def test_risk_fm10_refetch_only_jobs_without_block() -> None:
    """FM-10: only stored jobs without the insights block are refetched."""
    store = _Store()
    await store.upsert_pipeline(PipelineJob(job_id="a", position="A", description=BLOCK_88))
    await store.upsert_pipeline(PipelineJob(job_id="b", position="B", description="plain text"))
    await store.upsert_pipeline(PipelineJob(job_id="c", position="C", description=""))
    gateway = _Gateway(["a", "b", "c"])

    await _service(store, gateway).run_search(dict(_NO_FILTERS))

    assert gateway.fetched == ["b", "c"]


async def test_risk_fm9_empty_refetch_keeps_description_and_state() -> None:
    """FM-9: a refetch returning an empty Job wipes neither description nor pipeline state."""
    store = _Store()
    await store.upsert_pipeline(_stored_with_state("old text"))
    gateway = _Gateway(["1001"], {"1001": Job(job_id="1001")})

    await _service(store, gateway).run_search(dict(_NO_FILTERS))

    assert gateway.fetched == ["1001"]
    stored = await store.get_by_job_id("1001")
    assert stored is not None
    assert stored.description == "old text"
    assert stored.lifecycle_status == LifecycleState.SUBMITTED
    assert stored.progress_stage == ProgressStage.INTERVIEW
    assert stored.submitted_at == datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
    assert [e.id for e in stored.interviews] == ["ev1"]
    assert stored.headcount_growth_pct is None
    assert stored.fast_growing is False
