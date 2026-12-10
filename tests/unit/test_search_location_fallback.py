"""LinkedIn's redesigned search drops the location parameter: retry with it in the keywords."""

import json

import httpx
import pytest

from backend.domain.top_applicant import card_key
from backend.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient
from backend.infrastructure.linkedin_mcp.gateway import McpLinkedInGateway

URL = "http://mcp.test/mcp"
LOCATION = "Tel Aviv District, Israel"
BOOLEAN = '("Backend" OR "Tech Lead") NOT (PhD OR Intern)'


def dropped(names: str) -> dict:
    return {
        "search_results": {
            "error_type": "filters_dropped",
            "error_message": (
                f"LinkedIn did not keep {names} (landed on https://www.linkedin.com/jobs/"
                "search-results/?keywords=x), so the results are broader than the search asked for."
            ),
        }
    }


class FakeSearchServer:
    """MCP server answering search_jobs with the queued results, recording the arguments."""

    def __init__(self, *results: dict) -> None:
        self.results = list(results)
        self.calls: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["method"] == "initialize":
            return httpx.Response(200, headers={"mcp-session-id": "s1"}, json={"result": {}})
        self.calls.append(body["params"]["arguments"])
        text = json.dumps(self.results.pop(0))
        return httpx.Response(200, json={"result": {"content": [{"type": "text", "text": text}]}})

    def gateway(self) -> McpLinkedInGateway:
        return McpLinkedInGateway(
            client=McpHttpClient(URL, transport=httpx.MockTransport(self.handler))
        )


async def test_kept_location_is_one_call_without_warnings():
    server = FakeSearchServer({"job_ids": ["1"]})
    hits = await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert hits == ["1"]
    assert hits.warnings == []
    assert server.calls == [{"keywords": "python", "location": LOCATION, "max_pages": 1}]


async def test_dropped_location_is_retried_in_the_keywords():
    server = FakeSearchServer(
        {"job_ids": ["broad"], "section_errors": dropped("location")}, {"job_ids": ["local"]}
    )
    hits = await server.gateway().search_jobs(
        {"keywords": BOOLEAN, "location": LOCATION, "max_pages": 3, "date_posted": "past_week"}
    )
    assert hits == ["local"]
    assert server.calls[1] == {
        "keywords": f"{BOOLEAN} in {LOCATION}",
        "max_pages": 3,
        "date_posted": "past_week",
    }
    assert len(hits.warnings) == 1
    assert LOCATION in hits.warnings[0]


async def test_later_searches_go_straight_to_the_keywords():
    server = FakeSearchServer(
        {"job_ids": ["1"], "section_errors": dropped("location")},
        {"job_ids": ["2"]},
        {"job_ids": ["3"]},
        {"job_ids": ["4"]},
    )
    gateway = server.gateway()
    await gateway.search_jobs({"keywords": "python", "location": LOCATION})
    hits = await gateway.search_jobs({"keywords": "go", "location": "Haifa"})
    assert server.calls[2] == {"keywords": "go in Haifa", "max_pages": 1}
    assert "Haifa" in hits.warnings[0]
    no_location = await gateway.search_jobs({"keywords": "go", "location": None})
    assert server.calls[3] == {"keywords": "go", "max_pages": 1}
    assert no_location.warnings == []


async def test_other_dropped_filters_are_named_and_not_retried():
    server = FakeSearchServer({"job_ids": ["1"], "section_errors": dropped("f_E, sortBy")})
    hits = await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert len(server.calls) == 1
    assert "experience level, sort order" in hits.warnings[0]


async def test_dropped_location_and_other_filter_report_both():
    server = FakeSearchServer(
        {"job_ids": ["1"], "section_errors": dropped("f_JT, location")},
        {"job_ids": ["2"], "section_errors": dropped("f_JT")},
    )
    hits = await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert len(hits.warnings) == 2
    assert "ignored these filters: job type." in hits.warnings[1]


async def test_dropped_filters_with_no_ids_is_not_a_page_error():
    server = FakeSearchServer({"job_ids": [], "section_errors": dropped("sortBy")})
    hits = await server.gateway().search_jobs({"keywords": "python"})
    assert hits == []
    assert "sort order" in hits.warnings[0]


async def test_failed_retry_is_still_an_error():
    server = FakeSearchServer(
        {"job_ids": ["1"], "section_errors": dropped("location")},
        {"job_ids": [], "section_errors": {"search_results": {"error_message": "Timeout"}}},
    )
    with pytest.raises(McpClientError) as e:
        await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert e.value.code == "linkedin_page_error"


async def test_top_applicant_tags_come_from_the_retried_page():
    def page(title: str) -> dict:
        return {"search_results": f"{title} (Verified job)\n\n{title}\n\nAcme\n\nHaifa (Hybrid)\n\nYou'd be a top applicant\n"}

    server = FakeSearchServer(
        {"job_ids": ["1"], "sections": page("Broad Role"), "section_errors": dropped("location")},
        {"job_ids": ["2"], "sections": page("Local Role")},
    )
    hits = await server.gateway().search_jobs({"keywords": "python", "location": "Haifa"})
    assert card_key("Local Role", "Acme") in hits.top_applicant_cards
    assert card_key("Broad Role", "Acme") not in hits.top_applicant_cards
