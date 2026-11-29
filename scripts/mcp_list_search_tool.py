"""Print search_jobs inputSchema from MCP tools/list."""
import asyncio
import json
import os
import re

import httpx

from backend.infrastructure.linkedin_mcp.client import McpHttpClient, _parse_sse


async def main() -> None:
    base = os.getenv("MCP_BASE_URL", "http://127.0.0.1:3000/mcp")
    client = McpHttpClient(base)
    async with httpx.AsyncClient(timeout=30) as http:
        await client._initialize(http)
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "mcp-session-id": client._session_id or "",
        }
        resp = await http.post(
            base,
            json={"jsonrpc": "2.0", "id": "1", "method": "tools/list", "params": {}},
            headers=headers,
        )
        if "text/event-stream" in resp.headers.get("content-type", ""):
            data = _parse_sse(resp.text)
        else:
            data = resp.json()
        tools = (data.get("result") or {}).get("tools") or []
        names = [t.get("name") for t in tools]
        print("tools:", ", ".join(names))
        for tool in tools:
            if tool.get("name") == "search_jobs":
                print(json.dumps(tool.get("inputSchema"), indent=2))
                return
        print("search_jobs not found")


if __name__ == "__main__":
    asyncio.run(main())
