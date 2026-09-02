"""PHASE-03 locational parity (v2.2.0).

The per-bus locational path must honour the same criteria bounds and the same
operating scenarios as ``dss-grid hca``: bounds reach the search (a tightened
bound must actually move the answer) and ``scenarios=None`` resolves to
peak(1.0) + min_load(0.3), so a bus's reported HC is its *binding* scenario's
value rather than the peak-load-only number.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

from dss_grid.criteria import Screen

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
BRANCHED = _FIXTURES / "branched" / "Master.dss"
MINI = _FIXTURES / "mini" / "Master.dss"

_PEAK_ONLY = [{"name": "peak", "load_mult": 1.0}]
_BOTH = [
    {"name": "peak", "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
]


def _bus_params(bus: str) -> tuple[float, int]:
    """Return ``(kv, phases)`` as ``candidate_buses`` discovers them.

    Tests must use the same ``kv`` the hca-map path uses (the bus's
    line-to-ground kVBase, e.g. 0.231 for a 0.4 kV L-L bus) — a hand-picked
    line-to-line kv would place the trial PVSystem at a different operating
    point and measure a different capacity.
    """
    from dss_grid.hosting_capacity import candidate_buses

    params = {b: (kv, ph) for b, kv, ph in candidate_buses(BRANCHED)}
    return params[bus]


@pytest.mark.slow
def test_exact_hc_peak_only_on_branched_lv_b() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    kv, phases = _bus_params("lv_b")
    hc = exact_hosting_capacity(
        BRANCHED, "lv_b", kv, phases, hi=6000.0, tol_kva=10.0, scenarios=_PEAK_ONLY
    )
    assert 480.0 <= hc <= 500.0


@pytest.mark.slow
def test_exact_hc_both_scenarios_binds_lower() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    kv, phases = _bus_params("lv_b")
    peak_only = exact_hosting_capacity(
        BRANCHED, "lv_b", kv, phases, hi=6000.0, tol_kva=10.0, scenarios=_PEAK_ONLY
    )
    both = exact_hosting_capacity(
        BRANCHED, "lv_b", kv, phases, hi=6000.0, tol_kva=10.0, scenarios=_BOTH
    )
    assert 405.0 <= both <= 425.0
    assert both < peak_only


@pytest.mark.slow
def test_locational_default_scenarios_bind_lower_than_peak_only() -> None:
    from dss_grid.hosting_capacity import locational_hosting_capacity

    results = locational_hosting_capacity(BRANCHED, max_workers=2)
    by_bus = {r.bus: r.hc_kva for r in results}
    assert by_bus["end_b"] < by_bus["end_a"]

    peak_only_results = locational_hosting_capacity(
        BRANCHED, max_workers=2, scenarios=_PEAK_ONLY
    )
    peak_by_bus = {r.bus: r.hc_kva for r in peak_only_results}
    # min_load binds several buses lower than their peak-only value.
    assert peak_by_bus["end_b"] > by_bus["end_b"]
    assert peak_by_bus["lv_b"] > by_bus["lv_b"]


@pytest.mark.slow
def test_exact_hc_tightened_upper_bound_reaches_the_search() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    kv, phases = _bus_params("end_b")  # end_b binds on overvoltage
    standard = exact_hosting_capacity(
        BRANCHED, "end_b", kv, phases, hi=6000.0, tol_kva=10.0, scenarios=_PEAK_ONLY
    )
    tightened = exact_hosting_capacity(
        BRANCHED,
        "end_b",
        kv,
        phases,
        hi=6000.0,
        tol_kva=10.0,
        scenarios=_PEAK_ONLY,
        screen=Screen.defaults().merged(upper_pu=1.03),
    )
    assert tightened < standard


def test_locational_criteria_registry() -> None:
    from dss_grid import criteria

    assert criteria.LOCATIONAL_CRITERIA == (
        "overvoltage",
        "undervoltage",
        "xfmr_overload",
        "line_overload",
        "reverse_flow",
        "flicker",
    )
    with pytest.raises(KeyError):
        criteria.validate_subset(("overvoltage", "not-a-criterion"))


@pytest.mark.slow
def test_hca_map_records_provenance(tmp_path: Path) -> None:
    import json
    import shutil

    from typer.testing import CliRunner

    from dss_grid import criteria
    from dss_grid.cli import app

    # hca-map discovers leaf feeders two levels down (Master.dss + a leaf
    # marker sibling such as Loads.dss); copy the fixture directory and add
    # the marker (the inline-defined branched fixture ships without one).
    feeder_dir = tmp_path / "station" / "branched"
    shutil.copytree(BRANCHED.parent, feeder_dir)
    (feeder_dir / "Loads.dss").write_text("! empty marker for discovery\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        app, ["hca-map", str(tmp_path), "--output-dir", str(tmp_path / "run")]
    )
    assert result.exit_code == 0, result.output
    manifest = json.loads((tmp_path / "run" / "manifest.json").read_text())
    config = manifest["config"]
    assert config["criteria_evaluated"] == list(criteria.LOCATIONAL_CRITERIA)
    scenario_names = {s["name"] for s in config["scenarios"]}
    assert {"peak", "min_load"} <= scenario_names


def test_cli_config_flag_beats_builtin_default(tmp_path: Path) -> None:
    """`dss-grid hca --config examples/study.yaml` takes the YAML ladder."""
    import json as _json

    from typer.testing import CliRunner

    from dss_grid.cli import app

    study_yaml = Path("examples/study.yaml")
    if not study_yaml.exists():
        pytest.skip("examples/study.yaml not present")

    import yaml as _yaml

    cfg = _yaml.safe_load(study_yaml.read_text(encoding="utf-8"))
    expected_ladder = [float(x) for x in cfg["hca_penetrations_pct"]]

    runner = CliRunner()
    result = runner.invoke(
        app,
        ["hca", str(MINI), "--config", str(study_yaml), "--output-dir", str(tmp_path), "--no-cache"],
    )
    assert result.exit_code == 0, result.output
    import csv

    with open(tmp_path / "hosting_capacity.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    ladder_in_csv = sorted({float(r["PV penetration (%)"]) for r in rows})
    assert ladder_in_csv == sorted(expected_ladder)
    # And the explicit flag still beats the config.
    result2 = runner.invoke(
        app,
        ["hca", str(MINI), "--config", str(study_yaml), "--sweep", "0,50",
         "--output-dir", str(tmp_path), "--no-cache"],
    )
    assert result2.exit_code == 0, result2.output
    manifest = _json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["config"]["sweep"] == [0.0, 50.0]


def test_run_study_composes_enabled_analyses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``run_study`` writes controls.csv only when ``run_controls: true``."""
    from dss_grid import studies
    from dss_grid.config import StudyConfig

    def fake_sweep(*args, **kwargs):
        from dss_grid.hosting_capacity import HCSample

        return [
            HCSample(
                penetration_pct=0.0,
                scenario="peak",
                n_overvoltages=0,
                n_undervoltages=0,
                n_xfmr_overloads=0,
                n_line_overloads=0,
                reverse_flow=False,
                min_pu_voltage=1.0,
                max_pu_voltage=1.0,
                converged=True,
            )
        ]

    monkeypatch.setattr("dss_grid.hosting_capacity.sweep", fake_sweep)

    base = dict(master_file=MINI, output_dir=tmp_path / "study")
    studies.run_study(StudyConfig(**base))
    assert not (tmp_path / "study" / "controls_comparison.csv").exists()

    studies.run_study(StudyConfig(**base, run_controls=True))
    assert (tmp_path / "study" / "controls_comparison.csv").exists()
