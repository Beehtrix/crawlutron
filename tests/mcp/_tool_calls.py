"""Shared keyed tools/call helpers for the MCP tool suites."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from typing_extensions import TypedDict

from crawlutron_mcp.server import handle_mcp_request
from tests._async_harnesses import issue_key

if TYPE_CHECKING:
    from httpx import AsyncClient

    from crawlutron.models.json_value import JsonValue


class ToolStructured(TypedDict, total=False):
    """The structured-content record a successful tools/call returns."""

    resultType: str
    isError: bool
    content: list[dict[str, object]]
    structuredContent: object


PROTOCOL = "2026-07-28"

META: dict[str, JsonValue] = {
    "io.modelcontextprotocol/protocolVersion": PROTOCOL,
    "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1"},
    "io.modelcontextprotocol/clientCapabilities": {},
}

__all__ = [
    "KeyedToolCaller",
    "META",
    "PROTOCOL",
    "ToolStructured",
    "anonymous_tool_call",
    "direct_error_text",
    "issue_key",
    "tool_call",
    "tool_error_text",
    "tool_structured",
]


class KeyedToolCaller:
    """One keyed caller's view of the MCP surface: structured results and tool errors."""

    client: AsyncClient
    secret: str

    async def structured(self, tool: str, arguments: dict[str, JsonValue]) -> ToolStructured:
        return await tool_structured(self.client, tool, arguments, key=self.secret)

    async def error_text(self, tool: str, arguments: dict[str, JsonValue]) -> str:
        return await tool_error_text(self.client, tool, arguments, key=self.secret)

    async def rest_json(self, method: str, path: str):
        """The REST door's JSON for one path, asserted 200 first."""
        rest = await getattr(self.client, method)(path, headers={"X-API-Key": self.secret})
        assert rest.status_code == 200, rest.text
        return rest.json()


def _mcp_headers(*, key: str, tool: str) -> dict[str, str]:
    return {
        "MCP-Protocol-Version": PROTOCOL,
        "Mcp-Method": "tools/call",
        "Mcp-Name": tool,
        "Accept": "application/json, text/event-stream",
        "X-API-Key": key,
    }


def _tools_call_body(tool: str, arguments: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """The one JSON-RPC envelope every tools/call in these suites sends."""
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments, "_meta": META},
    }


async def tool_call(client: AsyncClient, tool: str, arguments: dict[str, JsonValue], *, key: str):
    """One keyed tools/call; returns the raw JSON-RPC result object."""
    response = await client.post(
        "/mcp",
        json=_tools_call_body(tool, arguments),
        headers=_mcp_headers(key=key, tool=tool),
    )
    assert response.status_code == 200, response.text
    return response.json()["result"]


async def tool_structured(client: AsyncClient, tool: str, arguments: dict[str, JsonValue], *, key: str):
    result = await tool_call(client, tool, arguments, key=key)
    assert result["isError"] is False, result
    return result["structuredContent"]


async def anonymous_tool_call(
    client: AsyncClient, tool: str, arguments: dict[str, JsonValue] | None = None
) -> dict[str, JsonValue]:
    """One tools/call that carries no credential at all -- no ``X-API-Key`` header."""
    headers = _mcp_headers(key="", tool=tool)
    del headers["X-API-Key"]
    response = await client.post(
        "/mcp",
        json=_tools_call_body(tool, arguments or {}),
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return cast("dict[str, JsonValue]", response.json()["result"])


async def direct_error_text(tool: str, arguments: dict[str, JsonValue]) -> tuple[str, dict[str, JsonValue]]:
    """One tools/call straight at the handler: its error text, plus the result it came in.

    No client stands in front of it, so a caller can assert on the result's own shape
    (an error carries text only) without restating the JSON-RPC envelope.
    """
    body = _tools_call_body(tool, arguments)
    status, payload = await handle_mcp_request(
        body,
        protocol_version_header=PROTOCOL,
        method_header="tools/call",
        name_header=tool,
        settings=None,
        shutdown_event=None,
    )
    assert status == 200, payload
    assert isinstance(payload, dict), payload
    result = payload["result"]
    assert isinstance(result, dict), result
    assert result["isError"] is True, result
    content = result["content"]
    assert isinstance(content, list) and content, content
    first = content[0]
    assert isinstance(first, dict), first
    return str(first["text"]), result


async def tool_error_text(
    client: AsyncClient, tool: str, arguments: dict[str, JsonValue], *, key: str
) -> str:
    result = await tool_call(client, tool, arguments, key=key)
    assert result["isError"] is True, result
    return str(result["content"][0]["text"])
