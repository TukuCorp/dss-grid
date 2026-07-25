"""MCP stdio server bridging the agent tool registry.

Guarded by ``pytest.importorskip("mcp")`` — the ``[mcp]`` extra is optional
and these tests skip cleanly (rather than fail) when it is not installed.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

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


# --------------------------------------------------------------------------- #
# PHASE-06 (2026-07-25 plan) -- --root path confinement
# --------------------------------------------------------------------------- #
def test_root_confinement_accepts_path_within_root(tmp_path: Path) -> None:
    from mcp import types

    from dss_grid.mcp_server import build_server

    (tmp_path / "m").mkdir()
    (tmp_path / "out").mkdir()
    server = build_server(root=tmp_path)
    handler = server.request_handlers[types.CallToolRequest]

    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(
            name="solve_snapshot",
            arguments={
                "master_file": str(tmp_path / "m" / "Master.dss"),
                "output_dir": str(tmp_path / "out"),
            },
        ),
    )
    result = asyncio.run(handler(request))
    payload = json.loads(result.root.content[0].text)
    error = payload.get("error", "")
    assert "outside the permitted root" not in error


def test_root_confinement_rejects_path_outside_root(tmp_path: Path) -> None:
    from mcp import types

    from dss_grid.mcp_server import build_server

    confined = tmp_path / "confined"
    confined.mkdir()
    server = build_server(root=confined)
    handler = server.request_handlers[types.CallToolRequest]

    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(
            name="solve_snapshot",
            arguments={
                "master_file": str(confined / "Master.dss"),
                "output_dir": str(tmp_path / "escape"),
            },
        ),
    )
    result = asyncio.run(handler(request))
    payload = json.loads(result.root.content[0].text)
    assert "outside the permitted root" in payload["error"]


def test_no_confinement_when_root_is_none(tmp_path: Path) -> None:
    """Unconfined behavior (root=None, the default) is unchanged."""
    from mcp import types

    from dss_grid.mcp_server import build_server

    server = build_server()  # no root
    handler = server.request_handlers[types.CallToolRequest]

    outside = tmp_path.parent / "definitely-outside"
    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(
            name="discover_feeders", arguments={"root": str(outside)}
        ),
    )
    result = asyncio.run(handler(request))
    payload = json.loads(result.root.content[0].text)
    assert "error" not in payload or "outside the permitted root" not in str(
        payload.get("error", "")
    )


def test_non_path_arguments_never_confinement_checked() -> None:
    from dss_grid.mcp_server import _path_arg_keys

    assert _path_arg_keys({"poc": "bus1", "n_trials": 5}) == []
