"""LinkedIn's "You'd be a top applicant" tag, read from the search page text."""

import json

from backend.domain.top_applicant import card_key, parse_top_applicant_cards
from backend.infrastructure.linkedin_mcp.client import McpHttpClient
from backend.infrastructure.linkedin_mcp.gateway import McpLinkedInGateway

# Shaped like mcp-server-linkedin 4.31 search results text.
PAGE = """99+ results

Backend Team Lead (Verified job)
Backend Team Lead

Mentee Robotics

Herzliya (On-site)

You’d be a top applicant

Viewed

Backend Tech Lead

Canopy

Tel Aviv-Yafo (On-site)

2 connections work here

You'd be a top applicant

Posted 5 months ago
5 months ago

 ·

Easy Apply

Team Lead

Axon Pulse

Tel Aviv District, Israel (On-site)

Actively reviewing applicants
"""


def test_tagged_cards_are_matched_by_title_and_company():
    keys = parse_top_applicant_cards(PAGE)
    assert card_key("Backend Team Lead", "Mentee Robotics") in keys
    assert card_key("backend  tech lead", "CANOPY") in keys


def test_untagged_cards_and_neighbours_do_not_match():
    keys = parse_top_applicant_cards(PAGE)
    assert card_key("Team Lead", "Axon Pulse") not in keys
    assert card_key("Backend Tech Lead", "Mentee Robotics") not in keys


def test_page_without_the_tag_has_no_cards():
    assert parse_top_applicant_cards("Team Lead\n\nAxon Pulse\n\nHaifa") == set()
    assert parse_top_applicant_cards("") == set()


class _FakeClient(McpHttpClient):
    def __init__(self, result):
        super().__init__("http://127.0.0.1:1/mcp")
        self.result = result

    async def call_tool(self, name, arguments):
        return json.loads(json.dumps(self.result))


async def test_gateway_returns_ids_with_tagged_cards():
    gw = McpLinkedInGateway(
        client=_FakeClient({"job_ids": ["1", "2"], "sections": {"search_results": PAGE}})
    )
    hits = await gw.search_jobs({"keywords": "x"})
    assert hits == ["1", "2"]
    assert card_key("Backend Tech Lead", "Canopy") in hits.top_applicant_cards


async def test_gateway_without_page_text_reports_unknown():
    gw = McpLinkedInGateway(client=_FakeClient({"job_ids": ["1"]}))
    hits = await gw.search_jobs({"keywords": "x"})
    assert hits.top_applicant_cards is None
