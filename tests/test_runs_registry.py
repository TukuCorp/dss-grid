"""Run registry: tabulating and diffing recorded runs via manifest.json."""

from __future__ import annotations

import json

from dss_grid.runs_registry import diff_runs, scan_runs

HASH_A = "a" * 64
HASH_B = "b" * 64


def _write_manifest(run_dir, *, sha256: str = HASH_A, config: dict | None = None, **overrides):
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "1.0",
        "dss_grid_version": "1.8.0",
        "git_commit": "abc123",
        "created_utc": "2026-07-18T00:00:00Z",
        "command": "study",
        "input_files": [{"path": "Master.dss", "sha256": sha256}],
        "config": config if config is not None else {"a": 1},
        "output_dir": str(run_dir),
    }
    manifest.update(overrides)
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _write_run_meta(run_dir, **fields):
    payload = {"master_file": "Master.dss", "dss_grid_version": "1.8.0"}
    payload.update(fields)
    (run_dir / "run_meta.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def test_scan_runs_mixed_dirs(tmp_path) -> None:
    run_a = tmp_path / "run_a"
    _write_manifest(run_a)
    _write_run_meta(run_a, hc_sg_pct=50.0, hc_of_pct=25.0)

    run_b = tmp_path / "run_b"
    _write_manifest(run_b)
    _write_run_meta(run_b, hc_sg_pct=100.0, hc_of_pct=50.0)

    bare = tmp_path / "run_bare"
    bare.mkdir()

    records = scan_runs(tmp_path)
    assert len(records) == 3
    by_name = {r.path.name: r for r in records}
    assert by_name["run_a"].hc_sg_pct == 50.0
    assert by_name["run_b"].hc_of_pct == 50.0
    assert by_name["run_bare"].command is None
    assert by_name["run_bare"].hc_sg_pct is None


def test_scan_runs_missing_root_returns_empty(tmp_path) -> None:
    assert scan_runs(tmp_path / "does-not-exist") == []


def test_scan_runs_falls_back_to_hosting_capacity_json(tmp_path) -> None:
    run_dir = tmp_path / "run_fallback"
    _write_manifest(run_dir)
    samples = [
        {
            "penetration_pct": 0.0,
            "scenario": "peak",
            "n_overvoltages": 0,
            "n_undervoltages": 0,
            "n_xfmr_overloads": 0,
            "n_line_overloads": 0,
            "reverse_flow": False,
            "converged": True,
            "n_protection_violations": 0,
            "n_flicker_violations": 0,
        },
        {
            "penetration_pct": 50.0,
            "scenario": "peak",
            "n_overvoltages": 0,
            "n_undervoltages": 0,
            "n_xfmr_overloads": 1,
            "n_line_overloads": 0,
            "reverse_flow": False,
            "converged": True,
            "n_protection_violations": 0,
            "n_flicker_violations": 0,
        },
    ]
    envelope = {"schema_version": "1.0", "kind": "hosting_capacity", "result": samples}
    (run_dir / "hosting_capacity.json").write_text(json.dumps(envelope), encoding="utf-8")

    records = scan_runs(tmp_path)
    record = next(r for r in records if r.path.name == "run_fallback")
    assert record.hc_sg_pct == 0.0
    assert record.hc_of_pct == 0.0


def test_diff_runs_input_change_only(tmp_path) -> None:
    run_a = tmp_path / "run_a"
    _write_manifest(run_a, sha256=HASH_A)
    _write_run_meta(run_a, hc_sg_pct=50.0)

    run_b = tmp_path / "run_b"
    _write_manifest(run_b, sha256=HASH_B)
    _write_run_meta(run_b, hc_sg_pct=50.0)

    diff = diff_runs(run_a, run_b)
    assert diff.input_changes == ["Master.dss"]
    assert diff.config_changes == []
    assert diff.same_inputs_different_results is False


def test_diff_runs_same_inputs_different_results(tmp_path) -> None:
    run_a = tmp_path / "run_a"
    _write_manifest(run_a)
    _write_run_meta(run_a, hc_sg_pct=50.0)

    run_b = tmp_path / "run_b"
    _write_manifest(run_b)
    _write_run_meta(run_b, hc_sg_pct=25.0)

    diff = diff_runs(run_a, run_b)
    assert diff.input_changes == []
    assert diff.config_changes == []
    assert diff.version_change is None
    assert diff.result_deltas["hc_sg_pct"] == (50.0, 25.0)
    assert diff.same_inputs_different_results is True


def test_diff_runs_config_change_detected(tmp_path) -> None:
    run_a = tmp_path / "run_a"
    _write_manifest(run_a, config={"hca": {"penetrations_pct": [0.0, 50.0]}})
    _write_run_meta(run_a, hc_sg_pct=50.0)

    run_b = tmp_path / "run_b"
    _write_manifest(run_b, config={"hca": {"penetrations_pct": [0.0, 100.0]}})
    _write_run_meta(run_b, hc_sg_pct=50.0)

    diff = diff_runs(run_a, run_b)
    assert diff.config_changes == ["hca.penetrations_pct"]
    assert diff.same_inputs_different_results is False


def test_diff_runs_version_change_detected(tmp_path) -> None:
    run_a = tmp_path / "run_a"
    _write_manifest(run_a, dss_grid_version="1.7.0")
    run_b = tmp_path / "run_b"
    _write_manifest(run_b, dss_grid_version="1.8.0")

    diff = diff_runs(run_a, run_b)
    assert diff.version_change == "1.7.0 -> 1.8.0"


def test_diff_runs_missing_manifest_raises(tmp_path) -> None:
    run_a = tmp_path / "run_a"
    _write_manifest(run_a)
    run_b = tmp_path / "run_b"
    run_b.mkdir()

    import pytest

    with pytest.raises(FileNotFoundError):
        diff_runs(run_a, run_b)


def test_runs_list_cli_smoke(tmp_path) -> None:
    from typer.testing import CliRunner

    from dss_grid.cli import app

    run_a = tmp_path / "run_a"
    _write_manifest(run_a)
    _write_run_meta(run_a, hc_sg_pct=50.0)

    runner = CliRunner()
    result = runner.invoke(app, ["runs", "list", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "run_a" in result.output


def test_runs_diff_cli_exits_2_on_regression(tmp_path) -> None:
    from typer.testing import CliRunner

    from dss_grid.cli import app

    run_a = tmp_path / "run_a"
    _write_manifest(run_a)
    _write_run_meta(run_a, hc_sg_pct=50.0)

    run_b = tmp_path / "run_b"
    _write_manifest(run_b)
    _write_run_meta(run_b, hc_sg_pct=25.0)

    runner = CliRunner()
    result = runner.invoke(app, ["runs", "diff", str(run_a), str(run_b)])
    assert result.exit_code == 2, result.output
