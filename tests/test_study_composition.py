"""The four opt-in study analyses compose into the study output directory.

``run_study`` runs HCA unconditionally and adds the locational map, the
controls comparison, the smart-inverter comparison, and the stochastic
distribution only when the matching ``run_*`` flag is set. Each flag on its
own must produce its CSV non-empty; all flags off must produce none of them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MINI = Path("tests/fixtures/mini/Master.dss")
LADDER = [0.0, 25.0]


def _run_study(tmp_path: Path, **flags) -> Path:
    from dss_grid.config import StudyConfig
    from dss_grid.studies import run_study

    cfg = StudyConfig(
        project_name="composition",
        master_file=MINI,
        output_dir=tmp_path,
        hca_penetrations_pct=list(LADDER),
        stochastic_trials=3,
        **flags,
    )
    run_study(cfg)
    return tmp_path


def _non_empty(run_dir: Path, name: str) -> Path:
    path = run_dir / name
    assert path.exists(), f"{name} was not written"
    assert path.stat().st_size > 0, f"{name} is empty"
    return path


@pytest.mark.parametrize(
    ("flag", "csvs"),
    [
        ("run_locational", ["locational_hca.csv"]),
        ("run_controls", ["controls_comparison.csv"]),
        ("run_smart_inverter", ["smart_inverter.csv"]),
        ("run_stochastic", ["stochastic_hca.csv", "stochastic.json"]),
    ],
)
def test_each_opt_in_writes_its_outputs(tmp_path: Path, flag: str, csvs: list[str]) -> None:
    run_dir = _run_study(tmp_path, **{flag: True})
    for name in csvs:
        _non_empty(run_dir, name)


def test_all_opt_out_writes_none(tmp_path: Path) -> None:
    run_dir = _run_study(tmp_path)
    for name in (
        "locational_hca.csv",
        "controls_comparison.csv",
        "smart_inverter.csv",
        "stochastic_hca.csv",
        "stochastic.json",
    ):
        assert not (run_dir / name).exists(), f"{name} written with all opt-ins off"


@pytest.mark.slow
def test_all_opt_in_writes_everything(tmp_path: Path) -> None:
    import json

    run_dir = _run_study(
        tmp_path,
        run_locational=True,
        run_controls=True,
        run_smart_inverter=True,
        run_stochastic=True,
    )
    for name in (
        "locational_hca.csv",
        "controls_comparison.csv",
        "smart_inverter.csv",
        "stochastic_hca.csv",
        "stochastic.json",
    ):
        _non_empty(run_dir, name)
    payload = json.loads((run_dir / "stochastic.json").read_text(encoding="utf-8"))
    assert payload["result"]["scenarios"] == [
        {"name": "peak", "load_mult": 1.0},
        {"name": "min_load", "load_mult": 0.3},
    ]
    report = run_dir / "STUDY_REPORT.md"
    assert report.exists()
    assert "## Smart-inverter hosting-capacity uplift" in report.read_text(encoding="utf-8")
