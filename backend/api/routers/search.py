import json
import logging
from collections.abc import AsyncIterator

from pydantic import ValidationError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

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

logger = logging.getLogger(__name__)

NDJSON = "application/x-ndjson"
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


def _http_error(e: SearchServiceError) -> HTTPException:
    return HTTPException(
        status_code=_STATUS.get(e.code, 503),
        detail={"error": e.code, "message": e.message},
    )


def _wants_stream(request: Request) -> bool:
    return NDJSON in request.headers.get("accept", "")


def _line(event: dict) -> bytes:
    return (json.dumps(event) + "\n").encode()


async def _stream(svc: SearchService, filters: dict, profile=None) -> StreamingResponse:
    """NDJSON, one event per line: start, chunk..., then done or error.

    The session check and the LinkedIn search run before the response starts, so
    their failures are still plain HTTP errors (401, 503). Only failures while jobs
    are being fetched arrive as an "error" event; jobs sent before it stay valid.
    """
    try:
        run = await svc.start(filters, profile)
    except SearchServiceError as e:
        raise _http_error(e) from e

    async def events() -> AsyncIterator[bytes]:
        yield _line({"type": "start", "total": len(run.job_ids)})
        try:
            async for chunk in svc.iter_chunks(run):
                rows = [_to_row(j).model_dump(mode="json") for j in chunk.jobs]
                yield _line(
                    {"type": "chunk", "jobs": rows, "processed": chunk.processed, "total": chunk.total}
                )
        except SearchServiceError as e:
            yield _line({"type": "error", "error": e.code, "message": e.message})
            return
        except Exception:
            logger.error("Search stream failed", exc_info=True)
            yield _line({"type": "error", "error": "internal_error", "message": "An unexpected error occurred"})
            return
        yield _line({"type": "done", "total": len(run.job_ids)})

    return StreamingResponse(events(), media_type=NDJSON)


@router.post("/", response_model=list[JobRow])
async def run_search(body: SearchRequest, request: Request):
    """Plain JSON by default; with `Accept: application/x-ndjson` results stream in chunks."""
    svc = get_search_service(body.use_llm)
    filters = body.model_dump(exclude={"use_llm"})
    if _wants_stream(request):
        response = await _stream(svc, filters)
        await get_settings_store().update({"use_llm_scoring": body.use_llm})
        return response
    try:
        jobs = await svc.run_search(filters, use_llm=body.use_llm)
    except SearchServiceError as e:
        raise _http_error(e) from e
    await get_settings_store().update({"use_llm_scoring": body.use_llm})
    return [_to_row(j) for j in jobs]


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
async def run_saved(saved_id: str, request: Request, use_llm: bool = False):
    """Same response formats as `POST /search/`."""
    svc = get_search_service(use_llm)
    try:
        if _wants_stream(request):
            filters, profile = await svc.saved_filters(saved_id)
            return await _stream(svc, filters, profile)
        jobs = await svc.run_saved(saved_id, use_llm=use_llm)
    except SearchServiceError as e:
        raise _http_error(e) from e
    return [_to_row(j) for j in jobs]


@router.get("/settings", response_model=SettingsResponse)
async def get_settings(
    store: JsonSettingsStore = Depends(get_settings_store),
) -> SettingsResponse:
    data = await store.get()
    return SettingsResponse(use_llm_scoring=data.get("use_llm_scoring", False))
