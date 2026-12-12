import asyncio
import json
import logging
from collections.abc import AsyncIterator

from pydantic import ValidationError
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.api.dependencies import get_search_service, get_sqlite_store
from backend.api.models import JobRow, SearchRequest
from backend.domain.entities import Job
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
        headcount_growth_pct=job.headcount_growth_pct,
        fast_growing=job.fast_growing,
        match_score=job.match_score,
        location=job.location,
        work_type=job.work_type,
        salary=job.salary or "—",
        url=job.url,
        lifecycle_status=job.lifecycle_status.value if job.lifecycle_status else None,
        progress_stage=job.progress_stage.value if job.progress_stage else None,
        already_applied=job.already_applied,
        top_applicant=job.top_applicant,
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

    Stopping a search = the client closing the connection (the UI's Stop button aborts
    the request). Starlette then cancels this generator, so no further job is fetched
    and a LinkedIn page load in progress is abandoned. Jobs already fetched stay stored.
    """
    try:
        run = await svc.start(filters, profile)
    except SearchServiceError as e:
        raise _http_error(e) from e

    async def events() -> AsyncIterator[bytes]:
        start: dict = {"type": "start", "total": len(run.job_ids)}
        if run.warnings:
            start["warnings"] = run.warnings
        yield _line(start)
        processed = 0
        try:
            async for chunk in svc.iter_chunks(run):
                processed = chunk.processed
                rows = [_to_row(j).model_dump(mode="json") for j in chunk.jobs]
                yield _line(
                    {"type": "chunk", "jobs": rows, "processed": chunk.processed, "total": chunk.total}
                )
        except asyncio.CancelledError:
            logger.info("Search stopped by the client after %d of %d jobs", processed, len(run.job_ids))
            raise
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
    svc = get_search_service()
    filters = body.model_dump()
    # Only a validated body is stored; a search that fails later is still the last one used.
    await get_sqlite_store().save_last_search(body.model_dump(mode="json"))
    if _wants_stream(request):
        return await _stream(svc, filters)
    try:
        jobs = await svc.run_search(filters)
    except SearchServiceError as e:
        raise _http_error(e) from e
    return [_to_row(j) for j in jobs]


@router.get("/last", response_model=SearchRequest | None)
async def last_search() -> SearchRequest | None:
    """The last search, or null when none is stored or the stored value no longer validates."""
    raw = await get_sqlite_store().get_last_search()
    if raw is None:
        return None
    try:
        return SearchRequest.model_validate(raw)
    except ValidationError:
        return None
