"""Candidate 4 step 1: typed HCA bundle behind the RunArtifacts seam.

CSV becomes an adapter: put_hca writes JSON (truth) + CSV (rendering) from
one sample list; get_hca reads JSON only. Headline logic must never derive
numbers from a DataFrame again.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from dss_grid.hosting_capacity.sweep import HCSample
from dss_grid.run_artifacts import RunArtifacts


def _samples() -> list[HCSample]:
    return [
        HCSample(
            penetration_pct=0.0,
            scenario="peak",
            n_overvoltages=0,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=0.98,
            max_pu_voltage=1.0,
            converged=True,
            pv_kw=0.0,
        ),
        HCSample(
            penetration_pct=50.0,
            scenario="peak",
            n_overvoltages=1,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=0.98,
            max_pu_voltage=1.06,
            converged=True,
            pv_kw=100.0,
        ),
    ]


def test_put_hca_writes_json_and_csv(tmp_path: Path) -> None:
    art = RunArtifacts(tmp_path)
    csv_path = art.put_hca(_samples())
    assert csv_path == tmp_path / "hosting_capacity.csv"
    assert (tmp_path / "hosting_capacity.csv").exists()
    envelope = json.loads((tmp_path / "hosting_capacity.json").read_text(encoding="utf-8"))
    assert envelope["kind"] == "hosting_capacity"
    assert len(envelope["result"]) == 2
    assert envelope["result"][0]["scenario"] == "peak"


def test_put_hca_csv_matches_legacy_writer(tmp_path: Path) -> None:
    """Adapter neutrality: put_hca's CSV bytes equal write_hca_csv's bytes."""
    from dss_grid.reporting.csv import write_hca_csv

    samples = _samples()
    art = RunArtifacts(tmp_path)
    art.put_hca(samples)
    legacy_dir = tmp_path / "legacy"
    legacy_dir.mkdir()
    write_hca_csv(legacy_dir, samples)
    assert (tmp_path / "hosting_capacity.csv").read_bytes() == (
        legacy_dir / "hosting_capacity.csv"
    ).read_bytes()


def test_get_hca_summary_matches_aggregate(tmp_path: Path) -> None:
    from dss_grid.hosting_capacity.aggregate import (
        binding_criterion_of,
        binding_criterion_sg,
        binding_scenario,
        hosting_capacity_kw,
        hosting_capacity_of,
        hosting_capacity_of_by_scenario,
        hosting_capacity_sg,
        hosting_capacity_sg_by_scenario,
    )

    samples = _samples()
    RunArtifacts(tmp_path).put_hca(samples)
    bundle = RunArtifacts(tmp_path).get_hca()
    assert bundle is not None
    assert bundle.summary.hc_sg_pct == hosting_capacity_sg(samples)
    assert bundle.summary.hc_of_pct == hosting_capacity_of(samples)
    assert bundle.summary.hc_sg_by_scenario == hosting_capacity_sg_by_scenario(samples)
    assert bundle.summary.hc_of_by_scenario == hosting_capacity_of_by_scenario(samples)
    assert bundle.summary.binding_sg == binding_criterion_sg(samples)
    assert bundle.summary.binding_of == binding_criterion_of(samples)
    assert bundle.summary.binding_scenario == binding_scenario(samples)
    assert bundle.summary.hc_sg_kw == hosting_capacity_kw(samples)


def test_get_hca_none_when_never_ran(tmp_path: Path) -> None:
    assert RunArtifacts(tmp_path).get_hca() is None


def test_bundle_from_empty_samples() -> None:
    """An empty sweep (e.g. a monkeypatched one) still yields a zero summary."""
    from dss_grid.run_artifacts import HcaBundle

    summary = HcaBundle.from_samples([]).summary
    assert summary.hc_sg_pct == 0.0
    assert summary.hc_of_pct == 0.0
    assert summary.hc_sg_by_scenario == {}
    assert summary.binding_sg == "none"
    assert summary.binding_of == "none"
    assert summary.binding_scenario == "n/a"
    assert summary.hc_sg_kw == 0.0


def test_get_hca_none_on_corrupt_json(tmp_path: Path) -> None:
    (tmp_path / "hosting_capacity.json").write_text("{not json", encoding="utf-8")
    assert RunArtifacts(tmp_path).get_hca() is None


def test_hcarun_persists_typed_envelope(tmp_path: Path) -> None:
    """HcaRun.execute writes hosting_capacity.json; its numbers come from it."""
    import pytest as _pytest

    _pytest.importorskip("opendssdirect")

    from dss_grid.runs import HcaRun

    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    run = HcaRun(
        master_file=mini, output_dir=tmp_path, penetrations_pct=[0.0, 50.0]
    ).execute()
    bundle = RunArtifacts(tmp_path).get_hca()
    assert bundle is not None, "HcaRun.execute wrote no typed HCA envelope"
    assert run.hc_sg_pct == bundle.summary.hc_sg_pct
    assert run.hc_of_pct == bundle.summary.hc_of_pct
    assert run.binding_criterion_sg == bundle.summary.binding_sg
    assert run.binding_criterion_of == bundle.summary.binding_of


def test_hourly_cli_path_persists_typed_envelope(tmp_path: Path, monkeypatch) -> None:
    """_run_hca_hourly writes hosting_capacity.json, not just the CSV adapter."""
    from types import SimpleNamespace

    import dss_grid.hosting_capacity as hc_mod
    from dss_grid.cli import _run_hca_hourly

    fake_result = SimpleNamespace(
        samples=_samples(),
        scenarios=[{"name": "h00", "load_mult": 1.0, "pv_mult": 1.0}],
        hc_sg_pct=0.0,
        hc_of_pct=0.0,
        by_hour_sg={},
        by_hour_of={},
    )
    monkeypatch.setattr(
        hc_mod, "hosting_capacity_hourly", lambda *_a, **_k: fake_result
    )

    console = SimpleNamespace(print=lambda *_a, **_k: None)
    master = tmp_path / "Master.dss"
    master.write_text("", encoding="utf-8")
    out = tmp_path / "run"
    _run_hca_hourly(
        console,
        master_file=master,
        output_dir=out,
        penetrations=[0.0, 50.0],
        screen=SimpleNamespace(as_cache_params=lambda: {}),
        n_steps=24,
        load_profile=None,
        pv_profile=None,
        cache=None,
        study_config_path=None,
    )
    bundle = RunArtifacts(out).get_hca()
    assert bundle is not None, "hourly CLI path wrote no typed HCA envelope"
    assert bundle.summary.hc_sg_pct == 0.0  # synthetic 50% sample violates
    assert (out / "hosting_capacity.csv").exists()


def test_reported_hc_equals_hcarun_hc_without_csv(tmp_path: Path) -> None:
    """Reported HC equals HcaRun HC — even when the CSV adapter is gone.

    This is the correctness bug candidate 4 exists to close: headlines must
    come from the typed envelope, never from CSV strings.
    """
    import pytest as _pytest

    _pytest.importorskip("opendssdirect")

    from dss_grid.reporting.narrative import write_markdown_report
    from dss_grid.reporting.study import write_study_report
    from dss_grid.runs import HcaRun

    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    run = HcaRun(
        master_file=mini, output_dir=tmp_path, penetrations_pct=[0.0, 50.0]
    ).execute()
    assert run.hc_sg_pct > 0, "ladder must yield a nonzero HC for this test"
    (tmp_path / "hosting_capacity.csv").unlink()

    study = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert f"is {run.hc_sg_pct:g}% overall" in study
    assert run.binding_criterion_sg in study

    narrative = write_markdown_report(tmp_path).read_text(encoding="utf-8")
    assert f"{run.hc_sg_pct:g}%" in narrative


def test_reported_hc_ignores_divergent_csv(tmp_path: Path) -> None:
    """A tampered CSV must not move the reported headline off the typed truth."""
    import pytest as _pytest

    _pytest.importorskip("opendssdirect")

    from dss_grid.reporting.study import write_study_report
    from dss_grid.runs import HcaRun

    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    run = HcaRun(
        master_file=mini, output_dir=tmp_path, penetrations_pct=[0.0, 50.0]
    ).execute()
    assert run.hc_sg_pct > 0, "ladder must yield a nonzero HC for this test"

    csv_path = tmp_path / "hosting_capacity.csv"
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    header, rows = lines[0], lines[1:]
    # Poison every data row: a violation at every level, so a CSV-derived
    # overall HC would collapse to 0%.
    cols = header.split(",")
    poisoned = []
    for row in rows:
        cells = row.split(",")
        for col in ("Overvoltages", "Undervoltages", "Transformer overloads", "Line overloads"):
            cells[cols.index(col)] = "99"
        poisoned.append(",".join(cells))
    csv_path.write_text("\n".join([header, *poisoned]) + "\n", encoding="utf-8")

    study = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert f"is {run.hc_sg_pct:g}% overall" in study


def test_deleting_json_kills_headlines(tmp_path: Path) -> None:
    """Deletion test for the seam: JSON is the interface, CSV the adapter.

    Deleting hosting_capacity.json must move the headlines (the typed seam is
    alive); deleting the CSV must not (the CSV is dead for headlines).
    """
    import pytest as _pytest

    _pytest.importorskip("opendssdirect")

    from dss_grid.reporting.study import write_study_report
    from dss_grid.runs import HcaRun

    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    run = HcaRun(
        master_file=mini, output_dir=tmp_path, penetrations_pct=[0.0, 50.0]
    ).execute()
    assert run.hc_sg_pct > 0, "ladder must yield a nonzero HC for this test"
    headline = f"is {run.hc_sg_pct:g}% overall"

    full = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert headline in full

    (tmp_path / "hosting_capacity.json").unlink()
    without_json = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert headline not in without_json


def test_registry_agrees_with_bundle(tmp_path: Path) -> None:
    from dss_grid.runs_registry import _hc_from_result_samples

    samples = _samples()
    RunArtifacts(tmp_path).put_hca(samples)
    bundle = RunArtifacts(tmp_path).get_hca()
    assert bundle is not None
    envelope = json.loads((tmp_path / "hosting_capacity.json").read_text(encoding="utf-8"))
    sg, of_ = _hc_from_result_samples(envelope["result"])
    assert sg == bundle.summary.hc_sg_pct
    assert of_ == bundle.summary.hc_of_pct
    # asdict shape is what the registry reads
    assert envelope["result"][0] == asdict(samples[0])
