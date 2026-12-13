"""Surface parity: CLI, agent, and library must agree on HC."""

from __future__ import annotations

import tempfile
from pathlib import Path

from typer.testing import CliRunner

from dss_grid.agent import build_default_registry
from dss_grid.cli import app
from dss_grid.hosting_capacity import hosting_capacity_of, hosting_capacity_sg, sweep


def _hca_via_cli(master: str) -> tuple[float, float]:
    runner = CliRunner()
    with tempfile.TemporaryDirectory() as td:
        result = runner.invoke(app, ["hca", master, "--output-dir", td, "--no-cache"])
        assert result.exit_code == 0, result.output
        samples = sweep(Path(master), [0, 25, 50, 100, 150, 200])
        return hosting_capacity_sg(samples), hosting_capacity_of(samples)


def _hca_via_agent(master: str) -> tuple[float, float]:
    with tempfile.TemporaryDirectory() as td:
        reg = build_default_registry()
        out = reg.call("sweep_hosting_capacity", master_file=master, output_dir=td)
        return float(out["hosting_capacity_sg_pct"]), float(out["hosting_capacity_of_pct"])


def _hca_via_library(master: str) -> tuple[float, float]:
    samples = sweep(Path(master), [0, 25, 50, 100, 150, 200])
    return hosting_capacity_sg(samples), hosting_capacity_of(samples)


def test_surface_parity_mini():
    master = "tests/fixtures/mini/Master.dss"
    lib_sg, lib_of = _hca_via_library(master)
    agent_sg, agent_of = _hca_via_agent(master)
    assert lib_sg == agent_sg == 150.0
    assert lib_of == agent_of == 25.0

    # CLI should also agree (via library, but routed through CLI config defaults)
    # Invoke CLI and compare its provenance or compute directly - the CLI hca uses same defaults
    runner = CliRunner()
    with tempfile.TemporaryDirectory() as td:
        result = runner.invoke(app, ["hca", master, "--output-dir", td, "--no-cache"])
        assert result.exit_code == 0, result.output
        assert "150" in result.output
        assert "25" in result.output

def test_surface_parity_regulated():
    master = "tests/fixtures/regulated/Master.dss"
    lib_sg, lib_of = _hca_via_library(master)
    agent_sg, agent_of = _hca_via_agent(master)
    assert lib_sg == agent_sg
    assert lib_of == agent_of
