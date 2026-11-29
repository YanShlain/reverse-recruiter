import json
import logging
import uuid
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_ACCEPT = "application/json, text/event-stream"


class McpClientError(Exception):
    def __init__(self, message: str, code: str = "mcp_error") -> None:
        self.message = message
        self.code = code
        super().__init__(message)


class McpHttpClient:
    """JSON-RPC client for MCP Streamable HTTP transport."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport
        self._session_id: str | None = None

    def _new_client(self, timeout: float | None = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=timeout if timeout is not None else self._timeout,
            transport=self._transport,
        )

    async def _initialize(self, client: httpx.AsyncClient) -> None:
        logger.info("MCP initialize url=%s", self._base_url)
        resp = await client.post(
            self._base_url,
            json={
                "jsonrpc": "2.0",
                "id": str(uuid.uuid4()),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "reverse-recruiter", "version": "1.0"},
                },
            },
            headers={"Accept": _ACCEPT},
        )
        logger.info("MCP initialize status=%s", resp.status_code)
        if resp.status_code >= 400:
            logger.error(
                "MCP initialize failed status=%s body=%s",
                resp.status_code,
                resp.text[:500],
            )
            raise McpClientError(f"MCP initialize failed: {resp.status_code}")
        self._session_id = resp.headers.get("mcp-session-id")
        # Spec: the client confirms initialization before issuing requests.
        notify_headers = {"Accept": _ACCEPT}
        if self._session_id:
            notify_headers["mcp-session-id"] = self._session_id
        await client.post(
            self._base_url,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers=notify_headers,
        )

    async def _post_tool_call(
        self, client: httpx.AsyncClient, name: str, arguments: dict[str, Any]
    ) -> httpx.Response:
        headers = {"Accept": _ACCEPT, "Content-Type": "application/json"}
        if self._session_id:
            headers["mcp-session-id"] = self._session_id
        logger.info(
            "MCP tools/call url=%s tool=%s args_keys=%s",
            self._base_url,
            name,
            sorted(arguments.keys()),
        )
        resp = await client.post(
            self._base_url,
            json={
                "jsonrpc": "2.0",
                "id": str(uuid.uuid4()),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            headers=headers,
        )
        logger.info("MCP tools/call tool=%s status=%s", name, resp.status_code)
        return resp

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        async with self._new_client() as client:
            if not self._session_id:
                await self._initialize(client)
            resp = await self._post_tool_call(client, name, arguments)
            if resp.status_code == 404 and self._session_id:
                # Server no longer knows our session (e.g. the MCP container was
                # restarted). Start a new session and retry once.
                logger.warning("MCP session not found; re-initializing tool=%s", name)
                self._session_id = None
                await self._initialize(client)
                resp = await self._post_tool_call(client, name, arguments)
            if resp.status_code >= 400:
                logger.error(
                    "MCP tool call failed tool=%s status=%s body=%s",
                    name,
                    resp.status_code,
                    resp.text[:500],
                )
                raise McpClientError(f"MCP tool call failed: {resp.status_code}")
            return _parse_mcp_response(resp)

    async def ping(self) -> bool:
        try:
            async with self._new_client(timeout=5.0) as client:
                resp = await client.get(f"{self._base_url.rsplit('/', 1)[0]}/health")
                return resp.status_code < 500
        except Exception:
            return False


def _parse_mcp_response(resp: httpx.Response) -> Any:
    content_type = resp.headers.get("content-type", "")
    if "text/event-stream" in content_type:
        return _parse_sse(resp.text)
    return _parse_message(resp.json())


def _parse_sse(body: str) -> Any:
    for line in body.splitlines():
        if not line.startswith("data: "):
            continue
        try:
            data = json.loads(line[6:])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and ("result" in data or "error" in data):
            return _parse_message(data)
    raise McpClientError("No valid SSE data in MCP response")


def _parse_message(data: Any) -> Any:
    if isinstance(data, dict) and "error" in data:
        err = data["error"]
        raise McpClientError(err.get("message", "MCP error"), code=str(err.get("code", "mcp_error")))
    result = data.get("result", data) if isinstance(data, dict) else data
    return _parse_tool_result(result)


def _parse_tool_result(result: Any) -> Any:
    if not (isinstance(result, dict) and "content" in result):
        return result
    texts = [c.get("text", "") for c in result["content"] if c.get("type") == "text"]
    combined = "\n".join(texts)
    if result.get("isError"):
        # Tool-level failure: surface the server's message instead of treating
        # the error text as a (empty) result.
        first_line = combined.strip().splitlines()[0] if combined.strip() else "MCP tool error"
        raise McpClientError(first_line, code="tool_error")
    try:
        return json.loads(combined)
    except json.JSONDecodeError:
        return combined
