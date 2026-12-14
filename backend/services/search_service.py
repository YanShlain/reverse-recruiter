import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from uuid import uuid4

from backend.domain.company_growth import has_premium_insights
from backend.domain.entities import Job, PipelineJob, ProfileSnapshot
from backend.domain.enums import ProgressStage
from backend.domain.exclusions import company_key
from backend.domain.gateways import ILinkedInGateway, IMatchScorer
from backend.domain.repositories import IJobStore, ISearchStore
from backend.domain.top_applicant import card_key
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


def sort_jobs(jobs: list[Job]) -> list[Job]:
    """Newest first (unknown age last), then best match first."""

    def key(j: Job) -> tuple:
        age = parse_age_days(j.published)
        return (age is None, age or 0, -(j.match_score or 0))

    return sorted(jobs, key=key)


# Jobs fetched between two partial results. Each uncached job is a LinkedIn page
# load of a few seconds, so 5 jobs is roughly one update every 15-30 seconds.
CHUNK_SIZE = 5


@dataclass
class SearchRun:
    """A search after LinkedIn returned its job ids, before any job is fetched."""

    run_id: str
    profile: ProfileSnapshot
    job_ids: list[str]
    max_days: int | None
    min_score: float | None
    work_types: list[str] | None
    top_applicant_cards: set[tuple[str, str]] | None = None
    # Messages for the user about how LinkedIn ran the search.
    warnings: list[str] = field(default_factory=list)

    def keeps(self, job: Job) -> bool:
        age = parse_age_days(job.published)
        return (
            (self.min_score is None or (job.match_score or 0) >= self.min_score)
            and (self.max_days is None or age is None or age <= self.max_days)
            and (not self.work_types or matches_work_type(job.work_type, self.work_types))
        )


@dataclass
class SearchChunk:
    jobs: list[Job]  # the jobs of this chunk that pass the filters
    processed: int  # jobs fetched so far, shown or not
    total: int


class SearchServiceError(Exception):
    def __init__(self, message: str, code: str = "search_error") -> None:
        self.message = message
        self.code = code
        super().__init__(message)


def _service_error(e: McpClientError) -> SearchServiceError:
    if e.code in ("session_expired", "linkedin_blocked"):
        return SearchServiceError(e.message, code=e.code)
    return SearchServiceError(e.message, code="mcp_unavailable")


class SearchService:
    def __init__(
        self,
        job_store: IJobStore,
        store: ISearchStore,
        gateway: ILinkedInGateway,
        scorer: IMatchScorer,
        pipeline: PipelineService,
    ) -> None:
        self._jobs = job_store
        self._store = store
        self._gateway = gateway
        self._scorer = scorer
        self._pipeline = pipeline

    async def run_search(self, filters: dict, profile: ProfileSnapshot | None = None) -> list[Job]:
        """Whole search in one call: every chunk collected, then sorted."""
        run = await self.start(filters, profile)
        shown: list[Job] = []
        async for chunk in self.iter_chunks(run):
            shown.extend(chunk.jobs)
        return sort_jobs(shown)

    async def start(self, filters: dict, profile: ProfileSnapshot | None = None) -> SearchRun:
        """Session, profile and the LinkedIn search: the fast part, before any job is fetched."""
        try:
            await self._gateway.ensure_session()
            prof = profile or await self._gateway.get_my_profile()
            max_days = filters.get("max_days_old")
            # Allowlist for the gateway: post-filter keys never go to MCP.
            args = {k: v for k, v in filters.items() if k not in _POST_FILTER_KEYS}
            bucket = date_bucket(max_days) if max_days is not None else None
            if bucket:
                args["date_posted"] = bucket
            job_ids = await self._gateway.search_jobs(args)
        except McpClientError as e:
            raise _service_error(e) from e
        # Excluded positions are never fetched, scored or stored in the pipeline.
        excluded_ids = await self._store.excluded_position_ids()
        return SearchRun(
            run_id=str(uuid4()),
            profile=prof,
            # Every page LinkedIn returned; pages can repeat a posting.
            job_ids=[i for i in dict.fromkeys(job_ids) if i not in excluded_ids],
            max_days=max_days,
            min_score=filters.get("min_match_score"),
            work_types=filters.get("work_type"),
            top_applicant_cards=getattr(job_ids, "top_applicant_cards", None),
            warnings=getattr(job_ids, "warnings", []),
        )

    async def iter_chunks(
        self, run: SearchRun, chunk_size: int = CHUNK_SIZE
    ) -> AsyncIterator[SearchChunk]:
        """Fetch, score and store jobs, yielding the ones that pass the filters every chunk_size jobs."""
        total = len(run.job_ids)
        try:
            for start in range(0, total, chunk_size):
                batch: list[Job] = []
                for job_id in run.job_ids[start : start + chunk_size]:
                    stored = await self._jobs.get_by_job_id(job_id)
                    job = self._reusable(stored) or await self._gateway.get_job_details(job_id)
                    if stored and not job.description:
                        # Empty refetch (page came back without text): keep what is stored.
                        job = self._reusable(stored, force=True) or job
                    job.match_score = await self._scorer.score(run.profile, job)
                    if run.top_applicant_cards is not None:
                        key = card_key(job.position, job.company)
                        job.top_applicant = key in run.top_applicant_cards
                    await self._pipeline.upsert_from_search(job.model_dump())
                    batch.append(job)
                await self._store.upsert_positions(batch)
                # Read after fetching so an X clicked while the search runs still applies.
                keys = await self._store.excluded_company_keys()
                ids = await self._store.excluded_position_ids()
                # Every scored job is already stored above; filtering only shapes the response.
                shown = [
                    j
                    for j in batch
                    if run.keeps(j) and company_key(j.company) not in keys and j.job_id not in ids
                ]
                merged = await self._jobs.merge_search_snapshot(shown, run.run_id)
                # Latest stage wins over the JSON one; read per chunk so a rejection made
                # while the search runs still applies. Rejected positions never come back.
                stages = await self._store.latest_stages()
                dates = await self._store.latest_status_dates()
                for j in merged:
                    if j.job_id in stages:
                        j.progress_stage = ProgressStage(stages[j.job_id])
                    j.status_changed_at = dates.get(j.job_id)
                merged = [j for j in merged if j.progress_stage != ProgressStage.REJECTED]
                yield SearchChunk(jobs=merged, processed=min(start + chunk_size, total), total=total)
        except McpClientError as e:
            raise _service_error(e) from e

    @staticmethod
    def _reusable(stored: PipelineJob | None, force: bool = False) -> Job | None:
        """Reuse a posting fetched by an earlier search: each fetch is a slow LinkedIn page load."""
        # No Premium insights block in the stored text: fetch again to pick up the growth figure.
        if stored is None or not (force or has_premium_insights(stored.description)):
            return None
        return Job.model_validate(stored.model_dump(include=set(Job.model_fields)))
