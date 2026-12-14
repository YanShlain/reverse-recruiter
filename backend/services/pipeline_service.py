from datetime import datetime, timezone
from uuid import uuid4

from backend.domain.entities import InterviewEvent, PipelineJob
from backend.domain.enums import InterviewType, ProgressStage
from backend.domain.repositories import IApplicationStore, IJobStore


class PipelineServiceError(Exception):
    def __init__(self, message: str, code: str = "pipeline_error") -> None:
        self.message = message
        self.code = code
        super().__init__(message)


class PipelineService:
    def __init__(self, job_store: IJobStore, applications: IApplicationStore) -> None:
        self._jobs = job_store
        self._applications = applications

    async def _record(self, job: PipelineJob, stage: ProgressStage) -> None:
        """Write the stage (never a lifecycle state) to the applications table."""
        await self._applications.record_status(
            job.job_id, job.company, job.position, stage.value, datetime.now(timezone.utc)
        )

    @staticmethod
    def _with_stage(
        job: PipelineJob, stages: dict[str, str], dates: dict[str, str]
    ) -> PipelineJob:
        """The shown stage is the latest applications row; the JSON value is the fallback."""
        stage = stages.get(job.job_id)
        if stage is not None:
            job.progress_stage = ProgressStage(stage)
        # Unconditional: a JSON-only stage has no date, whatever the JSON record carries.
        job.status_changed_at = dates.get(job.job_id)
        return job

    async def _shown(self, job: PipelineJob) -> PipelineJob:
        return self._with_stage(
            job,
            await self._applications.latest_stages(),
            await self._applications.latest_status_dates(),
        )

    async def list_pipeline(self) -> list[PipelineJob]:
        stages = await self._applications.latest_stages()
        dates = await self._applications.latest_status_dates()
        jobs = await self._jobs.list_with_stage(set(stages))
        shown = [self._with_stage(j, stages, dates) for j in jobs]
        return [j for j in shown if j.progress_stage is not None]

    async def get_details(self, job_id: str) -> PipelineJob:
        job = await self._jobs.get_by_job_id(job_id)
        if not job:
            raise PipelineServiceError("Job not found", code="not_found")
        return await self._shown(job)

    async def update(
        self, job_id: str, progress_stage: ProgressStage | None = None
    ) -> PipelineJob:
        job = await self._jobs.get_by_job_id(job_id)
        if not job:
            raise PipelineServiceError("Job not found", code="not_found")
        if progress_stage is not None:
            # applications first: if SQLite is busy nothing is written and JSON never diverges.
            await self._record(job, progress_stage)
            job.progress_stage = progress_stage
            await self._jobs.upsert_pipeline(job)
        return await self._shown(job)

    async def add_interview(
        self,
        job_id: str,
        dt: datetime,
        with_whom: str,
        interview_type: InterviewType,
        notes: str,
    ) -> PipelineJob:
        job = await self._jobs.get_by_job_id(job_id)
        if not job:
            raise PipelineServiceError("Job not found", code="not_found")
        event = InterviewEvent(
            id=str(uuid4()),
            datetime=dt,
            with_whom=with_whom,
            interview_type=interview_type,
            notes=notes,
        )
        job.interviews.append(event)
        await self._jobs.upsert_pipeline(job)
        return await self._shown(job)

    async def update_interview(
        self, job_id: str, event_id: str, patch: dict
    ) -> PipelineJob:
        job = await self._jobs.get_by_job_id(job_id)
        if not job:
            raise PipelineServiceError("Job not found", code="not_found")
        for ev in job.interviews:
            if ev.id == event_id:
                if "datetime" in patch:
                    ev.datetime = patch["datetime"]
                if "with_whom" in patch:
                    ev.with_whom = patch["with_whom"]
                if "interview_type" in patch:
                    ev.interview_type = patch["interview_type"]
                if "notes" in patch:
                    ev.notes = patch["notes"]
                break
        else:
            raise PipelineServiceError("Interview not found", code="not_found")
        await self._jobs.upsert_pipeline(job)
        return await self._shown(job)

    async def delete_interview(self, job_id: str, event_id: str) -> PipelineJob:
        job = await self._jobs.get_by_job_id(job_id)
        if not job:
            raise PipelineServiceError("Job not found", code="not_found")
        job.interviews = [e for e in job.interviews if e.id != event_id]
        await self._jobs.upsert_pipeline(job)
        return await self._shown(job)

    async def upsert_from_search(self, job_data: dict) -> PipelineJob:
        existing = await self._jobs.get_by_job_id(job_data["job_id"])
        if existing:
            for key in ("company", "position", "published", "location", "work_type", "salary", "url", "match_score", "top_applicant"):
                if job_data.get(key) is not None:
                    setattr(existing, key, job_data[key])
            # A refetched page adds the Premium insights; an empty refetch never wipes stored data.
            if job_data.get("description"):
                existing.description = job_data["description"]
            if job_data.get("headcount_growth_pct") is not None:
                existing.headcount_growth_pct = job_data["headcount_growth_pct"]
            await self._jobs.upsert_pipeline(existing)
            return existing
        pj = PipelineJob(**job_data)
        await self._jobs.upsert_pipeline(pj)
        return pj
