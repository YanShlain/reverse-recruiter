import pytest

from backend.infrastructure.linkedin_mcp.client import McpClientError, McpHttpClient


@pytest.mark.asyncio
async def test_call_tool_maps_connect_error_to_mcp_unavailable():
    client = McpHttpClient("http://127.0.0.1:1/mcp", timeout=1.0)
    with pytest.raises(McpClientError) as exc_info:
        await client.call_tool("get_my_profile", {})
    err = exc_info.value
    assert err.code == "mcp_unavailable"
    assert "127.0.0.1:1" in err.message


def test_tool_result_with_is_error_raises():
    from backend.infrastructure.linkedin_mcp.client import _parse_sse

    body = (
        'event: message\n'
        'data: {"jsonrpc":"2.0","id":1,"result":{"isError":true,'
        '"content":[{"type":"text","text":"Network error. Check your connection.\\n\\nDiagnostics: ..."}]}}\n'
    )
    with pytest.raises(McpClientError) as exc_info:
        _parse_sse(body)
    assert exc_info.value.code == "mcp_tool_error"
    assert exc_info.value.message == "Network error. Check your connection."
