from datetime import datetime
from typing import Protocol

from backend.domain.entities import Job, PipelineJob, ProfileSnapshot


class IJobStore(Protocol):
    async def get_by_job_id(self, job_id: str) -> PipelineJob | None: ...

    async def list_with_stage(self, stage_ids: set[str]) -> list[PipelineJob]: ...

    async def upsert_pipeline(self, job: PipelineJob) -> None: ...

    async def merge_search_snapshot(
        self, jobs: list[Job], search_run_id: str
    ) -> list[Job]: ...


class ISearchStore(Protocol):
    async def upsert_positions(self, jobs: list[Job]) -> None: ...

    async def excluded_company_keys(self) -> set[str]: ...

    async def excluded_position_ids(self) -> set[str]: ...

    async def latest_stages(self) -> dict[str, str]: ...


class IApplicationStore(Protocol):
    async def record_status(
        self, position_id: str, company: str, position_name: str, status: str, changed_at: datetime
    ) -> None: ...

    async def latest_stages(self) -> dict[str, str]: ...
