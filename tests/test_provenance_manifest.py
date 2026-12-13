"""PHASE-01 — typed result + provenance layer (``dss_grid.results``)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_manifest_has_full_hash_and_commit(tmp_path: Path) -> None:
    from dss_grid.results import write_manifest

    master = tmp_path / "Master.dss"
    shutil.copy(MINI, master)

    path = write_manifest(tmp_path, command="study", master_file=master, config={"a": 1})
    manifest = json.loads(path.read_text(encoding="utf-8"))

    assert manifest["schema_version"] == "1.1"
    assert manifest["command"] == "study"
    assert manifest["config"] == {"a": 1}
    assert len(manifest["input_files"]) >= 1
    sha = manifest["input_files"][0]["sha256"]
    assert len(sha) == 64
    assert all(c in "0123456789abcdef" for c in sha)
    assert isinstance(manifest["git_commit"], str)
    assert manifest["git_commit"] != ""
    assert isinstance(manifest["git_dirty"], bool)
    assert "git_repo" in manifest


def test_git_commit_resolves_package_tree_not_cwd(tmp_path: Path, monkeypatch) -> None:
    """git_commit/git_dirty resolve against the package tree, not the CWD."""
    from dss_grid import results
    from dss_grid.results import write_manifest

    master = tmp_path / "Master.dss"
    shutil.copy(MINI, master)
    monkeypatch.chdir(tmp_path)  # tmp_path is not a git repository

    path = write_manifest(tmp_path, command="study", master_file=master)
    manifest = json.loads(path.read_text(encoding="utf-8"))

    expected = results.git_commit(cwd=results._package_tree())
    assert manifest["git_commit"] == expected
    if expected != "unknown":
        # Running from a source checkout: the manifest records the dss-grid HEAD.
        assert manifest["git_repo"] is not None
    else:
        assert manifest["git_repo"] is None


def test_study_honors_user_tea_config(tmp_path: Path, monkeypatch) -> None:
    """run_study threads StudyConfig.tea through to the economics — the config
    drop PHASE-04 exists to prevent (discount_rate/fx_vnd_per_usd must change
    both the recorded manifest AND the computed cashflow)."""
    pytest.importorskip("opendssdirect")
    import json

    import dss_grid.reopt_client as reopt_client_mod
    from dss_grid.config import StudyConfig
    from dss_grid.studies import run_study

    class _FakeREoptClient:
        api_key = None
        cache_hits = 0

        def __init__(self, *args, **kwargs) -> None:
            pass

        def solve_many(self, payloads, workers: int = 4) -> list[dict]:
            return [
                {
                    "outputs": {
                        "Financial": {
                            "npv": 1_000_000.0,
                            "initial_capital_costs": 500_000.0,
                        },
                        "PV": {"size_kw": 1000.0, "lcoe_per_kwh": 0.05},
                        "ElectricStorage": {"size_kw": 0.0, "size_kwh": 0.0},
                        "ElectricTariff": {
                            "year_one_bill_before_tax": 100_000.0,
                            "year_one_bill_after_tax": 80_000.0,
                        },
                    }
                }
                for _ in payloads
            ]

    monkeypatch.setattr(reopt_client_mod, "REoptClient", _FakeREoptClient)

    def _run(discount_rate: float, tag: str):
        out = tmp_path / tag
        cfg = StudyConfig(
            project_name="t",
            master_file=MINI,
            output_dir=out,
            tea={
                "scenario": "private-wire",
                "discount_rate": discount_rate,
                "fx_vnd_per_usd": 31_000.0,
            },
        )
        run_study(cfg)
        return out

    out_18 = _run(0.18, "r18")
    manifest = json.loads((out_18 / "tea" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["config"]["discount_rate"] == 0.18
    assert manifest["config"]["fx_vnd_per_usd"] == 31_000.0

    import pandas as pd

    cashflow_18 = pd.read_csv(out_18 / "tea" / "tea_cashflow.csv")["discounted_cashflow_usd"]
    out_10 = _run(0.10, "r10")
    cashflow_10 = pd.read_csv(out_10 / "tea" / "tea_cashflow.csv")["discounted_cashflow_usd"]
    # The computation consumed 0.18, not the packaged default 0.10: the two
    # runs' discounted cashflows must differ.
    assert not cashflow_18.equals(cashflow_10)


def test_dump_result_json_round_trips(tmp_path: Path) -> None:
    from dss_grid.results import dump_result_json

    path = dump_result_json(tmp_path, "snapshot", {"hc_sg_pct": 50.0})
    envelope = json.loads(path.read_text(encoding="utf-8"))

    assert envelope["kind"] == "snapshot"
    assert envelope["result"] == {"hc_sg_pct": 50.0}
    assert envelope["schema_version"] == "1.1"


def test_collect_input_files_includes_siblings(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    (tmp_path / "Master.dss").write_text("Clear\n")
    (tmp_path / "Lines.dss").write_text("! lines\n")
    (tmp_path / "notes.txt").write_text("not a model file\n")

    files = collect_input_files(tmp_path / "Master.dss")

    assert files[0] == tmp_path / "Master.dss"
    assert (tmp_path / "Lines.dss") in files
    assert (tmp_path / "notes.txt") not in files
    assert len(files) == 2


def test_run_study_emits_manifest(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.config import StudyConfig
    from dss_grid.studies import run_study

    cfg = StudyConfig(
        project_name="t",
        master_file=MINI,
        output_dir=tmp_path,
        hca_penetrations_pct=[0.0, 50.0],
    )
    run_study(cfg)

    assert (tmp_path / "manifest.json").exists()
    assert (tmp_path / "hosting_capacity.json").exists()
    assert (tmp_path / "run_meta.json").exists()

    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["command"] == "study"

    hca = json.loads((tmp_path / "hosting_capacity.json").read_text(encoding="utf-8"))
    assert hca["kind"] == "hosting_capacity"
    assert isinstance(hca["result"], list)
    assert len(hca["result"]) > 0
