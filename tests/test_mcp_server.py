"""MCP stdio server bridging the agent tool registry.

Guarded by ``pytest.importorskip("mcp")`` — the ``[mcp]`` extra is optional
and these tests skip cleanly (rather than fail) when it is not installed.
"""

from __future__ import annotations

import asyncio
import json

import pytest

pytest.importorskip("mcp")


def test_server_lists_registry_tools() -> None:
    from mcp import types

    from dss_grid.agent import build_default_registry
    from dss_grid.mcp_server import build_server

    server = build_server()
    handler = server.request_handlers[types.ListToolsRequest]

    result = asyncio.run(handler(types.ListToolsRequest(method="tools/list")))
    tools = result.root.tools

    assert {t.name for t in tools} == set(build_default_registry().names())
    for t in tools:
        assert isinstance(t.inputSchema, dict)
        assert t.inputSchema["type"] == "object"


def test_call_tool_returns_json_error_for_unknown() -> None:
    from mcp import types

    from dss_grid.mcp_server import build_server

    server = build_server()
    handler = server.request_handlers[types.CallToolRequest]

    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(name="nope", arguments={}),
    )
    result = asyncio.run(handler(request))
    content = result.root.content
    assert len(content) == 1
    payload = json.loads(content[0].text)
    assert "error" in payload


def test_call_tool_returns_json_result_for_known(tmp_path) -> None:
    from mcp import types

    from dss_grid.mcp_server import build_server

    server = build_server()
    handler = server.request_handlers[types.CallToolRequest]

    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(
            name="discover_feeders", arguments={"root": str(tmp_path)}
        ),
    )
    result = asyncio.run(handler(request))
    content = result.root.content
    assert len(content) == 1
    payload = json.loads(content[0].text)
    assert payload == []
