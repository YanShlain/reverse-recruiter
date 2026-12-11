import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.api.dependencies import get_sqlite_store
from backend.api.models import (
    ExcludeCompanyRequest,
    ExcludeCompanyResponse,
    ExcludePositionRequest,
    ExcludePositionResponse,
)
from backend.infrastructure.sqlite.store import SqliteStore

router = APIRouter(prefix="/exclusions", tags=["exclusions"])

# Locked past the busy timeout, disk full, ...
_BUSY = HTTPException(
    status_code=503,
    detail={"error": "storage_unavailable", "message": "Storage is busy, try again"},
)


@router.post("/companies", response_model=ExcludeCompanyResponse)
async def exclude_company(
    body: ExcludeCompanyRequest, store: SqliteStore = Depends(get_sqlite_store)
) -> ExcludeCompanyResponse:
    try:
        created = await store.exclude_company(body.company)
    except sqlite3.OperationalError as e:
        raise _BUSY from e
    return ExcludeCompanyResponse(company=body.company, created=created)


@router.post("/positions", response_model=ExcludePositionResponse)
async def exclude_position(
    body: ExcludePositionRequest, store: SqliteStore = Depends(get_sqlite_store)
) -> ExcludePositionResponse:
    try:
        created = await store.exclude_position(body.position_id, body.company, body.position)
    except sqlite3.OperationalError as e:
        raise _BUSY from e
    return ExcludePositionResponse(position_id=body.position_id, created=created)
