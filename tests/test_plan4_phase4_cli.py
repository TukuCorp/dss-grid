"""Plan 4, Phase 4 - CLI + report integration."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.reporter import write_html_report, write_study_report


def test_private_wire_csv_readable_by_study_report(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json(timestamp="2026-06-18T12:00:00")
    (tmp_path / "private_wire.csv").write_text(
        "Scenario,Net feeder power (kW),POC bus,Remote PV (kW),Remote BESS (kW),Remote BESS (kWh)\n"
        "baseline,302.0,lv,0.0,0.0,0.0\n"
        "with_private_wire,-150.0,lv,2000.0,500.0,1000.0\n"
    )
    content = write_study_report(tmp_path).read_text()
    assert "Private wire" in content or "private_wire" in content
    assert "baseline" in content


def test_html_report_with_private_wire_csv(tmp_path: Path) -> None:
    (tmp_path / "private_wire.csv").write_text(
        "Scenario,Net feeder power (kW),POC bus,Remote PV (kW),Remote BESS (kW),Remote BESS (kWh)\n"
        "baseline,302.0,lv,0.0,0.0,0.0\n"
        "with_private_wire,-150.0,lv,2000.0,500.0,1000.0\n"
    )
    html_path = write_html_report(tmp_path)
    assert html_path.exists()
    content = html_path.read_text()
    assert "Private wire" in content


def test_private_wire_cli_on_mini(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")
    from typer.testing import CliRunner

    from dss_grid.cli import app

    output_dir = tmp_path / "private-wire"
    result = CliRunner().invoke(
        app,
        [
            "private-wire",
            "tests/fixtures/mini/Master.dss",
            "--poc",
            "lv",
            "--distance-km",
            "10",
            "--remote-pv-kw",
            "500",
            "--output-dir",
            str(output_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (output_dir / "private_wire.csv").exists()
