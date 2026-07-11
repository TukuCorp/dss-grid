"""Plan 1 — slide-ready PNG chart export (``write_chart_pngs``).

These run without OpenDSS: they synthesize the run CSVs directly, then exercise
the PNG exporter. The tests skip if the optional ``report`` extra (plotly) or
its static-image backend (kaleido) is not installed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.reporter import write_chart_pngs

pytestmark = pytest.mark.slow


def _make_run(tmp_path: Path) -> Path:
    (tmp_path / "Summary_data.csv").write_text(
        "Total peak time real losses (kW),Total peak time circuit power (kW),"
        "Percentage peak time real losses\n1687.2,17856.2,9.45\n"
    )
    (tmp_path / "peak_voltages.csv").write_text(
        "OpenDSS Value (p.u.),Bus\n0.82,a\n0.95,b\n1.00,c\n"
    )
    (tmp_path / "bus_voltages.csv").write_text(
        "Bus,Distance (km),OpenDSS Value (p.u.)\na,1.2,0.82\nb,0.6,0.95\nc,0.0,1.00\n"
    )
    (tmp_path / "peak_under_voltages.csv").write_text("OpenDSS Value (p.u.),Bus\n0.82,a\n")
    (tmp_path / "peak_over_voltages.csv").write_text("OpenDSS Value (p.u.),Bus\n")
    (tmp_path / "peak_transformer_overloads.csv").write_text(
        "Loading (p.u.),Name,Bus and Phases,kVA,Number of Phases\n1.2,Transformer.t,a,100,3\n"
    )
    (tmp_path / "peak_line_overloads.csv").write_text("Loading (p.u.),Name,Bus1,Bus2\n")
    (tmp_path / "hosting_capacity.csv").write_text(
        "PV penetration (%),Overvoltages,Undervoltages,Transformer overloads,"
        "Line overloads,Total violations,Min p.u. voltage,Max p.u. voltage,Converged\n"
        "0,0,0,1,0,1,0.96,1.00,True\n"
        "100,0,0,0,0,0,0.98,1.00,True\n"
        "400,1,0,1,0,2,1.00,1.07,True\n"
    )
    (tmp_path / "crosscheck.csv").write_text(
        "Bus,OpenDSS p.u.,pandapower p.u.,abs diff\n"
        "a,0.82,0.816,0.004\nb,0.95,0.948,0.002\nc,1.00,1.000,0.0\n"
    )
    return tmp_path


def _require_export() -> None:
    pytest.importorskip("plotly")
    pytest.importorskip("kaleido")


def test_write_chart_pngs_full_run(tmp_path: Path) -> None:
    """A run dir with every CSV yields all six headline PNGs, each non-trivial."""
    _require_export()
    run = _make_run(tmp_path)
    out = tmp_path / "charts"
    pngs = write_chart_pngs(run, out)

    names = {p.name for p in pngs}
    assert names == {
        "voltage_histogram.png",
        "voltage_percentiles.png",
        "distance_scatter.png",
        "violation_summary.png",
        "hosting_capacity.png",
        "crosscheck.png",
    }
    for p in pngs:
        assert p.exists()
        assert p.stat().st_size > 1024  # a real raster, not a stub


def test_write_chart_pngs_skips_absent_csvs(tmp_path: Path) -> None:
    """A crosscheck-only run dir renders just the crosscheck chart, no errors."""
    _require_export()
    (tmp_path / "crosscheck.csv").write_text(
        "Bus,OpenDSS p.u.,pandapower p.u.,abs diff\na,0.82,0.816,0.004\nb,0.95,0.948,0.002\n"
    )
    out = tmp_path / "charts"
    pngs = write_chart_pngs(tmp_path, out)
    assert [p.name for p in pngs] == ["crosscheck.png"]
    assert pngs[0].stat().st_size > 1024


def test_write_chart_pngs_empty_run(tmp_path: Path) -> None:
    """An empty run dir produces no PNGs and does not raise."""
    _require_export()
    pngs = write_chart_pngs(tmp_path, tmp_path / "charts")
    assert pngs == []
