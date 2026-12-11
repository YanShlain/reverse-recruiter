"""Profile caching, stored-detail reuse, skill matching, MCP token and LinkedIn error detection."""

import json

import httpx
import pytest

from backend.config import settings
from backend.domain.entities import Job, PipelineJob, ProfileSnapshot
from backend.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient
from backend.infrastructure.linkedin_mcp.gateway import McpLinkedInGateway
from backend.infrastructure.scoring.rules_scorer import RulesMatchScorer
from backend.infrastructure.sqlite.store import DB_FILE, SqliteStore
from backend.services.pipeline_service import PipelineService
from backend.services.search_service import SearchService, SearchServiceError
from tests.unit.test_pipeline_service import InMemoryJobStore

URL = "http://mcp.test/mcp"

_PROFILE = {
    "url": "https://www.linkedin.com/in/me/",
    "sections": {
        "main_profile": "Dana Example\n\nBackend Team Lead\n\nBerlin, Germany\n",
        "experience": (
            "Experience\n\nSoftware Team Lead\n\nAcme · Full-time\n\n"
            "Sep 2024 - Present · 1 yr\n"
        ),
        "skills": "Skills\n\nPython\n\nSoftware Team Lead at Acme\n",
    },
}


class FakeMcpServer:
    """Minimal Streamable HTTP MCP server returning one canned tool result."""

    def __init__(self, tool_text: str, is_error: bool = False) -> None:
        self.tool_text = tool_text
        self.is_error = is_error
        self.tool_calls = 0
        self.auth_headers: list[str | None] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.auth_headers.append(request.headers.get("authorization"))
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(
                200,
                headers={"mcp-session-id": "s1"},
                json={"jsonrpc": "2.0", "id": body["id"], "result": {}},
            )
        self.tool_calls += 1
        payload = {
            "jsonrpc": "2.0",
            "id": body["id"],
            "result": {
                "content": [{"type": "text", "text": self.tool_text}],
                "isError": self.is_error,
            },
        }
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=f"data: {json.dumps(payload)}\n\n",
        )


def _gateway(server: FakeMcpServer, clock=None) -> McpLinkedInGateway:
    client = McpHttpClient(URL, transport=httpx.MockTransport(server.handler))
    if clock:
        return McpLinkedInGateway(client=client, clock=clock)
    return McpLinkedInGateway(client=client)


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.asyncio
async def test_profile_is_cached_until_ttl():
    server = FakeMcpServer(json.dumps(_PROFILE))
    clock = _Clock()
    gateway = _gateway(server, clock)
    await gateway.ensure_session()
    profile = await gateway.get_my_profile()  # what a search does: no second page load
    assert profile.headline == "Backend Team Lead"
    assert server.tool_calls == 1
    clock.now = McpLinkedInGateway.PROFILE_TTL_SECONDS + 1
    await gateway.get_my_profile()
    assert server.tool_calls == 2


@pytest.mark.asyncio
async def test_redirect_loop_means_session_expired():
    server = FakeMcpServer(
        "Error: Page.goto: net::ERR_TOO_MANY_REDIRECTS at https://www.linkedin.com/in/me/",
        is_error=True,
    )
    with pytest.raises(McpClientError) as exc:
        await _gateway(server).ensure_session()
    assert exc.value.code == "session_expired"


@pytest.mark.asyncio
async def test_search_detects_bot_check_page():
    page = {
        "sections": {"search_results": "www.linkedin.com\nPerforming security verification\n"},
        "job_ids": [],
    }
    with pytest.raises(McpClientError) as exc:
        await _gateway(FakeMcpServer(json.dumps(page))).search_jobs({"keywords": "x"})
    assert exc.value.code == "linkedin_blocked"


@pytest.mark.asyncio
async def test_search_surfaces_page_errors():
    page = {
        "sections": {},
        "job_ids": [],
        "section_errors": {"search_results": "Timeout 30000ms exceeded.\nmore"},
    }
    with pytest.raises(McpClientError) as exc:
        await _gateway(FakeMcpServer(json.dumps(page))).search_jobs({"keywords": "x"})
    assert exc.value.code == "linkedin_page_error"
    assert "Timeout 30000ms exceeded." in exc.value.message


@pytest.mark.asyncio
async def test_genuinely_empty_search_returns_empty_list():
    page = {"sections": {"search_results": "No matching jobs found."}, "job_ids": []}
    assert await _gateway(FakeMcpServer(json.dumps(page))).search_jobs({"keywords": "x"}) == []


@pytest.mark.asyncio
async def test_client_sends_bearer_token_when_configured():
    server = FakeMcpServer("{}")
    client = McpHttpClient(URL, transport=httpx.MockTransport(server.handler), token="t" * 32)
    await client.call_tool("get_my_profile", {})
    assert server.auth_headers and all(h == "Bearer " + "t" * 32 for h in server.auth_headers)


@pytest.mark.asyncio
async def test_client_sends_no_auth_header_without_token():
    server = FakeMcpServer("{}")
    client = McpHttpClient(URL, transport=httpx.MockTransport(server.handler), token="")
    await client.call_tool("x", {})
    assert server.auth_headers == [None, None]


@pytest.mark.asyncio
async def test_multi_word_and_parenthesised_skills_match_whole_words():
    profile = ProfileSnapshot(
        skills=[
            "Distributed Systems",
            "Go (Programming Language)",
            "Model Context Protocol (MCP)",
            "Rust",
        ]
    )
    job = Job(
        job_id="1",
        description="Build distributed systems in Go and expose them over MCP. Good pay.",
    )
    assert await RulesMatchScorer().score(profile, job) == 18.8  # 3 of 4 skills * 25
    go_profile = ProfileSnapshot(skills=["Go"])
    googling = Job(job_id="2", description="Good googling")
    assert await RulesMatchScorer().score(go_profile, googling) == 0.0


class _CountingGateway:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def ensure_session(self) -> None:
        self.calls.append("ensure_session")

    async def get_my_profile(self) -> ProfileSnapshot:
        self.calls.append("get_my_profile")
        return ProfileSnapshot(headline="Engineer")

    async def search_jobs(self, filters: dict) -> list[str]:
        return ["old", "new"]

    async def get_job_details(self, job_id: str) -> Job:
        self.calls.append(f"details:{job_id}")
        return Job(job_id=job_id, position="Engineer", description="fresh")

    async def ping(self) -> bool:
        return True


class _Store(InMemoryJobStore):
    async def merge_search_snapshot(self, jobs, search_run_id: str):
        return jobs


class _Scorer:
    async def score(self, profile: ProfileSnapshot, job: Job) -> float:
        return 1.0


# A stored description with the Premium insights block: reused, never refetched (FR-12).
_STORED_WITH_INSIGHTS = (
    "stored\n\nExclusive Job Seeker Insights about Acme\n\n88%\n\nCompany-wide\n\n2 year growth"
)


@pytest.mark.asyncio
async def test_search_reuses_stored_job_details():
    store = _Store()
    old = PipelineJob(job_id="old", position="Engineer", description=_STORED_WITH_INSIGHTS)
    await store.upsert_pipeline(old)
    await store.upsert_pipeline(PipelineJob(job_id="new"))  # seen before, details never loaded
    gateway = _CountingGateway()
    sqlite = SqliteStore(settings.data_dir / DB_FILE)
    svc = SearchService(store, sqlite, gateway, _Scorer(), PipelineService(store, sqlite))

    results = await svc.run_search({"keywords": "x"})

    assert [c for c in gateway.calls if c.startswith("details:")] == ["details:new"]
    expected = {"old": _STORED_WITH_INSIGHTS, "new": "fresh"}
    assert {j.job_id: j.description for j in results} == expected


@pytest.mark.asyncio
async def test_bot_check_reaches_the_api_as_its_own_error_code():
    class _Blocked(_CountingGateway):
        async def search_jobs(self, filters: dict) -> list[str]:
            raise McpClientError("bot check", code="linkedin_blocked")

    store = _Store()
    sqlite = SqliteStore(settings.data_dir / DB_FILE)
    svc = SearchService(store, sqlite, _Blocked(), _Scorer(), PipelineService(store, sqlite))
    with pytest.raises(SearchServiceError) as exc:
        await svc.run_search({"keywords": "x"})
    assert exc.value.code == "linkedin_blocked"
