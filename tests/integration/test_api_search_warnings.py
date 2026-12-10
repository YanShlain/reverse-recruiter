"""Warnings about dropped LinkedIn filters reach the streamed `start` event."""

import json

from backend.domain.gateways import SearchHits
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway

STREAM = {"Accept": "application/x-ndjson"}


def _first_event(resp) -> dict:
    assert resp.status_code == 200, resp.text
    return json.loads(resp.text.splitlines()[0])


def _warn(monkeypatch, *warnings: str) -> None:
    async def search_jobs(self, filters):
        return SearchHits(["1001"], warnings=list(warnings))

    monkeypatch.setattr(MockLinkedInGateway, "search_jobs", search_jobs)


def test_search_stream_start_event_carries_warnings(client, monkeypatch):
    _warn(monkeypatch, "location ignored")
    resp = client.post("/api/v1/search/", json={"keywords": "engineer"}, headers=STREAM)
    assert _first_event(resp) == {"type": "start", "total": 1, "warnings": ["location ignored"]}


def test_saved_search_stream_carries_warnings(client, monkeypatch):
    saved = client.post(
        "/api/v1/search/saved", json={"name": "s", "filters": {"keywords": "engineer"}}
    ).json()
    _warn(monkeypatch, "location ignored")
    resp = client.post(f"/api/v1/search/saved/{saved['id']}/run", headers=STREAM)
    assert _first_event(resp)["warnings"] == ["location ignored"]
