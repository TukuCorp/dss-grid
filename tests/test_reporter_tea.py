from pathlib import Path

from dss_grid.reporter import write_html_report


def test_report_includes_tea_figures(tmp_path: Path) -> None:
    (tmp_path / "tea_results.csv").write_text(
        "scenario,npv_usd\nbaseline,0\nrooftop,100000\n", encoding="utf-8"
    )
    (tmp_path / "tea_sweep.csv").write_text(
        "distance_km,npv_usd\n1,100\n10,-100\n", encoding="utf-8"
    )
    html = write_html_report(tmp_path).read_text(encoding="utf-8")
    assert "TEA scenario comparison" in html
    assert "breakeven distance" in html
