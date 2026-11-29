import json

import httpx
import pytest

from reverse_recruiter.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient
from reverse_recruiter.infrastructure.linkedin_mcp.gateway import McpLinkedInGateway

URL = "http://mcp.test/mcp"


def _sse(payload: dict) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream"},
        text=f"event: message\ndata: {json.dumps(payload)}\n\n",
    )


def _tool_result(text: str, is_error: bool = False) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": "1",
        "result": {"content": [{"type": "text", "text": text}], "isError": is_error},
    }


class FakeMcpServer:
    """Minimal Streamable HTTP MCP server that hands out numbered sessions."""

    def __init__(self, tool_text: str = "{}", tool_is_error: bool = False) -> None:
        self.tool_text = tool_text
        self.tool_is_error = tool_is_error
        self.live_sessions: set[str] = set()
        self.initializations = 0
        self.tool_calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        method = body.get("method")
        if method == "initialize":
            self.initializations += 1
            sid = f"s{self.initializations}"
            self.live_sessions.add(sid)
            return httpx.Response(200, headers={"mcp-session-id": sid}, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if request.headers.get("mcp-session-id") not in self.live_sessions:
            return httpx.Response(404, json={"error": "session not found"})
        if method == "notifications/initialized":
            return httpx.Response(202)
        self.tool_calls += 1
        return _sse(_tool_result(self.tool_text, self.tool_is_error))

    def restart(self) -> None:
        self.live_sessions.clear()


def _client(server: FakeMcpServer) -> McpHttpClient:
    return McpHttpClient(URL, transport=httpx.MockTransport(server.handler))


async def test_reconnects_after_server_restart():
    server = FakeMcpServer(tool_text=json.dumps({"ok": True}))
    client = _client(server)

    assert await client.call_tool("get_my_profile", {}) == {"ok": True}
    server.restart()
    assert await client.call_tool("get_my_profile", {}) == {"ok": True}

    assert server.initializations == 2
    assert server.tool_calls == 2


async def test_persistent_404_is_raised_after_one_retry():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(200, headers={"mcp-session-id": "s"}, json={"result": {}})
        if body.get("method") == "notifications/initialized":
            return httpx.Response(202)
        return httpx.Response(404)

    client = McpHttpClient(URL, transport=httpx.MockTransport(handler))
    with pytest.raises(McpClientError, match="404"):
        await client.call_tool("search_jobs", {})


async def test_tool_error_result_raises_with_server_message():
    server = FakeMcpServer(
        tool_text="Network error. Check your connection and try again.\n\nDiagnostics: ...",
        tool_is_error=True,
    )
    with pytest.raises(McpClientError) as exc:
        await _client(server).call_tool("search_jobs", {"keywords": "x"})
    assert exc.value.code == "tool_error"
    assert exc.value.message == "Network error. Check your connection and try again."


async def test_search_jobs_detects_bot_check_page():
    page = {
        "url": "https://www.linkedin.com/jobs/search/?keywords=x",
        "sections": {"search_results": "www.linkedin.com\nPerforming security verification\n..."},
        "job_ids": [],
    }
    gateway = McpLinkedInGateway(client=_client(FakeMcpServer(tool_text=json.dumps(page))))
    with pytest.raises(McpClientError) as exc:
        await gateway.search_jobs({"keywords": "x"})
    assert exc.value.code == "linkedin_blocked"


async def test_search_jobs_genuinely_empty_returns_empty_list():
    page = {"sections": {"search_results": "No matching jobs found."}, "job_ids": []}
    gateway = McpLinkedInGateway(client=_client(FakeMcpServer(tool_text=json.dumps(page))))
    assert await gateway.search_jobs({"keywords": "x"}) == []


async def test_search_jobs_returns_ids():
    page = {"sections": {}, "job_ids": ["111", "222"]}
    gateway = McpLinkedInGateway(client=_client(FakeMcpServer(tool_text=json.dumps(page))))
    assert await gateway.search_jobs({"keywords": "x"}) == ["111", "222"]


async def test_redirect_loop_on_profile_means_session_expired():
    server = FakeMcpServer(
        tool_text="Error: Page.goto: net::ERR_TOO_MANY_REDIRECTS at https://www.linkedin.com/in/me/",
        tool_is_error=True,
    )
    gateway = McpLinkedInGateway(client=_client(server))
    with pytest.raises(McpClientError) as exc:
        await gateway.ensure_session()
    assert exc.value.code == "session_expired"


_JOB_PAGE = """Protego Health

Senior Software Engineer

Tel Aviv District, Israel · 4 months ago · Over 100 applicants

Promoted by hirer · Actively reviewing applicants

Hybrid
Full-time
Easy Apply
Save
About the job

About Us

Protego builds AI-powered tools.
"""


async def test_job_details_parsed_from_page_text():
    raw = {"url": "https://www.linkedin.com/jobs/view/4446635664/", "sections": {"job_posting": _JOB_PAGE}}
    gateway = McpLinkedInGateway(client=_client(FakeMcpServer(tool_text=json.dumps(raw))))
    job = await gateway.get_job_details("4446635664")
    assert job.company == "Protego Health"
    assert job.position == "Senior Software Engineer"
    assert job.location == "Tel Aviv District, Israel"
    assert job.published == "4 months ago"
    assert job.applicant_count == "Over 100 applicants"
    assert job.work_type == "Hybrid"
    assert job.easy_apply is True
    assert job.already_applied is None
    assert job.description.startswith("About Us")
    assert job.url == "https://www.linkedin.com/jobs/view/4446635664/"


async def test_job_details_structured_fields_still_supported():
    raw = {"title": "Dev", "company": "Acme", "location": "Remote"}
    gateway = McpLinkedInGateway(client=_client(FakeMcpServer(tool_text=json.dumps(raw))))
    job = await gateway.get_job_details("1")
    assert (job.company, job.position, job.location) == ("Acme", "Dev", "Remote")


async def test_search_page_error_is_reported_not_empty():
    page = {
        "sections": {},
        "job_ids": [],
        "section_errors": {"search_results": {"message": "Page.goto: Timeout 29922ms exceeded.\nmore"}},
    }
    gateway = McpLinkedInGateway(client=_client(FakeMcpServer(tool_text=json.dumps(page))))
    with pytest.raises(McpClientError) as exc:
        await gateway.search_jobs({"keywords": "x"})
    assert exc.value.code == "linkedin_page_error"
    assert "Timeout 29922ms exceeded." in exc.value.message
