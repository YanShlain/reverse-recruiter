import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.api.dependencies import get_pipeline_service
from backend.api.models import (
    InterviewCreateRequest,
    InterviewUpdateRequest,
    PipelineUpdateRequest,
)
from backend.domain.enums import InterviewType
from backend.services.pipeline_service import PipelineService, PipelineServiceError

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.get("")
async def list_pipeline(
    svc: PipelineService = Depends(get_pipeline_service),
) -> list[dict]:
    jobs = await svc.list_pipeline()
    return [j.model_dump(mode="json") for j in jobs]


@router.get("/{job_id}")
async def get_job(
    job_id: str,
    svc: PipelineService = Depends(get_pipeline_service),
) -> dict:
    try:
        job = await svc.get_details(job_id)
        return job.model_dump(mode="json")
    except PipelineServiceError as e:
        raise HTTPException(
            status_code=404,
            detail={"error": e.code, "message": e.message},
        ) from e


@router.patch("/{job_id}")
async def update_job(
    job_id: str,
    body: PipelineUpdateRequest,
    svc: PipelineService = Depends(get_pipeline_service),
) -> dict:
    try:
        job = await svc.update(job_id, body.progress_stage)
        return job.model_dump(mode="json")
    except PipelineServiceError as e:
        raise HTTPException(
            status_code=404,
            detail={"error": e.code, "message": e.message},
        ) from e
    except sqlite3.OperationalError as e:
        # Locked past the busy timeout: nothing was written (applications is written first).
        raise HTTPException(
            status_code=503,
            detail={"error": "storage_unavailable", "message": "Storage is busy, try again"},
        ) from e


@router.post("/{job_id}/interviews")
async def add_interview(
    job_id: str,
    body: InterviewCreateRequest,
    svc: PipelineService = Depends(get_pipeline_service),
) -> dict:
    try:
        job = await svc.add_interview(
            job_id,
            body.datetime,
            body.with_whom,
            InterviewType(body.interview_type),
            body.notes,
        )
        return job.model_dump(mode="json")
    except PipelineServiceError as e:
        raise HTTPException(
            status_code=404,
            detail={"error": e.code, "message": e.message},
        ) from e


@router.patch("/{job_id}/interviews/{event_id}")
async def update_interview(
    job_id: str,
    event_id: str,
    body: InterviewUpdateRequest,
    svc: PipelineService = Depends(get_pipeline_service),
) -> dict:
    patch = body.model_dump(exclude_none=True)
    if "interview_type" in patch:
        patch["interview_type"] = InterviewType(patch["interview_type"])
    try:
        job = await svc.update_interview(job_id, event_id, patch)
        return job.model_dump(mode="json")
    except PipelineServiceError as e:
        raise HTTPException(
            status_code=404,
            detail={"error": e.code, "message": e.message},
        ) from e


@router.delete("/{job_id}/interviews/{event_id}")
async def delete_interview(
    job_id: str,
    event_id: str,
    svc: PipelineService = Depends(get_pipeline_service),
) -> dict:
    try:
        job = await svc.delete_interview(job_id, event_id)
        return job.model_dump(mode="json")
    except PipelineServiceError as e:
        raise HTTPException(
            status_code=404,
            detail={"error": e.code, "message": e.message},
        ) from e
