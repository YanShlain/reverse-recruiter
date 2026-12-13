"""The single most recent search (GET /search/last), restart durability and the removed
saved-search endpoints.

Design: docs/jobs-table-sqlite/design.md (API Contract: GET /search/last, POST /search/ side
effects, Removed; Assumption 2; scenarios 7, 8, 23, 35; FM-13, FM-15, FM-18).
"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.api.dependencies import reset_dependencies
from backend.config import settings
from backend.infrastructure.linkedin_mcp.client import McpClientError
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway
from backend.main import app

SEARCH = "/api/v1/search/"
LAST = "/api/v1/search/last"
STREAM = {"Accept": "application/x-ndjson"}
ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "max_days_old": None,
    "min_match_score": None,
    "work_type": [],
}
BERLIN: dict[str, Any] = {
    "keywords": "data engineer",
    "location": "Berlin",
    "max_days_old": 3,
    "min_match_score": 25,
    "work_type": ["hybrid"],
    "max_pages": 4,
}
BERLIN_WITH_DEFAULTS: dict[str, Any] = {
    **BERLIN,
    "job_type": None,
    "experience_level": None,
    "easy_apply": False,
    "sort_by": None,
}


def _db() -> Path:
    return settings.data_dir / "reverse_recruiter.db"


def _execute(sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(_db())) as conn, conn:
        return list(conn.execute(sql, params).fetchall())


def _last(client: TestClient) -> Any:
    resp = client.get(LAST)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_example_no_search_yet_is_null(client: TestClient) -> None:
    # Given no search was ever run, When GET /search/last, Then 200 with body null
    resp = client.get(LAST)
    assert resp.status_code == 200
    assert resp.json() is None


def test_example_last_search_round_trip(client: TestClient) -> None:
    # Given a search with every form field set
    assert client.post(SEARCH, json=BERLIN).status_code == 200
    # When the last search is read, Then those values plus the defaults come back
    assert _last(client) == BERLIN_WITH_DEFAULTS


def test_example_streamed_search_is_stored_too(client: TestClient) -> None:
    # Given an NDJSON search, When the last search is read, Then it is that search
    resp = client.post(SEARCH, json=BERLIN, headers=STREAM)
    assert resp.status_code == 200
    assert _last(client) == BERLIN_WITH_DEFAULTS


def test_edge_second_search_replaces_the_first(client: TestClient) -> None:
    assert client.post(SEARCH, json={"keywords": "first"}).status_code == 200
    assert client.post(SEARCH, json=BERLIN).status_code == 200
    assert _last(client) == BERLIN_WITH_DEFAULTS
    assert _execute("SELECT COUNT(*) FROM last_search") == [(1,)]


def test_edge_invalid_search_body_is_not_stored(client: TestClient) -> None:
    # Given nothing stored, When a 422 search is sent, Then nothing is stored
    assert client.post(SEARCH, json={"keywords": "bad", "max_pages": 9}).status_code == 422
    assert _last(client) is None
    # Given a valid last search, When a 422 search is sent, Then the valid one stays
    assert client.post(SEARCH, json=BERLIN).status_code == 200
    assert client.post(SEARCH, json={"keywords": ""}).status_code == 422
    assert _last(client) == BERLIN_WITH_DEFAULTS


def test_edge_failed_search_is_still_the_last_search(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Assumption 2: stored after validation, before LinkedIn is called
    async def expired(self: MockLinkedInGateway) -> None:
        raise McpClientError("Please log in", code="session_expired")

    monkeypatch.setattr(MockLinkedInGateway, "ensure_session", expired)
    assert client.post(SEARCH, json=BERLIN).status_code == 401
    assert _last(client) == BERLIN_WITH_DEFAULTS


def test_risk_fm13_restart_keeps_everything(client: TestClient) -> None:
    """FM-13: exclusion, applications row and last search survive a restart."""
    assert client.post("/api/v1/exclusions/companies", json={"company": "Acme Corp"}).json() == {
        "company": "Acme Corp",
        "created": True,
    }
    restart_search = {**ALL_FIVE, "keywords": "restart check"}
    assert client.post(SEARCH, json=restart_search).status_code == 200
    staged = client.patch("/api/v1/pipeline/1003", json={"progress_stage": "applied"})
    assert staged.status_code == 200

    reset_dependencies()
    with TestClient(app) as fresh:
        last = fresh.get(LAST).json()
        assert last is not None
        assert last["keywords"] == "restart check"
        again = fresh.post("/api/v1/exclusions/companies", json={"company": "Acme Corp"})
        assert again.status_code == 200
        assert again.json()["created"] is False
        rows = fresh.post(SEARCH, json=ALL_FIVE).json()
        assert rows
        assert all(r["company"] != "Acme Corp" for r in rows)

    assert _db().is_file()
    assert _execute("SELECT position_id, status FROM applications") == [("1003", "applied")]
    assert _execute("SELECT company_key FROM excluded_companies") == [("acme corp",)]


def test_risk_fm15_corrupt_last_search_is_null(client: TestClient) -> None:
    """FM-15: a stored value that is not JSON, or no longer validates, reads as null."""
    assert client.post(SEARCH, json=BERLIN).status_code == 200
    for corrupt in ("not json", '{"keywords":"x","max_pages":99}'):
        _execute("UPDATE last_search SET filters = ?", (corrupt,))
        resp = client.get(LAST)
        assert resp.status_code == 200, corrupt
        assert resp.json() is None, corrupt

    assert client.post(SEARCH, json={"keywords": "recovered"}).status_code == 200
    last = _last(client)
    assert last["keywords"] == "recovered"
    assert _execute("SELECT COUNT(*) FROM last_search") == [(1,)]


def test_risk_fm18_saved_search_endpoints_gone() -> None:
    """FM-18: an old saved_searches.json is ignored; the three saved-search calls are 404."""
    saved_file = settings.data_dir / "saved_searches.json"
    old = [
        {
            "id": "old-1",
            "name": "x",
            "filters": {"keywords": "x"},
            "profile_snapshot": {},
            "created_at": "2026-01-01T00:00:00Z",
        }
    ]
    saved_file.write_text(json.dumps(old), encoding="utf-8")
    before = saved_file.read_bytes()

    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/search/saved").status_code == 404
        new_saved = {"name": "s", "filters": {"keywords": "x"}}
        created = client.post("/api/v1/search/saved", json=new_saved)
        assert created.status_code == 404
        assert client.post("/api/v1/search/saved/old-1/run").status_code == 404
        assert client.post("/api/v1/search/saved/x/run").status_code == 404

    assert saved_file.read_bytes() == before


def test_api_last_search_shape(client: TestClient) -> None:
    assert client.post(SEARCH, json={"keywords": "shape"}).status_code == 200
    resp = client.get(LAST)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    body = resp.json()
    assert set(body) == {
        "keywords",
        "location",
        "max_days_old",
        "min_match_score",
        "work_type",
        "max_pages",
        "job_type",
        "experience_level",
        "easy_apply",
        "sort_by",
    }
    # Omitted fields come back as the SearchRequest defaults
    assert body["max_days_old"] == 7
    assert body["min_match_score"] == 60
    assert body["work_type"] == ["on-site", "hybrid"]
    assert body["max_pages"] == 3
