from backend.infrastructure.linkedin_mcp.gateway import _job_from_raw, _parse_job_posting_section

SAMPLE_POSTING = """Dropit

Principal Data Scientist – Retail Optimization

Tel Aviv District, Israel · 2 days ago · 18 people clicked apply

Promoted by hirer · Responses managed off LinkedIn

Hybrid
Full-time
Apply
Save
About the job

About Us

For over a decade, we have been quietly mastering retail data.
"""


def test_parse_job_posting_section():
    parsed = _parse_job_posting_section(SAMPLE_POSTING)
    assert parsed["company"] == "Dropit"
    assert "Principal Data Scientist" in parsed["title"]
    assert parsed["location"] == "Tel Aviv District, Israel"
    assert parsed["published"] == "2 days ago"
    assert parsed["applicant_count"] == "18 people clicked apply"
    assert "Hybrid" in parsed["work_type"]
    assert "About Us" in parsed["description"]


def test_job_from_raw_sections():
    job = _job_from_raw(
        "4413670730",
        {"sections": {"job_posting": SAMPLE_POSTING}},
    )
    assert job.company == "Dropit"
    assert "Principal Data Scientist" in job.position
    assert job.location == "Tel Aviv District, Israel"
    assert job.published == "2 days ago"
