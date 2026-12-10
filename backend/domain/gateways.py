from typing import Protocol

from backend.domain.entities import Job, ProfileSnapshot


class SearchHits(list[str]):
    """Job ids of a search, plus messages for the user about how LinkedIn ran it."""

    def __init__(self, job_ids: list[str], warnings: list[str] | None = None) -> None:
        super().__init__(job_ids)
        self.warnings = warnings or []


class ILinkedInGateway(Protocol):
    async def ensure_session(self) -> None: ...

    async def get_my_profile(self) -> ProfileSnapshot: ...

    async def search_jobs(self, filters: dict) -> list[str]: ...

    async def get_job_details(self, job_id: str) -> Job: ...

    async def ping(self) -> bool: ...


class IMatchScorer(Protocol):
    async def score(self, profile: ProfileSnapshot, job: Job) -> float: ...
