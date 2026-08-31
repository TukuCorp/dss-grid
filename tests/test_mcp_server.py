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


@pytest.fixture(autouse=True)
def _shutdown_mcp_executors():
    """Every test's build_server() spawns a dedicated child process; shut it
    down at test end so the suite does not accumulate leaked processes."""
    yield
    from dss_grid.mcp_server import shutdown_all_executors

    shutdown_all_executors()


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
    from dss_grid.agent import build_default_registry

    reg = build_default_registry()
    # poc and n_trials are non-path params of private_wire_study / stochastic_hc
    assert "poc" not in reg._tools["private_wire_study"].path_args
    assert "n_trials" not in reg._tools["stochastic_hc"].path_args


# --------------------------------------------------------------------------- #
# PHASE-01 (2026-07-25 engine-safety plan) -- process-isolated dispatch
# --------------------------------------------------------------------------- #
_MINI = Path("tests/fixtures/mini/Master.dss")
_FEEDER_4160 = Path("examples/feeder-4160/Master.dss")


def test_tool_call_after_main_thread_engine_use(tmp_path: Path) -> None:
    """The exact ordering that segfaulted test-locked under asyncio.to_thread."""
    from mcp import types

    from dss_grid.mcp_server import build_server
    from dss_grid.solver import analyze_snapshot

    # Use the engine on the main thread first.
    analyze_snapshot(_MINI)

    server = build_server()
    handler = server.request_handlers[types.CallToolRequest]
    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(
            name="solve_snapshot",
            arguments={"master_file": str(_MINI), "output_dir": str(tmp_path)},
        ),
    )
    result = asyncio.run(handler(request))
    payload = json.loads(result.root.content[0].text)
    assert payload["converged"] is True


def test_concurrent_tool_calls_match_serial_results(tmp_path: Path) -> None:
    from mcp import types

    from dss_grid.hosting_capacity import hosting_capacity_of, hosting_capacity_sg, sweep
    from dss_grid.mcp_server import build_server

    penetrations = [0.0, 100.0, 200.0]
    serial = {}
    for master in (_MINI, _FEEDER_4160):
        samples = sweep(master, penetrations)
        serial[str(master)] = {
            "hosting_capacity_sg_pct": hosting_capacity_sg(samples),
            "hosting_capacity_of_pct": hosting_capacity_of(samples),
        }

    server = build_server()
    handler = server.request_handlers[types.CallToolRequest]

    async def _call(master: Path, idx: int):
        out_dir = tmp_path / f"out{idx}"
        request = types.CallToolRequest(
            method="tools/call",
            params=types.CallToolRequestParams(
                name="sweep_hosting_capacity",
                arguments={
                    "master_file": str(master),
                    "output_dir": str(out_dir),
                    "penetrations": penetrations,
                },
            ),
        )
        result = await handler(request)
        return master, json.loads(result.root.content[0].text)

    async def _run_all():
        return await asyncio.gather(
            _call(_MINI, 0), _call(_FEEDER_4160, 1), _call(_MINI, 2), _call(_FEEDER_4160, 3)
        )

    results = asyncio.run(_run_all())
    for master, payload in results:
        assert "error" not in payload
        expected = serial[str(master)]
        assert payload["hosting_capacity_sg_pct"] == expected["hosting_capacity_sg_pct"]
        assert payload["hosting_capacity_of_pct"] == expected["hosting_capacity_of_pct"]


def test_unknown_tool_does_not_poison_pool() -> None:
    from mcp import types

    from dss_grid.mcp_server import build_server

    server = build_server()
    handler = server.request_handlers[types.CallToolRequest]

    bad_request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(name="nope", arguments={}),
    )
    result = asyncio.run(handler(bad_request))
    payload = json.loads(result.root.content[0].text)
    assert "error" in payload

    good_request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(name="discover_feeders", arguments={"root": "."}),
    )
    result2 = asyncio.run(handler(good_request))
    payload2 = json.loads(result2.root.content[0].text)
    assert isinstance(payload2, list)


def test_nonexistent_master_file_surfaces_as_error() -> None:
    from mcp import types

    from dss_grid.mcp_server import build_server

    server = build_server()
    handler = server.request_handlers[types.CallToolRequest]

    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(
            name="solve_snapshot",
            arguments={"master_file": "no/such.dss", "output_dir": "no/such/out"},
        ),
    )
    result = asyncio.run(handler(request))
    payload = json.loads(result.root.content[0].text)
    assert "error" in payload

    # The server remains usable after an error.
    request2 = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(name="discover_feeders", arguments={"root": "."}),
    )
    result2 = asyncio.run(handler(request2))
    payload2 = json.loads(result2.root.content[0].text)
    assert isinstance(payload2, list)
