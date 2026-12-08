"""SearchFilters / SearchRequest validation (design: Constraints, scenarios 9, 10, 13, 14)."""

import pytest
from pydantic import ValidationError

from backend.api.models import SearchRequest
from backend.domain.search_filters import SearchFilters


def test_example_defaults():
    # Given no optional fields
    f = SearchFilters(keywords="engineer")
    # Then the documented defaults apply
    assert f.max_days_old == 7
    assert f.min_match_score == 60
    assert set(f.work_type) == {"on-site", "hybrid"}
    assert f.max_pages == 3
    assert f.location is None


def test_edge_null_means_no_restriction_omitted_means_default():
    """Explicit null removes the restriction, omission gets the default."""
    f = SearchFilters(keywords="x", max_days_old=None, min_match_score=None, work_type=[])
    assert f.max_days_old is None
    assert f.min_match_score is None
    assert f.work_type == []
    assert not SearchFilters(keywords="x", work_type=None).work_type
    d = SearchFilters(keywords="x")
    assert d.max_days_old == 7 and d.min_match_score == 60


@pytest.mark.parametrize("score", [0, 100, 60, 59.9, 100.0])
def test_edge_min_score_accepted(score):
    assert SearchFilters(keywords="x", min_match_score=score).min_match_score == score


@pytest.mark.parametrize("score", [-1, 100.1, "abc"])
def test_edge_min_score_rejected(score):
    with pytest.raises(ValidationError):
        SearchFilters(keywords="x", min_match_score=score)


@pytest.mark.parametrize("pages", [1, 5])
def test_edge_max_pages_accepted(pages):
    assert SearchFilters(keywords="x", max_pages=pages).max_pages == pages


@pytest.mark.parametrize("pages", [0, 6, -1, "5; rm", None])
def test_edge_max_pages_rejected(pages):
    with pytest.raises(ValidationError):
        SearchFilters(keywords="x", max_pages=pages)


@pytest.mark.parametrize("days", [1, 7, 365])
def test_edge_max_days_accepted(days):
    assert SearchFilters(keywords="x", max_days_old=days).max_days_old == days


@pytest.mark.parametrize("days", [0, -3, 366, 2.5, "soon"])
def test_edge_max_days_rejected(days):
    with pytest.raises(ValidationError):
        SearchFilters(keywords="x", max_days_old=days)


@pytest.mark.parametrize("wt", [["remote"], ["onsite"], "hybrid", [1], ["hybrid", "remote"]])
def test_edge_work_type_rejected(wt):
    with pytest.raises(ValidationError):
        SearchFilters(keywords="x", work_type=wt)


def test_edge_work_type_deduplicated():
    """Duplicates removed, result equals the unique list."""
    f = SearchFilters(keywords="x", work_type=["hybrid", "on-site", "hybrid", "on-site"])
    assert sorted(f.work_type) == ["hybrid", "on-site"]


def test_edge_text_lengths():
    """Long boolean queries and locations are accepted; only empty keywords are rejected."""
    long_query = (
        '("Software Engineer" OR "AI Engineer" OR "Staff Engineer" OR "Tech Lead" OR "Backend" '
        'OR "Developer" OR "Team Lead" OR "Team Leader" OR "Software Engineering Manager" '
        'OR "SW Engineer" OR "Full Stack Engineer" OR "Back End Developer") '
        "NOT (Researcher OR PhD OR Intern)"
    )
    assert len(long_query) > 200
    f = SearchFilters(keywords=long_query, location="l" * 1000)
    assert f.keywords == long_query
    with pytest.raises(ValidationError):
        SearchFilters(keywords="")


def test_edge_unknown_keys_ignored():
    f = SearchFilters.model_validate({"keywords": "x", "evil": "rm -rf"})
    assert "evil" not in f.model_dump()


def test_example_search_request_extends_filters():
    r = SearchRequest(keywords="x", job_type="F", sort_by="date")
    assert r.job_type == "F"
    assert r.max_days_old == 7
    assert "date_posted" not in SearchRequest.model_fields


def test_edge_old_use_llm_key_is_ignored():
    """Old clients and saved files may still send use_llm; it is dropped, never forwarded."""
    r = SearchRequest.model_validate({"keywords": "x", "use_llm": True})
    assert "use_llm" not in r.model_dump()
