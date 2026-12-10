from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, computed_field, model_validator

from backend.config import settings
from backend.domain.company_growth import is_fast_growing, parse_company_growth
from backend.domain.company_size import parse_company_size
from backend.domain.enums import InterviewType, LifecycleState, ProgressStage


class InterviewEvent(BaseModel):
    id: str
    datetime: datetime
    with_whom: str = ""
    interview_type: InterviewType = InterviewType.OTHER
    notes: str = ""


class _CompanySizeMixin(BaseModel):
    """Company size, employees on LinkedIn and 2-year headcount growth, read from the posting
    text when absent. `fast_growing` is derived at access time from the current threshold."""

    company_size: str | None = None
    employees_on_linkedin: int | None = None
    headcount_growth_pct: float | None = None

    @model_validator(mode="after")
    def _fill_company_size(self):
        description = getattr(self, "description", "")
        if self.company_size is None and self.employees_on_linkedin is None:
            self.company_size, self.employees_on_linkedin = parse_company_size(description)
        if self.headcount_growth_pct is None:
            self.headcount_growth_pct = parse_company_growth(description)
        return self

    @computed_field
    @property
    def fast_growing(self) -> bool:
        return is_fast_growing(self.headcount_growth_pct, settings.fast_growing_threshold_pct)


class Job(_CompanySizeMixin):
    job_id: str
    company: str = ""
    position: str = ""
    published: str = ""
    applicant_count: str | None = None
    location: str = ""
    work_type: str = ""
    salary: str | None = None
    url: str = ""
    description: str = ""
    easy_apply: bool = False
    already_applied: bool | None = None
    # LinkedIn's "You'd be a top applicant" tag as of the last search; None = never checked.
    top_applicant: bool | None = None
    match_score: float | None = None
    lifecycle_status: LifecycleState | None = None
    progress_stage: ProgressStage | None = None


class PipelineJob(_CompanySizeMixin):
    job_id: str
    company: str = ""
    position: str = ""
    published: str = ""
    applicant_count: str | None = None
    location: str = ""
    work_type: str = ""
    salary: str | None = None
    url: str = ""
    description: str = ""
    easy_apply: bool = False
    already_applied: bool | None = None
    # LinkedIn's "You'd be a top applicant" tag as of the last search; None = never checked.
    top_applicant: bool | None = None
    match_score: float | None = None
    lifecycle_status: LifecycleState | None = None
    progress_stage: ProgressStage | None = None
    submitted_at: datetime | None = None
    interviews: list[InterviewEvent] = Field(default_factory=list)
    last_search_run_id: str | None = None


class ProfileSnapshot(BaseModel):
    headline: str = ""
    location: str = ""
    skills: list[str] = Field(default_factory=list)
    experience_titles: list[str] = Field(default_factory=list)
    preferred_work_types: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class SavedSearch(BaseModel):
    id: str
    name: str = ""
    filters: dict[str, Any] = Field(default_factory=dict)
    profile_snapshot: ProfileSnapshot
    created_at: datetime
