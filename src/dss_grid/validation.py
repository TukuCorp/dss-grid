"""Measured replication-agreement validation against partner outputs.

Turns the dev-only ``test_snapshot_matches_partner`` assertion into a
computed, reported deliverable: per-bus voltage RMSE / max-abs-error,
violation-set Jaccard agreement, transformer/line loading error, and
summary-loss relative error, written as ``validation.json`` +
``VALIDATION.md``. A committed *fingerprint* (metrics + partner-file
hashes, never partner CSV rows) lets CI regression-guard the replication
claim without redistributing the proprietary ``ref/`` tree.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from dss_grid.run_artifacts import RunArtifacts

DEFAULT_TOLERANCES: dict[str, float] = {
    "voltage_rmse_pu": 1e-3,
    "voltage_max_abs_err_pu": 5e-3,
    "violation_jaccard": 1.0,
    "xfmr_loading_max_abs_err_pu": 5e-3,
    "line_loading_max_abs_err_pu": 5e-3,
    "summary_loss_rel_err": 1e-2,
}

# Minimum number of shared buses required for a validation run to be
# considered meaningful. Below this, every metric degrades to its "perfect
# agreement" value by construction (empty-intersection arithmetic), so a
# PASS would be vacuous rather than earned.
MIN_SHARED_BUSES: int = 1

# ValidationMetrics fields that are sample *counts*, not error metrics — they
# have no entry in DEFAULT_TOLERANCES and must be skipped wherever the code
# iterates metric/tolerance pairs.
COUNT_FIELDS: tuple[str, ...] = ("n_buses", "n_shared_loading_elements")


@dataclass
class ValidationMetrics:
    n_buses: int
    voltage_rmse_pu: float
    voltage_max_abs_err_pu: float
    violation_jaccard: float
    xfmr_loading_max_abs_err_pu: float
    line_loading_max_abs_err_pu: float
    summary_loss_rel_err: float
    n_shared_loading_elements: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def passes(self, tolerances: dict[str, float] | None = None) -> bool:
        tol = tolerances or DEFAULT_TOLERANCES
        return (
            self.n_buses >= MIN_SHARED_BUSES
            and self.voltage_rmse_pu <= tol["voltage_rmse_pu"]
            and self.voltage_max_abs_err_pu <= tol["voltage_max_abs_err_pu"]
            and self.violation_jaccard >= tol["violation_jaccard"]
            and self.xfmr_loading_max_abs_err_pu <= tol["xfmr_loading_max_abs_err_pu"]
            and self.line_loading_max_abs_err_pu <= tol["line_loading_max_abs_err_pu"]
            and self.summary_loss_rel_err <= tol["summary_loss_rel_err"]
        )


def _read_key_value_map(path: Path, key_col: str, value_col: str) -> dict[str, float]:
    import pandas as pd

    if not path.exists():
        return {}
    df = pd.read_csv(path)
    if key_col not in df.columns or value_col not in df.columns:
        return {}
    return dict(zip(df[key_col], df[value_col].astype(float), strict=True))


def _voltage_map(directory: Path) -> dict[str, float]:
    return _read_key_value_map(
        RunArtifacts(directory).path("peak_voltages"), "Bus", "OpenDSS Value (p.u.)"
    )


def _violation_bus_set(directory: Path) -> set[str]:
    voltage_col = "OpenDSS Value (p.u.)"
    loading_col = "Loading (p.u.)"
    buses: set[str] = set()
    buses |= set(_read_key_value_map(RunArtifacts(directory).path("under"), "Bus", voltage_col))
    buses |= set(_read_key_value_map(RunArtifacts(directory).path("over"), "Bus", voltage_col))
    buses |= set(
        _read_key_value_map(RunArtifacts(directory).path("xfmr"), "Name", loading_col)
    )
    buses |= set(_read_key_value_map(RunArtifacts(directory).path("line"), "Name", loading_col))
    return buses


def _loading_max_abs_err(computed_dir: Path, partner_dir: Path, kind: str) -> tuple[float, int]:
    """Return ``(max_abs_error, n_shared)`` for a loading table's shared element names.

    Takes a logical artifact kind rather than a file name: the partner snapshot
    directories use the same layout as ours, so both sides resolve through
    :class:`~dss_grid.run_artifacts.RunArtifacts`.
    """
    got = _read_key_value_map(RunArtifacts(computed_dir).path(kind), "Name", "Loading (p.u.)")
    exp = _read_key_value_map(RunArtifacts(partner_dir).path(kind), "Name", "Loading (p.u.)")
    shared = set(got) & set(exp)
    if not shared:
        return 0.0, 0
    return max(abs(got[k] - exp[k]) for k in shared), len(shared)


def _summary_loss(directory: Path) -> float:
    import pandas as pd

    path = RunArtifacts(directory).path("summary")
    if not path.exists():
        return 0.0
    df = pd.read_csv(path)
    if "Total peak time real losses (kW)" not in df.columns or df.empty:
        return 0.0
    return float(df["Total peak time real losses (kW)"].iloc[0])


def compare_snapshot(computed_dir: Path, partner_dir: Path) -> ValidationMetrics:
    """Compute replication-agreement metrics between two snapshot CSV directories."""
    computed_dir = Path(computed_dir)
    partner_dir = Path(partner_dir)

    vc = _voltage_map(computed_dir)
    vp = _voltage_map(partner_dir)
    shared_buses = set(vc) & set(vp)
    if shared_buses:
        diffs = [vc[b] - vp[b] for b in shared_buses]
        voltage_rmse_pu = math.sqrt(sum(d * d for d in diffs) / len(diffs))
        voltage_max_abs_err_pu = max(abs(d) for d in diffs)
    else:
        voltage_rmse_pu = 0.0
        voltage_max_abs_err_pu = 0.0

    sc = _violation_bus_set(computed_dir)
    sp = _violation_bus_set(partner_dir)
    union = sc | sp
    violation_jaccard = 1.0 if not union else len(sc & sp) / len(union)

    xfmr_err, xfmr_n = _loading_max_abs_err(
        computed_dir, partner_dir, "xfmr"
    )
    line_err, line_n = _loading_max_abs_err(computed_dir, partner_dir, "line")

    loss_c = _summary_loss(computed_dir)
    loss_p = _summary_loss(partner_dir)
    summary_loss_rel_err = abs(loss_c - loss_p) / max(abs(loss_p), 1e-9)

    return ValidationMetrics(
        n_buses=len(shared_buses),
        voltage_rmse_pu=voltage_rmse_pu,
        voltage_max_abs_err_pu=voltage_max_abs_err_pu,
        violation_jaccard=violation_jaccard,
        xfmr_loading_max_abs_err_pu=xfmr_err,
        line_loading_max_abs_err_pu=line_err,
        summary_loss_rel_err=summary_loss_rel_err,
        n_shared_loading_elements=xfmr_n + line_n,
    )


def failure_reasons(
    metrics: ValidationMetrics, tolerances: dict[str, float] | None = None
) -> list[str]:
    """Return one human-readable sentence per failed check; ``[]`` when all pass.

    Order: the shared-bus coverage check first, then the six tolerance checks
    in ``DEFAULT_TOLERANCES`` declaration order.
    """
    tol = tolerances or DEFAULT_TOLERANCES
    reasons: list[str] = []
    if metrics.n_buses == 0:
        reasons.append(
            "0 buses in common between computed and partner snapshots — check bus naming "
            "conventions match between the partner export and this model."
        )
    elif metrics.n_buses < MIN_SHARED_BUSES:
        reasons.append(
            f"only {metrics.n_buses} bus(es) in common between computed and partner "
            f"snapshots — below the minimum of {MIN_SHARED_BUSES} required for a meaningful "
            "comparison."
        )
    if metrics.voltage_rmse_pu > tol["voltage_rmse_pu"]:
        reasons.append(
            f"voltage_rmse_pu {metrics.voltage_rmse_pu:.6g} exceeds tolerance "
            f"{tol['voltage_rmse_pu']:.6g}."
        )
    if metrics.voltage_max_abs_err_pu > tol["voltage_max_abs_err_pu"]:
        reasons.append(
            f"voltage_max_abs_err_pu {metrics.voltage_max_abs_err_pu:.6g} exceeds tolerance "
            f"{tol['voltage_max_abs_err_pu']:.6g}."
        )
    if metrics.violation_jaccard < tol["violation_jaccard"]:
        reasons.append(
            f"violation_jaccard {metrics.violation_jaccard:.6g} is below tolerance "
            f"{tol['violation_jaccard']:.6g}."
        )
    if metrics.xfmr_loading_max_abs_err_pu > tol["xfmr_loading_max_abs_err_pu"]:
        reasons.append(
            f"xfmr_loading_max_abs_err_pu {metrics.xfmr_loading_max_abs_err_pu:.6g} exceeds "
            f"tolerance {tol['xfmr_loading_max_abs_err_pu']:.6g}."
        )
    if metrics.line_loading_max_abs_err_pu > tol["line_loading_max_abs_err_pu"]:
        reasons.append(
            f"line_loading_max_abs_err_pu {metrics.line_loading_max_abs_err_pu:.6g} exceeds "
            f"tolerance {tol['line_loading_max_abs_err_pu']:.6g}."
        )
    if metrics.summary_loss_rel_err > tol["summary_loss_rel_err"]:
        reasons.append(
            f"summary_loss_rel_err {metrics.summary_loss_rel_err:.6g} exceeds tolerance "
            f"{tol['summary_loss_rel_err']:.6g}."
        )
    return reasons


def _write_validation_md(
    path: Path,
    metrics: ValidationMetrics,
    tolerances: dict[str, float],
    passed: bool,
) -> None:
    lines = [
        "# Validation Report",
        "",
        f"**Overall: {'PASS' if passed else 'FAIL'}**",
        "",
        "| Metric | Value | Tolerance |",
        "|---|---|---|",
    ]
    for m in metrics.to_dict():
        if m in COUNT_FIELDS:
            continue
        lines.append(f"| {m} | {getattr(metrics, m):.6g} | {tolerances[m]:.6g} |")
    lines.append("")
    lines.append(
        f"Compared over {metrics.n_buses} shared buses and "
        f"{metrics.n_shared_loading_elements} shared loading elements."
    )
    if not passed:
        lines.append("")
        lines.append("### Why this failed")
        lines.append("")
        for reason in failure_reasons(metrics, tolerances):
            lines.append(f"- {reason}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def validate(
    master_file: Path,
    partner_dir: Path,
    output_dir: Path,
    tolerances: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Solve ``master_file``, compare against ``partner_dir``'s snapshot CSVs.

    Writes ``validation.json``, ``VALIDATION.md``, ``manifest.json``, and
    ``run_meta.json`` into ``output_dir``. Returns
    ``{"metrics": {...}, "passed": bool, "tolerances": {...}}``.
    """
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solver import analyze_snapshot

    master_file = Path(master_file)
    partner_dir = Path(partner_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    tol = tolerances or DEFAULT_TOLERANCES

    analysis = analyze_snapshot(master_file)
    computed_dir = output_dir / "computed"
    write_snapshot_csvs(computed_dir, analysis)

    metrics = compare_snapshot(computed_dir, partner_dir)
    passed = metrics.passes(tol)

    payload = {"metrics": metrics.to_dict(), "passed": passed, "tolerances": tol}
    RunArtifacts(output_dir).write_json("validation", payload)
    _write_validation_md(RunArtifacts(output_dir).path("validation_md"), metrics, tol, passed)
    write_run_provenance(
        output_dir,
        command="validate",
        master_file=master_file,
        config={"partner_dir": str(partner_dir), "tolerances": tol},
    )

    return payload


def write_fingerprint(metrics: ValidationMetrics, partner_dir: Path, path: Path) -> Path:
    """Write a license-safe fingerprint: rounded metrics + partner-file hashes (no partner data)."""
    from dss_grid.results import sha256_file

    partner_dir = Path(partner_dir)
    partner_files = []
    if partner_dir.exists():
        for f in sorted(partner_dir.glob("*.csv")):
            partner_files.append({"name": f.name, "sha256": sha256_file(f)})

    fingerprint = {
        "metrics": {
            k: round(v, 6) for k, v in metrics.to_dict().items() if k not in COUNT_FIELDS
        },
        "n_buses": metrics.n_buses,
        "n_shared_loading_elements": metrics.n_shared_loading_elements,
        "partner_files": partner_files,
        "tolerances": DEFAULT_TOLERANCES,
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fingerprint, indent=2), encoding="utf-8")
    return path


def check_fingerprint(current: ValidationMetrics, fingerprint_path: Path) -> bool:
    """Return True when ``current`` matches the committed fingerprint within 1e-6."""
    fingerprint_path = Path(fingerprint_path)
    if not fingerprint_path.exists():
        return False
    stored = json.loads(fingerprint_path.read_text(encoding="utf-8"))["metrics"]
    current_dict = current.to_dict()
    for key, value in stored.items():
        if abs(current_dict[key] - value) > 1e-6:
            return False
    return True
