"""Declared path confinement completeness + behaviour."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pytest

from dss_grid.agent import _path_args_from_signature, build_default_registry
from dss_grid.mcp_server import _escapes_root, build_server

mcp = pytest.importorskip("mcp")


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
    not_a_path: dict[tuple[str, str], str] = {}
    offenders = []
    for tool in reg._tools.values():
        for param in tool.schema["properties"]:
            if pattern.search(param) and param not in tool.path_args and (tool.name, param) not in not_a_path:
                offenders.append(f"{tool.name}.{param}")
    assert not offenders, f"unconfined path params: {offenders}"


def test_confinement_rejects_outside_root():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "models"
        root.mkdir()
        outside = Path(tmp) / "elsewhere"
        outside.mkdir()
        assert _escapes_root(str(outside / "x.dss"), root) is True
        assert _escapes_root(str(root / "a.dss"), root) is False
        # behavioural: tool declares root as path_arg, outside should be flagged
        reg = build_default_registry()
        tool = reg._tools["batch_solve"]
        assert "root" in tool.path_args
        assert _escapes_root(str(outside), root.resolve())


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
    from dss_grid.mcp_server import shutdown_all_executors

    shutdown_all_executors()
    assert server is not None
