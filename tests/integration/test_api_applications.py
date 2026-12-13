"""The `applications` table: one row per (position id, progress stage), written by PATCH.

Design: docs/jobs-table-sqlite/design.md (API Contract: PATCH /pipeline/{job_id};
scenarios 6, 27-29; FM-5, FM-23). Mock: 1001 Acme Corp, 1003 BigCo.
POST /apply was removed and `rejected` became a stage: docs/progress-status-column/design.md
(FR-2, FR-11).
"""

import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from typing import Any

from fastapi.testclient import TestClient

from backend.config import settings

SEARCH = "/api/v1/search/"
ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "max_days_old": None,
    "min_match_score": None,
    "work_type": [],
}
STAGES = ("applied", "screening", "interview", "offer", "hired", "withdrawn", "rejected")


def _applications(position_id: str) -> dict[str, tuple[str, str, str]]:
    """status -> (company, position_name, status_changed_at) for one position id."""
    path = settings.data_dir / "reverse_recruiter.db"
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path)) as conn:
        tables = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='applications'"
        ).fetchall()
        if not tables:
            return {}
        rows = conn.execute(
            "SELECT status, company, position_name, status_changed_at FROM applications "
            "WHERE position_id = ?",
            (position_id,),
        ).fetchall()
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def _search(client: TestClient) -> None:
    assert client.post(SEARCH, json=ALL_FIVE).status_code == 200


def _patch(client: TestClient, job_id: str, body: dict[str, Any]) -> None:
    resp = client.patch(f"/api/v1/pipeline/{job_id}", json=body)
    assert resp.status_code == 200, resp.text


def _ts(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    assert parsed.tzinfo is not None, "status_changed_at is ISO-8601 with a UTC offset"
    return parsed


def test_example_stage_change_adds_a_row(client: TestClient) -> None:
    # Given 1001 applied
    _search(client)
    _patch(client, "1001", {"progress_stage": "applied"})
    # When its stage becomes screening
    _patch(client, "1001", {"progress_stage": "screening"})
    # Then two rows: applied and screening
    assert set(_applications("1001")) == {"applied", "screening"}


def test_edge_every_progress_stage_is_recorded(client: TestClient) -> None:
    _search(client)
    for stage in STAGES:
        _patch(client, "1003", {"progress_stage": stage})
    rows = _applications("1003")
    assert set(rows) == set(STAGES)
    assert all(company == "BigCo" for company, _, _ in rows.values())


def test_risk_fm5_repeat_status_updates_date(client: TestClient) -> None:
    """FM-5: PATCH screening twice: still one screening row, later date; applied unchanged."""
    _search(client)
    _patch(client, "1001", {"progress_stage": "applied"})
    _patch(client, "1001", {"progress_stage": "screening"})
    first = _applications("1001")
    time.sleep(0.01)
    _patch(client, "1001", {"progress_stage": "screening"})
    second = _applications("1001")

    assert set(second) == {"applied", "screening"}
    assert _ts(second["screening"][2]) > _ts(first["screening"][2])
    assert second["applied"] == first["applied"]


def test_risk_fm23_legacy_pipeline_job_gets_application_row(client: TestClient) -> None:
    """FM-23: a pipeline job stored before this job (not in positions) still gets its row."""
    legacy = {
        "9001": {
            "job_id": "9001",
            "company": "Legacy Co",
            "position": "Legacy Engineer",
            "url": "https://www.linkedin.com/jobs/view/9001",
            "lifecycle_status": "in_progress",
        }
    }
    (settings.data_dir / "pipeline_jobs.json").write_text(json.dumps(legacy), encoding="utf-8")
    resp = client.patch("/api/v1/pipeline/9001", json={"progress_stage": "applied"})
    assert resp.status_code == 200, resp.text
    rows = _applications("9001")
    assert set(rows) == {"applied"}
    assert rows["applied"][:2] == ("Legacy Co", "Legacy Engineer")


def test_api_patch_responses_unchanged(client: TestClient) -> None:
    _search(client)
    patched = client.patch("/api/v1/pipeline/1001", json={"progress_stage": "screening"})
    assert patched.status_code == 200
    assert patched.json()["progress_stage"] == "screening"
    missing = client.patch("/api/v1/pipeline/nope", json={"progress_stage": "screening"})
    assert missing.status_code == 404
    assert missing.json()["detail"]["error"] == "not_found"
    assert _applications("nope") == {}
