from datetime import datetime as DateTime
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints

from backend.domain.enums import LifecycleState, ProgressStage
from backend.domain.search_filters import SearchFilters


class ErrorResponse(BaseModel):
    error: str
    message: str
    detail: Any | None = None


class SearchRequest(SearchFilters):
    # job_type / experience_level / easy_apply / sort_by are forwarded to MCP unchanged.
    job_type: str | None = None
    experience_level: str | None = None
    easy_apply: bool = False
    sort_by: str | None = None


class JobRow(BaseModel):
    job_id: str
    company: str
    position: str
    published: str
    applicant_count: str | None = None
    company_size: str | None = None
    employees_on_linkedin: int | None = None
    headcount_growth_pct: float | None = None
    fast_growing: bool = False
    match_score: float | None = None
    location: str
    work_type: str
    salary: str | None = None
    url: str
    lifecycle_status: str | None = None
    progress_stage: str | None = None
    already_applied: bool | None = None
    top_applicant: bool | None = None
    dimmed: bool = False


class ApplyRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1)


class ApplyResponse(BaseModel):
    jobs: list[dict]


class ConfirmRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1)
    action: str


class PipelineUpdateRequest(BaseModel):
    # Enums, so an unknown value is a 422 rather than a server error.
    lifecycle_status: LifecycleState | None = None
    progress_stage: ProgressStage | None = None
    rejected: bool | None = None


class InterviewCreateRequest(BaseModel):
    datetime: DateTime
    with_whom: str = ""
    interview_type: str = "other"
    notes: str = ""


class InterviewUpdateRequest(BaseModel):
    datetime: DateTime | None = None
    with_whom: str | None = None
    interview_type: str | None = None
    notes: str | None = None


class ExcludeCompanyRequest(BaseModel):
    company: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ExcludePositionRequest(BaseModel):
    position_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    company: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    position: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class ExcludeCompanyResponse(BaseModel):
    company: str
    created: bool


class ExcludePositionResponse(BaseModel):
    position_id: str
    created: bool
