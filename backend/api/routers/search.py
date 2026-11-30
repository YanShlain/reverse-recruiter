from pydantic import ValidationError
from fastapi import APIRouter, Depends, HTTPException

from backend.api.dependencies import (
    get_saved_search_service,
    get_search_service,
    get_settings_store,
)
from backend.api.models import (
    JobRow,
    SavedSearchCreateRequest,
    SearchRequest,
    SettingsResponse,
)
from backend.domain.entities import Job
from backend.domain.search_filters import SearchFilters
from backend.infrastructure.json.settings_store import JsonSettingsStore
from backend.services.saved_search_service import SavedSearchService
from backend.services.search_service import SearchService, SearchServiceError

router = APIRouter(prefix="/search", tags=["search"])

_STATUS = {"session_expired": 401, "invalid_filters": 422}


def _to_row(job: Job) -> JobRow:
    dimmed = job.lifecycle_status is not None
    return JobRow(
        job_id=job.job_id,
        company=job.company,
        position=job.position,
        published=job.published,
        applicant_count=job.applicant_count,
        company_size=job.company_size,
        employees_on_linkedin=job.employees_on_linkedin,
        match_score=job.match_score,
        location=job.location,
        work_type=job.work_type,
        salary=job.salary or "—",
        url=job.url,
        lifecycle_status=job.lifecycle_status.value if job.lifecycle_status else None,
        progress_stage=job.progress_stage.value if job.progress_stage else None,
        already_applied=job.already_applied,
        dimmed=dimmed,
    )


@router.post("/", response_model=list[JobRow])
async def run_search(body: SearchRequest) -> list[JobRow]:
    svc = get_search_service(body.use_llm)
    try:
        jobs = await svc.run_search(
            body.model_dump(exclude={"use_llm"}),
            use_llm=body.use_llm,
        )
        store = get_settings_store()
        await store.update({"use_llm_scoring": body.use_llm})
        return [_to_row(j) for j in jobs]
    except SearchServiceError as e:
        status = 401 if e.code == "session_expired" else 503
        raise HTTPException(
            status_code=status,
            detail={"error": e.code, "message": e.message},
        ) from e


@router.get("/saved")
async def list_saved(
    svc: SavedSearchService = Depends(get_saved_search_service),
) -> list[dict]:
    items = await svc.list()
    return [s.model_dump(mode="json") for s in items]


@router.post("/saved")
async def save_search(
    body: SavedSearchCreateRequest,
    svc: SavedSearchService = Depends(get_saved_search_service),
) -> dict:
    try:
        filters = SearchFilters.model_validate(body.filters)
    except ValidationError as e:
        raise HTTPException(
            status_code=422, detail=e.errors(include_url=False, include_context=False)
        ) from e
    saved = await svc.save(body.name, filters.model_dump())
    return saved.model_dump(mode="json")


@router.post("/saved/{saved_id}/run", response_model=list[JobRow])
async def run_saved(saved_id: str, use_llm: bool = False) -> list[JobRow]:
    svc = get_search_service(use_llm)
    try:
        jobs = await svc.run_saved(saved_id, use_llm=use_llm)
        return [_to_row(j) for j in jobs]
    except SearchServiceError as e:
        status = _STATUS.get(e.code, 503)
        raise HTTPException(
            status_code=status,
            detail={"error": e.code, "message": e.message},
        ) from e


@router.get("/settings", response_model=SettingsResponse)
async def get_settings(
    store: JsonSettingsStore = Depends(get_settings_store),
) -> SettingsResponse:
    data = await store.get()
    return SettingsResponse(use_llm_scoring=data.get("use_llm_scoring", False))
