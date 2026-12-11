"""Exclusion endpoints (the two X buttons) and their effect on later searches, in mock mode.

Design: docs/jobs-table-sqlite/design.md (API Contract; scenarios 1-4, 20, 21, 24-26;
FM-1, FM-2, FM-8, FM-9, FM-10, FM-11, FM-14; Performance SLA: X endpoints p95).
Mock data: 1001 Acme Corp, 1002 TechStart, 1003 BigCo, 1004 StartupXYZ, 1005 CloudNine.
"""

import json
import math
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

import backend.infrastructure.sqlite.store as store_module
from backend.config import settings
from backend.domain.entities import Job
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway
from backend.main import app

SEARCH = "/api/v1/search/"
COMPANIES = "/api/v1/exclusions/companies"
POSITIONS = "/api/v1/exclusions/positions"
STREAM = {"Accept": "application/x-ndjson"}
ALL_FIVE: dict[str, Any] = {
    "keywords": "engineer",
    "max_days_old": None,
    "min_match_score": None,
    "work_type": [],
}
STORAGE_BUSY = {"detail": {"error": "storage_unavailable", "message": "Storage is busy, try again"}}


def _db() -> Path:
    return settings.data_dir / "reverse_recruiter.db"


def _rows(sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(_db())) as conn:
        return list(conn.execute(sql, params).fetchall())


def _count(table: str) -> int:
    return int(_rows(f"SELECT COUNT(*) FROM {table}")[0][0])


def _json_rows(client: TestClient, body: dict[str, Any]) -> list[dict[str, Any]]:
    resp = client.post(SEARCH, json=body)
    assert resp.status_code == 200, resp.text
    rows: list[dict[str, Any]] = resp.json()
    return rows


def _events(client: TestClient, body: dict[str, Any]) -> list[dict[str, Any]]:
    resp = client.post(SEARCH, json=body, headers=STREAM)
    assert resp.status_code == 200, resp.text
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


def _streamed_rows(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [j for e in events if e["type"] == "chunk" for j in e["jobs"]]


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every job id passed to MockLinkedInGateway.get_job_details."""
    calls: list[str] = []
    original = MockLinkedInGateway.get_job_details

    async def counting(self: MockLinkedInGateway, job_id: str) -> Job:
        calls.append(job_id)
        return await original(self, job_id)

    monkeypatch.setattr(MockLinkedInGateway, "get_job_details", counting)
    return calls


# ---------- Examples ----------


def test_example_search_fills_positions(client: TestClient) -> None:
    # Given an empty data dir, When an all-five search runs
    _json_rows(client, ALL_FIVE)
    # Then positions holds 5 rows, description = the position name (FR-7)
    rows = _rows("SELECT position_id, company, position, description FROM positions")
    assert len(rows) == 5
    assert ("1001", "Acme Corp", "Engineer — Role 1001", "Engineer — Role 1001") in rows


def test_example_exclude_company(client: TestClient) -> None:
    # Given a search
    _json_rows(client, ALL_FIVE)
    # When BigCo is excluded
    resp = client.post(COMPANIES, json={"company": "BigCo"})
    # Then 200 created and one row keyed "bigco" (FR-5)
    assert resp.status_code == 200
    assert resp.json() == {"company": "BigCo", "created": True}
    assert _rows("SELECT company_key FROM excluded_companies") == [("bigco",)]


def test_example_excluded_company_hidden_in_json_and_ndjson(client: TestClient) -> None:
    # Given BigCo excluded
    _json_rows(client, ALL_FIVE)
    assert client.post(COMPANIES, json={"company": "BigCo"}).status_code == 200
    # When the same search runs again (JSON and NDJSON)
    plain = _json_rows(client, ALL_FIVE)
    streamed = _streamed_rows(_events(client, ALL_FIVE))
    # Then no BigCo row, and positions still has 1003 (Assumption 5)
    for rows in (plain, streamed):
        assert len(rows) == 4
        assert all(r["company"] != "BigCo" for r in rows)
    assert _rows("SELECT company FROM positions WHERE position_id = '1003'") == [("BigCo",)]


def test_example_exclude_position(client: TestClient, fetched: list[str]) -> None:
    # Given a search
    _json_rows(client, ALL_FIVE)
    # When position 1001 is excluded
    body = {"position_id": "1001", "company": "Acme Corp", "position": "Engineer — Role 1001"}
    resp = client.post(POSITIONS, json=body)
    # Then 200 created, one row with company and position, and the next search has no 1001
    assert resp.status_code == 200
    assert resp.json() == {"position_id": "1001", "created": True}
    assert _rows("SELECT position_id, company, position FROM excluded_positions") == [
        ("1001", "Acme Corp", "Engineer — Role 1001")
    ]
    fetched.clear()
    rows = _json_rows(client, ALL_FIVE)
    assert "1001" not in {r["job_id"] for r in rows}
    assert "1001" not in fetched


# ---------- Boundaries and traps ----------


def test_edge_company_length_bounds(client: TestClient) -> None:
    ok = client.post(COMPANIES, json={"company": "a" * 200})
    assert ok.status_code == 200
    assert ok.json()["company"] == "a" * 200
    for bad in ("a" * 201, "   ", ""):
        assert client.post(COMPANIES, json={"company": bad}).status_code == 422, repr(bad)
    assert _count("excluded_companies") == 1


def test_edge_position_id_bounds(client: TestClient) -> None:
    longest = ("Ab9_-" * 13)[:64]
    assert client.post(POSITIONS, json={"position_id": longest}).status_code == 200
    for bad in ("1" * 65, "10 01", "../1", ""):
        assert client.post(POSITIONS, json={"position_id": bad}).status_code == 422, repr(bad)
    assert _rows("SELECT position_id FROM excluded_positions") == [(longest,)]


def test_edge_repeat_position_x_is_not_an_error(client: TestClient) -> None:
    body = {"position_id": "1001", "company": "Acme Corp", "position": "Engineer"}
    assert client.post(POSITIONS, json=body).json() == {"position_id": "1001", "created": True}
    second = client.post(POSITIONS, json=body)
    assert second.status_code == 200
    assert second.json() == {"position_id": "1001", "created": False}
    assert _count("excluded_positions") == 1


def test_edge_two_searches_keep_one_positions_row_per_id(client: TestClient) -> None:
    _json_rows(client, ALL_FIVE)
    _json_rows(client, ALL_FIVE)
    ids = [r[0] for r in _rows("SELECT position_id FROM positions")]
    assert sorted(ids) == ["1001", "1002", "1003", "1004", "1005"]


def _post_company(raw: TestClient, name: str, barrier: threading.Barrier) -> httpx.Response:
    barrier.wait()
    return raw.post(COMPANIES, json={"company": name})


def test_risk_fm1_double_click_company_x(client: TestClient) -> None:
    """FM-1: two simultaneous POSTs of the same company, 10 rounds on a fresh name each."""
    assert client.post(COMPANIES, json={"company": "Warm Up Co"}).status_code == 200
    # Without a `with` block every request runs on its own event loop thread: real parallelism.
    raw = TestClient(app)
    names = ["Acme Corp"] + [f"Double Click Co {i}" for i in range(1, 10)]
    try:
        for name in names:
            barrier = threading.Barrier(2)
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(_post_company, raw, name, barrier) for _ in range(2)]
                responses = [f.result() for f in futures]
            assert [r.status_code for r in responses] == [200, 200], name
            assert sorted(r.json()["created"] for r in responses) == [False, True], name
            key = name.lower()
            count = _rows("SELECT COUNT(*) FROM excluded_companies WHERE company_key = ?", (key,))
            assert count == [(1,)], name
    finally:
        raw.close()
    assert _count("excluded_companies") == 1 + len(names)


def test_risk_fm2_case_and_spaces(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """FM-2: "Acme Corp" then "  ACME corp "; a later job with company "acme corp" is hidden."""
    first = client.post(COMPANIES, json={"company": "Acme Corp"})
    assert first.json() == {"company": "Acme Corp", "created": True}
    second = client.post(COMPANIES, json={"company": "  ACME corp "})
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert _rows("SELECT company_key FROM excluded_companies") == [("acme corp",)]

    original = MockLinkedInGateway.get_job_details

    async def lower_case(self: MockLinkedInGateway, job_id: str) -> Job:
        job = await original(self, job_id)
        if job_id == "1001":
            job.company = "acme corp"
        return job

    monkeypatch.setattr(MockLinkedInGateway, "get_job_details", lower_case)
    rows = _json_rows(client, ALL_FIVE)
    assert rows, "the other companies are still shown"
    assert all(r["company"].strip().lower() != "acme corp" for r in rows)
    assert "1001" not in {r["job_id"] for r in rows}


def test_risk_fm8_hostile_text_via_api(client: TestClient) -> None:
    """FM-8: SQL-like and HTML text is stored byte-for-byte; positions still works."""
    sql_like = "Robert'); DROP TABLE positions;--"
    html = "<img src=x onerror=alert(1)>"
    quoted = 'O\'Brien "Lead"'
    resp = client.post(COMPANIES, json={"company": sql_like})
    assert resp.status_code == 200
    assert resp.json() == {"company": sql_like, "created": True}
    resp = client.post(POSITIONS, json={"position_id": "2001", "company": html, "position": quoted})
    assert resp.status_code == 200
    assert resp.json() == {"position_id": "2001", "created": True}

    assert _rows("SELECT company_key, company FROM excluded_companies") == [
        (sql_like.lower(), sql_like)
    ]
    assert _rows("SELECT position_id, company, position FROM excluded_positions") == [
        ("2001", html, quoted)
    ]
    _json_rows(client, ALL_FIVE)
    assert _count("positions") == 5


def test_risk_fm9_invalid_input_422(client: TestClient) -> None:
    """FM-9: empty, blank, oversized, missing and non-JSON bodies are 422; nothing stored."""
    assert client.post(COMPANIES, json={"company": "Seed Co"}).status_code == 200
    assert client.post(POSITIONS, json={"position_id": "seed"}).status_code == 200

    bad_companies: list[dict[str, Any]] = [
        {"company": ""},
        {"company": "   "},
        {"company": "a" * 201},
        {},
    ]
    for body in bad_companies:
        assert client.post(COMPANIES, json=body).status_code == 422, body
    bad_positions: list[dict[str, Any]] = [
        {"position_id": "../1"},
        {"position_id": "1" * 65},
        {"position_id": "1", "position": "p" * 301},
        {"position_id": "1", "company": "c" * 201},
        {},
    ]
    for body in bad_positions:
        assert client.post(POSITIONS, json=body).status_code == 422, body
    for url in (COMPANIES, POSITIONS):
        resp = client.post(url, content=b"not json", headers={"Content-Type": "application/json"})
        assert resp.status_code == 422, url

    assert _rows("SELECT company FROM excluded_companies") == [("Seed Co",)]
    assert _rows("SELECT position_id FROM excluded_positions") == [("seed",)]


def test_risk_fm10_excluded_id_never_fetched(client: TestClient, fetched: list[str]) -> None:
    """FM-10: excluded 1001 is not fetched, not returned, and start.total is 4."""
    body = {"position_id": "1001", "company": "Acme Corp", "position": "Engineer — Role 1001"}
    assert client.post(POSITIONS, json=body).status_code == 200

    events = _events(client, ALL_FIVE)
    assert events[0]["type"] == "start"
    assert events[0]["total"] == 4
    assert events[-1]["type"] == "done"
    streamed = {r["job_id"] for r in _streamed_rows(events)}
    plain = {r["job_id"] for r in _json_rows(client, ALL_FIVE)}
    assert streamed == plain == {"1002", "1003", "1004", "1005"}
    assert "1001" not in fetched
    assert fetched, "the other jobs were fetched"


def test_risk_fm11_excluded_company_hidden_but_stored(client: TestClient) -> None:
    """FM-11: StartupXYZ excluded; 1004 never shown, still in positions and the pipeline."""
    assert client.post(COMPANIES, json={"company": "StartupXYZ"}).status_code == 200

    events = _events(client, ALL_FIVE)
    for event in events:
        if event["type"] == "chunk":
            assert all(j["company"] != "StartupXYZ" for j in event["jobs"])
    streamed = {r["job_id"] for r in _streamed_rows(events)}
    plain = {r["job_id"] for r in _json_rows(client, ALL_FIVE)}
    assert streamed == plain == {"1001", "1002", "1003", "1005"}
    assert _rows("SELECT company FROM positions WHERE position_id = '1004'") == [("StartupXYZ",)]
    assert client.get("/api/v1/pipeline/1004").status_code == 200


def _acme_rows() -> int:
    sql = "SELECT COUNT(*) FROM excluded_companies WHERE company_key = 'acme corp'"
    return int(_rows(sql)[0][0])


def test_risk_fm14_locked_db_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """FM-14: the file is locked past the busy timeout: 503 storage_unavailable, no row."""
    monkeypatch.setattr(store_module, "BUSY_TIMEOUT_S", 0.2)
    assert client.post(COMPANIES, json={"company": "Seed Co"}).status_code == 200

    locker = sqlite3.connect(_db(), isolation_level=None)
    try:
        locker.execute("BEGIN EXCLUSIVE")
        start = time.perf_counter()
        locked = client.post(COMPANIES, json={"company": "Acme Corp"})
        elapsed = time.perf_counter() - start
        locker.execute("ROLLBACK")
    finally:
        locker.close()

    assert locked.status_code == 503
    assert locked.json() == STORAGE_BUSY
    assert elapsed < 2.0
    assert _acme_rows() == 0

    after = client.post(COMPANIES, json={"company": "Acme Corp"})
    assert after.status_code == 200
    assert after.json() == {"company": "Acme Corp", "created": True}
    assert _acme_rows() == 1


def test_perf_exclusion_endpoints_p95(client: TestClient) -> None:
    # Given 1,000 rows pre-loaded into each exclusion table (outside the timed region)
    assert client.post(COMPANIES, json={"company": "Warm Up Co"}).status_code == 200
    assert client.post(POSITIONS, json={"position_id": "warm-up"}).status_code == 200
    with closing(sqlite3.connect(_db())) as conn, conn:
        conn.executemany(
            "INSERT INTO excluded_companies VALUES (?, ?, ?)",
            ((f"pre co {i}", f"Pre Co {i}", "2026-01-01T00:00:00+00:00") for i in range(1000)),
        )
        conn.executemany(
            "INSERT INTO excluded_positions VALUES (?, ?, ?, ?)",
            ((f"pre-{i}", "Co", "Pos", "2026-01-01T00:00:00+00:00") for i in range(1000)),
        )
    company_bodies = [{"company": f"Perf Co {i}"} for i in range(50)]
    position_bodies = [
        {"position_id": f"perf-{i}", "company": "Co", "position": "P"} for i in range(50)
    ]

    def p95(url: str, bodies: list[dict[str, str]]) -> float:
        latencies: list[float] = []
        for body in bodies:
            start = time.perf_counter()
            resp = client.post(url, json=body)
            latencies.append(time.perf_counter() - start)
            assert resp.status_code == 200
        return sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1]

    # When 50 sequential calls per endpoint, Then p95 < 200 ms each (NFR-3)
    companies_p95 = p95(COMPANIES, company_bodies)
    positions_p95 = p95(POSITIONS, position_bodies)
    assert companies_p95 < 0.2, f"companies p95 {companies_p95 * 1000:.1f} ms"
    assert positions_p95 < 0.2, f"positions p95 {positions_p95 * 1000:.1f} ms"


# ---------- API shape ----------


def test_api_exclusion_responses_are_json_and_trimmed(client: TestClient) -> None:
    resp = client.post(COMPANIES, json={"company": "  Trim Co  ", "extra": "ignored"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json() == {"company": "Trim Co", "created": True}
    assert _rows("SELECT company_key, company FROM excluded_companies") == [("trim co", "Trim Co")]

    resp = client.post(
        POSITIONS,
        json={"position_id": "a-1_B", "company": "  Co  ", "position": "  Pos  ", "x": 1},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json() == {"position_id": "a-1_B", "created": True}
    assert _rows("SELECT company, position FROM excluded_positions") == [("Co", "Pos")]

    bad = client.post(COMPANIES, json={"company": ""})
    assert bad.status_code == 422
    assert isinstance(bad.json()["detail"], list)

