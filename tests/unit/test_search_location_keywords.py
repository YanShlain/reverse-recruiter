"""LinkedIn's redesigned search drops the location parameter: the location goes in the keywords."""

import json

import httpx
import pytest

from backend.domain.top_applicant import card_key
from backend.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient
from backend.infrastructure.linkedin_mcp.gateway import McpLinkedInGateway

URL = "http://mcp.test/mcp"
LOCATION = "Central District, Israel"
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


async def test_location_goes_in_the_keywords_in_one_call_without_warnings():
    server = FakeSearchServer({"job_ids": ["1"]})
    hits = await server.gateway().search_jobs(
        {"keywords": BOOLEAN, "location": LOCATION, "max_pages": 3, "date_posted": "past_week"}
    )
    assert hits == ["1"]
    assert hits.warnings == []
    assert server.calls == [
        {"keywords": f"{BOOLEAN} in {LOCATION}", "max_pages": 3, "date_posted": "past_week"}
    ]


async def test_no_location_leaves_the_keywords_alone():
    server = FakeSearchServer({"job_ids": ["1"]}, {"job_ids": ["2"]})
    gateway = server.gateway()
    await gateway.search_jobs({"keywords": "go", "location": None})
    await gateway.search_jobs({"keywords": "go", "location": ""})
    assert server.calls == [{"keywords": "go", "max_pages": 1}] * 2


async def test_every_search_puts_its_own_location_in_the_keywords():
    server = FakeSearchServer({"job_ids": ["1"]}, {"job_ids": ["2"]})
    gateway = server.gateway()
    await gateway.search_jobs({"keywords": "python", "location": LOCATION})
    hits = await gateway.search_jobs({"keywords": "go", "location": "Haifa"})
    assert server.calls[1] == {"keywords": "go in Haifa", "max_pages": 1}
    assert hits.warnings == []


async def test_other_dropped_filters_are_named_and_not_retried():
    server = FakeSearchServer({"job_ids": ["1"], "section_errors": dropped("f_E, sortBy")})
    hits = await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert len(server.calls) == 1
    assert hits.warnings == [
        "LinkedIn ignored these filters: experience level, sort order. "
        "Results are broader than you asked for."
    ]


async def test_a_reported_location_drop_is_not_a_warning():
    server = FakeSearchServer({"job_ids": ["1"], "section_errors": dropped("f_JT, location")})
    hits = await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert len(server.calls) == 1
    assert len(hits.warnings) == 1
    assert "ignored these filters: job type." in hits.warnings[0]


async def test_unreadable_drop_message_still_warns():
    errors = {"search_results": {"error_type": "filters_dropped", "error_message": "???"}}
    server = FakeSearchServer({"job_ids": ["1"], "section_errors": errors})
    hits = await server.gateway().search_jobs({"keywords": "python"})
    assert "some filters LinkedIn did not name" in hits.warnings[0]


async def test_dropped_filters_with_no_ids_is_not_a_page_error():
    server = FakeSearchServer({"job_ids": [], "section_errors": dropped("sortBy")})
    hits = await server.gateway().search_jobs({"keywords": "python"})
    assert hits == []
    assert "sort order" in hits.warnings[0]


async def test_failed_search_is_still_an_error():
    server = FakeSearchServer(
        {"job_ids": [], "section_errors": {"search_results": {"error_message": "Timeout"}}},
    )
    with pytest.raises(McpClientError) as e:
        await server.gateway().search_jobs({"keywords": "python", "location": LOCATION})
    assert e.value.code == "linkedin_page_error"


async def test_top_applicant_tags_come_from_the_search_page():
    def page(title: str) -> dict:
        return {"search_results": f"{title} (Verified job)\n\n{title}\n\nAcme\n\nHaifa (Hybrid)\n\nYou'd be a top applicant\n"}

    server = FakeSearchServer({"job_ids": ["2"], "sections": page("Local Role")})
    hits = await server.gateway().search_jobs({"keywords": "python", "location": "Haifa"})
    assert card_key("Local Role", "Acme") in hits.top_applicant_cards
