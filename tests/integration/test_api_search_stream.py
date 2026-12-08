"""Streamed search: POST /search/ and /search/saved/{id}/run with Accept: application/x-ndjson.

Mock data: with the default filters the result is 1001 then 1003 (see test_api_search_filters.py).
"""

import json

from backend.infrastructure.linkedin_mcp.client import McpClientError
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway

SEARCH = "/api/v1/search/"
STREAM = {"Accept": "application/x-ndjson"}


def _events(resp) -> list[dict]:
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


def _shown(events: list[dict]) -> list[str]:
    return [j["job_id"] for e in events if e["type"] == "chunk" for j in e["jobs"]]


def test_example_stream_sends_start_chunks_done(client):
    events = _events(client.post(SEARCH, json={"keywords": "engineer"}, headers=STREAM))
    assert events[0] == {"type": "start", "total": 5}
    assert events[-1] == {"type": "done", "total": 5}
    chunks = [e for e in events if e["type"] == "chunk"]
    assert chunks[-1]["processed"] == 5
    assert sorted(_shown(events)) == ["1001", "1003"]


def test_example_stream_and_plain_json_return_the_same_jobs(client):
    body = {"keywords": "engineer", "max_days_old": None, "min_match_score": None, "work_type": []}
    plain = [r["job_id"] for r in client.post(SEARCH, json=body).json()]
    streamed = _shown(_events(client.post(SEARCH, json=body, headers=STREAM)))
    assert sorted(streamed) == sorted(plain)
    assert len(plain) == 5


def test_example_plain_json_is_still_the_default(client):
    resp = client.post(SEARCH, json={"keywords": "engineer"})
    assert resp.headers["content-type"].startswith("application/json")
    assert [r["job_id"] for r in resp.json()] == ["1001", "1003"]


def test_risk_session_expired_before_stream_is_http_401(client, monkeypatch):
    async def expired(self):
        raise McpClientError("Please log in", code="session_expired")

    monkeypatch.setattr(MockLinkedInGateway, "ensure_session", expired)
    resp = client.post(SEARCH, json={"keywords": "engineer"}, headers=STREAM)
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"] == "session_expired"


def test_risk_failure_while_fetching_is_an_error_event(client, monkeypatch):
    original = MockLinkedInGateway.get_job_details

    async def flaky(self, job_id):
        if job_id == "1005":
            raise McpClientError("LinkedIn blocked", code="linkedin_blocked")
        return await original(self, job_id)

    monkeypatch.setattr(MockLinkedInGateway, "get_job_details", flaky)
    events = _events(client.post(SEARCH, json={"keywords": "engineer"}, headers=STREAM))
    assert events[-1]["type"] == "error"
    assert events[-1]["error"] == "linkedin_blocked"
    assert not any(e["type"] == "done" for e in events)


def test_edge_invalid_filters_are_422_not_a_stream(client):
    resp = client.post(SEARCH, json={"keywords": "engineer", "max_pages": 6}, headers=STREAM)
    assert resp.status_code == 422


def test_example_saved_search_streams(client):
    saved = client.post(
        "/api/v1/search/saved", json={"name": "s", "filters": {"keywords": "engineer"}}
    ).json()
    events = _events(client.post(f"/api/v1/search/saved/{saved['id']}/run", headers=STREAM))
    assert events[-1]["type"] == "done"
    assert sorted(_shown(events)) == ["1001", "1003"]


def test_edge_missing_saved_search_is_an_http_error_not_a_stream(client):
    resp = client.post("/api/v1/search/saved/nope/run", headers=STREAM)
    assert resp.status_code >= 400
    assert resp.json()["detail"]["error"] == "not_found"
