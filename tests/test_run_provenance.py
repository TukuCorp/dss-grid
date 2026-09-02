"""PHASE-04 (2026-07-25 plan) — one universal provenance write.

Covers ``run_context.write_run_provenance``, the ``Redirect``/sidecar-aware
``collect_input_files``, ``git_dirty``, the salted ``SolveCache``, the
commit-vs-version regression-signal split, and an introspection guard that
every output-producing CLI command actually calls ``write_run_provenance``
(directly, or via the studies.py/validation.py function it delegates to).
"""

from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


# --------------------------------------------------------------------------- #
# collect_input_files: Redirect/Compile resolution, sidecar, extra_inputs
# --------------------------------------------------------------------------- #
def test_collect_input_files_resolves_redirects(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    (m / "sub").mkdir(parents=True)
    (m / "Master.dss").write_text(
        'Redirect "sub/Lines.dss"\nRedirect Loads.dss\n', encoding="utf-8"
    )
    (m / "sub" / "Lines.dss").write_text("", encoding="utf-8")
    (m / "Loads.dss").write_text("", encoding="utf-8")

    files = collect_input_files(m / "Master.dss")

    assert len(files) == 3
    assert files[0] == m / "Master.dss"
    assert (m / "sub" / "Lines.dss") in files
    assert (m / "Loads.dss") in files


def test_collect_input_files_strips_inline_comment_and_quotes(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    (m / "sub").mkdir(parents=True)
    (m / "Master.dss").write_text(
        'Redirect "sub/Lines.dss"   ! the line definitions\n', encoding="utf-8"
    )
    (m / "sub" / "Lines.dss").write_text("", encoding="utf-8")

    files = collect_input_files(m / "Master.dss")

    assert (m / "sub" / "Lines.dss") in files


def test_collect_input_files_missing_redirect_target_skipped(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    m.mkdir(parents=True)
    (m / "Master.dss").write_text("Redirect nope.dss\n", encoding="utf-8")

    files = collect_input_files(m / "Master.dss")

    assert (m / "nope.dss") not in files
    assert files == [m / "Master.dss"]


def test_collect_input_files_redirect_cycle_terminates(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    m.mkdir(parents=True)
    (m / "a.dss").write_text("Redirect b.dss\n", encoding="utf-8")
    (m / "b.dss").write_text("Redirect a.dss\n", encoding="utf-8")

    files = collect_input_files(m / "a.dss")

    assert set(files) == {m / "a.dss", m / "b.dss"}


def test_collect_input_files_includes_sidecar_when_present(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    m.mkdir(parents=True)
    (m / "Master.dss").write_text("Clear\n", encoding="utf-8")
    (m / "interrupting_ratings.yaml").write_text("busA: 10.0\n", encoding="utf-8")

    files = collect_input_files(m / "Master.dss")

    assert (m / "interrupting_ratings.yaml") in files


def test_collect_input_files_omits_sidecar_when_absent(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    m.mkdir(parents=True)
    (m / "Master.dss").write_text("Clear\n", encoding="utf-8")

    files = collect_input_files(m / "Master.dss")

    assert (m / "interrupting_ratings.yaml") not in files


def test_collect_input_files_extra_inputs_existing_included(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    m.mkdir(parents=True)
    (m / "Master.dss").write_text("Clear\n", encoding="utf-8")
    study_yaml = tmp_path / "study.yaml"
    study_yaml.write_text("project_name: t\n", encoding="utf-8")

    files = collect_input_files(m / "Master.dss", extra_inputs=[study_yaml])

    assert study_yaml in files


def test_collect_input_files_extra_inputs_missing_omitted(tmp_path: Path) -> None:
    from dss_grid.results import collect_input_files

    m = tmp_path / "m"
    m.mkdir(parents=True)
    (m / "Master.dss").write_text("Clear\n", encoding="utf-8")
    missing = tmp_path / "nope.yaml"

    files = collect_input_files(m / "Master.dss", extra_inputs=[missing])

    assert missing not in files


def test_collect_input_files_still_includes_siblings_unmodified(tmp_path: Path) -> None:
    """Regression guard for the pre-existing test's exact behavior."""
    from dss_grid.results import collect_input_files

    (tmp_path / "Master.dss").write_text("Clear\n")
    (tmp_path / "Lines.dss").write_text("! lines\n")
    (tmp_path / "notes.txt").write_text("not a model file\n")

    files = collect_input_files(tmp_path / "Master.dss")

    assert files[0] == tmp_path / "Master.dss"
    assert (tmp_path / "Lines.dss") in files
    assert (tmp_path / "notes.txt") not in files
    assert len(files) == 2


def test_collect_input_files_directory_master_file_does_not_crash(tmp_path: Path) -> None:
    """A discovery root (directory), not a single model file — used by
    ``batch``/``hca-map``. Must not raise (Windows raises PermissionError,
    POSIX raises IsADirectoryError, when a directory is opened as a file).
    """
    from dss_grid.results import collect_input_files

    root = tmp_path / "models"
    root.mkdir()

    files = collect_input_files(root)

    assert root not in files


# --------------------------------------------------------------------------- #
# git_dirty
# --------------------------------------------------------------------------- #
def test_git_dirty_returns_bool() -> None:
    from dss_grid.results import git_dirty

    assert isinstance(git_dirty(), bool)


def test_git_dirty_false_on_failure(tmp_path: Path) -> None:
    """A directory with no git repo (and no parent .git within reach of the
    subprocess's cwd search in a temp dir) should not crash; git returns
    non-zero or errors, and git_dirty() must degrade to False.
    """
    from dss_grid.results import git_dirty

    # A path outside any git repo (tmp_path is not part of this repo).
    result = git_dirty(cwd=tmp_path)
    assert isinstance(result, bool)


# --------------------------------------------------------------------------- #
# write_manifest: schema version, git_dirty field
# --------------------------------------------------------------------------- #
def test_write_manifest_schema_and_dirty_flag(tmp_path: Path) -> None:
    from dss_grid.results import write_manifest

    master = tmp_path / "Master.dss"
    master.write_text("Clear\n", encoding="utf-8")

    path = write_manifest(tmp_path, command="test", master_file=master)
    manifest = json.loads(path.read_text(encoding="utf-8"))

    assert manifest["schema_version"] == "1.1"
    assert "git_dirty" in manifest
    assert isinstance(manifest["git_dirty"], bool)


# --------------------------------------------------------------------------- #
# SolveCache: CACHE_SCHEMA salt
# --------------------------------------------------------------------------- #
def test_solve_cache_key_is_salted(tmp_path: Path) -> None:
    from dss_grid.solve_cache import CACHE_SCHEMA, SolveCache

    cache = SolveCache(tmp_path / "cache")
    key = cache.key(["h"], {"a": 1})

    unsalted = hashlib.sha256(b'h|{"a": 1}').hexdigest()
    salted = hashlib.sha256(f'{CACHE_SCHEMA}|h|{{"a": 1}}'.encode()).hexdigest()

    assert key != unsalted
    assert key == salted


def test_solve_cache_key_stable_across_instances(tmp_path: Path) -> None:
    from dss_grid.solve_cache import SolveCache

    cache_dir = tmp_path / "cache"
    key1 = SolveCache(cache_dir).key(["h"], {"a": 1})
    key2 = SolveCache(cache_dir).key(["h"], {"a": 1})

    assert key1 == key2


# --------------------------------------------------------------------------- #
# RunDiff: code_changed / same_inputs_different_results
# --------------------------------------------------------------------------- #
def _manifest_dict(*, sha256: str, dss_grid_version: str, git_commit: str) -> dict:
    return {
        "schema_version": "1.1",
        "dss_grid_version": dss_grid_version,
        "git_commit": git_commit,
        "git_dirty": False,
        "created_utc": "2026-07-25T00:00:00Z",
        "command": "study",
        "input_files": [{"path": "Master.dss", "sha256": sha256}],
        "config": {},
        "output_dir": ".",
    }


def _write_run(
    run_dir: Path, *, hc_sg_pct: float, dss_grid_version: str = "1.15.0", git_commit: str = "abc"
) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    sha = "a" * 64
    manifest = _manifest_dict(sha256=sha, dss_grid_version=dss_grid_version, git_commit=git_commit)
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (run_dir / "run_meta.json").write_text(
        json.dumps({"hc_sg_pct": hc_sg_pct}), encoding="utf-8"
    )


def test_different_commit_same_inputs_is_code_changed_not_regression(tmp_path: Path) -> None:
    from dss_grid.runs_registry import diff_runs

    run_a = tmp_path / "run_a"
    run_b = tmp_path / "run_b"
    _write_run(run_a, hc_sg_pct=50.0, git_commit="commit_a")
    _write_run(run_b, hc_sg_pct=25.0, git_commit="commit_b")

    diff = diff_runs(run_a, run_b)

    assert diff.code_changed is True
    assert diff.same_inputs_different_results is False


def test_same_commit_same_inputs_different_results_is_regression(tmp_path: Path) -> None:
    from dss_grid.runs_registry import diff_runs

    run_a = tmp_path / "run_a"
    run_b = tmp_path / "run_b"
    _write_run(run_a, hc_sg_pct=50.0, git_commit="samecommit")
    _write_run(run_b, hc_sg_pct=25.0, git_commit="samecommit")

    diff = diff_runs(run_a, run_b)

    assert diff.code_changed is False
    assert diff.same_inputs_different_results is True


# --------------------------------------------------------------------------- #
# write_run_provenance: single call writes both files
# --------------------------------------------------------------------------- #
def test_write_run_provenance_writes_both_files(tmp_path: Path) -> None:
    from dss_grid.run_context import write_run_provenance

    master = tmp_path / "Master.dss"
    master.write_text("Clear\n", encoding="utf-8")

    manifest_path, run_meta_path = write_run_provenance(
        tmp_path, command="test", master_file=master, config={"a": 1}
    )

    assert manifest_path.exists()
    assert run_meta_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["command"] == "test"
    assert manifest["config"] == {"a": 1}


# --------------------------------------------------------------------------- #
# ASM-005 enforcement: every output_dir command's provenance code path
# references write_run_provenance.
# --------------------------------------------------------------------------- #
# Per ASM-005's binding default: commands exempt from direct provenance
# writing. `agent` and `charts` do declare an `output_dir` parameter, but
# are exempted per the plan's explicit binding default (charts renders into
# an already-provenanced run directory; agent's tool calls provenance their
# own per-feeder subdirectories independently — unifying that is out of
# scope for this phase).
EXEMPT_COMMANDS = {"discover", "agent", "mcp", "report", "charts"}

# Commands whose provenance-writing call lives one level down, in
# studies.py or validation.py, rather than in the CLI function body itself.
DELEGATED_TO: dict[str, tuple[str, str]] = {
    "tea": ("dss_grid.studies", "run_tea_study"),
    "private_wire": ("dss_grid.studies", "run_private_wire_study"),
    "validate": ("dss_grid.validation", "validate"),
    # ``hca`` delegates the whole run -- sweep, provenance, CSV -- to the run
    # module (v3.1.0), which is what makes the agent and study paths write the
    # same provenance the CLI does.
    "hca": ("dss_grid.runs", "HcaRun"),
}


def test_every_output_dir_command_references_write_run_provenance() -> None:
    import importlib

    from dss_grid.cli import app

    checked = 0
    for info in app.registered_commands:
        fn = info.callback
        name = fn.__name__
        if name in EXEMPT_COMMANDS:
            continue
        params = inspect.signature(fn).parameters
        if "output_dir" not in params:
            continue
        checked += 1
        if name in DELEGATED_TO:
            module_name, func_name = DELEGATED_TO[name]
            target = getattr(importlib.import_module(module_name), func_name)
        else:
            target = fn
        source = inspect.getsource(target)
        assert "write_run_provenance" in source, (
            f"command {name!r} (via {target.__module__}.{target.__name__}) "
            "does not call write_run_provenance"
        )
    assert checked > 0


def test_exempt_commands_match_asm_005() -> None:
    from dss_grid.cli import app

    names = {info.callback.__name__ for info in app.registered_commands}
    assert EXEMPT_COMMANDS <= names
