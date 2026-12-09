"""Company-wide 2-year headcount growth, parsed from the LinkedIn Premium insights block.

Design: docs/company-growth/design.md (scenarios 1-3, 9-12, 14, 16-21, 23-24; FM-1, 2, 4, 5, 6, 12;
Performance SLA: parser and entity load).
"""

import time

import pytest

from backend.config import settings
from backend.domain.company_growth import (
    has_premium_insights,
    is_fast_growing,
    parse_company_growth,
)
from backend.domain.entities import Job, PipelineJob
from backend.infrastructure.linkedin_mcp.gateway import MockLinkedInGateway, _job_from_raw

TAIL = "\n\nCompany-wide\n\n2 year growth"

# A live-shaped Premium block (answers-1.md): free-text percent first, then company-wide, then
# a function growth entry.
BLOCK_88 = (
    "Exclusive Job Seeker Insights about Acme Corp\n\n"
    "Hiring & headcount\n"
    "The company grew with 63% employee percentage difference\n"
    "… more\n\n"
    "The latest hiring trend\n\n"
    "489\n\n"
    "Total employees\n\n"
    "88%\n\n"
    "Company-wide\n\n"
    "2 year growth\n\n"
    "69%\n\n"
    "Engineering\n\n"
    "2 year growth\n\n"
    "Median employee tenure: 1.5 years"
)
UPSELL = (
    "Job search faster with Premium\n"
    "Access company insights like strategic priorities, headcount growth and more"
)


def _block(pct: str) -> str:
    return f"Exclusive Job Seeker Insights about X\n\n{pct}{TAIL}"


@pytest.fixture
def threshold_30(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fast_growing_threshold_pct", 30.0)


# ---------- Examples ----------


async def test_example_mock_1001_text_parses_88() -> None:
    # Given the 1001 mock job text
    job = await MockLinkedInGateway().get_job_details("1001")
    # When the parser runs on its description
    pct = parse_company_growth(job.description)
    # Then it returns the company-wide growth, 88.0
    assert pct == 88.0


def test_example_live_shaped_text() -> None:
    # Given a live-shaped insights text
    text = (
        "Total employees\n\n88%\n\nCompany-wide\n\n2 year growth\n\n69%\n\nEngineering\n\n"
        "2 year growth\n\nMedian employee tenure: 1.5 years"
    )
    # When parsed
    # Then the company-wide figure is returned
    assert parse_company_growth(text) == 88.0


def test_example_job_derives_growth_and_flag(threshold_30: None) -> None:
    # Given a Job built with the 1001-like description
    job = Job(job_id="1", description=BLOCK_88)
    # When built
    # Then growth is derived and the job is fast growing
    assert job.headcount_growth_pct == 88.0
    assert job.fast_growing is True


def test_example_has_premium_insights_marker_or_block() -> None:
    # Given texts with the marker, with only the block, and with neither
    # When checked
    # Then the marker alone or the block alone counts as Premium insights
    assert has_premium_insights("Exclusive Job Seeker Insights about X\n\nnothing else")
    assert has_premium_insights("5%" + TAIL)
    assert has_premium_insights(BLOCK_88)
    assert not has_premium_insights("Looking for an engineer.")


# ---------- Boundaries ----------


def test_edge_threshold_boundary(threshold_30: None) -> None:
    assert is_fast_growing(30.0, 30.0) is True
    assert is_fast_growing(29.99, 30.0) is False
    assert is_fast_growing(None, 30.0) is False
    assert Job(job_id="a", description=_block("30%")).fast_growing is True
    assert Job(job_id="b", description=_block("29.99%")).fast_growing is False


def test_edge_zero_is_not_none(threshold_30: None) -> None:
    assert parse_company_growth("0%" + TAIL) == 0.0
    job = Job(job_id="z", description="0%" + TAIL)
    assert job.headcount_growth_pct == 0.0
    assert job.fast_growing is False


@pytest.mark.parametrize(
    "pct,expected",
    [
        ("-100%", -100.0),
        ("10000%", 10000.0),
        ("-101%", None),
        ("10001%", None),
        ("123456%", None),
    ],
)
def test_edge_range_limits(pct: str, expected: float | None) -> None:
    assert parse_company_growth(pct + TAIL) == expected


def test_edge_decimal_growth() -> None:
    assert parse_company_growth("12.5%" + TAIL) == 12.5


def test_edge_empty_text() -> None:
    assert parse_company_growth("") is None
    assert has_premium_insights("") is False
    job = Job(job_id="e")
    assert job.headcount_growth_pct is None
    assert job.fast_growing is False


# ---------- Traps ----------


def test_edge_free_text_percent_before_block() -> None:
    assert parse_company_growth(BLOCK_88) == 88.0


def test_edge_function_growth_only_is_none() -> None:
    assert parse_company_growth("69%\n\nEngineering\n\n2 year growth") is None


def test_edge_unicode_and_ascii_minus(threshold_30: None) -> None:
    for text in ("−12%" + TAIL, "-12%" + TAIL):
        assert parse_company_growth(text) == -12.0
        assert Job(job_id="n", description=text).fast_growing is False


def test_edge_upsell_only(threshold_30: None) -> None:
    assert parse_company_growth(UPSELL) is None
    assert has_premium_insights(UPSELL) is False
    assert Job(job_id="u", description=UPSELL).fast_growing is False


def test_edge_old_stored_record_derives_values(threshold_30: None) -> None:
    # Written before this job: no growth keys at all.
    old = PipelineJob.model_validate({"job_id": "o", "description": BLOCK_88})
    assert old.headcount_growth_pct == 88.0
    assert old.fast_growing is True
    # A stale stored flag is ignored and recomputed.
    stale = PipelineJob.model_validate(
        {"job_id": "s", "description": _block("10%"), "fast_growing": True}
    )
    assert stale.headcount_growth_pct == 10.0
    assert stale.fast_growing is False


def test_edge_fast_growing_in_model_dump(threshold_30: None) -> None:
    dumped = PipelineJob(job_id="d", description=BLOCK_88).model_dump(mode="json")
    assert dumped["headcount_growth_pct"] == 88.0
    assert dumped["fast_growing"] is True


# ---------- Invariants ----------


@pytest.mark.parametrize("threshold", [0.0, 10.0, 30.0, 88.0, 90.0])
def test_edge_invariant_flag_matches_growth_and_threshold(
    monkeypatch: pytest.MonkeyPatch, threshold: float
) -> None:
    monkeypatch.setattr(settings, "fast_growing_threshold_pct", threshold)
    texts = ["", UPSELL, BLOCK_88, _block("10%"), _block("−12%"), _block("30%"), _block("0%")]
    for i, text in enumerate(texts):
        built = (Job(job_id=str(i), description=text), PipelineJob(job_id=str(i), description=text))
        for job in built:
            pct = job.headcount_growth_pct
            assert job.fast_growing == (pct is not None and pct >= threshold)


def test_edge_invariant_values_within_range() -> None:
    candidates = [
        "-100%", "-99.99%", "+5%", "0.5%", "9999.99%", "10000%", "10000.01%", "99999%",
        "-100.5%", "1e9%", "-0%", "+0%", "00001%",
    ]
    for c in candidates:
        pct = parse_company_growth(c + TAIL)
        assert pct is None or -100.0 <= pct <= 10000.0, (c, pct)


# ---------- Risk ----------


def test_risk_fm1_free_text_percent_ignored() -> None:
    """FM-1: a free-text percent in the hiring paragraph is never read as growth."""
    text = (
        "Hiring & headcount\nThe company grew with 63% employee percentage difference\n… more\n\n"
        "The latest hiring trend\n\n489\n\nTotal employees\n\n88%\n\nCompany-wide\n\n2 year growth"
    )
    assert parse_company_growth(text) == 88.0


def test_risk_fm2_function_growth_ignored(threshold_30: None) -> None:
    """FM-2: function growth (Information Technology, Engineering) is never company growth."""
    for function in ("Information Technology", "Engineering"):
        text = (
            f"341\n\nTotal employees\n\n23%\n\n{function}\n\n2 year growth\n\n"
            "Median employee tenure: 3.9 years"
        )
        assert parse_company_growth(text) is None
        job = Job(job_id="f", description=text)
        assert job.headcount_growth_pct is None
        assert job.fast_growing is False


@pytest.mark.parametrize(
    "pct",
    ["10001%", "-101%", "123456%", "%", "1.2.3%", "abc%"],
)
def test_risk_fm4_out_of_range_or_malformed_is_none(pct: str) -> None:
    """FM-4: out-of-range or malformed numbers give None, never an exception."""
    assert parse_company_growth(pct + TAIL) is None


HOSTILE = [
    "9" * 200_000,
    " " * 100_000 + "%" + "\n" * 99_999,
    "1%\n" * 66_666,
]


@pytest.mark.parametrize("index", range(len(HOSTILE)))
def test_risk_fm5_hostile_input_is_fast(index: int) -> None:
    """FM-5: hostile 200k-char inputs return (None, False) within 0.1 s each."""
    text = HOSTILE[index]
    parse_company_growth("warm-up" + TAIL)
    has_premium_insights("warm-up")

    start = time.perf_counter()
    pct = parse_company_growth(text)
    parse_elapsed = time.perf_counter() - start

    start = time.perf_counter()
    premium = has_premium_insights(text)
    premium_elapsed = time.perf_counter() - start

    assert pct is None
    assert premium is False
    assert parse_elapsed < 0.1, parse_elapsed
    assert premium_elapsed < 0.1, premium_elapsed


async def test_risk_fm6_negative_and_unicode_minus(threshold_30: None) -> None:
    """FM-6: negative growth keeps its sign (ASCII hyphen and U+2212), never fast growing."""
    assert parse_company_growth("−12%" + TAIL) == -12.0
    assert parse_company_growth("-12%" + TAIL) == -12.0
    job = await MockLinkedInGateway().get_job_details("1004")
    assert job.headcount_growth_pct == -12.0
    assert job.fast_growing is False


def test_risk_fm12_block_reaches_description_via_gateway_parser(threshold_30: None) -> None:
    """FM-12: the insights block lands in description through the real gateway parser."""
    posting = (
        "Buildots\n"
        "Senior Backend Engineer\n"
        "Tel Aviv, Israel · 2 days ago · 30 applicants\n"
        "Hybrid\n"
        "Full-time\n"
        "About the job\n"
        "We build construction analytics. You will own backend services.\n\n"
        "Exclusive Job Seeker Insights about Buildots\n\n"
        "Hiring & headcount\n"
        "The company grew with 63% employee percentage difference\n"
        "… more\n\n"
        "The latest hiring trend\n\n"
        "489\n\n"
        "Total employees\n\n"
        "88%\n\n"
        "Company-wide\n\n"
        "2 year growth\n\n"
        "69%\n\n"
        "Engineering\n\n"
        "2 year growth\n\n"
        "Median employee tenure: 1.5 years\n\n"
        "About the company\n\n"
        "Buildots\n\n"
        "12,000 followers\n\n"
        "Software Development\n\n · \n\n201-500 employees\n\n · \n\n208 on LinkedIn\n\n"
        "Buildots makes construction measurable."
    )
    job = _job_from_raw("4242", {"sections": {"job_posting": posting}})
    assert job.headcount_growth_pct == 88.0
    assert job.fast_growing is True
    assert job.company_size == "201-500"


# ---------- Performance ----------

_FILLER = (
    "We are looking for a backend engineer to join our platform team. "
    "You will design services, review code and mentor others.\n"
)


def _six_kb_text(i: int) -> str:
    body = f"Posting {i}\n" + _FILLER * 45  # ~5.6 KB
    return body + "\n" + BLOCK_88


def test_perf_parse_1000_descriptions() -> None:
    texts = [_six_kb_text(i) for i in range(1000)]
    assert 5_000 <= len(texts[0]) <= 8_000
    parse_company_growth(texts[0])  # warm-up (regex compile)

    start = time.perf_counter()
    results = [parse_company_growth(t) for t in texts]
    elapsed = time.perf_counter() - start

    assert all(r == 88.0 for r in results)
    assert elapsed < 1.0, elapsed


def test_perf_validate_1000_pipeline_jobs() -> None:
    about = "\n\nAbout the company\n\nAcme\n\n51-200 employees\n\n · \n\n73 on LinkedIn"
    rows = [
        {"job_id": str(i), "position": "P", "description": _six_kb_text(i) + about}
        for i in range(1000)
    ]
    PipelineJob.model_validate(rows[0])  # warm-up

    start = time.perf_counter()
    jobs = [PipelineJob.model_validate(r) for r in rows]
    elapsed = time.perf_counter() - start

    assert all(j.headcount_growth_pct == 88.0 for j in jobs)
    assert elapsed < 1.0, elapsed
