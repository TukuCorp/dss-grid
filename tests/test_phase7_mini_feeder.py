"""Phase 7 — end-to-end coverage on a bundled synthetic feeder.

Unlike the ref-gated tests, these run anywhere (including CI) because the
``tests/fixtures/mini`` feeder ships with the repo. They exercise the real
OpenDSS engine through the whole pipeline: solve -> CSVs -> HCA sweep ->
report -> pandapower cross-check.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"

pytest.importorskip("opendssdirect")


def test_mini_solves_and_writes_csvs(tmp_path: Path) -> None:
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    a = analyze_snapshot(MINI)
    assert a.result.converged
    assert a.result.total_power_kw > 0
    # src, mid, lv buses present and energized.
    buses = {name for _, name in a.bus_voltages}
    assert {"src", "mid", "lv"} <= buses
    written = write_snapshot_csvs(tmp_path, a)
    assert (tmp_path / "peak_voltages.csv") in written
    assert (tmp_path / "bus_voltages.csv").exists()


def test_mini_hca_sweep_runs() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(MINI, [0, 100, 300])
    assert len(samples) == 3
    assert all(s.converged for s in samples)
    assert all(s.scenario == "peak" for s in samples)
    # Synthesized PV at the load bus lifts the minimum voltage as it grows.
    assert samples[-1].min_pu_voltage >= samples[0].min_pu_voltage


def test_mini_report(tmp_path: Path) -> None:
    pytest.importorskip("plotly")
    from dss_grid.reporter import write_html_report, write_markdown_report, write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    write_snapshot_csvs(tmp_path, analyze_snapshot(MINI))
    assert write_html_report(tmp_path).exists()
    assert write_markdown_report(tmp_path).exists()


def test_mini_crosscheck_agrees() -> None:
    pytest.importorskip("pandapower")
    from dss_grid.crosscheck import solve_pandapower

    result = solve_pandapower(MINI)
    assert result.converged
    assert result.max_abs_diff < 0.005, result.exceedances(0.005)
