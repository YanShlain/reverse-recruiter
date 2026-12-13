import pytest

from backend.config import settings
from backend.domain.entities import Job, PipelineJob
from backend.domain.enums import ProgressStage
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore
from backend.services.pipeline_service import PipelineService, PipelineServiceError


class InMemoryJobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, PipelineJob] = {}

    async def get_by_job_id(self, job_id: str) -> PipelineJob | None:
        return self._jobs.get(job_id)

    async def list_with_stage(self, stage_ids: set[str]) -> list[PipelineJob]:
        jobs = [
            j for j in self._jobs.values() if j.progress_stage is not None or j.job_id in stage_ids
        ]
        return sorted(jobs, key=lambda j: j.position)

    async def upsert_pipeline(self, job: PipelineJob) -> None:
        self._jobs[job.job_id] = job

    async def merge_search_snapshot(self, jobs: list[Job], search_run_id: str) -> list[Job]:
        raise NotImplementedError


@pytest.fixture
def store() -> InMemoryJobStore:
    return InMemoryJobStore()


@pytest.fixture
def applications() -> SqliteStore:
    return SqliteStore(settings.data_dir / DB_FILE)


@pytest.fixture
def svc(store: InMemoryJobStore, applications: SqliteStore) -> PipelineService:
    return PipelineService(store, applications)


async def test_get_details_not_found(svc: PipelineService) -> None:
    with pytest.raises(PipelineServiceError) as exc:
        await svc.get_details("missing")
    assert exc.value.code == "not_found"


async def test_update_rejected(
    svc: PipelineService, store: InMemoryJobStore, applications: SqliteStore
) -> None:
    # Rejected is a progress stage now (FR-2): stored on the job and in applications
    await store.upsert_pipeline(PipelineJob(job_id="j1", url="https://example.com/j1"))
    updated = await svc.update("j1", progress_stage=ProgressStage.REJECTED)
    assert updated.progress_stage == ProgressStage.REJECTED
    stored = await store.get_by_job_id("j1")
    assert stored is not None
    assert stored.progress_stage == ProgressStage.REJECTED
    assert await applications.latest_stages() == {"j1": "rejected"}


async def test_list_pipeline_is_every_job_with_a_stage(
    svc: PipelineService, store: InMemoryJobStore, applications: SqliteStore
) -> None:
    # FR-12: no stage -> not listed; a stage in the JSON or in applications -> listed
    await store.upsert_pipeline(PipelineJob(job_id="none", position="A"))
    await store.upsert_pipeline(
        PipelineJob(job_id="json", position="B", progress_stage=ProgressStage.WITHDRAWN)
    )
    await store.upsert_pipeline(PipelineJob(job_id="staged", position="C"))
    await svc.update("staged", progress_stage=ProgressStage.SCREENING)
    listed = await svc.list_pipeline()
    assert [(j.job_id, j.progress_stage) for j in listed] == [
        ("json", ProgressStage.WITHDRAWN),
        ("staged", ProgressStage.SCREENING),
    ]
