"""PHASE-01 integrity tests: study.yaml config threading, HCA->TEA chaining,
percent-as-kW hand-off fix, and voltage-base threading through private-wire.

See plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md PHASE-01.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

MINI = Path("tests/fixtures/mini/Master.dss")

pytest.importorskip("opendssdirect")


def test_run_study_threads_bounds_and_scenarios(monkeypatch, tmp_path: Path) -> None:
    import dss_grid.hosting_capacity as hc_mod
    import dss_grid.reporter as reporter_mod
    import dss_grid.solver as solver_mod
    from dss_grid.config import StudyConfig

    recorded_sweep_kwargs: dict = {}
    recorded_analyze_kwargs: dict = {}

    def fake_analyze_snapshot(master_file, **kwargs):
        recorded_analyze_kwargs.update(kwargs)
        return object()

    def fake_sweep(master_file, penetrations_pct, **kwargs):
        recorded_sweep_kwargs.update(kwargs)
        return []

    def fake_write_snapshot_csvs(result_dir, analysis):
        return []

    def fake_write_hca_csv(result_dir, samples):
        return Path(result_dir) / "hosting_capacity.csv"

    def fake_write_study_report(run_dir, **kwargs):
        path = Path(run_dir) / "STUDY_REPORT.md"
        path.write_text("Study Report\n", encoding="utf-8")
        return path

    monkeypatch.setattr(solver_mod, "analyze_snapshot", fake_analyze_snapshot)
    monkeypatch.setattr(hc_mod, "sweep", fake_sweep)
    monkeypatch.setattr(reporter_mod, "write_snapshot_csvs", fake_write_snapshot_csvs)
    monkeypatch.setattr(reporter_mod, "write_hca_csv", fake_write_hca_csv)
    monkeypatch.setattr(reporter_mod, "write_study_report", fake_write_study_report)

    cfg = StudyConfig(
        project_name="t",
        master_file=MINI,
        output_dir=tmp_path,
        voltage={"upper_pu": 1.04, "lower_pu": 0.96},
        loading={"transformer_max_pu": 0.9, "line_max_pu": 0.8},
        scenarios={"scenarios": [{"name": "only", "load_mult": 0.5}]},
    )

    from dss_grid.studies import run_study

    run_study(cfg)

    # The study's bounds reach the sweep inside one Screen (v3.1.0) rather than
    # as four separate keyword arguments.
    screen = recorded_sweep_kwargs["screen"]
    assert screen.upper_pu == 1.04
    assert screen.lower_pu == 0.96
    assert screen.transformer_max_pu == 0.9
    assert screen.line_max_pu == 0.8
    assert recorded_sweep_kwargs["scenarios"] == [{"name": "only", "load_mult": 0.5}]

    assert recorded_analyze_kwargs["upper_pu"] == 1.04
    assert recorded_analyze_kwargs["lower_pu"] == 0.96
    assert recorded_analyze_kwargs["transformer_max_pu"] == 0.9
    assert recorded_analyze_kwargs["line_max_pu"] == 0.8


def test_run_study_chains_tea(monkeypatch, tmp_path: Path) -> None:
    import dss_grid.hosting_capacity as hc_mod
    import dss_grid.reporter as reporter_mod
    import dss_grid.solver as solver_mod
    import dss_grid.studies as studies_mod
    from dss_grid.config import StudyConfig, TEAConfig

    def fake_analyze_snapshot(master_file, **kwargs):
        return object()

    def fake_sweep(master_file, penetrations_pct, **kwargs):
        return []

    def fake_write_snapshot_csvs(result_dir, analysis):
        return []

    def fake_write_hca_csv(result_dir, samples):
        return Path(result_dir) / "hosting_capacity.csv"

    def fake_write_study_report(run_dir, **kwargs):
        path = Path(run_dir) / "STUDY_REPORT.md"
        path.write_text("Study Report\n", encoding="utf-8")
        return path

    recorded_tea_kwargs: dict = {}

    def fake_run_tea_study(master_file, cfg=None, **kwargs):
        recorded_tea_kwargs.update(kwargs)
        return []

    monkeypatch.setattr(solver_mod, "analyze_snapshot", fake_analyze_snapshot)
    monkeypatch.setattr(hc_mod, "sweep", fake_sweep)
    monkeypatch.setattr(reporter_mod, "write_snapshot_csvs", fake_write_snapshot_csvs)
    monkeypatch.setattr(reporter_mod, "write_hca_csv", fake_write_hca_csv)
    monkeypatch.setattr(reporter_mod, "write_study_report", fake_write_study_report)
    monkeypatch.setattr(studies_mod, "run_tea_study", fake_run_tea_study)

    cfg = StudyConfig(
        project_name="t",
        master_file=MINI,
        output_dir=tmp_path,
        tea=TEAConfig(scenario="baseline"),
    )

    studies_mod.run_study(cfg)

    assert recorded_tea_kwargs["from_run"] == tmp_path


def test_read_run_inputs_prefers_pv_kw_column(tmp_path: Path) -> None:
    from dss_grid.tea import read_run_inputs

    csv_text = (
        "PV penetration (%),PV (kW),Total violations\n"
        "0.0,0.0,0\n"
        "50.0,150.0,0\n"
        "100.0,300.0,2\n"
    )
    (tmp_path / "hosting_capacity.csv").write_text(csv_text, encoding="utf-8")

    values = read_run_inputs(tmp_path)
    assert values["hca_cap_kw"] == 150.0


def test_read_run_inputs_legacy_fallback(tmp_path: Path) -> None:
    from dss_grid.tea import read_run_inputs

    csv_text = "PV penetration (%),Total violations\n0.0,0\n50.0,0\n100.0,2\n"
    (tmp_path / "hosting_capacity.csv").write_text(csv_text, encoding="utf-8")

    values = read_run_inputs(tmp_path)
    assert values["hca_cap_kw"] == 50.0


def test_read_run_inputs_private_wire_subdir(tmp_path: Path) -> None:
    from dss_grid.tea import read_run_inputs

    pw_dir = tmp_path / "private-wire"
    pw_dir.mkdir()
    csv_text = (
        "Scenario,Net feeder power (kW),POC bus,Remote PV (kW),Remote BESS (kW),Remote BESS (kWh)\n"
        "baseline,100.0,src,0.0,0.0,0.0\n"
        "with_private_wire,90.0,src,5000.0,1000.0,2000.0\n"
    )
    (pw_dir / "private_wire.csv").write_text(csv_text, encoding="utf-8")

    values = read_run_inputs(tmp_path)
    assert values["remote_pv_kw"] == 5000.0
    assert values["remote_bess_kw"] == 1000.0
    assert values["remote_bess_kwh"] == 2000.0


def test_hcsample_pv_kw_populated() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(MINI, [0.0, 100.0])
    zero = next(s for s in samples if s.penetration_pct == 0.0)
    full = next(s for s in samples if s.penetration_pct == 100.0)

    assert zero.pv_kw == 0.0
    assert full.pv_kw > 0.0
    assert full.losses_kw > 0.0


def test_private_wire_voltage_bases_recorded(tmp_path: Path) -> None:
    from dss_grid.config import PrivateWireConfig
    from dss_grid.studies import run_private_wire_study

    run_private_wire_study(
        MINI,
        PrivateWireConfig(
            point_of_connection="src",
            line_length_km=5.0,
            remote_pv_kw=100.0,
            voltage_bases_kv=[22.0, 0.4],
        ),
        output_dir=tmp_path,
    )

    meta = json.loads((tmp_path / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["voltage_bases_kv"] == [22.0, 0.4]
