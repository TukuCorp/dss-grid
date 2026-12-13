"""One module owns the run directory's shape.

Before ``RunArtifacts``, ~23 filenames and their column layouts were known
independently by six modules: ``_read_run_csvs`` hard-coded 18, ``study.py``
built five more paths by hand, ``runs_registry`` knew three, and the writers
in ``reporting/csv.py`` spelled them out a third time. Renaming an artifact was
six edits with no error at import time -- the readers just stopped finding it.

These tests pin the declaration and the one rule that keeps it honest: no
module outside ``run_artifacts`` may spell a run artifact's file name.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from dss_grid.run_artifacts import ARTIFACTS, TABLE_KINDS, RunArtifacts, UnknownArtifact

SRC = Path(__file__).resolve().parent.parent / "src" / "dss_grid"


def test_path_resolves_a_logical_name(tmp_path: Path) -> None:
    assert RunArtifacts(tmp_path).path("hca") == tmp_path / "hosting_capacity.csv"


def test_unknown_artifact_is_an_error_not_a_silent_miss(tmp_path: Path) -> None:
    """A typo must fail loudly; the old hard-coded paths failed silently."""
    with pytest.raises(UnknownArtifact):
        RunArtifacts(tmp_path).path("hosting_capacity.csv")


def test_missing_table_reads_as_none(tmp_path: Path) -> None:
    assert RunArtifacts(tmp_path).read_table("hca") is None


def test_empty_table_reads_as_empty_frame_not_none(tmp_path: Path) -> None:
    """"Ran and found nothing" is not "never ran"; the report renders them differently."""
    (tmp_path / "hosting_capacity.csv").write_text("", encoding="utf-8")
    table = RunArtifacts(tmp_path).read_table("hca")
    assert table is not None
    assert table.empty


def test_json_round_trip(tmp_path: Path) -> None:
    runs = RunArtifacts(tmp_path)
    runs.write_json("validation", {"passed": True})
    assert runs.read_json("validation") == {"passed": True}


def test_missing_json_reads_as_empty_dict(tmp_path: Path) -> None:
    assert RunArtifacts(tmp_path).read_json("manifest") == {}


def test_corrupt_json_reads_as_empty_dict(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{not json", encoding="utf-8")
    assert RunArtifacts(tmp_path).read_json("manifest") == {}


def test_load_tables_returns_only_what_the_run_has(tmp_path: Path) -> None:
    (tmp_path / "hosting_capacity.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    loaded = RunArtifacts(tmp_path).load_tables()
    assert set(loaded) == {"hca"}


def test_every_table_kind_is_a_declared_artifact() -> None:
    assert set(TABLE_KINDS) <= set(ARTIFACTS)


def test_artifact_file_names_are_unique() -> None:
    names = list(ARTIFACTS.values())
    assert len(names) == len(set(names)), "two logical names map to one file"


def _string_literals(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def test_no_other_module_spells_a_run_artifact_filename() -> None:
    """The whole point: the on-disk names live in exactly one module.

    ``manifest.json`` and ``run_meta.json`` are exempt -- ``results.py`` and
    ``reporting/meta.py`` are the writers that define them, and the provenance
    layer predates this module.
    """
    exempt_files = {"manifest.json", "run_meta.json"}
    tracked = set(ARTIFACTS.values()) - exempt_files
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if path.name in {"run_artifacts.py", "results.py"}:
            continue
        for literal in _string_literals(path) & tracked:
            offenders.append(f"{path.relative_to(SRC).as_posix()}: {literal!r}")
    assert not offenders, (
        "run artifact file name(s) spelled outside run_artifacts.py: "
        f"{sorted(offenders)} — use RunArtifacts(run_dir).path(<kind>)"
    )
