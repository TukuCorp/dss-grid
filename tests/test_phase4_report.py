"""Phase 4 — Plotly HTML dashboard + markdown narrative.

These run without OpenDSS: they synthesize the run CSVs directly, then exercise
the reporters. The HTML test skips if the optional ``report`` extra (plotly) is
not installed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.reporter import _binding_from_rows, _narrative, write_markdown_report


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
    return tmp_path


def test_narrative_violating_with_hosting_zero() -> None:
    txt = _narrative(31, 0, 15, 4, 0.82, 1.0, 0.0, use_llm=False)
    assert "violates" in txt
    assert "31 undervoltage" in txt
    assert "0%" in txt


def test_narrative_clean() -> None:
    txt = _narrative(0, 0, 0, 0, 0.99, 1.01, 100, use_llm=False)
    assert "meets all" in txt
    assert "100%" in txt


def test_binding_from_rows_compares_by_penetration_not_row_order() -> None:
    # Rows are scenario-major (all "peak" rows, then all "min_load" rows), as
    # written by write_hca_csv() from a sweep(). "min_load" undervoltage at 0%
    # penetration is the true binding criterion even though its row index (3)
    # is later than the "peak" overvoltage's row index (2) at 100%.
    rows = [
        {"PV penetration (%)": 0, "Scenario": "peak", "Overvoltages": 0, "Undervoltages": 0},
        {"PV penetration (%)": 50, "Scenario": "peak", "Overvoltages": 0, "Undervoltages": 0},
        {"PV penetration (%)": 100, "Scenario": "peak", "Overvoltages": 2, "Undervoltages": 0},
        {"PV penetration (%)": 0, "Scenario": "min_load", "Overvoltages": 0, "Undervoltages": 5},
        {"PV penetration (%)": 50, "Scenario": "min_load", "Overvoltages": 0, "Undervoltages": 0},
        {"PV penetration (%)": 100, "Scenario": "min_load", "Overvoltages": 0, "Undervoltages": 0},
    ]
    assert _binding_from_rows(rows) == "undervoltage"


def test_binding_from_rows_none_when_no_violations() -> None:
    rows = [
        {"PV penetration (%)": 0, "Scenario": "peak"},
        {"PV penetration (%)": 100, "Scenario": "peak"},
    ]
    assert _binding_from_rows(rows) == "none"


def test_write_markdown_report(tmp_path: Path) -> None:
    run = _make_run(tmp_path)
    out = write_markdown_report(run, use_llm=False)
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "Real losses | 1687.2 kW (9.45%)" in text
    assert "Undervoltage buses | 1" in text
    # Corrected conservative aggregation (v2.0.0): the synthetic ladder's 0%
    # row already violates (transformer overload), so the clean-prefix walk
    # yields HC = 0 even though the 100% row is clean (the old max(clean)
    # formula reported 100).
    assert "Hosting capacity: 0%" in text
    assert "## Interpretation" in text


def test_write_html_report(tmp_path: Path) -> None:
    pytest.importorskip("plotly")
    from dss_grid.reporter import write_html_report

    run = _make_run(tmp_path)
    out = write_html_report(run)
    assert out.exists()
    html = out.read_text(encoding="utf-8")
    assert "<html" in html.lower()
    assert "plotly" in html.lower()  # CDN script or div
    assert "Hosting capacity" in html or "violations vs PV" in html
