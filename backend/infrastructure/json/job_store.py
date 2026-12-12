import asyncio
from pathlib import Path

from backend.domain.entities import Job, PipelineJob
from backend.domain.enums import LEGACY_SUBMITTED, LifecycleState
from backend.infrastructure.json.atomic import read_json, write_json_atomic


def _rename_submitted(data: dict[str, dict]) -> bool:
    """Rewrite the merged-away "submitted" status as "applied"; True when anything changed."""
    changed = False
    for record in data.values():
        if record.get("lifecycle_status") == LEGACY_SUBMITTED:
            record["lifecycle_status"] = LifecycleState.APPLIED.value
            changed = True
    return changed


class JsonJobStore:
    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / "pipeline_jobs.json"
        self._lock = asyncio.Lock()

    async def _read_map(self) -> dict[str, dict]:
        async with self._lock:
            data = read_json(self._path, {})
            if _rename_submitted(data):
                write_json_atomic(self._path, data)  # converted once, on the first read
            return data

    async def _write_map(self, data: dict[str, dict]) -> None:
        async with self._lock:
            write_json_atomic(self._path, data)

    async def get_by_job_id(self, job_id: str) -> PipelineJob | None:
        data = await self._read_map()
        row = data.get(job_id)
        return PipelineJob.model_validate(row) if row else None

    async def list_by_lifecycle(
        self, state: str | None = None, include_rejected: bool = False
    ) -> list[PipelineJob]:
        data = await self._read_map()
        jobs = [
            PipelineJob.model_validate(v)
            for v in data.values()
            if v.get("lifecycle_status")
        ]
        if state is None:
            return sorted(jobs, key=lambda j: j.position)
        try:
            wanted = LifecycleState(state)  # the old "submitted" means APPLIED
        except ValueError:
            return []
        if wanted == LifecycleState.APPLIED and include_rejected:
            return [
                j
                for j in jobs
                if j.lifecycle_status in (LifecycleState.APPLIED, LifecycleState.REJECTED)
            ]
        return [j for j in jobs if j.lifecycle_status == wanted]

    async def upsert_pipeline(self, job: PipelineJob) -> None:
        data = await self._read_map()
        data[job.job_id] = job.model_dump(mode="json")
        await self._write_map(data)

    async def merge_search_snapshot(
        self, jobs: list[Job], search_run_id: str
    ) -> list[Job]:
        data = await self._read_map()
        merged: list[Job] = []
        for job in jobs:
            existing = data.get(job.job_id)
            if existing:
                pj = PipelineJob.model_validate(existing)
                job.lifecycle_status = pj.lifecycle_status
                job.progress_stage = pj.progress_stage
                pj.last_search_run_id = search_run_id
                pj.match_score = job.match_score
                data[job.job_id] = pj.model_dump(mode="json")
            merged.append(job)
        await self._write_map(data)
        return merged
