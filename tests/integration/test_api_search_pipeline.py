"""Search -> stage -> pipeline, and rejected positions never coming back in a search.

Design: docs/progress-status-column/design.md (API Contract: POST /search/; scenarios 4, 5, 28;
FM-8, FM-10). Mock: 1001-1005; default filters show 1001 and 1003, all-five filters show all.
"""

import json
import sqlite3
from contextlib import closing
from typing import Any

from fastapi.testclient import TestClient

from backend.config import settings
from backend.infrastructure.sqlite.store import DB_FILE

SEARCH = "/api/v1/search/"
STREAM = {"Accept": "application/x-ndjson"}
ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "max_days_old": None,
    "min_match_score": None,
    "work_type": [],
}


def _rows(client: TestClient, body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    resp = client.post(SEARCH, json=body)
    assert resp.status_code == 200, resp.text
    return {r["job_id"]: r for r in resp.json()}


def _events(client: TestClient, body: dict[str, Any]) -> list[dict[str, Any]]:
    resp = client.post(SEARCH, json=body, headers=STREAM)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


def _streamed_ids(events: list[dict[str, Any]]) -> list[str]:
    return [j["job_id"] for e in events if e["type"] == "chunk" for j in e["jobs"]]


def _set_stage(client: TestClient, job_id: str, stage: str) -> None:
    resp = client.patch(f"/api/v1/pipeline/{job_id}", json={"progress_stage": stage})
    assert resp.status_code == 200, resp.text


def _pipeline_stages(client: TestClient) -> dict[str, str]:
    resp = client.get("/api/v1/pipeline")
    assert resp.status_code == 200, resp.text
    return {j["job_id"]: j["progress_stage"] for j in resp.json()}


def test_search_stage_pipeline_flow(client: TestClient) -> None:
    search_resp = client.post(SEARCH, json={"keywords": "engineer"})
    assert search_resp.status_code == 200
    rows = search_resp.json()
    assert len(rows) >= 1
    assert rows[0]["match_score"] is not None

    job_ids = [r["job_id"] for r in rows[:2]]
    for job_id in job_ids:
        _set_stage(client, job_id, "applied")

    pipeline = _pipeline_stages(client)
    assert pipeline == {job_id: "applied" for job_id in job_ids}


def test_search_settings_endpoint_is_gone(client: TestClient) -> None:
    """LLM scoring was removed, and with it the settings endpoint that only stored its toggle."""
    assert client.get("/api/v1/search/settings").status_code in (404, 405)


def test_session_ensure(client: TestClient) -> None:
    resp = client.post("/api/v1/session/ensure")
    assert resp.status_code == 200
    body = resp.json()
    assert body["headline"]
    assert body["skills"]


def test_example_rejected_hidden_from_search(client: TestClient) -> None:
    # Given 1001 rejected
    _rows(client, ALL_FIVE)
    _set_stage(client, "1001", "rejected")
    # When a search runs with all-five filters, as JSON and as NDJSON
    plain = _rows(client, ALL_FIVE)
    streamed = _streamed_ids(_events(client, ALL_FIVE))
    # Then no row 1001, and the pipeline still lists 1001 as rejected
    assert set(plain) == {"1002", "1003", "1004", "1005"}
    assert sorted(streamed) == ["1002", "1003", "1004", "1005"]
    assert _pipeline_stages(client) == {"1001": "rejected"}


def test_example_search_row_shows_latest_stage(client: TestClient) -> None:
    # Given 1001 at screening
    _rows(client, ALL_FIVE)
    _set_stage(client, "1001", "screening")
    # When a default search runs
    rows = _rows(client, {"keywords": "engineer"})
    # Then the 1001 row shows screening and has no lifecycle_status or dimmed key
    assert rows["1001"]["progress_stage"] == "screening"
    assert rows["1003"]["progress_stage"] is None
    for row in rows.values():
        assert "lifecycle_status" not in row
        assert "dimmed" not in row


def test_risk_fm8_rejected_never_in_search(client: TestClient) -> None:
    """FM-8: a rejected position comes back in a later search."""
    assert len(_rows(client, ALL_FIVE)) == 5
    _set_stage(client, "1001", "rejected")

    plain = _rows(client, ALL_FIVE)
    events = _events(client, ALL_FIVE)

    assert "1001" not in plain
    assert len(plain) == 4
    for event in events:
        if event["type"] == "chunk":
            assert all(j["job_id"] != "1001" for j in event["jobs"])
    assert events[0] == {"type": "start", "total": 5}
    assert events[-1] == {"type": "done", "total": 5}
    assert sorted(_streamed_ids(events)) == ["1002", "1003", "1004", "1005"]
    assert _pipeline_stages(client) == {"1001": "rejected"}
    with closing(sqlite3.connect(settings.data_dir / DB_FILE)) as conn:
        kept = conn.execute("SELECT company FROM positions WHERE position_id = '1001'").fetchall()
    assert kept == [("Acme Corp",)]


def test_risk_fm10_unrejected_job_returns(client: TestClient) -> None:
    """FM-10: a job moved out of rejected stays hidden."""
    _rows(client, ALL_FIVE)
    _set_stage(client, "1001", "rejected")
    assert "1001" not in _rows(client, ALL_FIVE)
    _set_stage(client, "1001", "screening")

    rows = _rows(client, ALL_FIVE)
    assert "1001" in rows
    assert rows["1001"]["progress_stage"] == "screening"
    assert _pipeline_stages(client) == {"1001": "screening"}


def test_example_search_rows_carry_status_changed_at(client: TestClient) -> None:
    """status-date-row-numbers API Contract: staged row has the date, unstaged row null."""
    _rows(client, ALL_FIVE)
    _set_stage(client, "1001", "screening")
    expected = client.get("/api/v1/pipeline/1001").json()["status_changed_at"]
    assert expected is not None
    rows = _rows(client, {"keywords": "engineer"})
    assert rows["1001"]["status_changed_at"] == expected
    assert "status_changed_at" in rows["1003"]
    assert rows["1003"]["status_changed_at"] is None
    streamed = [
        j
        for e in _events(client, {"keywords": "engineer"})
        if e["type"] == "chunk"
        for j in e["jobs"]
    ]
    by_id = {j["job_id"]: j for j in streamed}
    assert by_id["1001"]["status_changed_at"] == expected
    assert by_id["1003"]["status_changed_at"] is None
