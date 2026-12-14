"""The pipeline router: GET /pipeline, GET|PATCH /pipeline/{job_id}, interviews.

Design: docs/progress-status-column/design.md (API Contract; Data Model; scenarios 1-3, 6,
17-19, 24, 26, 27; FM-3, FM-4, FM-6, FM-7, FM-11, FM-12, FM-17; Performance SLA:
GET /pipeline). Mock: 1001 Acme Corp, 1003 BigCo, positions "Engineer — Role <id>".
"""

import asyncio
import json
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.infrastructure.sqlite.store as store_module
from backend.config import settings
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore

SEARCH = "/api/v1/search/"
PIPELINE = "/api/v1/pipeline"
STREAM = {"Accept": "application/x-ndjson"}
ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "max_days_old": None,
    "min_match_score": None,
    "work_type": [],
}
STAGES = ("applied", "screening", "interview", "offer", "hired", "withdrawn", "rejected")
INVALID_STAGES: tuple[Any, ...] = ("in_progress", "submitted", "skipped", "Rejected", "", 123)
STORAGE_BUSY = {"detail": {"error": "storage_unavailable", "message": "Storage is busy, try again"}}


def _db() -> Path:
    return Path(settings.data_dir) / DB_FILE


def _json_file() -> Path:
    return Path(settings.data_dir) / "pipeline_jobs.json"


def _applications(position_id: str) -> list[str]:
    """Statuses of the applications rows of one position ([] when the table is absent)."""
    if not _db().exists():
        return []
    with closing(sqlite3.connect(_db())) as conn:
        tables = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='applications'"
        ).fetchall()
        if not tables:
            return []
        rows = conn.execute(
            "SELECT status FROM applications WHERE position_id = ? ORDER BY status",
            (position_id,),
        ).fetchall()
    return [r[0] for r in rows]


def _search(client: TestClient, body: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    resp = client.post(SEARCH, json=body or ALL_FIVE)
    assert resp.status_code == 200, resp.text
    return {r["job_id"]: r for r in resp.json()}


def _patch(client: TestClient, job_id: str, body: dict[str, Any]) -> dict[str, Any]:
    resp = client.patch(f"{PIPELINE}/{job_id}", json=body)
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _get(client: TestClient, job_id: str) -> dict[str, Any]:
    resp = client.get(f"{PIPELINE}/{job_id}")
    assert resp.status_code == 200, resp.text
    result: dict[str, Any] = resp.json()
    return result


def _listed(client: TestClient, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
    resp = client.get(PIPELINE, params=params)
    assert resp.status_code == 200, resp.text
    result: list[dict[str, Any]] = resp.json()
    return result


def _stages(listed: list[dict[str, Any]]) -> dict[str, str | None]:
    return {j["job_id"]: j["progress_stage"] for j in listed}


def _write_jobs(records: dict[str, dict[str, Any]]) -> None:
    _json_file().write_text(json.dumps(records), encoding="utf-8")


def _record(job_id: str, **extra: Any) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "company": f"Legacy Co {job_id}",
        "position": f"Legacy Engineer {job_id}",
        "url": f"https://www.linkedin.com/jobs/view/{job_id}",
        **extra,
    }


def _record_status(job_id: str, status: str, changed_at: datetime) -> None:
    store = SqliteStore(_db())
    asyncio.run(store.record_status(job_id, "Legacy Co", "Legacy Engineer", status, changed_at))


# ---------- kept from before (lifecycle set-up replaced by a stage) ----------


def test_get_pipeline_job(client: TestClient, staged_job_id: str) -> None:
    body = _get(client, staged_job_id)
    assert body["job_id"] == staged_job_id
    assert body["progress_stage"] == "applied"
    assert "lifecycle_status" not in body


def test_get_pipeline_job_not_found(client: TestClient) -> None:
    resp = client.get(f"{PIPELINE}/nonexistent-job")
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "not_found"


def test_patch_pipeline_job(client: TestClient, staged_job_id: str) -> None:
    body = _patch(client, staged_job_id, {"progress_stage": "screening"})
    assert body["progress_stage"] == "screening"


def test_pipeline_interviews_crud(client: TestClient, staged_job_id: str) -> None:
    interview_at = datetime(2026, 6, 1, 14, 0, tzinfo=UTC).isoformat()
    create_resp = client.post(
        f"{PIPELINE}/{staged_job_id}/interviews",
        json={
            "datetime": interview_at,
            "with_whom": "Alex Recruiter",
            "interview_type": "video",
            "notes": "Round 1",
        },
    )
    assert create_resp.status_code == 200
    created = create_resp.json()
    assert created["progress_stage"] == "applied"
    assert "lifecycle_status" not in created
    interviews = created["interviews"]
    assert len(interviews) == 1
    event_id = interviews[0]["id"]

    patch_resp = client.patch(
        f"{PIPELINE}/{staged_job_id}/interviews/{event_id}",
        json={"notes": "Round 1 rescheduled"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["interviews"][0]["notes"] == "Round 1 rescheduled"

    delete_resp = client.delete(f"{PIPELINE}/{staged_job_id}/interviews/{event_id}")
    assert delete_resp.status_code == 200
    assert delete_resp.json()["interviews"] == []


# ---------- Examples ----------


def test_example_patch_rejected_records_row(client: TestClient) -> None:
    # Given a search
    _search(client)
    # When 1001 is set to rejected
    body = _patch(client, "1001", {"progress_stage": "rejected"})
    # Then the body says rejected and applications holds (1001, Acme Corp, ..., rejected, ISO date)
    assert body["progress_stage"] == "rejected"
    with closing(sqlite3.connect(_db())) as conn:
        rows = conn.execute(
            "SELECT company, position_name, status, status_changed_at FROM applications "
            "WHERE position_id = '1001'"
        ).fetchall()
    assert len(rows) == 1
    company, position_name, status, changed_at = rows[0]
    assert (company, position_name, status) == ("Acme Corp", "Engineer — Role 1001", "rejected")
    assert datetime.fromisoformat(changed_at).tzinfo is not None


def test_example_get_job_latest_stage_no_lifecycle_key(client: TestClient) -> None:
    # Given 1001 at screening
    _search(client)
    _patch(client, "1001", {"progress_stage": "screening"})
    # When it is read
    body = _get(client, "1001")
    # Then it says screening and carries no lifecycle_status key
    assert body["progress_stage"] == "screening"
    assert "lifecycle_status" not in body


def test_example_list_pipeline_only_staged_jobs(client: TestClient) -> None:
    # Given 1001 screening, 1003 interview and no stage on the others
    _search(client)
    _patch(client, "1001", {"progress_stage": "screening"})
    _patch(client, "1003", {"progress_stage": "interview"})
    # When the pipeline is listed
    listed = _listed(client)
    # Then exactly those two jobs, with their stages
    assert _stages(listed) == {"1001": "screening", "1003": "interview"}
    assert len(listed) == 2
    assert all("lifecycle_status" not in j for j in listed)


def test_example_apply_and_confirm_removed_on_fresh_dir(client: TestClient) -> None:
    # Given a fresh data dir
    # When the removed endpoints are called
    apply = client.post("/api/v1/apply", json={"job_ids": ["1001"]})
    confirm = client.post(f"{PIPELINE}/confirm", json={"job_ids": ["1001"], "action": "applied"})
    # Then 404 and 405
    assert apply.status_code == 404
    assert confirm.status_code == 405


# ---------- Boundaries ----------


def test_edge_every_stage_accepted_invalid_values_422(client: TestClient) -> None:
    _search(client)
    for stage in STAGES:
        assert _patch(client, "1001", {"progress_stage": stage})["progress_stage"] == stage
    for value in INVALID_STAGES:
        resp = client.patch(f"{PIPELINE}/1003", json={"progress_stage": value})
        assert resp.status_code == 422, value
    assert _applications("1003") == []
    assert _applications("1001") == sorted(STAGES)


def test_edge_patch_empty_body_changes_nothing(client: TestClient) -> None:
    _search(client)
    before = _get(client, "1001")
    after = _patch(client, "1001", {})
    assert after == before
    assert _get(client, "1001") == before
    assert after["progress_stage"] is None
    assert _applications("1001") == []


def test_edge_pipeline_empty_on_fresh_dir_and_after_search(client: TestClient) -> None:
    assert _listed(client) == []
    _search(client)
    assert _listed(client) == []


# ---------- Risk ----------


def test_risk_fm3_old_json_lifecycle_ignored_and_dropped(client: TestClient) -> None:
    """FM-3: an old pipeline_jobs.json with lifecycle values (in_progress, submitted, ...)."""
    old = {
        "9101": _record("9101", lifecycle_status="in_progress", progress_stage="withdrawn"),
        "9102": _record("9102", lifecycle_status="submitted"),
        "9103": _record("9103", lifecycle_status="skipped"),
        "9104": _record("9104", lifecycle_status="rejected"),
    }
    _write_jobs(old)
    raw_before = _json_file().read_bytes()

    listed = _listed(client)
    singles = [_get(client, job_id) for job_id in old]
    assert _stages(listed) == {"9101": "withdrawn"}
    assert [s["progress_stage"] for s in singles] == ["withdrawn", None, None, None]
    assert all("lifecycle_status" not in j for j in [*listed, *singles])
    # Reading never rewrites the file
    assert _json_file().read_bytes() == raw_before

    patched = _patch(client, "9101", {"progress_stage": "screening"})
    assert patched["progress_stage"] == "screening"
    assert "lifecycle_status" not in patched
    after = _listed(client)
    assert _stages(after) == {"9101": "screening"}
    assert all("lifecycle_status" not in j for j in after)
    saved = json.loads(_json_file().read_text(encoding="utf-8"))
    assert "lifecycle_status" not in saved["9101"]
    assert saved["9101"]["progress_stage"] == "screening"


def test_risk_fm4_reset_stage_is_latest(client: TestClient) -> None:
    """FM-4: an earlier stage set again (screening, interview, screening) is the latest."""
    _search(client)
    _patch(client, "1001", {"progress_stage": "screening"})
    time.sleep(0.01)
    _patch(client, "1001", {"progress_stage": "interview"})
    time.sleep(0.01)
    _patch(client, "1001", {"progress_stage": "screening"})

    assert _get(client, "1001")["progress_stage"] == "screening"
    assert _stages(_listed(client)) == {"1001": "screening"}
    assert _search(client)["1001"]["progress_stage"] == "screening"


def test_risk_fm6_legacy_and_stale_json_stage(client: TestClient) -> None:
    """FM-6: a stage only in the JSON (legacy), or a JSON stage older than applications."""
    _write_jobs(
        {
            "9001": _record("9001", progress_stage="withdrawn"),
            "9002": _record("9002", progress_stage="screening"),
        }
    )
    _record_status("9002", "interview", datetime(2026, 11, 1, 9, 0, tzinfo=UTC))

    assert _stages(_listed(client)) == {"9001": "withdrawn", "9002": "interview"}
    assert _get(client, "9002")["progress_stage"] == "interview"
    assert _get(client, "9001")["progress_stage"] == "withdrawn"


def test_risk_fm7_rejected_written_to_both_stores(client: TestClient) -> None:
    """FM-7: rejected written to the JSON only or to SQLite only."""
    _search(client)
    assert _patch(client, "1001", {"progress_stage": "rejected"})["progress_stage"] == "rejected"
    assert _applications("1001") == ["rejected"]
    saved = json.loads(_json_file().read_text(encoding="utf-8"))
    assert saved["1001"]["progress_stage"] == "rejected"
    assert _get(client, "1001")["progress_stage"] == "rejected"


def test_risk_fm11_removed_endpoints(client: TestClient) -> None:
    """FM-11: POST /apply, POST /pipeline/confirm and the list filters are gone."""
    _search(client)
    _patch(client, "1003", {"progress_stage": "screening"})
    raw_before = _json_file().read_bytes()

    apply = client.post("/api/v1/apply", json={"job_ids": ["1001"]})
    confirm = client.post(f"{PIPELINE}/confirm", json={"job_ids": ["1001"], "action": "applied"})
    filtered = client.get(PIPELINE, params={"lifecycle": "applied", "include_rejected": "true"})

    assert apply.status_code == 404
    assert confirm.status_code == 405
    assert filtered.status_code == 200
    assert filtered.json() == _listed(client)
    assert _stages(filtered.json()) == {"1003": "screening"}
    assert _applications("1001") == []
    assert _json_file().read_bytes() == raw_before


def test_risk_fm12_invalid_and_removed_fields(client: TestClient) -> None:
    """FM-12: removed or invalid stage values, and the removed lifecycle/rejected fields."""
    _search(client)
    before = _get(client, "1001")
    for value in ("in_progress", "submitted", "skipped", "Rejected", ""):
        resp = client.patch(f"{PIPELINE}/1001", json={"progress_stage": value})
        assert resp.status_code == 422, value
        assert "lifecycle_status" not in resp.text
    for body in ({"lifecycle_status": "applied"}, {"rejected": True}):
        resp = client.patch(f"{PIPELINE}/1001", json=body)
        assert resp.status_code == 200, body
        assert resp.json() == before
        assert "lifecycle_status" not in resp.json()
    assert _get(client, "1001") == before
    with closing(sqlite3.connect(_db())) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE position_id = '1001'"
        ).fetchone()
    assert count == (0,)


def test_risk_fm17_locked_db_patch_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """FM-17: SQLite locked past the busy timeout during a stage change."""
    monkeypatch.setattr(store_module, "BUSY_TIMEOUT_S", 0.2)
    _search(client)
    _patch(client, "1001", {"progress_stage": "screening"})

    locker = sqlite3.connect(_db(), isolation_level=None)
    try:
        locker.execute("BEGIN EXCLUSIVE")
        start = time.perf_counter()
        locked = client.patch(f"{PIPELINE}/1001", json={"progress_stage": "interview"})
        elapsed = time.perf_counter() - start
        saved_while_locked = json.loads(_json_file().read_text(encoding="utf-8"))
        locker.execute("ROLLBACK")
    finally:
        locker.close()

    assert locked.status_code == 503
    assert locked.json() == STORAGE_BUSY
    assert elapsed < 2.0
    assert saved_while_locked["1001"]["progress_stage"] == "screening"
    assert _get(client, "1001")["progress_stage"] == "screening"
    assert _applications("1001") == ["screening"]

    again = _patch(client, "1001", {"progress_stage": "interview"})
    assert again["progress_stage"] == "interview"
    assert _get(client, "1001")["progress_stage"] == "interview"


# ---------- API ----------


def test_api_pipeline_list_shape_and_order(client: TestClient) -> None:
    _search(client)
    _patch(client, "1003", {"progress_stage": "offer"})
    _patch(client, "1001", {"progress_stage": "hired"})
    resp = client.get(PIPELINE)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    listed = resp.json()
    # Sorted by position: "Engineer — Role 1001" before "Engineer — Role 1003"
    assert [j["job_id"] for j in listed] == ["1001", "1003"]
    for job in listed:
        assert {"job_id", "company", "position", "url", "progress_stage", "interviews"} <= set(job)
        assert "lifecycle_status" not in job


def test_api_patch_unknown_job_404_nothing_written(client: TestClient) -> None:
    _search(client)
    resp = client.patch(f"{PIPELINE}/nope", json={"progress_stage": "rejected"})
    assert resp.status_code == 404
    assert resp.json() == {"detail": {"error": "not_found", "message": "Job not found"}}
    assert _applications("nope") == []


def test_api_ndjson_rows_have_no_lifecycle_or_dimmed(client: TestClient) -> None:
    _search(client)
    _patch(client, "1001", {"progress_stage": "interview"})
    resp = client.post(SEARCH, json=ALL_FIVE, headers=STREAM)
    assert resp.status_code == 200
    events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
    rows = {j["job_id"]: j for e in events if e["type"] == "chunk" for j in e["jobs"]}
    assert rows["1001"]["progress_stage"] == "interview"
    assert rows["1003"]["progress_stage"] is None
    for row in rows.values():
        assert "lifecycle_status" not in row
        assert "dimmed" not in row


# ---------- Performance ----------


def test_perf_pipeline_list_600_jobs(client: TestClient) -> None:
    # Given 600 pipeline jobs with a 3 KB description, 300 of them staged, and 1,000
    # applications rows over those 300 positions (all built outside the timed region)
    description = ("Looking for a backend engineer with Python and API experience. " * 50)[:3000]
    records = {
        f"p{i:03d}": _record(
            f"p{i:03d}",
            description=description,
            progress_stage="applied" if i < 300 else None,
        )
        for i in range(600)
    }
    _write_jobs(records)
    SqliteStore(_db())
    base = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        (
            f"p{n % 300:03d}",
            "Co",
            "Pos",
            STAGES[n // 300],
            (base + timedelta(seconds=n)).isoformat(),
        )
        for n in range(1000)
    ]
    with closing(sqlite3.connect(_db())) as conn, conn:
        conn.executemany(
            "INSERT INTO applications"
            "(position_id, company, position_name, status, status_changed_at) "
            "VALUES (?, ?, ?, ?, ?)",
            rows,
        )
    warm = _listed(client)

    # When GET /pipeline is called 20 times
    timings: list[float] = []
    for _ in range(20):
        start = time.perf_counter()
        resp = client.get(PIPELINE)
        timings.append(time.perf_counter() - start)
        assert resp.status_code == 200

    # Then p95 < 500 ms, and the list is the 300 staged jobs with their latest stage
    p95 = sorted(timings)[18]
    assert p95 < 0.5, f"p95 {p95 * 1000:.0f} ms"
    assert len(warm) == 300
    stages = _stages(warm)
    assert stages["p000"] == "offer"  # rows 0, 300, 600, 900 -> STAGES[3]
    assert stages["p299"] == "interview"  # rows 299, 599, 899 -> STAGES[2]


# ---------- status-date-row-numbers: status_changed_at ----------
# docs/status-date-row-numbers/design.md (API Contract; scenarios 1, 9, 10; FM-1, FM-2, FM-3,
# FM-12; invariants 24, 25)


def test_example_list_date_is_the_row_that_gave_the_stage(client: TestClient) -> None:
    # Given applied at 12-10 and screening at 12-14 for one job
    _write_jobs({"d1": _record("d1")})
    _record_status("d1", "applied", datetime(2026, 12, 10, 9, tzinfo=UTC))
    _record_status("d1", "screening", datetime(2026, 12, 14, 10, tzinfo=UTC))
    # When GET /pipeline and GET /pipeline/{id} are called
    job = _listed(client)[0]
    # Then stage and date belong to the screening row
    assert job["progress_stage"] == "screening"
    assert job["status_changed_at"] == "2026-12-14T10:00:00+00:00"
    assert _get(client, "d1")["status_changed_at"] == "2026-12-14T10:00:00+00:00"


def test_example_patch_returns_the_time_of_the_write(client: TestClient) -> None:
    _search(client)
    before = datetime.now(UTC)
    body = _patch(client, "1001", {"progress_stage": "applied"})
    after = datetime.now(UTC)
    written = datetime.fromisoformat(body["status_changed_at"])
    assert before <= written <= after
    assert _get(client, "1001")["status_changed_at"] == body["status_changed_at"]


def test_edge_job_without_applications_row_has_null_date(client: TestClient) -> None:
    _write_jobs({"j1": _record("j1", progress_stage="withdrawn")})
    job = _listed(client)[0]
    assert job["progress_stage"] == "withdrawn"
    assert "status_changed_at" in job
    assert job["status_changed_at"] is None


def test_api_stage_and_date_from_the_same_row_out_of_order(client: TestClient) -> None:
    """Scenario 18: screening dated 12-14, then applied (inserted later) dated 12-10."""
    _write_jobs({"d1": _record("d1")})
    _record_status("d1", "screening", datetime(2026, 12, 14, tzinfo=UTC))
    _record_status("d1", "applied", datetime(2026, 12, 10, tzinfo=UTC))
    job = _listed(client)[0]
    assert job["progress_stage"] == "screening"
    assert job["status_changed_at"] == "2026-12-14T00:00:00+00:00"


def test_api_json_only_stage_date_is_ignored(client: TestClient) -> None:
    """Scenario 19: JSON record with progress_stage applied and a status_changed_at key, no row."""
    _write_jobs(
        {
            "j1": _record(
                "j1", progress_stage="applied", status_changed_at="2020-01-01T00:00:00+00:00"
            )
        }
    )
    resp = client.get(PIPELINE)
    assert resp.status_code == 200
    assert [j["job_id"] for j in resp.json()] == ["j1"]
    assert resp.json()[0]["status_changed_at"] is None
    assert _get(client, "j1")["status_changed_at"] is None


def test_api_re_set_stage_moves_the_date(client: TestClient) -> None:
    """Scenario 17: PATCH applied, screening, applied again."""
    _search(client)
    first = _patch(client, "1001", {"progress_stage": "applied"})
    second = _patch(client, "1001", {"progress_stage": "screening"})
    third = _patch(client, "1001", {"progress_stage": "applied"})
    d2 = datetime.fromisoformat(second["status_changed_at"])
    d3 = datetime.fromisoformat(third["status_changed_at"])
    assert datetime.fromisoformat(first["status_changed_at"]) <= d2 < d3
    listed = _listed(client)[0]
    assert listed["progress_stage"] == "applied"
    assert listed["status_changed_at"] == third["status_changed_at"]


def _seed_500() -> None:
    _write_jobs({f"p{i:03d}": _record(f"p{i:03d}") for i in range(500)})
    SqliteStore(_db())
    base = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        (
            f"p{n % 500:03d}",
            "Co",
            "Pos",
            STAGES[n // 500],
            (base + timedelta(seconds=n)).isoformat(),
        )
        for n in range(1000)
    ]
    with closing(sqlite3.connect(_db())) as conn, conn:
        conn.executemany(
            "INSERT INTO applications"
            "(position_id, company, position_name, status, status_changed_at) "
            "VALUES (?, ?, ?, ?, ?)",
            rows,
        )


def test_perf_pipeline_list_500_jobs_with_dates(client: TestClient) -> None:
    """Performance SLA: 500 staged jobs, 20 calls, p95 < 300 ms."""
    _seed_500()
    warm = _listed(client)

    timings: list[float] = []
    for _ in range(20):
        start = time.perf_counter()
        resp = client.get(PIPELINE)
        timings.append(time.perf_counter() - start)
        assert resp.status_code == 200
    p95 = sorted(timings)[18]
    assert p95 < 0.3, f"p95 {p95 * 1000:.0f} ms"
    assert len(warm) == 500
    assert all(j["status_changed_at"] is not None for j in warm)


def test_risk_fm12_fixed_number_of_queries(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FM-12: 500 staged jobs; SQLite is read a fixed number of times, not once per job."""
    _seed_500()
    calls = {"stages": 0, "dates": 0}
    stages_fn = SqliteStore.latest_stages
    dates_fn = SqliteStore.latest_status_dates

    async def count_stages(self: SqliteStore) -> dict[str, str]:
        calls["stages"] += 1
        return await stages_fn(self)

    async def count_dates(self: SqliteStore) -> dict[str, str]:
        calls["dates"] += 1
        return await dates_fn(self)

    monkeypatch.setattr(SqliteStore, "latest_stages", count_stages)
    monkeypatch.setattr(SqliteStore, "latest_status_dates", count_dates)
    assert client.get(PIPELINE).status_code == 200
    assert calls["stages"] <= 1
    assert calls["dates"] <= 1
