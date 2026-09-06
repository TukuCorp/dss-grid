"""Study-grade report writer (``STUDY_REPORT.md``) + its helpers.

Split out of the former monolithic ``dss_grid.reporter`` module.
``CRITERIA_CITATIONS`` and the per-criterion results table are now derived
from the single :mod:`dss_grid.criteria` registry rather than a hardcoded
dict/list — see that module's docstring for why.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dss_grid import criteria as _criteria
from dss_grid.reporting.csv import _controls_val, _read_run_csvs
from dss_grid.run_artifacts import RunArtifacts

CRITERIA_CITATIONS: dict[str, str] = {c.key: c.citation for c in _criteria.CRITERIA}


def _criterion_status_strings(run_dir: Path) -> tuple[str, str]:
    """Return ``(interrupting_ratings_status, losses_criterion_status)`` sentences.

    Derived from the run's ``manifest.json`` ``config`` block (written by
    ``dss-grid study``/``dss-grid protection``/``dss-grid stochastic``, etc.)
    so the report states the criterion's *actual* configured state instead
    of a hardcoded literal. Falls back to the "inactive" wording for both
    when no manifest exists yet (e.g. a run directory populated only by
    ``dss-grid hca``, which — until provenance is unified — may not carry a
    manifest of its own).
    """
    import json

    run_dir = Path(run_dir)
    manifest_path = run_dir / "manifest.json"
    config: dict[str, Any] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        config = manifest.get("config") or {}

    ratings = config.get("interrupting_ratings") or config.get("ratings") or {}
    margin = config.get("protection_margin_pct")
    if margin is None:
        margin = config.get("margin_pct")
    if ratings:
        ratings_status = f"{len(ratings)} device rating(s) supplied; protection criterion active"
        if margin is not None:
            ratings_status += f"; coordination-margin threshold {margin}%"
    else:
        ratings_status = "none supplied — protection criterion inactive (no buses flagged)"

    losses_threshold = config.get("losses_max_increase_pct")
    if losses_threshold is None:
        losses_status = "not configured — losses criterion inactive"
    else:
        losses_status = (
            f"active — flags a sample whose losses exceed the scenario baseline by more "
            f"than {losses_threshold}%"
        )

    return ratings_status, losses_status


def write_study_report(run_dir: Path, *, use_llm: bool = False) -> Path:
    """Render the full study-grade report from the Jinja2 template.

    Reads ``run_meta.json`` + all run CSVs and produces ``STUDY_REPORT.md`` with
    the full section skeleton: Executive Summary, Methodology, Data Provenance,
    Assumptions, Criteria & Thresholds (cited), Per-Criterion Results, Hosting
    Capacity (feeder + locational), Validation, Sensitivity, Limitations,
    Recommendations, References.
    """
    import json

    from jinja2 import Template

    run_dir = Path(run_dir)
    data = _read_run_csvs(run_dir)

    meta_path = run_dir / "run_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    title = f"dss-grid Study Report — {run_dir.name}"
    timestamp = meta.get("timestamp", "unknown")
    master_file = meta.get("master_file", "unknown")
    master_hash = meta.get("master_file_sha256_16", "")
    dss_grid_version = meta.get("dss_grid_version", "unknown")
    opendssdirect_version = meta.get("opendssdirect_version", "unknown")
    scenarios = meta.get("scenarios", [{"name": "peak", "load_mult": 1.0}])
    scenarios_summary = ", ".join(
        f"{s['name']} (load_mult={s.get('load_mult', 1.0)})" for s in scenarios
    )
    voltage = meta.get("voltage_bounds", {"upper_pu": 1.05, "lower_pu": 0.95})
    loading = meta.get("loading_bounds", {"transformer_max_pu": 1.0, "line_max_pu": 1.0})
    voltage_step_pct = meta.get("voltage_step_pct", 0.03)
    min_load_mult = next(
        (s.get("load_mult", 1.0) for s in scenarios if s["name"] == "min_load"), 1.0
    )

    hca = data.get("hca")
    hca_rows = hca.to_dict("records") if hca is not None and len(hca) else []
    # Headlines come from the typed HCA bundle, never from CSV strings: the
    # CSV is an adapter rendering, so a tampered or stale CSV must not move
    # the reported numbers. Legacy run dirs (CSV, no JSON) keep the old
    # recompute verbatim as a fallback.
    bundle = RunArtifacts(run_dir).get_hca()
    hc_sg_peak = hc_of_peak = hc_sg_min = hc_of_min = 0.0
    hc_sg_overall = hc_of_overall = 0.0
    hc_sg_kw = 0.0
    binding = binding_sg = binding_of = "none"
    binding_scenario = "n/a"
    if bundle is not None:
        summary = bundle.summary
        hc_sg_peak = summary.hc_sg_by_scenario.get("peak", 0.0)
        hc_sg_min = summary.hc_sg_by_scenario.get("min_load", 0.0)
        hc_of_peak = summary.hc_of_by_scenario.get("peak", 0.0)
        hc_of_min = summary.hc_of_by_scenario.get("min_load", 0.0)
        hc_sg_overall = summary.hc_sg_pct
        hc_of_overall = summary.hc_of_pct
        hc_sg_kw = summary.hc_sg_kw
        binding_sg = summary.binding_sg
        binding_of = summary.binding_of
        binding = summary.binding_of
        binding_scenario = summary.binding_scenario
    elif hca_rows:
        def _scenario_entries(
            rows: list[dict[str, Any]], of: bool
        ) -> list[tuple[str, float, bool, int]]:
            return [
                (
                    str(r.get("Scenario", "peak")),
                    float(r["PV penetration (%)"]),
                    True,
                    _criteria.of_violation_count(r) if of else _criteria.sg_violation_count(r),
                )
                for r in rows
            ]

        sg_by_scenario = _criteria.hosting_capacity_by_scenario(
            [
                (
                    str(r.get("Scenario", "peak")),
                    float(r["PV penetration (%)"]),
                    bool(r.get("Converged", True)),
                    _criteria.sg_violation_count(r),
                )
                for r in hca_rows
            ]
        )
        of_by_scenario = _criteria.hosting_capacity_by_scenario(
            [
                (
                    str(r.get("Scenario", "peak")),
                    float(r["PV penetration (%)"]),
                    bool(r.get("Converged", True)),
                    _criteria.of_violation_count(r),
                )
                for r in hca_rows
            ]
        )
        hc_sg_peak = sg_by_scenario.get("peak", 0.0)
        hc_sg_min = sg_by_scenario.get("min_load", 0.0)
        hc_of_peak = of_by_scenario.get("peak", 0.0)
        hc_of_min = of_by_scenario.get("min_load", 0.0)
        hc_sg_overall = _criteria.hosting_capacity_overall(
            _scenario_entries(hca_rows, of=False)
        )
        hc_of_overall = _criteria.hosting_capacity_overall(
            _scenario_entries(hca_rows, of=True)
        )
        if sg_by_scenario:
            binding_scenario = min(sg_by_scenario, key=lambda s: sg_by_scenario[s])
        # S5: the PV nameplate in kW placed at the overall ICA-SG level in the
        # binding scenario (0.0 when no level is clean).
        placed_kw = [
            float(r.get("PV (kW)", 0.0))
            for r in hca_rows
            if str(r.get("Scenario", "peak")) == binding_scenario
            and float(r.get("PV penetration (%)", -1.0)) == hc_sg_overall
        ]
        hc_sg_kw = max(placed_kw) if placed_kw else 0.0
        sg_keys = tuple(c.key for c in _criteria.sg_criteria())
        binding_sg = _binding_from_rows(hca_rows, keys=sg_keys)
        binding_of = _binding_from_rows(hca_rows)
        binding = binding_of

    lhca = data.get("locational_hca")
    locational_table = []
    locational_baseline_infeasible_note = ""
    if lhca is not None and len(lhca):
        for _, row in lhca.head(20).iterrows():
            locational_table.append(
                {
                    "bus": row.get("Bus", ""),
                    "feeder": row.get("Feeder", ""),
                    "hc_kva": f"{row.get('HC_kVA', 0):.0f}",
                    "distance_km": f"{row.get('Distance_km', 0):.1f}",
                    "binding": row.get("Binding_criterion", ""),
                }
            )
        has_infeasible = "Binding_criterion" in lhca.columns and (
            lhca["Binding_criterion"] == "baseline_infeasible"
        ).any()
        if has_infeasible:
            locational_baseline_infeasible_note = (
                "One or more buses report 'baseline_infeasible': the feeder already violates a "
                "criterion with no PV present, so no hosting capacity can be attributed to PV at "
                "those buses."
            )

    if bundle is not None:
        typed_samples = bundle.samples

        def _violations(key: str, scenario: str) -> int:
            criterion = _criteria.criterion_by_key(key)
            return sum(
                _criteria.count_from(sample, criterion)
                for sample in typed_samples
                if sample.get("scenario", "peak") == scenario
            )
    else:

        def _violations(key: str, scenario: str) -> int:
            if key == "reverse_flow":
                return _count_rev(hca_rows, scenario)
            return _count_col(
                hca_rows, _criteria.criterion_by_key(key).csv_column, scenario
            )

    criteria_results = [
        {
            "name": c.label,
            "description": c.description,
            "violations_peak": _violations(c.key, "peak"),
            "violations_min_load": _violations(c.key, "min_load"),
            "binding": binding == c.key,
        }
        for c in _criteria.CRITERIA
    ]

    xc = data.get("crosscheck")
    if xc is not None and len(xc):
        max_diff = float(xc["abs diff"].max()) if "abs diff" in xc.columns else 0.0
        validation_text = (
            f"Independent pandapower Newton-Raphson power flow agrees with OpenDSS "
            f"to {max_diff * 100:.3f}% max bus-voltage difference."
        )
    else:
        validation_text = "*Pandapower cross-check not run for this study.*"

    sens = data.get("sensitivity")
    sensitivity_rows = []
    if sens is not None and len(sens):
        for _, row in sens.iterrows():
            sensitivity_rows.append(
                {
                    "parameter": row.get("parameter", ""),
                    "label": row.get("label", ""),
                    "delta": row.get("delta", 0.0),
                    "value": row.get("value", ""),
                    "hc_sg_peak": row.get("hc_sg_peak", 0.0),
                    "hc_sg_min": row.get("hc_sg_min", 0.0),
                    "binding": row.get("binding_criterion", ""),
                }
            )
        base_hc = next((r["hc_sg_peak"] for r in sensitivity_rows if r["parameter"] == "base"), 0.0)
        sensitivity_text = (
            f"A coarse sensitivity sweep around the base case (ICA-SG HC peak = {base_hc:g}%) "
            "varied voltage bounds, flicker threshold, and thermal limits. "
            "The table below shows how each assumption shifts the peak-load HC."
        )
    else:
        sensitivity_text = "*Sensitivity analysis not yet computed for this run.*"

    ts = data.get("timeseries")
    timeseries_rows = []
    if ts is not None and len(ts):
        for _, row in ts.iterrows():
            timeseries_rows.append(
                {
                    "step": int(row.get("Step", 0)),
                    "hour": float(row.get("Hour", 0.0)),
                    "min_v": float(row.get("Min p.u. voltage", 0.0)),
                    "max_v": float(row.get("Max p.u. voltage", 0.0)),
                    "losses_pct": float(row.get("Losses (%)", 0.0)),
                    "violations": int(row.get("Overvoltages", 0))
                    + int(row.get("Undervoltages", 0))
                    + int(row.get("Transformer overloads", 0))
                    + int(row.get("Line overloads", 0))
                    + (1 if row.get("Reverse flow") else 0),
                }
            )
        n_violating_steps = sum(1 for r in timeseries_rows if r["violations"] > 0)
        timeseries_text = (
            f"A 24-hour quasi-static time-series (QSTS) run was performed using synthetic "
            f"illustrative load and PV shapes. {n_violating_steps} of {len(timeseries_rows)} "
            "steps recorded at least one violation."
        )

        manifest_path = run_dir / "manifest.json"
        qsts_criteria = _criteria.QSTS_CRITERIA
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text())
            recorded = (manifest.get("config") or {}).get("criteria_evaluated")
            if recorded:
                qsts_criteria = tuple(recorded)
        timeseries_text += (
            " Criteria evaluated per step: "
            + ", ".join(sorted(qsts_criteria))
            + "."
        )
    else:
        timeseries_text = "*QSTS analysis not yet computed for this run.*"

    controls = data.get("controls")
    controls_row: dict | None = None
    if controls is not None and len(controls):
        controls_row = {
            "hc_with_sg": _controls_val(controls, "HC with controls (ICA-SG %)", 0.0),
            "hc_without_sg": _controls_val(controls, "HC without controls (ICA-SG %)", 0.0),
            "delta_sg": _controls_val(controls, "Delta ICA-SG (pp)", 0.0),
            "regulator_present": _controls_val(controls, "Regulator present", False),
            "capacitor_present": _controls_val(controls, "Capacitor control present", False),
        }
        controls_detected = bool(
            _controls_val(controls, "Controls detected", False)
        ) or bool(controls_row["regulator_present"] or controls_row["capacitor_present"])
        if controls_detected:
            controls_text = (
                f"Voltage controls are present (regulator={controls_row['regulator_present']}, "
                f"capacitor={controls_row['capacitor_present']}). Disabling controls reduces the "
                f"ICA-SG HC from {controls_row['hc_with_sg']:g}% to "
                f"{controls_row['hc_without_sg']:g}% "
                f"(delta {controls_row['delta_sg']:g} pp)."
            )
        else:
            controls_text = (
                "No voltage-regulating devices were detected on this feeder, so the "
                "controls-on and controls-off hosting-capacity cases are identical by "
                "construction."
            )
    else:
        controls_text = "*Voltage-control comparison not yet computed for this run.*"

    pw = data.get("private_wire")
    private_wire_rows: list[dict[str, Any]] = []
    if pw is not None and len(pw):
        for _, row in pw.iterrows():
            private_wire_rows.append(
                {
                    "scenario": str(row.get("Scenario", "")),
                    "net_kw": float(row.get("Net feeder power (kW)", 0.0)),
                    "poc": str(row.get("POC bus", "")),
                    "pv_kw": float(row.get("Remote PV (kW)", 0.0)),
                    "bess_kw": float(row.get("Remote BESS (kW)", 0.0)),
                    "bess_kwh": float(row.get("Remote BESS (kWh)", 0.0)),
                }
            )
        if private_wire_rows:
            augmented = next(
                (r for r in private_wire_rows if r["scenario"] == "with_private_wire"),
                private_wire_rows[-1],
            )
            baseline = next(
                (r for r in private_wire_rows if r["scenario"] == "baseline"),
                private_wire_rows[0],
            )
            delta = augmented["net_kw"] - baseline["net_kw"]
            private_wire_text = (
                f"The private wire scenario augments the feeder with a new 22 kV line from "
                f"bus `{augmented['poc']}` to a remote solar (+ optional BESS) facility. "
                f"With {augmented['pv_kw']:g} kW remote PV and {augmented['bess_kw']:g} kW / "
                f"{augmented['bess_kwh']:g} kWh BESS, the net feeder power shifts by "
                f"{delta:+.0f} kW relative to the baseline. The NREL Vietnam IP scope "
                "requires no back-feed; a sized BESS (via `--size-bess`) absorbs excess PV."
            )
        else:
            private_wire_text = "*Private wire scenario not yet computed for this run.*"
    else:
        private_wire_text = "*Private wire scenario not yet computed for this run.*"

    executive_summary = _study_executive_summary(
        hc_sg_overall=hc_sg_overall,
        hc_of_overall=hc_of_overall,
        hc_sg_peak=hc_sg_peak,
        hc_of_peak=hc_of_peak,
        hc_sg_kw=hc_sg_kw,
        binding_sg=binding_sg,
        binding_of=binding_of,
        binding_scenario=binding_scenario,
        n_under=_violations("undervoltage", "peak"),
        n_over=_violations("overvoltage", "peak"),
        n_xfmr=_violations("xfmr_overload", "peak"),
        n_line=_violations("line_overload", "peak"),
        n_rev=_violations("reverse_flow", "peak"),
        use_llm=use_llm,
    )
    recommendations = (
        f"The feeder-level ICA-SG hosting capacity is {hc_sg_overall:g}% overall "
        f"(peak {hc_sg_peak:g}% / min-load {hc_sg_min:g}%; the binding scenario is "
        f"'{binding_scenario}') and the ICA-OF hosting capacity is {hc_of_overall:g}% "
        f"overall. The ICA-SG binding criterion is '{binding_sg}' and the ICA-OF "
        "binding criterion is '" + binding_of + "'. "
        "Refer to the per-criterion sections and locational HC table for siting guidance."
    )

    interrupting_ratings_status, losses_criterion_status = _criterion_status_strings(run_dir)

    template_path = Path(__file__).parent.parent / "templates" / "report.md.j2"
    template = Template(template_path.read_text(encoding="utf-8"))
    md = template.render(
        title=title,
        timestamp=timestamp,
        master_file=master_file,
        master_file_sha256_16=master_hash,
        dss_grid_version=dss_grid_version,
        opendssdirect_version=opendssdirect_version,
        scenarios_summary=scenarios_summary,
        min_load_mult=min_load_mult,
        voltage_lower_pu=voltage.get("lower_pu", 0.95),
        voltage_upper_pu=voltage.get("upper_pu", 1.05),
        voltage_step_pct=voltage_step_pct,
        transformer_max_pu=loading.get("transformer_max_pu", 1.0),
        line_max_pu=loading.get("line_max_pu", 1.0),
        interrupting_ratings_status=interrupting_ratings_status,
        losses_criterion_status=losses_criterion_status,
        criteria_results=criteria_results,
        hc_sg_peak=hc_sg_peak,
        hc_of_peak=hc_of_peak,
        hc_sg_min_load=hc_sg_min,
        hc_of_min_load=hc_of_min,
        hc_sg_overall=hc_sg_overall,
        hc_of_overall=hc_of_overall,
        binding_criterion=binding,
        locational_hc_table=locational_table,
        locational_baseline_infeasible_note=locational_baseline_infeasible_note,
        validation_text=validation_text,
        sensitivity_text=sensitivity_text,
        sensitivity_rows=sensitivity_rows,
        timeseries_text=timeseries_text,
        timeseries_rows=timeseries_rows,
        controls_text=controls_text,
        controls_row=controls_row,
        private_wire_text=private_wire_text,
        private_wire_rows=private_wire_rows,
        executive_summary=executive_summary,
        recommendations=recommendations,
    )
    tea_results = data.get("tea_results")
    if tea_results is not None and len(tea_results):
        fx = float(meta.get("fx_vnd_per_usd", 25000.0))
        lines = [
            "\n## Techno-economic analysis (REopt fixture replay)\n",
            "| Scenario | NPV (USD) | NPV (VND equivalent) | LCOE (USD/kWh) | IRR | Payback |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for _, row in tea_results.iterrows():
            npv = float(row.get("npv_usd", 0.0))
            lines.append(
                f"| {row.get('scenario', '')} | {npv:,.0f} | {npv * fx:,.0f} | "
                f"{float(row.get('lcoe_usd_per_kwh', 0.0)):.4f} | "
                f"{row.get('irr', '')} | {row.get('simple_payback_years', '')} |"
            )
        lines.extend(
            [
                (
                    "\nThe model reports DER-versus-EVN-baseline economics only; "
                    "it does not assign grid-upgrade deferral value."
                ),
                "The far-case 350 MVA fault level and X/R=9 are assumed pending utility data.",
                (
                    "This is a single-site REopt approximation constrained by grid HCA, "
                    "not CADET network capacity-expansion optimization."
                ),
                (
                    "Tariff: EVN Decision 1279/QD-BCT (9 May 2025). FX: pinned "
                    "State Bank of Vietnam central-rate study value; see "
                    "`tea_defaults.yaml` for URLs and all assumptions.\n"
                ),
            ]
        )
        md += "\n".join(lines)

    validation_path = RunArtifacts(run_dir).path("validation")
    if validation_path.exists():
        md += _render_validation_section(validation_path)

    protection_path = RunArtifacts(run_dir).path("protection")
    if protection_path.exists():
        md += _render_protection_section(protection_path)

    stochastic_path = RunArtifacts(run_dir).path("stochastic")
    if stochastic_path.exists():
        md += _render_stochastic_section(stochastic_path, run_dir)

    smart_inverter_path = RunArtifacts(run_dir).path("smart_inverter")
    if smart_inverter_path.exists():
        md += _render_smart_inverter_section(smart_inverter_path)
    hourly_hca = data.get("hourly_hca")
    if hourly_hca is not None and len(hourly_hca):
        md += _render_hourly_section(hourly_hca)

    out = RunArtifacts(run_dir).path("study_report_md")
    out.write_text(md, encoding="utf-8")
    return out


def _render_validation_section(validation_path: Path) -> str:
    """Markdown for a ``validation.json`` (measured replication agreement)."""
    import json

    payload = json.loads(validation_path.read_text(encoding="utf-8"))
    metrics = payload.get("metrics", {})
    tolerances = payload.get("tolerances", {})
    passed = payload.get("passed", False)

    lines = [
        "\n## Replication validation\n",
        f"Overall: **{'PASS' if passed else 'FAIL'}**\n",
        "| Metric | Value | Tolerance |",
        "|---|---:|---:|",
    ]
    for key, value in metrics.items():
        if key == "n_buses":
            continue
        tol = tolerances.get(key)
        tol_str = f"{tol:.6g}" if isinstance(tol, int | float) else "—"
        val_str = f"{value:.6g}" if isinstance(value, int | float) else str(value)
        lines.append(f"| {key} | {val_str} | {tol_str} |")
    return "\n".join(lines) + "\n"


def _render_protection_section(protection_path: Path) -> str:
    """Markdown for a ``protection.csv`` (fault-current/protection impact by bus)."""
    import pandas as pd

    prot = pd.read_csv(protection_path)
    n_rows = len(prot)
    n_flagged = 0
    if n_rows and "Flagged" in prot.columns:
        n_flagged = int(prot["Flagged"].astype(str).str.lower().eq("true").sum())

    lines = [
        "\n## Protection impact\n",
        f"{n_rows} bus(es) assessed; {n_flagged} flagged.\n",
    ]
    if n_rows and "Delta (kA)" in prot.columns:
        top5 = prot.reindex(
            prot["Delta (kA)"].abs().sort_values(ascending=False).index
        ).head(5)
        lines.append(
            "| Bus | Baseline Isc (kA) | Max-penetration Isc (kA) | Delta (kA) "
            "| Rating (kA) | Flagged |"
        )
        lines.append("|---|---:|---:|---:|---:|---|")
        for _, row in top5.iterrows():
            rating = row.get("Rating (kA)", "")
            rating_str = f"{rating:.3f}" if isinstance(rating, int | float) else str(rating)
            lines.append(
                f"| {row['Bus']} | {row['Baseline Isc (kA)']:.3f} | "
                f"{row['Max-penetration Isc (kA)']:.3f} | {row['Delta (kA)']:+.3f} | "
                f"{rating_str} | {row['Flagged']} |"
            )
    return "\n".join(lines) + "\n"


def _render_smart_inverter_section(smart_inverter_path: Path) -> str:
    """Markdown for a ``smart_inverter.csv`` (plain-vs-smart HC comparison)."""
    import pandas as pd

    df = pd.read_csv(smart_inverter_path)
    mode = _controls_val(df, "mode", "volt-var")
    plain_sg = _controls_val(df, "hc_plain_sg", 0.0)
    smart_sg = _controls_val(df, "hc_smart_sg", 0.0)
    delta_sg = _controls_val(df, "delta_sg", 0.0)
    plain_of = _controls_val(df, "hc_plain_of", 0.0)
    smart_of = _controls_val(df, "hc_smart_of", 0.0)
    delta_of = _controls_val(df, "delta_of", 0.0)
    lines = [
        "\n## Smart-inverter hosting-capacity uplift\n",
        (
            f"With IEEE 1547-2018 `{mode}` control, hosting capacity rises from "
            f"{plain_sg:g}% to {smart_sg:g}% ICA-SG (uplift {delta_sg:g} pp) and from "
            f"{plain_of:g}% to {smart_of:g}% ICA-OF (uplift {delta_of:g} pp)."
        ),
        "",
        "| Definition | Plain PV HC (%) | Smart-inverter HC (%) | Uplift (pp) |",
        "|---|---:|---:|---:|",
        f"| ICA-SG | {plain_sg:g} | {smart_sg:g} | {delta_sg:g} |",
        f"| ICA-OF | {plain_of:g} | {smart_of:g} | {delta_of:g} |",
    ]
    return "\n".join(lines) + "\n"


def _render_hourly_section(hourly: Any) -> str:
    """Markdown for an ``hourly_hca`` table (per-hour hosting capacity).

    Names the binding hour — the lowest ICA-SG hour, ties broken by hour
    order — and tabulates every hour's multipliers and ICA-SG/ICA-OF.
    """
    rows = hourly.to_dict("records") if len(hourly) else []
    sg = [(str(r.get("Hour", "")), float(r.get("ICA-SG (%)", 0.0))) for r in rows]
    binding = min(sg, key=lambda t: (t[1], t[0]))[0] if sg else "n/a"
    overall_sg = min((v for _, v in sg), default=0.0)
    overall_of = min((float(r.get("ICA-OF (%)", 0.0)) for r in rows), default=0.0)
    lines = [
        "\n## Hourly hosting capacity\n",
        (
            f"Across {len(rows)} hourly scenarios, the overall hosting capacity is "
            f"{overall_sg:g}% ICA-SG / {overall_of:g}% ICA-OF, and the binding hour is "
            f"'{binding}' — the lowest ICA-SG hour (ties broken by hour order), "
            "so the minimum across hours decides, exactly as the minimum across "
            "the peak+min_load envelope decides the headline number."
        ),
        "",
        "| Hour | Load multiplier | PV multiplier | ICA-SG (%) | ICA-OF (%) |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r.get('Hour', '')} | {float(r.get('Load multiplier', 0.0)):.3f} | "
            f"{float(r.get('PV multiplier', 0.0)):.3f} | "
            f"{float(r.get('ICA-SG (%)', 0.0)):g} | {float(r.get('ICA-OF (%)', 0.0)):g} |"
        )
    return "\n".join(lines) + "\n"


def _render_stochastic_section(stochastic_path: Path, run_dir: Path) -> str:
    """Markdown for a ``stochastic.json`` (Monte-Carlo HC uncertainty).

    Also renders the ``_fig_stochastic_hc`` percentile-band figure to
    ``stochastic_hc.png`` beside the report and links it, when the
    ``[report]`` extra (plotly + kaleido) is importable; otherwise the
    section is text-only.
    """
    import json

    payload = json.loads(stochastic_path.read_text(encoding="utf-8"))
    result = payload.get("result", {})
    p10, p50, p90 = result.get("p10_pct"), result.get("p50_pct"), result.get("p90_pct")
    n_trials = result.get("n_trials")
    criteria_evaluated = result.get("criteria_evaluated")

    lines = [
        "\n## Hosting-capacity uncertainty\n",
        (
            f"Over {n_trials} Monte-Carlo PV-siting trials, hosting capacity is "
            f"P10={p10:g}% / P50={p50:g}% / P90={p90:g}%."
        ),
    ]
    if criteria_evaluated:
        lines.append(
            "Criteria evaluated per trial: " + ", ".join(sorted(criteria_evaluated)) + "."
        )
    else:
        # Older runs (pre-v1.19.0) did not record the subset; do not fabricate it.
        lines.append(
            "*(The per-trial criteria subset was not recorded by the version that "
            "produced this run.)*"
        )
    try:
        import pandas as pd

        from dss_grid.reporting.figures import _fig_stochastic_hc

        trial_df = pd.DataFrame({"HC (%)": result.get("trial_hc_pct", [])})
        fig = _fig_stochastic_hc(trial_df)
        png_path = RunArtifacts(run_dir).path("stochastic_png")
        fig.write_image(str(png_path), width=1200, height=675, scale=2)
        lines.append(f"\n![Stochastic hosting-capacity distribution]({png_path.name})")
    except ImportError:
        pass
    return "\n".join(lines) + "\n"


def _count_col(rows: list[dict[str, Any]], col: str, scenario: str) -> int:
    """Sum a violation column across rows matching ``scenario``."""
    vals = [r.get(col, 0) for r in rows if r.get("Scenario") == scenario]
    return sum(int(v) for v in vals if v is not None)


def _count_rev(rows: list[dict[str, Any]], scenario: str) -> int:
    """Count reverse-flow occurrences in a scenario."""
    return sum(1 for r in rows if r.get("Scenario") == scenario and r.get("Reverse flow", False))


def format_capacity_kw(hc_kw: float, hc_pct: float) -> str:
    """Format a hosting capacity as ``8.40 MW (150% of connected load)`` or ``412 kW (50%)``.

    Penetration is percent of connected load kVA; ``hc_kw`` is the PV nameplate
    in kW placed at that level in the binding scenario (S5 of the
    surface-parity plan). Shared by the study executive summary and the
    ``dss-grid hca`` console output so both surfaces quote the same figure.
    """
    if hc_kw >= 1000:
        return f"{hc_kw / 1000:.2f} MW ({hc_pct:g}% of connected load)"
    return f"{hc_kw:.0f} kW ({hc_pct:g}%)"


def _study_executive_summary(
    *,
    hc_sg_overall: float,
    hc_of_overall: float,
    hc_sg_peak: float,
    hc_of_peak: float,
    hc_sg_kw: float,
    binding_sg: str,
    binding_of: str,
    binding_scenario: str,
    n_under: int,
    n_over: int,
    n_xfmr: int,
    n_line: int,
    n_rev: int,
    use_llm: bool,
) -> str:
    """Build a coherent study-grade executive summary from HC facts.

    Quotes the *overall* ICA-SG/ICA-OF numbers (minimum across evaluated
    scenarios — the binding scenario decides), names the SG- and OF-binding
    criteria separately, and states which scenario binds. The per-scenario
    peak values are kept for context. The ICA-SG figure is also stated as a
    PV nameplate (``hc_sg_kw`` kW at the overall level in the binding
    scenario) per S5.
    """
    if use_llm:
        try:
            from dss_grid.agent import narrate_run

            return narrate_run(n_under, n_over, n_xfmr, n_line, None, None, hc_sg_peak)
        except Exception:
            pass
    capacity = format_capacity_kw(hc_sg_kw, hc_sg_overall)
    thermal_voltage = n_under + n_over + n_xfmr + n_line
    if thermal_voltage == 0 and n_rev == 0:
        if hc_sg_overall > 0:
            return (
                f"The feeder is clean at the base case and can host up to {capacity} "
                f"of PV overall (the binding scenario is '{binding_scenario}') before "
                "voltage or thermal limits bind."
            )
        return (
            "The feeder meets all voltage and thermal limits at the analysed operating point, "
            "but the hosting capacity is 0% because no penetration levels were evaluated."
        )
    scenario_note = f" across all evaluated scenarios; the binding scenario is '{binding_scenario}'"
    if binding_of == "reverse_flow" and binding_sg == "none":
        return (
            f"The feeder is electrically healthy from a voltage and thermal standpoint, but "
            f"reverse power flow binds the ICA-OF hosting capacity at {hc_of_overall:g}%. "
            f"The ICA-SG hosting capacity is {capacity}{scenario_note}."
        )
    if binding_of != "none":
        return (
            f"The ICA-SG binding criterion is '{binding_sg}' and the ICA-OF binding criterion "
            f"is '{binding_of}'. The overall ICA-SG hosting capacity is {capacity} "
            f"(peak {hc_sg_peak:g}%) and the overall ICA-OF hosting capacity is "
            f"{hc_of_overall:g}% (peak {hc_of_peak:g}%){scenario_note}."
        )
    return (
        f"The overall ICA-SG hosting capacity is {capacity} and the overall ICA-OF "
        f"hosting capacity is {hc_of_overall:g}%{scenario_note}."
    )


def _binding_from_rows(
    rows: list[dict[str, Any]], keys: Sequence[str] | None = None
) -> str:
    """Infer the binding criterion from HCA CSV rows.

    Ranks by the lowest ``PV penetration (%)`` at which each criterion first
    violates, not by raw row order — rows are written scenario-major (all of
    one scenario, then all of the next), so row index conflates "which
    scenario block" with "how early within it" a violation occurred. Shares
    :func:`dss_grid.criteria.binding_criterion_from_counts` with
    :func:`dss_grid.hosting_capacity.binding_criterion`, so both agree on tie
    order and on which criteria (including protection and losses) exist.
    ``keys`` restricts the considered criteria (the ICA-SG envelope passes
    its seven).
    """
    entries = [
        (
            r["PV penetration (%)"],
            {c.key: _criteria.count_from(r, c) for c in _criteria.CRITERIA},
        )
        for r in rows
    ]
    return _criteria.binding_criterion_from_counts(entries, keys=keys)
