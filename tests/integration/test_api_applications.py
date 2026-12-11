"""The `applications` table: one row per (position id, progress stage), written by apply and PATCH.

Design: docs/jobs-table-sqlite/design.md (API Contract: POST /apply, PATCH /pipeline/{job_id};
scenarios 5, 6, 27-29; FM-5, FM-6, FM-7, FM-23). Mock: 1001 Acme Corp, 1003 BigCo.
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
STAGES = ("applied", "screening", "interview", "offer", "hired", "withdrawn")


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


def _apply(client: TestClient, *job_ids: str) -> None:
    resp = client.post("/api/v1/apply", json={"job_ids": list(job_ids)})
    assert resp.status_code == 200, resp.text


def _patch(client: TestClient, job_id: str, body: dict[str, Any]) -> None:
    resp = client.patch(f"/api/v1/pipeline/{job_id}", json=body)
    assert resp.status_code == 200, resp.text


def _ts(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    assert parsed.tzinfo is not None, "status_changed_at is ISO-8601 with a UTC offset"
    return parsed


def test_example_apply_writes_applied_row(client: TestClient) -> None:
    # Given a search
    _search(client)
    # When 1001 is applied
    _apply(client, "1001")
    # Then one applications row (1001, Acme Corp, Engineer — Role 1001, applied, <ISO date>)
    rows = _applications("1001")
    assert set(rows) == {"applied"}
    company, position_name, changed_at = rows["applied"]
    assert (company, position_name) == ("Acme Corp", "Engineer — Role 1001")
    _ts(changed_at)


def test_example_stage_change_adds_a_row(client: TestClient) -> None:
    # Given 1001 applied
    _search(client)
    _apply(client, "1001")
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


def test_edge_apply_on_screening_job_adds_no_applied_row(client: TestClient) -> None:
    # Given 1003 at screening without ever being applied, When it is applied
    _search(client)
    _patch(client, "1003", {"progress_stage": "screening"})
    _apply(client, "1003")
    # Then no applied row is added (apply sets applied only when no stage is set)
    assert set(_applications("1003")) == {"screening"}


def test_risk_fm5_repeat_status_updates_date(client: TestClient) -> None:
    """FM-5: PATCH screening twice: still one screening row, later date; applied unchanged."""
    _search(client)
    _apply(client, "1001")
    _patch(client, "1001", {"progress_stage": "screening"})
    first = _applications("1001")
    time.sleep(0.01)
    _patch(client, "1001", {"progress_stage": "screening"})
    second = _applications("1001")

    assert set(second) == {"applied", "screening"}
    assert _ts(second["screening"][2]) > _ts(first["screening"][2])
    assert second["applied"] == first["applied"]


def test_risk_fm6_lifecycle_not_written(client: TestClient) -> None:
    """FM-6: confirm skipped, lifecycle submitted and rejected on 1003 write no applications row."""
    _search(client)
    resp = client.post("/api/v1/pipeline/confirm", json={"job_ids": ["1003"], "action": "skipped"})
    assert resp.status_code == 200
    _patch(client, "1003", {"lifecycle_status": "submitted"})
    _patch(client, "1003", {"rejected": True})
    _patch(client, "1003", {"lifecycle_status": "in_progress"})
    # The search created the file, so the table exists: an exact count, never a vacuous pass.
    with closing(sqlite3.connect(settings.data_dir / "reverse_recruiter.db")) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE position_id = '1003'"
        ).fetchone()
    assert count == (0,)


def test_risk_fm7_apply_with_existing_stage_writes_nothing(client: TestClient) -> None:
    """FM-7: apply, stage interview, apply again: rows {applied, interview}, applied date kept."""
    _search(client)
    _apply(client, "1001")
    _patch(client, "1001", {"progress_stage": "interview"})
    applied_before = _applications("1001")["applied"]
    time.sleep(0.01)
    _apply(client, "1001")
    rows = _applications("1001")
    assert set(rows) == {"applied", "interview"}
    assert rows["applied"] == applied_before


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


def test_api_apply_and_patch_responses_unchanged(client: TestClient) -> None:
    _search(client)
    resp = client.post("/api/v1/apply", json={"job_ids": ["1001"]})
    assert resp.status_code == 200
    assert resp.json() == {
        "jobs": [{"job_id": "1001", "url": "https://www.linkedin.com/jobs/view/1001"}]
    }
    patched = client.patch("/api/v1/pipeline/1001", json={"progress_stage": "screening"})
    assert patched.status_code == 200
    assert patched.json()["progress_stage"] == "screening"
    missing = client.patch("/api/v1/pipeline/nope", json={"progress_stage": "screening"})
    assert missing.status_code == 404
    assert missing.json()["detail"]["error"] == "not_found"
    assert _applications("nope") == {}
