"""Search filters through the HTTP API in mock mode.

Mock data contract (see tests/unit/test_search_filtering.py): jobs 1001 (5 hours, Hybrid),
1002 (1 day, On-site), 1003 (2 days, Hybrid), 1004 (3 weeks, Remote), 1005 (2 days, Remote).
With the default filters the result is 1001 then 1003 (1002 scores below 60).
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import pytest

from backend.config import settings
from backend.infrastructure.linkedin_mcp.client import McpClientError
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway

SEARCH = "/api/v1/search/"
ALL_IDS = ["1001", "1002", "1003", "1004", "1005"]
UNRESTRICTED: dict[str, Any] = {"max_days_old": None, "min_match_score": None, "work_type": []}


@pytest.fixture
def gateway_calls(monkeypatch):
    calls: list[dict[str, Any]] = []
    original = MockLinkedInGateway.search_jobs

    async def spy(self, filters):
        calls.append(dict(filters))
        return await original(self, filters)

    monkeypatch.setattr(MockLinkedInGateway, "search_jobs", spy)
    return calls


def _search(client, **body):
    return client.post(SEARCH, json={"keywords": "engineer", **body})


def _ids(resp) -> list[str]:
    assert resp.status_code == 200, resp.text
    return [r["job_id"] for r in resp.json()]


def _stored_ids() -> set[str]:
    path = settings.data_dir / "pipeline_jobs.json"
    return set(json.loads(path.read_text())) if path.exists() else set()


def test_example_default_search_is_filtered_and_sorted(client):
    # Given mock mode, When searching with only keywords
    rows = _search(client).json()
    # Then only recent, well-scored, non-remote jobs, newest first
    assert [r["job_id"] for r in rows] == ["1001", "1003"]
    assert all(r["work_type"] in ("Hybrid", "On-site") for r in rows)
    assert all(r["match_score"] >= 60 for r in rows)


def test_example_hybrid_within_three_days(client):
    # When hybrid only, 3 days, no score limit
    resp = _search(client, max_days_old=3, min_match_score=0, work_type=["hybrid"])
    # Then every row is hybrid and recent
    assert _ids(resp) == ["1001", "1003"]


def test_example_max_pages_reaches_gateway(client, gateway_calls):
    # Given max_pages 3, Then the gateway receives 3
    _search(client, max_pages=3)
    assert gateway_calls[-1]["max_pages"] == 3


@pytest.mark.parametrize(
    "days,bucket",
    [
        (1, "past_24_hours"),
        (2, "past_week"),
        (7, "past_week"),
        (8, "past_month"),
        (30, "past_month"),
        (31, None),
        (365, None),
    ],
)
def test_example_date_posted_bucket(client, gateway_calls, days, bucket):
    assert _search(client, max_days_old=days).status_code == 200
    assert gateway_calls[-1].get("date_posted") == bucket


def test_example_gateway_receives_only_allowlisted_keys(client, gateway_calls):
    _search(client, location="Berlin", job_type="F", evil="x", use_llm=False)
    args = gateway_calls[-1]
    assert args["keywords"] == "engineer" and args["location"] == "Berlin"
    assert args["job_type"] == "F"
    for key in ("max_days_old", "min_match_score", "work_type", "evil", "use_llm"):
        assert key not in args


def test_edge_min_score_bounds(client):
    assert _search(client, min_match_score=0).status_code == 200
    assert _ids(_search(client, min_match_score=100)) == []
    assert _search(client, min_match_score=-1).status_code == 422
    assert _search(client, min_match_score=100.1).status_code == 422


def test_edge_page_and_age_bounds(client):
    assert _search(client, max_pages=1).status_code == 200
    assert _search(client, max_pages=5).status_code == 200
    for bad in (0, 6):
        assert _search(client, max_pages=bad).status_code == 422
    assert _search(client, max_days_old=1).status_code == 200
    for bad in (0, -3):
        assert _search(client, max_days_old=bad).status_code == 422


@pytest.mark.parametrize("wt", [[], None])
def test_edge_empty_or_null_work_type_means_no_restriction(client, wt):
    resp = _search(client, work_type=wt, max_days_old=None, min_match_score=0)
    assert set(_ids(resp)) == set(ALL_IDS)


def test_risk_fm1_invalid_values_rejected_nothing_stored(client, gateway_calls):
    """FM-1: invalid values give 422, the gateway is not called, the pipeline is untouched."""
    bad_bodies: list[dict[str, Any]] = [
        {"max_pages": 0},
        {"max_pages": 6},
        {"max_days_old": 0},
        {"min_match_score": 101},
        {"work_type": ["remote"]},
        {"work_type": ["onsite"]},
        {"work_type": "hybrid"},
        {"work_type": [1]},
        {"max_pages": "5; rm"},
        {"max_days_old": 2.5},
        {"min_match_score": "abc"},
        {"keywords": "k" * 201},
    ]
    for extra in bad_bodies:
        resp = client.post(SEARCH, json={"keywords": "engineer", **extra})
        assert resp.status_code == 422, extra
    assert gateway_calls == []
    assert _stored_ids() == set()


def test_edge_unparsable_published_kept_last_via_api(client, monkeypatch):
    """A job with unknown age is kept and listed after known ages."""
    original = MockLinkedInGateway.get_job_details

    async def patched(self, job_id):
        job = await original(self, job_id)
        if job_id == "1002":
            job.published = "Be an early applicant"
        return job

    monkeypatch.setattr(MockLinkedInGateway, "get_job_details", patched)
    ids = _ids(_search(client, min_match_score=0, work_type=[], max_days_old=None))
    assert set(ids) == set(ALL_IDS)
    assert ids[-1] == "1002"


def test_example_saved_search_round_trip(client):
    filters = {
        "keywords": "engineer",
        "max_days_old": 3,
        "min_match_score": 0,
        "work_type": ["hybrid"],
        "max_pages": 2,
    }
    created = client.post("/api/v1/search/saved", json={"name": "s", "filters": filters})
    assert created.status_code == 200
    listed = client.get("/api/v1/search/saved").json()
    stored = next(s for s in listed if s["id"] == created.json()["id"])["filters"]
    for key, value in filters.items():
        assert stored[key] == value
    run = client.post(f"/api/v1/search/saved/{created.json()['id']}/run")
    direct = _search(client, max_days_old=3, min_match_score=0, work_type=["hybrid"], max_pages=2)
    assert _ids(run) == _ids(direct) == ["1001", "1003"]


def test_edge_saved_search_invalid_filters_rejected_and_not_stored(client):
    resp = client.post(
        "/api/v1/search/saved",
        json={"name": "bad", "filters": {"keywords": "x", "max_pages": 9}},
    )
    assert resp.status_code == 422
    assert client.get("/api/v1/search/saved").json() == []


def _write_saved(filters: dict[str, Any]) -> None:
    entry = {
        "id": "old-1",
        "name": "old",
        "filters": filters,
        "profile_snapshot": {
            "headline": "Software Engineer",
            "skills": ["Python"],
            "experience_titles": ["Software Engineer"],
        },
        "created_at": datetime.now(UTC).isoformat(),
    }
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "saved_searches.json").write_text(json.dumps([entry]))


def test_risk_fm3_old_saved_search_runs_with_defaults(client, gateway_calls):
    """FM-3: an entry without the new keys runs with defaults."""
    _write_saved({"keywords": "x", "location": None, "max_pages": 1})
    resp = client.post("/api/v1/search/saved/old-1/run")
    assert resp.status_code == 200, resp.text
    assert gateway_calls[-1]["date_posted"] == "past_week"
    assert gateway_calls[-1]["max_pages"] == 1
    assert all(r["work_type"] != "Remote" for r in resp.json())
    assert all(r["match_score"] >= 60 for r in resp.json())


def test_risk_fm4_corrupt_saved_filters_give_422(client, gateway_calls):
    """FM-4: a hand-edited file with max_pages 99 is 422 invalid_filters, not forwarded."""
    _write_saved({"keywords": "x", "max_pages": 99})
    resp = client.post("/api/v1/search/saved/old-1/run")
    assert resp.status_code == 422
    assert resp.json()["detail"]["error"] == "invalid_filters"
    assert gateway_calls == []


def test_risk_fm5_everything_filtered_out_still_stored(client):
    """FM-5: 200 with [] and all scored jobs remain in the pipeline."""
    assert _ids(_search(client, min_match_score=100)) == []
    assert _stored_ids() == set(ALL_IDS)


def test_edge_hidden_jobs_are_in_pipeline(client):
    assert _ids(_search(client)) == ["1001", "1003"]
    assert _stored_ids() == set(ALL_IDS)
    assert client.get("/api/v1/pipeline/1004").status_code == 200


def test_risk_fm6_omitted_default_vs_null_unrestricted(client):
    """FM-6: omitted fields use defaults, null removes the restriction."""
    assert _ids(_search(client)) == ["1001", "1003"]
    assert set(_ids(_search(client, **UNRESTRICTED))) == set(ALL_IDS)
    age_off = _ids(_search(client, max_days_old=None))
    assert "1004" not in age_off  # remote is still excluded by the work_type default


@pytest.mark.parametrize(
    "code,status",
    [("session_expired", 401), ("linkedin_blocked", 503), ("mcp_unavailable", 503)],
)
def test_risk_fm10_mcp_errors_keep_existing_mapping(client, monkeypatch, code, status):
    """FM-10: MCP failures keep their status; no partial results."""

    async def boom(self, filters):
        raise McpClientError("down", code=code)

    monkeypatch.setattr(MockLinkedInGateway, "search_jobs", boom)
    resp = _search(client, max_pages=5)
    assert resp.status_code == status
    assert resp.json()["detail"]["error"] == code


def test_risk_fm12_duplicate_and_reordered_work_types_equivalent(client):
    """FM-12: duplicates and order do not change the result."""
    base = _ids(_search(client, work_type=["hybrid", "on-site"], min_match_score=0))
    dup = _ids(_search(client, work_type=["on-site", "hybrid", "hybrid"], min_match_score=0))
    assert dup == base


def test_risk_fm13_concurrent_searches_keep_store_consistent(client):
    """FM-13: simultaneous searches all succeed and the JSON store stays valid."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_search, client) for _ in range(4)]
        results = [f.result() for f in futures]
    assert [r.status_code for r in results] == [200] * 4
    assert all([x["job_id"] for x in r.json()] == ["1001", "1003"] for r in results)
    assert _stored_ids() == set(ALL_IDS)


def test_risk_fm14_hidden_job_state_survives_a_filtered_search(client):
    """FM-14: a stored job that a later search hides keeps its lifecycle state."""
    _search(client, **UNRESTRICTED)
    assert client.post("/api/v1/apply", json={"job_ids": ["1002"]}).status_code == 200
    assert "1002" not in _ids(_search(client))  # hidden by the default score filter
    again = _search(client, **UNRESTRICTED).json()
    row = next(r for r in again if r["job_id"] == "1002")
    assert row["lifecycle_status"] == "in_progress"
    assert client.get("/api/v1/pipeline/1002").json()["lifecycle_status"] == "in_progress"


def test_perf_mock_search_under_budget(client):
    client.post(SEARCH, json={"keywords": "engineer"})  # warm up
    start = time.perf_counter()
    resp = client.post(SEARCH, json={"keywords": "engineer", "max_days_old": 30})
    assert resp.status_code == 200
    assert time.perf_counter() - start < 2.0


def test_api_search_response_shape_unchanged(client):
    row = _search(client).json()[0]
    keys = ("job_id", "company", "position", "published", "match_score", "work_type", "url")
    for key in (*keys, "dimmed"):
        assert key in row
