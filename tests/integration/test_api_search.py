"""Company growth through the REST API (mock mode): search rows, NDJSON, pipeline, refetch.

Design: docs/company-growth/design.md (scenarios 4-6, 13, 15; FM-3, FM-6, FM-7, FM-8, FM-14;
Performance SLA: network calls). Apply and lifecycle set-up replaced by a progress stage
(docs/progress-status-column/design.md, FR-3, FR-11, FR-12). Mock data contract: 1001 88%
(fast), 1002 10%, 1003 none (upsell), 1004 -12%, 1005 30% (fast, boundary). Default filters
show 1001 and 1003.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import settings
from backend.domain.entities import Job
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway

SEARCH = "/api/v1/search/"
STREAM = {"Accept": "application/x-ndjson"}
ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "min_match_score": None,
    "max_days_old": None,
    "work_type": [],
}
EXPECTED: dict[str, tuple[float | None, bool]] = {
    "1001": (88.0, True),
    "1002": (10.0, False),
    "1003": (None, False),
    "1004": (-12.0, False),
    "1005": (30.0, True),
}
BLOCK_88 = "Exclusive Job Seeker Insights about A\n\n88%\n\nCompany-wide\n\n2 year growth"
BLOCK_10 = "Exclusive Job Seeker Insights about B\n\n10%\n\nCompany-wide\n\n2 year growth"


@pytest.fixture(autouse=True)
def _threshold_30(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fast_growing_threshold_pct", 30.0)


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Job ids passed to MockLinkedInGateway.get_job_details, in call order."""
    calls: list[str] = []
    original = MockLinkedInGateway.get_job_details

    async def counting(self: MockLinkedInGateway, job_id: str) -> Job:
        calls.append(job_id)
        return await original(self, job_id)

    monkeypatch.setattr(MockLinkedInGateway, "get_job_details", counting)
    yield calls


def _rows(resp: Any) -> dict[str, dict[str, Any]]:
    assert resp.status_code == 200, resp.text
    return {r["job_id"]: r for r in resp.json()}


def _growth(row: dict[str, Any]) -> tuple[float | None, bool]:
    return row["headcount_growth_pct"], row["fast_growing"]


def _pipeline_file() -> Path:
    return Path(settings.data_dir) / "pipeline_jobs.json"


# ---------- Examples ----------


def test_example_search_rows_carry_growth(client: TestClient) -> None:
    # Given mock mode and an empty DATA_DIR
    # When a default search runs
    rows = _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    # Then 1001 is fast growing at 88% and 1003 (no Premium block) has nulls
    assert set(rows) == {"1001", "1003"}
    assert _growth(rows["1001"]) == (88.0, True)
    assert _growth(rows["1003"]) == (None, False)


def test_example_ndjson_rows_carry_growth(client: TestClient) -> None:
    # Given the same search sent as NDJSON
    resp = client.post(SEARCH, json={"keywords": "engineer"}, headers=STREAM)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/x-ndjson")
    # When the chunk events are read
    events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
    rows = {j["job_id"]: j for e in events if e["type"] == "chunk" for j in e["jobs"]}
    # Then the rows carry the same two fields with the same values
    assert _growth(rows["1001"]) == (88.0, True)
    assert _growth(rows["1003"]) == (None, False)
    assert events[-1]["type"] == "done"


def test_example_pipeline_and_stage_change_carry_growth(client: TestClient) -> None:
    # Given a mock search ran
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    # When the job is read from the pipeline, before and after a stage change
    before = client.get("/api/v1/pipeline/1001")
    staged = client.patch("/api/v1/pipeline/1001", json={"progress_stage": "applied"})
    after = client.get("/api/v1/pipeline/1001")
    # Then every read carries growth 88% and the fast-growing flag
    assert before.status_code == 200
    assert staged.status_code == 200
    assert after.status_code == 200
    assert _growth(before.json()) == (88.0, True)
    assert _growth(staged.json()) == (88.0, True)
    assert _growth(after.json()) == (88.0, True)
    assert after.json()["progress_stage"] == "applied"


# ---------- Boundaries ----------


def test_edge_threshold_change_applies_at_read_time(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    monkeypatch.setattr(settings, "fast_growing_threshold_pct", 90.0)
    at_90 = client.get("/api/v1/pipeline/1001").json()
    monkeypatch.setattr(settings, "fast_growing_threshold_pct", 30.0)
    at_30 = client.get("/api/v1/pipeline/1001").json()
    assert _growth(at_90) == (88.0, False)
    assert _growth(at_30) == (88.0, True)


def test_edge_all_five_mock_rows_match_the_contract(client: TestClient) -> None:
    rows = _rows(client.post(SEARCH, json=ALL_FIVE))
    assert {job_id: _growth(row) for job_id, row in rows.items()} == EXPECTED


# ---------- API ----------


def test_api_pipeline_list_has_growth_keys(client: TestClient) -> None:
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    for job_id in ("1001", "1003"):
        staged = client.patch(f"/api/v1/pipeline/{job_id}", json={"progress_stage": "applied"})
        assert staged.status_code == 200
    resp = client.get("/api/v1/pipeline")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    listed = {r["job_id"]: r for r in resp.json()}
    assert _growth(listed["1001"]) == (88.0, True)
    assert _growth(listed["1003"]) == (None, False)


def test_api_request_body_cannot_set_growth(client: TestClient) -> None:
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    resp = client.patch(
        "/api/v1/pipeline/1003",
        json={"headcount_growth_pct": 999, "fast_growing": True, "progress_stage": "screening"},
    )
    assert resp.status_code in (200, 422)
    assert _growth(client.get("/api/v1/pipeline/1003").json()) == (None, False)


def test_api_missing_job_error_format_unchanged(client: TestClient) -> None:
    resp = client.get("/api/v1/pipeline/nope")
    assert resp.status_code == 404
    assert resp.json()["detail"]["error"] == "not_found"


# ---------- Performance (network calls) ----------


def test_perf_second_search_refetches_only_the_non_premium_job(
    client: TestClient, fetched: list[str]
) -> None:
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    assert sorted(fetched) == ["1001", "1002", "1003", "1004", "1005"]
    fetched.clear()
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    assert fetched == ["1003"]


# ---------- Risk ----------


def test_risk_fm3_non_premium_row_is_null(client: TestClient) -> None:
    """FM-3: the upsell-only 1003 page neither breaks the search nor shows a fake value."""
    resp = client.post(SEARCH, json={"keywords": "engineer"})
    assert resp.status_code == 200
    rows = _rows(resp)
    assert rows["1003"]["headcount_growth_pct"] is None
    assert rows["1003"]["fast_growing"] is False


def test_risk_fm6_mock_1004_negative_not_fast(client: TestClient) -> None:
    """FM-6: the mock 1004 job (U+2212 minus) is -12%, not +12%, and not fast growing."""
    rows = _rows(client.post(SEARCH, json=ALL_FIVE))
    assert rows["1004"]["headcount_growth_pct"] == -12.0
    assert rows["1004"]["fast_growing"] is False


def test_risk_fm7_old_and_stale_records_load(client: TestClient) -> None:
    """FM-7: records stored before this job load, and a stale stored flag is recomputed."""
    _pipeline_file().write_text(
        json.dumps(
            {
                "x1": {
                    "job_id": "x1",
                    "position": "P",
                    "description": BLOCK_88,
                    "lifecycle_status": "in_progress",
                    "progress_stage": "screening",
                    "fast_growing": False,
                },
                "x2": {
                    "job_id": "x2",
                    "description": BLOCK_10,
                    "lifecycle_status": "in_progress",
                    "progress_stage": "screening",
                    "fast_growing": True,
                },
            }
        ),
        encoding="utf-8",
    )
    x1 = client.get("/api/v1/pipeline/x1")
    x2 = client.get("/api/v1/pipeline/x2")
    listed = client.get("/api/v1/pipeline")
    assert (x1.status_code, x2.status_code, listed.status_code) == (200, 200, 200)
    assert _growth(x1.json()) == (88.0, True)
    assert _growth(x2.json()) == (10.0, False)
    by_id = {r["job_id"]: r for r in listed.json()}
    assert _growth(by_id["x1"]) == (88.0, True)
    assert _growth(by_id["x2"]) == (10.0, False)


def test_risk_fm8_refetch_persists_growth_and_stops(
    client: TestClient, fetched: list[str]
) -> None:
    """FM-8: a refetched page is persisted, so growth stays and the job is not fetched again."""
    _pipeline_file().write_text(
        json.dumps(
            {
                "1001": {
                    "job_id": "1001",
                    "position": "Engineer",
                    "description": "Looking for an engineer.",
                    "progress_stage": "screening",
                }
            }
        ),
        encoding="utf-8",
    )
    first = _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    assert "1001" in fetched
    assert _growth(first["1001"]) == (88.0, True)

    stored = client.get("/api/v1/pipeline/1001")
    assert stored.status_code == 200
    assert _growth(stored.json()) == (88.0, True)
    assert stored.json()["progress_stage"] == "screening"

    fetched.clear()
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    assert "1001" not in fetched


def test_risk_fm14_threshold_applies_to_stored_jobs(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FM-14: a threshold change applies to stored jobs at read time, without a file rewrite."""
    _rows(client.post(SEARCH, json={"keywords": "engineer"}))
    before = _pipeline_file().read_bytes()

    monkeypatch.setattr(settings, "fast_growing_threshold_pct", 90.0)
    at_90 = client.get("/api/v1/pipeline/1001")
    monkeypatch.setattr(settings, "fast_growing_threshold_pct", 88.0)
    at_88 = client.get("/api/v1/pipeline/1001")

    assert (at_90.status_code, at_88.status_code) == (200, 200)
    assert _growth(at_90.json()) == (88.0, False)
    assert _growth(at_88.json()) == (88.0, True)
    assert _pipeline_file().read_bytes() == before
