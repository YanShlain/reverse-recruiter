import re
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import ValidationError

from backend.domain.entities import Job, PipelineJob, ProfileSnapshot
from backend.domain.gateways import ILinkedInGateway, IMatchScorer
from backend.domain.repositories import IJobStore, ISavedSearchStore
from backend.domain.search_filters import SearchFilters
from backend.infrastructure.linkedin_mcp.client import McpClientError
from backend.services.pipeline_service import PipelineService


_AGE_RE = re.compile(r"(\d{1,4})\+?\s*(minute|hour|day|week|month|year)s?\s+ago", re.IGNORECASE)
_AGE_DAYS = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}
# Applied after scoring, never sent to the MCP tool.
_POST_FILTER_KEYS = ("max_days_old", "min_match_score", "work_type")


def parse_age_days(published: str) -> int | None:
    """'3 days ago' -> 3; 'just now' -> 0; anything unrecognised -> None."""
    if re.search(r"\bjust now\b", published, re.IGNORECASE):
        return 0
    m = _AGE_RE.search(published)
    if not m:
        return None
    return int(m.group(1)) * _AGE_DAYS[m.group(2).lower()]


def date_bucket(max_days: int) -> str | None:
    """MCP date_posted value covering max_days; None when no bucket is narrow enough."""
    if max_days <= 1:
        return "past_24_hours"
    if max_days <= 7:
        return "past_week"
    if max_days <= 30:
        return "past_month"
    return None


def matches_work_type(work_type: str, allowed: list[str]) -> bool:
    """Empty text is kept (unknown); otherwise it must mention an allowed type."""
    norm = re.sub(r"[\s-]", "", work_type.lower())
    if not norm:
        return True
    return ("onsite" in norm and "on-site" in allowed) or ("hybrid" in norm and "hybrid" in allowed)


class SearchServiceError(Exception):
    def __init__(self, message: str, code: str = "search_error") -> None:
        self.message = message
        self.code = code
        super().__init__(message)


class SearchService:
    def __init__(
        self,
        job_store: IJobStore,
        saved_store: ISavedSearchStore,
        gateway: ILinkedInGateway,
        scorer: IMatchScorer,
        pipeline: PipelineService,
    ) -> None:
        self._jobs = job_store
        self._saved = saved_store
        self._gateway = gateway
        self._scorer = scorer
        self._pipeline = pipeline

    async def run_search(
        self, filters: dict, use_llm: bool = False, profile: ProfileSnapshot | None = None
    ) -> list[Job]:
        search_run_id = str(uuid4())
        try:
            await self._gateway.ensure_session()
            prof = profile or await self._gateway.get_my_profile()
            max_days = filters.get("max_days_old")
            min_score = filters.get("min_match_score")
            work_types = filters.get("work_type")
            # Allowlist for the gateway: post-filter keys never go to MCP.
            args = {k: v for k, v in filters.items() if k not in _POST_FILTER_KEYS}
            bucket = date_bucket(max_days) if max_days is not None else None
            if bucket:
                args["date_posted"] = bucket
            job_ids = await self._gateway.search_jobs(args)
            results: list[Job] = []
            for job_id in job_ids[:25]:
                job = await self._cached_details(job_id) or await self._gateway.get_job_details(job_id)
                job.match_score = await self._scorer.score(prof, job)
                await self._pipeline.upsert_from_search(job.model_dump())
                results.append(job)
            # Every scored job is already stored above; filtering only shapes the response.
            ages = {j.job_id: parse_age_days(j.published) for j in results}
            shown = [
                j
                for j in results
                if (min_score is None or (j.match_score or 0) >= min_score)
                and (max_days is None or ages[j.job_id] is None or ages[j.job_id] <= max_days)
                and (not work_types or matches_work_type(j.work_type, work_types))
            ]
            # Newest first (unknown age last), then best match first.
            shown.sort(key=lambda j: (ages[j.job_id] is None, ages[j.job_id] or 0, -(j.match_score or 0)))
            return await self._jobs.merge_search_snapshot(shown, search_run_id)
        except McpClientError as e:
            if e.code in ("session_expired", "linkedin_blocked"):
                raise SearchServiceError(e.message, code=e.code) from e
            raise SearchServiceError(e.message, code="mcp_unavailable") from e

    async def _cached_details(self, job_id: str) -> Job | None:
        """Reuse a posting fetched by an earlier search: each fetch is a slow LinkedIn page load."""
        stored = await self._jobs.get_by_job_id(job_id)
        if stored is None or not stored.description:
            return None
        return Job.model_validate(stored.model_dump(include=set(Job.model_fields)))

    async def run_saved(self, saved_search_id: str, use_llm: bool = False) -> list[Job]:
        saved = await self._saved.get(saved_search_id)
        if not saved:
            raise SearchServiceError("Saved search not found", code="not_found")
        try:
            filters = SearchFilters.model_validate(saved.filters).model_dump()
        except ValidationError as e:
            raise SearchServiceError(
                "Saved search has invalid filters", code="invalid_filters"
            ) from e
        return await self.run_search(
            filters, use_llm=use_llm, profile=saved.profile_snapshot
        )
