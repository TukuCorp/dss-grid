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
