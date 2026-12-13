"""Monte-Carlo PV-siting hosting-capacity distribution (P10/P50/P90).

Most tests here run real OpenDSS solves across many trials/levels and are
marked ``slow`` individually; ``test_stochastic_determinism`` stays a fast,
low-trial, unmarked test so the default (``-m "not slow"``) tier still
exercises this module.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_stochastic_determinism() -> None:
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    first = stochastic_hosting_capacity(MINI, [0.0, 50.0], n_trials=4, seed=0)
    second = stochastic_hosting_capacity(MINI, [0.0, 50.0], n_trials=4, seed=0)
    assert first.trial_hc_pct == second.trial_hc_pct
    assert first.p50_pct == second.p50_pct


def test_stochastic_records_criteria_evaluated() -> None:
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    result = stochastic_hosting_capacity(MINI, [0.0, 50.0], n_trials=3, seed=0)
    assert result.criteria_evaluated == [
        "overvoltage",
        "undervoltage",
        "xfmr_overload",
        "line_overload",
        "reverse_flow",
    ]


@pytest.mark.slow
def test_stochastic_now_counts_reverse_flow() -> None:
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    # reverse flow binds at 100% on the mini feeder and is now part of the
    # stochastic criteria set, so every trial's HC is capped below 100.
    result = stochastic_hosting_capacity(MINI, [0.0, 100.0, 200.0], n_trials=5, seed=0)
    assert all(hc <= 50.0 for hc in result.trial_hc_pct)


@pytest.mark.slow
def test_stochastic_percentiles_ordered() -> None:
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    ladder = [0.0, 25.0, 50.0, 100.0]
    result = stochastic_hosting_capacity(MINI, ladder, n_trials=20, seed=1)
    assert result.p10_pct <= result.p50_pct <= result.p90_pct
    assert all(v in set(ladder) for v in result.trial_hc_pct)


@pytest.mark.slow
def test_stochastic_uses_cache(tmp_path) -> None:
    from dss_grid.hosting_capacity import stochastic_hosting_capacity
    from dss_grid.solve_cache import SolveCache

    cache = SolveCache(tmp_path)
    result = stochastic_hosting_capacity(MINI, [0.0, 50.0], n_trials=6, seed=2, cache=cache)
    assert len(result.trial_hc_pct) == 6
    # The cache directory now holds at least one persisted solve summary.
    assert any(tmp_path.iterdir())
    # Re-running with the same seed and a warmed cache reproduces the same result.
    repeated = stochastic_hosting_capacity(MINI, [0.0, 50.0], n_trials=6, seed=2, cache=cache)
    assert repeated.trial_hc_pct == result.trial_hc_pct


@pytest.mark.slow
def test_stochastic_writes_json(tmp_path) -> None:
    import json
    from dataclasses import asdict

    from dss_grid.hosting_capacity import stochastic_hosting_capacity
    from dss_grid.results import dump_result_json

    result = stochastic_hosting_capacity(MINI, [0.0, 50.0], n_trials=3, seed=0)
    path = dump_result_json(tmp_path, "stochastic", asdict(result))
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload["result"]["p50_pct"], float)


@pytest.mark.slow
def test_stochastic_cli_writes_artifacts(tmp_path) -> None:
    from typer.testing import CliRunner

    from dss_grid.cli import app

    runner = CliRunner()
    output_dir = tmp_path / "stochastic"
    cache_dir = tmp_path / "cache"
    result = runner.invoke(
        app,
        [
            "stochastic",
            str(MINI),
            "--sweep",
            "0,50",
            "--n-trials",
            "5",
            "--seed",
            "0",
            "--cache-dir",
            str(cache_dir),
            "--output-dir",
            str(output_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (output_dir / "stochastic_hca.csv").exists()
    assert (output_dir / "stochastic.json").exists()
    assert (output_dir / "manifest.json").exists()
