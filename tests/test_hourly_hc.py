"""Hourly hosting capacity (v3.5.0): S4 scenario rules + the hourly path.

Covers ``profiles.hourly_scenarios`` naming/validation, the ``pv_mult``
backward-compatibility golden, ``pv_mult=0`` placement semantics, the
``hosting_capacity_hourly`` aggregation on ``mini`` and ``ieee13``, and the
``hourly_hca.csv`` writer. Engine-touching cases are ``slow``; the two pure
scenario-builder tests are not.

Measured reference (committed synthetic shapes, ladder
``[0,25,50,100,150,200]``): ``mini`` is clean through 200% at every hour —
night hours place no PV (``pv_mult=0``) and midday load absorbs full PV — so
the overall ICA-SG is 200 with binding hour ``h00`` (lowest index among
ties), while ICA-OF binds midday at 50. Under its ``study.yaml`` bounds,
``ieee13`` binds midday at 25.0 with binding hour ``h10``.

Sweeps pin analysis values, not memoization, except ``test_hca_hourly_cli``,
which runs through a hermetic cache to pin the hourly ``--cache-dir`` wiring.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

from tests._golden import assert_hcsamples_match

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = _FIXTURES / "golden"
MINI = _FIXTURES / "mini" / "Master.dss"
IEEE13 = _FIXTURES / "ieee13" / "Master.dss"
_LADDER = [0.0, 25.0, 50.0, 100.0, 150.0, 200.0]


def test_hourly_scenarios_naming_and_range() -> None:
    from dss_grid.profiles import hourly_scenarios

    scenarios = hourly_scenarios(4)
    assert [s["name"] for s in scenarios] == ["h00", "h01", "h02", "h03"]
    for s in scenarios:
        assert 0.0 <= float(s["load_mult"]) <= 1.0
        assert 0.0 <= float(s["pv_mult"]) <= 1.0


def test_hourly_scenarios_length_mismatch_names_shape() -> None:
    from dss_grid.profiles import hourly_scenarios

    with pytest.raises(ValueError, match="load_shape") as exc:
        hourly_scenarios(24, load_shape=[1.0] * 23)
    assert "23" in str(exc.value) and "24" in str(exc.value)
    with pytest.raises(ValueError, match="pv_shape") as exc2:
        hourly_scenarios(24, pv_shape=[1.0] * 23)
    assert "23" in str(exc2.value) and "24" in str(exc2.value)


def test_sweep_without_pv_mult_matches_golden() -> None:
    """A scenario dict without ``pv_mult`` behaves exactly as before (S4)."""
    from dss_grid.hosting_capacity import sweep

    scenarios = [
        {"name": "peak", "load_mult": 1.0},
        {"name": "min_load", "load_mult": 0.3},
    ]
    results = sweep(MINI, list(_LADDER), scenarios=scenarios)
    golden = json.loads((GOLDEN / "sweep_mini_pre_inplace.json").read_text(encoding="utf-8"))
    assert_hcsamples_match([asdict(s) for s in results], golden)


def test_pv_mult_zero_places_no_pv() -> None:
    """``pv_mult=0`` places no PV: every level matches the base case."""
    from dss_grid.hosting_capacity import sweep

    samples = sweep(
        MINI, [0.0, 100.0], scenarios=[{"name": "peak", "load_mult": 1.0, "pv_mult": 0.0}]
    )
    assert len(samples) == 2
    base, top = samples
    assert top.pv_kw == 0.0
    for field in (
        "n_overvoltages",
        "n_undervoltages",
        "n_xfmr_overloads",
        "n_line_overloads",
        "n_flicker_violations",
        "n_protection_violations",
    ):
        assert getattr(top, field) == getattr(base, field)
    assert top.reverse_flow == base.reverse_flow


@pytest.mark.slow
def test_hourly_mini() -> None:
    from dss_grid.hosting_capacity import hosting_capacity_hourly

    started = time.perf_counter()
    result = hosting_capacity_hourly(MINI, list(_LADDER), n_steps=24)
    elapsed = time.perf_counter() - started
    assert len(result.samples) == 144
    assert result.hc_sg_pct == 200.0
    assert result.by_hour_sg["h00"] == 200.0
    assert result.by_hour_sg["h06"] == 200.0
    assert result.binding_hour == "h00"
    assert result.hc_sg_pct == min(result.by_hour_sg.values())
    assert elapsed < 10.0


@pytest.mark.slow
def test_hourly_overall_is_min_across_hours() -> None:
    """The S4 aggregation: overall HC is the minimum across hours, both envelopes."""
    from dss_grid.criteria import Screen
    from dss_grid.hosting_capacity import hosting_capacity_hourly

    mini = hosting_capacity_hourly(MINI, list(_LADDER), n_steps=24)
    assert mini.hc_sg_pct == min(mini.by_hour_sg.values())
    assert mini.hc_of_pct == min(mini.by_hour_of.values())
    ieee13 = hosting_capacity_hourly(
        IEEE13,
        list(_LADDER),
        n_steps=24,
        screen=Screen(upper_pu=1.06, lower_pu=0.90, transformer_max_pu=1.25, line_max_pu=1.55),
    )
    assert len(ieee13.samples) == 144
    assert ieee13.hc_sg_pct == min(ieee13.by_hour_sg.values())
    assert ieee13.hc_of_pct == min(ieee13.by_hour_of.values())
    assert ieee13.hc_sg_pct == 25.0
    assert ieee13.hc_of_pct == 25.0
    assert ieee13.binding_hour == "h10"


def test_write_hourly_hca_csv_header_and_rows(tmp_path: Path) -> None:
    from dss_grid.hosting_capacity import hosting_capacity_hourly
    from dss_grid.reporting.csv import write_hourly_hca_csv

    result = hosting_capacity_hourly(MINI, [0.0, 100.0], n_steps=4)
    path = write_hourly_hca_csv(tmp_path, result)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "Hour,Load multiplier,PV multiplier,ICA-SG (%),ICA-OF (%)"
    assert len(lines) == 5
    assert [ln.split(",")[0] for ln in lines[1:]] == ["h00", "h01", "h02", "h03"]

@pytest.mark.slow
def test_hca_hourly_cli(tmp_path: Path) -> None:
    """``dss-grid hca mini --hourly`` prints overall HC + binding hour + CSV.

    Runs through the shared solve cache (in ``tmp_path``, so hermetic) to pin
    the ``--cache-dir`` wiring of the hourly path: the sweep cache key covers
    the penetration level and ``pv_mult``, so cached re-runs agree with fresh
    ones (see ``tests/test_inplace_trials.py`` for the key regression test).
    """
    from typer.testing import CliRunner

    from dss_grid.cli import app

    out = tmp_path / "hourly"
    invoked = CliRunner().invoke(
        app,
        [
            "hca",
            str(MINI),
            "--hourly",
            "--cache-dir",
            str(tmp_path / "cache"),
            "--output-dir",
            str(out),
        ],
    )
    assert invoked.exit_code == 0, f"exit {invoked.exit_code}:\n{invoked.output}"
    assert "200%" in invoked.output
    assert "h00" in invoked.output
    hourly_csv = out / "hourly_hca.csv"
    assert hourly_csv.exists()
    rows = hourly_csv.read_text(encoding="utf-8").splitlines()
    assert rows[0] == "Hour,Load multiplier,PV multiplier,ICA-SG (%),ICA-OF (%)"
    assert len(rows) == 25
    assert (out / "hosting_capacity.csv").exists()
