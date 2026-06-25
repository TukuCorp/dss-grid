"""Plan 4, Phase 4 - CLI + report integration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dss_grid.reporter import write_html_report, write_study_report


def test_private_wire_csv_readable_by_study_report(tmp_path: Path) -> None:
    meta = {
        "master_file": "test.dss",
        "master_file_sha256_16": "abc",
        "scenarios": [{"name": "peak", "load_mult": 1.0}],
        "voltage_bounds": {"upper_pu": 1.05, "lower_pu": 0.95},
        "loading_bounds": {"transformer_max_pu": 1.0, "line_max_pu": 1.0},
        "voltage_step_pct": 0.03,
        "dss_grid_version": "0.1.0",
        "opendssdirect_version": "0.5",
        "timestamp": "2026-06-18T12:00:00",
    }
    (tmp_path / "run_meta.json").write_text(json.dumps(meta))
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


@pytest.mark.skip(reason="requires opendssdirect and the mini fixture")
def test_private_wire_cli_on_mini() -> None:
    import subprocess

    result = subprocess.run(
        [
            ".venv", "Scripts", "dss-grid", "private-wire",
            "tests/fixtures/mini/Master.dss",
            "--poc", "lv",
            "--distance-km", "10",
            "--remote-pv-kw", "500",
            "--output-dir", "runs/test-private-wire",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert Path("runs/test-private-wire/private_wire.csv").exists()
