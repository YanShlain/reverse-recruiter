"""Company size and employees on LinkedIn, parsed from the posting's "About the company" block."""

import pytest

from backend.domain.company_size import parse_company_size
from backend.domain.entities import Job, PipelineJob

ABOUT = (
    "About the company\n\nSalt Security\n\n27,825 followers\n\nFollow\n\n"
    "Computer and Network Security\n\n · \n\n201-500 employees\n\n · \n\n208 on LinkedIn\n\n"
    "Salt Security developed the first API protection platform."
)


@pytest.mark.parametrize(
    "text,expected",
    [
        (ABOUT, ("201-500", 208)),
        ("Defense\n\n10001+ employees\n\n · \n\n7,046 on LinkedIn", ("10001+", 7046)),
        ("Software · 1,001-5,000 employees · 1,545 on LinkedIn", ("1,001-5,000", 1545)),
        ("Retail\n\n51-200 employees\n\nWe build carts", ("51-200", None)),
        ("We value our employees and partners. Follow us on LinkedIn.", (None, None)),
        ("", (None, None)),
    ],
)
def test_example_parse_company_size(text, expected):
    assert parse_company_size(text) == expected


def test_example_entities_fill_size_from_description():
    """Stored jobs fetched before this field existed still get it from their text."""
    assert Job(job_id="1", description=ABOUT).employees_on_linkedin == 208
    stored = PipelineJob.model_validate({"job_id": "2", "description": ABOUT})
    assert (stored.company_size, stored.employees_on_linkedin) == ("201-500", 208)


def test_edge_explicit_values_are_kept():
    job = Job(job_id="1", description=ABOUT, company_size="11-50", employees_on_linkedin=9)
    assert (job.company_size, job.employees_on_linkedin) == ("11-50", 9)


def test_example_search_rows_carry_employees_on_linkedin(client):
    rows = client.post("/api/v1/search/", json={"keywords": "engineer"}).json()
    by_id = {r["job_id"]: r for r in rows}
    assert by_id["1001"]["employees_on_linkedin"] == 73
    assert by_id["1001"]["company_size"] == "51-200"
