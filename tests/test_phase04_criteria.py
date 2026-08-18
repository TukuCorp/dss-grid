"""PHASE-04 one-registry tests (v1.24.0).

Every criteria-evaluating path must derive its criteria set from
``dss_grid.criteria`` (``QSTS_CRITERIA`` / ``STOCHASTIC_CRITERIA``) and record
``criteria_evaluated`` in its output, and ``criteria.py`` must stay engine-free
(import-isolation check). This pins the registry contract, the QSTS golden
(value-preservation after the criteria-driven rewrite), and the CLI/report
rendering of the recorded set.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINI = _FIXTURES / "mini" / "Master.dss"
_TIMESERIES_GOLDEN = _FIXTURES / "golden" / "timeseries_mini_qsts.json"

_FIVE = ("overvoltage", "undervoltage", "xfmr_overload", "line_overload", "reverse_flow")


def test_criteria_subsets_are_exact() -> None:
    from dss_grid.criteria import QSTS_CRITERIA, STOCHASTIC_CRITERIA

    assert QSTS_CRITERIA == _FIVE
    assert STOCHASTIC_CRITERIA == _FIVE


def test_validate_subset_rejects_unknown() -> None:
    from dss_grid.criteria import validate_subset

    with pytest.raises(KeyError, match="nope"):
        validate_subset(("overvoltage", "nope"))


def test_stochastic_criteria_reexported_from_hosting_capacity() -> None:
    from dss_grid import criteria as c
    from dss_grid.hosting_capacity import STOCHASTIC_CRITERIA as hc

    assert hc is c.STOCHASTIC_CRITERIA


def test_criteria_module_is_engine_free() -> None:
    """CON-001: importing criteria must not pull in opendssdirect or pandas."""
    code = (
        "import dss_grid.criteria, sys; "
        "assert 'opendssdirect' not in sys.modules, 'opendssdirect loaded'; "
        "assert 'pandas' not in sys.modules, 'pandas loaded'; print('ok')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert proc.returncode == 0, proc.stderr
    assert "ok" in proc.stdout


def test_solve_timeseries_matches_golden() -> None:
    pytest.importorskip("opendssdirect")

    from dss_grid.solver import solve_timeseries
    from tests._golden import assert_timeseries_match

    golden = json.loads(_TIMESERIES_GOLDEN.read_text(encoding="utf-8"))
    results = solve_timeseries(MINI, n_steps=4)
    # rel=1e-8, not the 1e-9 S1 default: total_power_kw (~90 kW) drifts
    # ~1.2e-9 relative across platforms (Windows-vs-Linux CI), just over 1e-9.
    assert_timeseries_match([asdict(r) for r in results], golden, rel=1e-8)


def test_timeseries_cli_records_criteria_evaluated(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")

    from typer.testing import CliRunner

    from dss_grid.cli import app

    out = tmp_path / "ts"
    result = CliRunner().invoke(
        app, ["timeseries", str(MINI), "--n-steps", "4", "--output-dir", str(out)]
    )
    assert result.exit_code == 0, result.output

    manifest = json.loads((out / "manifest.json").read_text())
    assert list(manifest["config"]["criteria_evaluated"]) == list(_FIVE)

    ts_json = json.loads((out / "timeseries.json").read_text())
    payload = ts_json["result"]
    assert list(payload["criteria_evaluated"]) == list(_FIVE)
    assert len(payload["steps"]) == 4


def test_study_report_renders_qsts_criteria(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")

    from dss_grid import criteria
    from dss_grid.reporter import write_study_report
    from dss_grid.reporting.csv import write_timeseries_csv
    from dss_grid.results import write_manifest
    from dss_grid.solver import solve_timeseries

    write_manifest(
        tmp_path,
        command="timeseries",
        master_file=MINI,
        config={"criteria_evaluated": list(criteria.QSTS_CRITERIA)},
    )
    write_timeseries_csv(tmp_path, solve_timeseries(MINI, n_steps=4))
    content = write_study_report(tmp_path).read_text()
    assert (
        "Criteria evaluated per step: line_overload, overvoltage, reverse_flow, "
        "undervoltage, xfmr_overload."
    ) in content
