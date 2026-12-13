"""Turns per-run provenance (``manifest.json``, ``run_meta.json``, and the
typed result envelopes) into an actionable index: list every recorded run,
or diff two runs to explain *why* their results differ (different inputs?
different config? different dss-grid version? or the same everything with
a different answer — the regression signal).

Pure JSON/CSV reading — no OpenDSS import, so this module stays importable
without the engine installed.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dss_grid import criteria
from dss_grid.run_artifacts import RunArtifacts


@dataclass
class RunRecord:
    path: Path
    command: str | None
    created_utc: str | None
    git_commit: str | None
    dss_grid_version: str | None
    input_hashes: dict[str, str] = field(default_factory=dict)
    hc_sg_pct: float | None = None
    hc_of_pct: float | None = None
    validation_passed: bool | None = None
    stochastic_p50_pct: float | None = None


@dataclass
class RunDiff:
    input_changes: list[str]
    config_changes: list[str]
    version_change: str | None
    commit_change: str | None
    result_deltas: dict[str, tuple[float | None, float | None]]

    @property
    def code_changed(self) -> bool:
        """True when the dss-grid version or the git commit differs between the two runs."""
        return self.version_change is not None or self.commit_change is not None

    @property
    def same_inputs_different_results(self) -> bool:
        """True when inputs/config/code are all identical but a result differs.

        This is the regression signal: nothing that should have changed the
        answer changed, yet the answer changed anyway. Requires an identical
        git commit (not just an identical package version) — during normal
        development a commit changes the code without necessarily bumping
        the version, and that should not itself trigger a regression alarm.
        """
        if self.input_changes or self.config_changes or self.code_changed:
            return False
        return any(a != b for a, b in self.result_deltas.values())


def _hc_from_result_samples(samples: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    """Recompute ICA-SG/ICA-OF HC from ``hosting_capacity.json``'s sample list.

    Delegates to the shared :func:`dss_grid.criteria.hosting_capacity_overall`
    aggregation (the single S1 definition) without importing the
    OpenDSS-touching ``hosting_capacity`` module. Returns ``(None, None)``
    for an empty sample list.
    """
    if not samples:
        return None, None

    sg_entries = [
        (
            str(s.get("scenario", "peak")),
            float(s["penetration_pct"]),
            bool(s.get("converged")),
            criteria.sg_violation_count(s),
        )
        for s in samples
    ]
    of_entries = [
        (sc, pct, conv, criteria.of_violation_count(s))
        for (sc, pct, conv, _), s in zip(sg_entries, samples, strict=True)
    ]
    return (
        criteria.hosting_capacity_overall(sg_entries),
        criteria.hosting_capacity_overall(of_entries),
    )


def _load_json(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _load_manifest(run_dir: Path) -> dict[str, Any]:
    path = Path(run_dir) / "manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist")
    return _load_json(path)


def _input_hash_keys(manifest: dict[str, Any]) -> dict[str, str]:
    """Map each hashed input file to a *stable, comparable* key.

    Keys are the file's path relative to the first input file's parent — two
    trees with identically-named inputs (e.g. ``FeederA/Lines.dss`` vs
    ``FeederB/Lines.dss``) therefore produce distinct keys, which basename keying
    collapsed. Falls back to the absolute path string when a relative path
    cannot be computed (a cross-drive case on Windows), since an absolute key
    is still better than a colliding basename. Never the raw absolute path
    when a relative one exists — absolute paths are machine-specific and would
    make every cross-machine ``runs diff`` report spurious changes.
    """
    files = manifest.get("input_files", [])
    base_dir: Path | None = None
    if files:
        try:
            base_dir = Path(files[0]["path"]).resolve().parent
        except OSError:
            base_dir = None

    hashes: dict[str, str] = {}
    for f in files:
        raw = Path(f["path"])
        try:
            resolved = raw.resolve()
        except OSError:
            resolved = raw
        if base_dir is not None:
            try:
                key = os.path.relpath(resolved, base_dir)
            except (ValueError, OSError):
                key = str(resolved)
        else:
            key = str(resolved)
        hashes[key] = f["sha256"]
    return hashes


def _scan_one(run_dir: Path) -> RunRecord:
    run_dir = Path(run_dir)
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        return RunRecord(
            path=run_dir,
            command=None,
            created_utc=None,
            git_commit=None,
            dss_grid_version=None,
        )
    manifest = _load_json(manifest_path)
    input_hashes = _input_hash_keys(manifest)

    hc_sg_pct: float | None = None
    hc_of_pct: float | None = None
    run_meta_path = run_dir / "run_meta.json"
    if run_meta_path.exists():
        run_meta = _load_json(run_meta_path)
        hc_sg_pct = run_meta.get("hc_sg_pct")
        hc_of_pct = run_meta.get("hc_of_pct")
    if hc_sg_pct is None:
        hc_json_path = RunArtifacts(run_dir).path("hca_result")
        if hc_json_path.exists():
            envelope = _load_json(hc_json_path)
            hc_sg_pct, hc_of_pct = _hc_from_result_samples(envelope.get("result", []))

    validation_passed: bool | None = None
    validation_path = RunArtifacts(run_dir).path("validation")
    if validation_path.exists():
        validation_passed = _load_json(validation_path).get("passed")

    stochastic_p50_pct: float | None = None
    stochastic_path = RunArtifacts(run_dir).path("stochastic")
    if stochastic_path.exists():
        stochastic_p50_pct = _load_json(stochastic_path).get("result", {}).get("p50_pct")

    return RunRecord(
        path=run_dir,
        command=manifest.get("command"),
        created_utc=manifest.get("created_utc"),
        git_commit=manifest.get("git_commit"),
        dss_grid_version=manifest.get("dss_grid_version"),
        input_hashes=input_hashes,
        hc_sg_pct=hc_sg_pct,
        hc_of_pct=hc_of_pct,
        validation_passed=validation_passed,
        stochastic_p50_pct=stochastic_p50_pct,
    )


def scan_runs(runs_root: Path) -> list[RunRecord]:
    """Return one :class:`RunRecord` per immediate subdirectory of ``runs_root``.

    Directories without a ``manifest.json`` are still listed, with
    ``command=None`` and every other field at its default (``None``/empty).
    """
    runs_root = Path(runs_root)
    if not runs_root.exists():
        return []
    return [_scan_one(p) for p in sorted(runs_root.iterdir()) if p.is_dir()]


def _diff_config(a: dict[str, Any], b: dict[str, Any], prefix: str = "") -> list[str]:
    """Dot-path keys whose values differ between two (possibly nested) dicts."""
    changes: list[str] = []
    for key in sorted(set(a) | set(b)):
        path = f"{prefix}.{key}" if prefix else str(key)
        va, vb = a.get(key), b.get(key)
        if isinstance(va, dict) and isinstance(vb, dict):
            changes.extend(_diff_config(va, vb, path))
        elif va != vb:
            changes.append(path)
    return changes


def diff_runs(a: Path, b: Path) -> RunDiff:
    """Explain why two run directories' results differ.

    Raises ``FileNotFoundError`` if either directory lacks ``manifest.json``.
    """
    a, b = Path(a), Path(b)
    manifest_a = _load_manifest(a)
    manifest_b = _load_manifest(b)

    hashes_a = _input_hash_keys(manifest_a)
    hashes_b = _input_hash_keys(manifest_b)
    input_changes = sorted(
        name
        for name in set(hashes_a) | set(hashes_b)
        if hashes_a.get(name) != hashes_b.get(name)
    )

    config_changes = _diff_config(manifest_a.get("config") or {}, manifest_b.get("config") or {})

    ver_a, ver_b = manifest_a.get("dss_grid_version"), manifest_b.get("dss_grid_version")
    version_change = f"{ver_a} -> {ver_b}" if ver_a != ver_b else None

    commit_a, commit_b = manifest_a.get("git_commit"), manifest_b.get("git_commit")
    commit_change = f"{commit_a} -> {commit_b}" if commit_a != commit_b else None

    record_a, record_b = _scan_one(a), _scan_one(b)
    result_deltas: dict[str, tuple[float | None, float | None]] = {
        "hc_sg_pct": (record_a.hc_sg_pct, record_b.hc_sg_pct),
        "hc_of_pct": (record_a.hc_of_pct, record_b.hc_of_pct),
        "stochastic_p50_pct": (record_a.stochastic_p50_pct, record_b.stochastic_p50_pct),
    }

    return RunDiff(
        input_changes=input_changes,
        config_changes=config_changes,
        version_change=version_change,
        commit_change=commit_change,
        result_deltas=result_deltas,
    )
