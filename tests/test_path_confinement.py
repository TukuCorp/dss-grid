"""Declared path confinement completeness + behaviour.

``dss-grid mcp --root`` confines every *declared* path argument (parameters
annotated ``PathArg`` in :mod:`dss_grid.agent`) to a directory tree. The
completeness guard below fails when any path-shaped parameter is not declared;
the behavioural tests prove an outside-root argument is rejected with the
``resolves outside the permitted root`` error and never reaches the tool.
"""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
from pathlib import Path
from typing import Any

import pytest

from dss_grid.agent import _path_args_from_signature, build_default_registry
from dss_grid.mcp_server import _escapes_root, build_server, shutdown_all_executors

mcp = pytest.importorskip("mcp")


@pytest.fixture(autouse=True)
def _shutdown_mcp_executors():
    """Each build_server() tracks a dedicated child-process executor; release it."""
    yield
    shutdown_all_executors()


#: Parameters matching the path-name pattern that are deliberately *not*
#: filesystem paths, keyed by ``(tool_name, param_name)`` with the reason as
#: value. Empty: every path-shaped parameter in the registry is a declared
#: ``PathArg``. A future non-path parameter with a path-like name must justify
#: itself here instead of silently escaping confinement.
_NOT_A_PATH: dict[tuple[str, str], str] = {}


def test_path_args_from_signature_basic():
    from dss_grid.agent import _tool_batch_solve, _tool_runs_diff, _tool_smart_inverter_hc

    assert _path_args_from_signature(_tool_batch_solve) == ("root", "output_dir")
    assert _path_args_from_signature(_tool_runs_diff) == ("run_a", "run_b")
    assert _path_args_from_signature(_tool_smart_inverter_hc) == ("master_file",)


def test_schema_neutrality():
    reg = build_default_registry()
    tool = reg._tools["batch_solve"]
    assert tool.schema["properties"]["root"] == {"type": "string"}
    assert "root" in tool.path_args
    assert tool.path_args == ("root", "output_dir")


def test_completeness_guard():
    reg = build_default_registry()
    pattern = re.compile(r"(^|_)(file|dir|path|root|run_[ab]|from_run|runs_root)($|_)")
    offenders = []
    for tool in reg._tools.values():
        for param in tool.schema["properties"]:
            if (
                pattern.search(param)
                and param not in tool.path_args
                and (tool.name, param) not in _NOT_A_PATH
            ):
                offenders.append(f"{tool.name}.{param}")
    assert not offenders, f"unconfined path params: {offenders}"


def _confined_spy_server(tool_names: list[str], calls: list[dict[str, Any]], root: Path):
    """A root-confined server whose tools are spies with the live ``path_args``.

    Rejection happens at the boundary, before dispatch — so the spies prove an
    outside-root call never reaches the tool, without running any analysis.
    """
    from dss_grid.agent import Tool, ToolRegistry

    live = build_default_registry()
    reg = ToolRegistry()
    for name in tool_names:
        real = live._tools[name]

        def _spy(real=real, **kwargs):
            calls.append({"tool": real.name, **kwargs})
            return {"ok": True}

        reg.register(Tool(real.name, real.description, real.schema, _spy, real.path_args))
    return build_server(registry=reg, root=root)


def _call_outside_root(server: Any, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call one tool through the MCP handler; return the decoded JSON payload."""
    from mcp import types

    handler = server.request_handlers[types.CallToolRequest]
    request = types.CallToolRequest(
        method="tools/call",
        params=types.CallToolRequestParams(name=name, arguments=arguments),
    )
    result = asyncio.run(handler(request))
    assert len(result.root.content) == 1
    return json.loads(result.root.content[0].text)


@pytest.mark.parametrize(
    "case",
    ["batch_solve", "discover_feeders", "runs_list", "runs_diff_a", "runs_diff_b", "tea_study"],
)
def test_confinement_rejects_outside_root(tmp_path: Path, case: str) -> None:
    root = tmp_path / "models"
    root.mkdir()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    inside = str(root / "feeder")
    out = str(outside / "feeder")

    tool_by_case = {
        "batch_solve": ("batch_solve", {"root": out, "output_dir": inside}),
        "discover_feeders": ("discover_feeders", {"root": out}),
        "runs_list": ("runs_list", {"runs_root": out}),
        "runs_diff_a": ("runs_diff", {"run_a": out, "run_b": inside}),
        "runs_diff_b": ("runs_diff", {"run_a": inside, "run_b": out}),
        "tea_study": (
            "tea_study",
            {"master_file": str(root / "Master.dss"), "from_run": out},
        ),
    }
    tool_name, arguments = tool_by_case[case]
    calls: list[dict[str, Any]] = []
    server = _confined_spy_server([tool_name], calls, root)
    payload = _call_outside_root(server, tool_name, arguments)
    assert "error" in payload, f"{case}: outside-root call was not rejected: {payload}"
    assert "resolves outside the permitted root" in payload["error"]
    assert calls == [], f"{case}: rejected call still reached the tool: {calls}"


def test_confinement_passthrough_inside_root():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "models"
        root.mkdir()
        reg = build_default_registry()
        tool = reg._tools["solve_snapshot"]
        assert "master_file" in tool.path_args
        assert not _escapes_root(str(root / "feeder/Master.dss"), root.resolve())


def test_root_none_no_confinement():
    reg = build_default_registry()
    server = build_server(registry=reg, root=None)
    shutdown_all_executors()
    assert server is not None
