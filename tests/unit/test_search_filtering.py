"""Age parsing, filtering and sorting through SearchService, plus the mock-data contract."""

import time

import pytest

from backend.config import settings
from backend.domain.entities import Job, ProfileSnapshot
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore
from backend.services.pipeline_service import PipelineService
from backend.services.search_service import SearchService, date_bucket, parse_age_days
from tests.unit.test_pipeline_service import InMemoryJobStore


class _Store(InMemoryJobStore):
    async def merge_search_snapshot(self, jobs, search_run_id: str):
        return jobs


class _Gateway:
    def __init__(self, specs: dict[str, tuple[str, str, float | None]]) -> None:
        # job_id -> (published, work_type, score)
        self.specs = specs
        self.search_args: list[dict] = []

    async def ensure_session(self) -> None:
        return

    async def get_my_profile(self) -> ProfileSnapshot:
        return ProfileSnapshot()

    async def search_jobs(self, filters: dict) -> list[str]:
        self.search_args.append(dict(filters))
        return list(self.specs)

    async def get_job_details(self, job_id: str) -> Job:
        published, work_type, _ = self.specs[job_id]
        return Job(
            job_id=job_id,
            position=f"P{job_id}",
            published=published,
            work_type=work_type,
            description="d",
        )


class _Scorer:
    def __init__(self, specs: dict[str, tuple[str, str, float | None]]) -> None:
        self.specs = specs

    async def score(self, profile: ProfileSnapshot, job: Job) -> float | None:
        return self.specs[job.job_id][2]


def _make(specs: dict[str, tuple[str, str, float | None]]):
    store = _Store()
    gw = _Gateway(specs)
    sqlite = SqliteStore(settings.data_dir / DB_FILE)
    svc = SearchService(store, sqlite, gw, _Scorer(specs), PipelineService(store, sqlite))
    return svc, gw, store


async def _ids(specs, filters) -> list[str]:
    svc, _, _ = _make(specs)
    return [j.job_id for j in await svc.run_search(filters)]


@pytest.mark.parametrize(
    "text,days",
    [
        ("7 days ago", 7),
        ("1 week ago", 7),
        ("8 days ago", 8),
        ("2 weeks ago", 14),
        ("just now", 0),
        ("5 minutes ago", 0),
        ("3 hours ago", 0),
        ("1 hour ago", 0),
        ("1 day ago", 1),
        ("1 month ago", 30),
        ("3 months ago", 90),
        ("1 year ago", 365),
        ("Reposted 2 days ago", 2),
    ],
)
def test_edge_parse_age_days(text, days):
    assert parse_age_days(text) == days


@pytest.mark.parametrize("text", ["", "Be an early applicant", "Hace 2 días"])
def test_risk_fm9_unparsable_age_is_none(text):
    """FM-9: non-English or unknown text is unparsable, never raises."""
    assert parse_age_days(text) is None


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
def test_example_date_bucket(days, bucket):
    assert date_bucket(days) == bucket


async def test_example_order_newest_then_score():
    # Given A (3 days, 70), B (1 day, 65), C (3 days, 90)
    specs = {
        "A": ("3 days ago", "Hybrid", 70.0),
        "B": ("1 day ago", "Hybrid", 65.0),
        "C": ("3 days ago", "Hybrid", 90.0),
    }
    # When searching with defaults, Then order is B, C, A
    assert await _ids(specs, {"keywords": "x"}) == ["B", "C", "A"]


async def test_edge_age_and_score_boundaries():
    specs = {
        "d7": ("7 days ago", "Hybrid", 60.0),
        "w1": ("1 week ago", "Hybrid", 60.0),
        "d8": ("8 days ago", "Hybrid", 90.0),
        "w2": ("2 weeks ago", "Hybrid", 90.0),
        "low": ("1 day ago", "Hybrid", 59.9),
        "now": ("just now", "Hybrid", 60.0),
        "min": ("5 minutes ago", "Hybrid", 60.0),
        "hrs": ("3 hours ago", "Hybrid", 60.0),
    }
    got = await _ids(specs, {"keywords": "x", "max_days_old": 7, "min_match_score": 60})
    assert sorted(got) == sorted(["d7", "w1", "now", "min", "hrs"])
    got1 = await _ids(specs, {"keywords": "x", "max_days_old": 1, "min_match_score": 0})
    assert sorted(got1) == sorted(["low", "now", "min", "hrs"])


async def test_risk_fm2_unparsable_published_kept_and_last():
    """FM-2: unknown age is kept and sorted after every known age."""
    specs = {
        "blank": ("", "Hybrid", 99.0),
        "early": ("Be an early applicant", "Hybrid", 98.0),
        "old": ("20 days ago", "Hybrid", 10.0),
        "new": ("1 day ago", "Hybrid", 10.0),
    }
    got = await _ids(specs, {"keywords": "x", "max_days_old": 30, "min_match_score": 0})
    assert got == ["new", "old", "blank", "early"]


async def test_risk_fm7_missing_score_treated_as_zero():
    """FM-7: None score never raises; counts as 0."""
    specs = {"n": ("1 day ago", "Hybrid", None), "s": ("1 day ago", "Hybrid", 5.0)}
    assert await _ids(specs, {"keywords": "x", "min_match_score": 1}) == ["s"]
    assert await _ids(specs, {"keywords": "x", "min_match_score": 0}) == ["s", "n"]


@pytest.mark.parametrize(
    "work_type,allowed,kept",
    [
        ("On-site", ["on-site"], True),
        ("Onsite", ["on-site"], True),
        ("On site", ["on-site"], True),
        ("ON-SITE", ["on-site"], True),
        ("Hybrid", ["hybrid"], True),
        ("hybrid", ["hybrid"], True),
        ("Hybrid, Remote", ["hybrid"], True),
        ("Hybrid", ["on-site"], False),
        ("On-site", ["hybrid"], False),
        ("Remote", ["on-site", "hybrid"], False),
        ("", ["hybrid"], True),
        ("Remote", [], True),
        ("Remote", None, True),
    ],
)
async def test_risk_fm8_work_type_variants(work_type, allowed, kept):
    """FM-8: normalized substring matching; empty is kept; remote dropped when restricted."""
    specs = {"j": ("1 day ago", work_type, 80.0)}
    filters: dict = {"keywords": "x"}
    if allowed is not None:
        filters["work_type"] = allowed
    assert (await _ids(specs, filters) == ["j"]) is kept


async def test_example_gateway_receives_only_allowlisted_args():
    specs = {"j": ("1 day ago", "Hybrid", 80.0)}
    svc, gw, _ = _make(specs)
    await svc.run_search(
        {
            "keywords": "x",
            "location": "Berlin",
            "max_pages": 3,
            "max_days_old": 7,
            "min_match_score": 60,
            "work_type": ["hybrid"],
            "job_type": "F",
        }
    )
    args = gw.search_args[0]
    assert args["keywords"] == "x"
    assert args["location"] == "Berlin"
    assert args["max_pages"] == 3
    assert args["date_posted"] == "past_week"
    assert args["job_type"] == "F"
    for key in ("max_days_old", "min_match_score", "work_type"):
        assert key not in args


async def test_edge_no_restrictions_when_keys_absent():
    specs = {"a": ("2 years ago", "Remote", 1.0), "b": ("", "", None)}
    svc, gw, _ = _make(specs)
    got = await svc.run_search({"keywords": "x"})
    assert {j.job_id for j in got} == {"a", "b"}
    assert gw.search_args[0].get("date_posted") is None


async def test_edge_every_scored_job_is_stored_even_when_hidden():
    """Invariant 22: filtering never prevents upserting scored jobs."""
    specs = {"a": ("1 day ago", "Hybrid", 90.0), "b": ("30 days ago", "Remote", 1.0)}
    svc, _, store = _make(specs)
    got = await svc.run_search({"keywords": "x", "max_days_old": 7, "min_match_score": 60})
    assert [j.job_id for j in got] == ["a"]
    assert set(store._jobs) == {"a", "b"}


async def test_edge_invariant_order_and_filters_hold_for_mixed_input():
    specs = {
        f"j{i}": (
            f"{(i * 7) % 10 + 1} days ago",
            ["Hybrid", "On-site", "Remote"][i % 3],
            float((i * 37) % 101),
        )
        for i in range(25)
    }
    got = await _ids(
        specs,
        {
            "keywords": "x",
            "max_days_old": 7,
            "min_match_score": 40,
            "work_type": ["hybrid", "on-site"],
        },
    )
    assert got
    keys = []
    for jid in got:
        published, work_type, score = specs[jid]
        age = parse_age_days(published)
        assert age is not None and age <= 7
        assert score is not None and score >= 40
        assert work_type != "Remote"
        keys.append((age, -score))
    assert keys == sorted(keys)


async def test_edge_every_returned_job_is_fetched_past_25():
    """Every id LinkedIn returns is fetched; there is no 25-job cap (3 pages ~ 75 jobs)."""
    specs = {f"j{i}": ("1 day ago", "Hybrid", 80.0) for i in range(75)}
    svc, _, store = _make(specs)
    got = await svc.run_search({"keywords": "x"})
    assert len(got) == 75
    assert len(store._jobs) == 75


async def test_edge_duplicate_ids_across_pages_fetched_once():
    svc, gw, _ = _make({"a": ("1 day ago", "Hybrid", 80.0)})
    gw.search_jobs = lambda filters: _async(["a", "a"])
    assert [j.job_id for j in await svc.run_search({"keywords": "x"})] == ["a"]


async def _async(value):
    return value


async def test_example_chunks_report_progress_and_only_shown_jobs():
    # 12 jobs, every third one below the score limit, chunks of 5
    specs = {f"j{i:02}": ("1 day ago", "Hybrid", 10.0 if i % 3 == 0 else 80.0) for i in range(12)}
    svc, _, store = _make(specs)
    run = await svc.start({"keywords": "x", "min_match_score": 60})
    chunks = [c async for c in svc.iter_chunks(run, chunk_size=5)]
    assert [(c.processed, c.total) for c in chunks] == [(5, 12), (10, 12), (12, 12)]
    shown = [j.job_id for c in chunks for j in c.jobs]
    assert shown == [jid for jid, (_, _, s) in specs.items() if s >= 60]
    assert len(store._jobs) == 12  # hidden jobs are still stored


async def test_risk_failure_mid_stream_keeps_earlier_chunks():
    """A LinkedIn failure after the first chunk raises, but the first chunk was already yielded."""
    from backend.infrastructure.linkedin_mcp.client import McpClientError
    from backend.services.search_service import SearchServiceError

    specs = {f"j{i}": ("1 day ago", "Hybrid", 80.0) for i in range(8)}
    svc, gw, _ = _make(specs)
    original = gw.get_job_details

    async def flaky(job_id):
        if job_id == "j6":
            raise McpClientError("boom", code="session_expired")
        return await original(job_id)

    gw.get_job_details = flaky
    run = await svc.start({"keywords": "x"})
    received = []
    with pytest.raises(SearchServiceError) as exc:
        async for c in svc.iter_chunks(run, chunk_size=5):
            received.extend(j.job_id for j in c.jobs)
    assert exc.value.code == "session_expired"
    assert received == [f"j{i}" for i in range(5)]


# --- mock data contract (the api task must meet this) ---------------------------------------

_MOCK = {
    "1001": ("5 hours ago", "Hybrid"),
    "1002": ("1 day ago", "On-site"),
    "1003": ("2 days ago", "Hybrid"),
    "1004": ("3 weeks ago", "Remote"),
    "1005": ("2 days ago", "Remote"),
}


async def test_example_mock_gateway_data_contract():
    gw = MockLinkedInGateway()
    ids = await gw.search_jobs({"keywords": "engineer"})
    assert ids == list(_MOCK)
    for jid, (published, work_type) in _MOCK.items():
        job = await gw.get_job_details(jid)
        assert (job.published, job.work_type) == (published, work_type)
        assert job.description


def test_perf_parse_age_days_1000_jobs():
    units = ["days", "weeks", "months", "hours"]
    texts = [f"{i % 40 + 1} {units[i % 4]} ago" for i in range(1000)]
    texts += ["", "Be an early applicant"] * 10
    start = time.perf_counter()
    results = [parse_age_days(t) for t in texts]
    results.sort(key=lambda a: (a is None, a or 0))
    assert time.perf_counter() - start < 1.0
    assert len(results) == 1020
