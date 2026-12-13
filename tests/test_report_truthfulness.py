"""What ``dss-grid study`` ran must be what the report says: sub-studies, scenarios, limits."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

import dss_grid
from dss_grid.config import PrivateWireConfig, StudyConfig, TEAConfig, VoltageBounds
from dss_grid.reporter import write_study_report
from dss_grid.studies import run_study, run_tea_study

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_private_wire_subfolder_reaches_report(tmp_path: Path) -> None:
    cfg = StudyConfig(
        master_file=MINI,
        output_dir=tmp_path,
        hca_penetrations_pct=[0.0, 50.0],
        private_wire=PrivateWireConfig(point_of_connection="mid", remote_pv_kw=100.0),
    )
    text = run_study(cfg).read_text(encoding="utf-8")
    assert (tmp_path / "private-wire" / "private_wire.csv").exists()
    assert "| with_private_wire |" in text
    assert "Private wire scenario not yet computed" not in text


def test_tea_subfolder_reaches_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NREL_API_KEY", raising=False)
    run_tea_study(MINI, TEAConfig(), output_dir=tmp_path / "tea")
    text = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "## Techno-economic analysis" in text


def test_report_states_the_scenarios_and_limits_the_study_used(tmp_path: Path) -> None:
    cfg = StudyConfig(
        master_file=MINI,
        output_dir=tmp_path,
        hca_penetrations_pct=[0.0, 50.0],
        voltage=VoltageBounds(upper_pu=1.07, lower_pu=0.93),
    )
    text = run_study(cfg).read_text(encoding="utf-8")
    assert "peak (load_mult=1.0), min_load (load_mult=0.3)" in text
    assert "Minimum-load multiplier: 0.3" in text
    assert "Voltage bounds: 0.93 – 1.07 p.u." in text  # noqa: RUF001


def test_package_version_matches_pyproject() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    declared = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]
    assert dss_grid.__version__ == declared
