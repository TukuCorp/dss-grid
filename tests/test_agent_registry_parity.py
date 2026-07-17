"""Agent tool-registry parity: 4 -> 14 tools, typed-envelope returns."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"

EXPECTED_TOOL_NAMES = {
    "discover_feeders",
    "solve_snapshot",
    "sweep_hosting_capacity",
    "locational_hc_map",
    "controls_comparison",
    "sensitivity_sweep",
    "run_timeseries",
    "crosscheck_powerflow",
    "private_wire_study",
    "tea_study",
    "write_report",
    "validate_replication",
    "protection_report",
    "stochastic_hc",
    "smart_inverter_hc",
}


def test_registry_has_full_toolset() -> None:
    from dss_grid.agent import build_default_registry

    assert set(build_default_registry().names()) == EXPECTED_TOOL_NAMES
    assert len(EXPECTED_TOOL_NAMES) == 15


def test_registry_schemas_are_wellformed() -> None:
    from dss_grid.agent import build_default_registry

    for schema in build_default_registry().schemas():
        assert schema["name"]
        assert schema["description"]
        input_schema = schema["input_schema"]
        assert input_schema["type"] == "object"
        properties = input_schema.get("properties", {})
        for required_name in input_schema.get("required", []):
            assert required_name in properties


def test_sweep_tool_returns_sg_of_envelope(tmp_path: Path) -> None:
    from dss_grid.agent import _tool_sweep_hosting_capacity

    result = _tool_sweep_hosting_capacity(str(MINI), str(tmp_path), [0.0, 50.0])
    assert "hosting_capacity_pct" in result
    assert "hosting_capacity_sg_pct" in result
    assert "hosting_capacity_of_pct" in result
    assert result["hosting_capacity_pct"] == result["hosting_capacity_sg_pct"]


def test_stochastic_tool_returns_distribution() -> None:
    from dss_grid.agent import _tool_stochastic_hc

    result = _tool_stochastic_hc(str(MINI), [0.0, 50.0], n_trials=3, seed=0)
    assert isinstance(result["p50_pct"], float)
    assert len(result["trial_hc_pct"]) == 3


def test_protection_tool_writes_csv(tmp_path: Path) -> None:
    from dss_grid.agent import _tool_protection_report

    result = _tool_protection_report(str(MINI), str(tmp_path), [0.0, 100.0])
    assert result["n_buses"] > 0
    assert result["n_flagged"] == 0  # no ratings sidecar for the mini fixture
    assert Path(result["csv"]).exists()


def test_validate_replication_tool_self_comparison(tmp_path: Path) -> None:
    from dss_grid.agent import _tool_validate_replication
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    partner_dir = tmp_path / "partner"
    write_snapshot_csvs(partner_dir, analyze_snapshot(MINI))

    result = _tool_validate_replication(str(MINI), str(partner_dir), str(tmp_path / "out"))
    assert result["passed"] is True


def test_controls_comparison_tool_smoke() -> None:
    from dss_grid.agent import _tool_controls_comparison

    result = _tool_controls_comparison(str(MINI))
    assert "hc_with_controls_sg" in result


@pytest.mark.slow
def test_sensitivity_sweep_tool_writes_csv(tmp_path: Path) -> None:
    from dss_grid.agent import _tool_sensitivity_sweep

    result = _tool_sensitivity_sweep(str(MINI), str(tmp_path))
    assert result["n_variations"] == len(result["rows"])
    assert (tmp_path / "sensitivity.csv").exists()


@pytest.mark.slow
def test_run_timeseries_tool_smoke(tmp_path: Path) -> None:
    from dss_grid.agent import _tool_run_timeseries

    result = _tool_run_timeseries(str(MINI), str(tmp_path), n_steps=4)
    assert result["n_steps"] == 4
    assert (tmp_path / "timeseries.csv").exists()


@pytest.mark.slow
def test_crosscheck_powerflow_tool_smoke() -> None:
    pytest.importorskip("pandapower")
    from dss_grid.agent import _tool_crosscheck_powerflow

    result = _tool_crosscheck_powerflow(str(MINI))
    assert result["buses_compared"] > 0
    assert result["n_exceedances"] >= 0


@pytest.mark.slow
def test_smart_inverter_hc_tool_smoke() -> None:
    from dss_grid.agent import _tool_smart_inverter_hc

    result = _tool_smart_inverter_hc(str(MINI))
    assert result["mode"] == "volt-var"
    assert isinstance(result["delta_sg"], float)


@pytest.mark.slow
def test_private_wire_study_tool_smoke(tmp_path: Path) -> None:
    from dss_grid.agent import _tool_private_wire_study

    result = _tool_private_wire_study(
        str(MINI), "mid", distance_km=2.0, remote_pv_kw=50.0, output_dir=str(tmp_path)
    )
    assert isinstance(result["baseline_kw"], float)
    assert isinstance(result["augmented_kw"], float)
