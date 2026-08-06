"""Provider-agnostic agent loop.

The agent plans a study from a natural-language goal, calls the analyzer tools,
and writes a markdown narrative. With ``provider="none"`` it runs a deterministic
scripted plan, so the entire package has zero LLM dependencies at import time.

Pluggable backends:
- ``"none"``              — deterministic scripted plan (no network, no API key)
- ``"anthropic"``         — Claude via the ``anthropic`` SDK
- ``"openai-compatible"`` — any OpenAI-protocol endpoint (Ollama, vLLM, ...)

The optional SDKs live behind the ``[agent]`` extra and are imported lazily.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

Provider = Literal["none", "anthropic", "openai-compatible"]

# Default models, overridable via the ``DSS_GRID_MODEL`` environment variable.
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = (
    "You are a distribution-system analyst. Given a goal, plan and execute a "
    "hosting-capacity / violations study using the provided tools, then write a "
    "concise markdown report of what you found. Prefer discovering feeders first, "
    "then solving and sweeping each, then summarizing. Always finish with a short "
    "natural-language interpretation. Beyond the core discover/solve/sweep loop, "
    "tools are also available for: locational (per-bus) hosting-capacity maps, "
    "voltage-control (regulator/cap-bank) comparison, threshold sensitivity sweeps, "
    "24-step QSTS time series, an independent pandapower power-flow cross-check, "
    "private-wire (DPPA) grid-impact studies, fixture-replayed REopt techno-economic "
    "scenarios, measured replication validation against partner data, PV-aware "
    "protection/fault-current impact, Monte-Carlo stochastic hosting-capacity "
    "uncertainty (P10/P50/P90), and smart-inverter (IEEE 1547-2018 volt-var/volt-watt) "
    "hosting-capacity uplift. Use them when the goal calls for that depth."
)


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    fn: Callable


class ToolRegistry:
    """Wraps the analyzer functions as JSON-schema'd tools the agent can call."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [
            {"name": t.name, "description": t.description, "input_schema": t.schema}
            for t in self._tools.values()
        ]

    def call(self, name: str, **kwargs):
        return self._tools[name].fn(**kwargs)


# --------------------------------------------------------------------------- #
# Tool implementations (JSON-serializable in/out so an LLM can drive them)
# --------------------------------------------------------------------------- #
def _tool_discover_feeders(root: str) -> list[dict[str, Any]]:
    from dss_grid.discover import find_feeders

    return [
        {"station": f.station, "feeder": f.feeder, "master_file": str(f.master_file)}
        for f in find_feeders(Path(root))
    ]


def _tool_solve_snapshot(master_file: str, output_dir: str) -> dict:
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    a = analyze_snapshot(Path(master_file))
    write_snapshot_csvs(Path(output_dir), a)
    return {
        "converged": a.result.converged,
        "total_power_kw": a.result.total_power_kw,
        "losses_kw": a.result.losses_kw,
        "pct_losses": a.result.pct_losses,
        "n_undervoltages": len(a.undervoltages),
        "n_overvoltages": len(a.overvoltages),
        "n_transformer_overloads": len(a.transformer_overloads),
        "n_line_overloads": len(a.line_overloads),
        "min_pu_voltage": a.bus_voltages[0][0] if a.bus_voltages else None,
        "max_pu_voltage": a.bus_voltages[-1][0] if a.bus_voltages else None,
        "output_dir": str(output_dir),
    }


def _tool_sweep_hosting_capacity(
    master_file: str, output_dir: str, penetrations: list[float] | None = None
) -> dict:
    from dss_grid.hosting_capacity import hosting_capacity_of, hosting_capacity_sg, sweep
    from dss_grid.reporter import write_hca_csv

    pens = penetrations or [0, 25, 50, 100, 150, 200]
    samples = sweep(Path(master_file), pens)
    write_hca_csv(Path(output_dir), samples)
    hc_sg = hosting_capacity_sg(samples)
    hc_of = hosting_capacity_of(samples)
    return {
        "hosting_capacity_pct": hc_sg,  # legacy key, points at SG (kept for back-compat)
        "hosting_capacity_sg_pct": hc_sg,
        "hosting_capacity_of_pct": hc_of,
        "samples": [
            {
                "penetration_pct": s.penetration_pct,
                "total_violations": s.total_violations,
                "min_pu_voltage": s.min_pu_voltage,
                "max_pu_voltage": s.max_pu_voltage,
            }
            for s in samples
        ],
        "output_dir": str(output_dir),
    }


def _tool_write_report(run_dir: str, use_llm: bool = False) -> dict:
    from dss_grid.reporter import write_html_report, write_markdown_report

    html = write_html_report(Path(run_dir))
    md = write_markdown_report(Path(run_dir), use_llm=use_llm)
    return {"html": str(html), "markdown": str(md)}


def _tool_locational_hc_map(master_file: str, output_dir: str, hi: float = 10000.0) -> dict:
    from dss_grid.hosting_capacity import locational_hosting_capacity
    from dss_grid.reporter import write_locational_hca_csv

    results = locational_hosting_capacity(Path(master_file), hi=hi)
    csv_path = write_locational_hca_csv(Path(output_dir), results)
    hc_values = [r.hc_kva for r in results]
    return {
        "n_buses": len(results),
        "min_hc_kva": min(hc_values) if hc_values else 0.0,
        "max_hc_kva": max(hc_values) if hc_values else 0.0,
        "csv": str(csv_path),
    }


def _tool_controls_comparison(master_file: str, penetrations: list[float] | None = None) -> dict:
    from dss_grid.hosting_capacity import controls_comparison

    return controls_comparison(Path(master_file), penetrations_pct=penetrations)


def _tool_sensitivity_sweep(master_file: str, output_dir: str) -> dict:
    from dss_grid.hosting_capacity import sensitivity_sweep
    from dss_grid.reporter import write_sensitivity_csv

    rows = sensitivity_sweep(Path(master_file))
    write_sensitivity_csv(Path(output_dir), rows)
    return {"n_variations": len(rows), "rows": rows}


def _tool_run_timeseries(
    master_file: str, output_dir: str, n_steps: int = 24, penetration_pct: float = 100.0
) -> dict:
    from dss_grid.reporter import write_timeseries_csv
    from dss_grid.solver import solve_timeseries

    results = solve_timeseries(
        Path(master_file), n_steps=n_steps, penetration_pct=penetration_pct
    )
    write_timeseries_csv(Path(output_dir), results)
    max_violation_steps = sum(
        1
        for r in results
        if (r.n_overvoltages + r.n_undervoltages + r.n_xfmr_overloads + r.n_line_overloads) > 0
    )
    return {
        "n_steps": len(results),
        "max_violation_steps": max_violation_steps,
        "min_pu_voltage": min((r.min_pu_voltage for r in results), default=0.0),
        "max_pu_voltage": max((r.max_pu_voltage for r in results), default=0.0),
    }


def _tool_crosscheck_powerflow(master_file: str) -> dict:
    from dss_grid.crosscheck import solve_pandapower

    result = solve_pandapower(Path(master_file))
    return {
        "n_exceedances": len(result.exceedances()),
        "buses_compared": len(result.comparison),
    }


def _tool_private_wire_study(
    master_file: str,
    poc: str,
    distance_km: float = 10.0,
    remote_pv_kw: float = 0.0,
    remote_bess_kw: float = 0.0,
    remote_bess_kwh: float = 0.0,
    scenario: str = "near",
    bess_dispatch: str = "charging",
    output_dir: str = "runs/agent/private-wire",
) -> dict:
    from dss_grid.config import PrivateWireConfig
    from dss_grid.studies import run_private_wire_study

    cfg = PrivateWireConfig(
        point_of_connection=poc,
        line_length_km=distance_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=remote_bess_kw,
        remote_bess_kwh=remote_bess_kwh,
        scenario=scenario,
        bess_dispatch=bess_dispatch,
    )
    return run_private_wire_study(Path(master_file), cfg, output_dir=Path(output_dir))


def _tool_tea_study(
    master_file: str,
    scenario: str = "all",
    from_run: str | None = None,
    output_dir: str = "runs/agent/tea",
) -> dict:
    from dss_grid.config import load_tea_config
    from dss_grid.studies import run_tea_study

    cfg = load_tea_config({"scenario": scenario})
    rows = run_tea_study(
        Path(master_file),
        cfg,
        from_run=Path(from_run) if from_run else None,
        output_dir=Path(output_dir),
    )
    return {"scenarios": rows}


def _tool_validate_replication(
    master_file: str, partner_dir: str, output_dir: str = "runs/agent/validate"
) -> dict:
    from dss_grid.validation import validate

    return validate(Path(master_file), Path(partner_dir), Path(output_dir))


def _tool_protection_report(
    master_file: str,
    output_dir: str = "runs/agent/protection",
    penetrations: list[float] | None = None,
) -> dict:
    from dss_grid.hosting_capacity import protection_report
    from dss_grid.protection import parse_interrupting_ratings
    from dss_grid.reporter import write_protection_csv

    pens = penetrations or [0.0, 50.0, 100.0]
    ratings = parse_interrupting_ratings(Path(master_file))
    rows = protection_report(Path(master_file), pens, interrupting_ratings=ratings or None)
    csv_path = write_protection_csv(Path(output_dir), rows)
    n_flagged = sum(1 for r in rows if r["Flagged"])
    return {"n_buses": len(rows), "n_flagged": n_flagged, "csv": str(csv_path)}


def _tool_stochastic_hc(
    master_file: str,
    penetrations: list[float] | None = None,
    n_trials: int = 20,
    seed: int = 0,
) -> dict:
    from dataclasses import asdict

    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    pens = penetrations or [0.0, 25.0, 50.0, 100.0]
    result = stochastic_hosting_capacity(Path(master_file), pens, n_trials=n_trials, seed=seed)
    return asdict(result)


def _tool_smart_inverter_hc(master_file: str, mode: str = "volt-var") -> dict:
    from dss_grid.hosting_capacity import smart_inverter_comparison

    return smart_inverter_comparison(Path(master_file), mode=mode)


def build_default_registry() -> ToolRegistry:
    """Register the analyzer functions as agent tools."""
    reg = ToolRegistry()
    reg.register(
        Tool(
            "discover_feeders",
            "List every (station, feeder, master_file) under a model root directory.",
            {
                "type": "object",
                "properties": {"root": {"type": "string"}},
                "required": ["root"],
            },
            _tool_discover_feeders,
        )
    )
    reg.register(
        Tool(
            "solve_snapshot",
            "Solve one feeder snapshot and write partner-compatible CSVs; returns "
            "loss and violation counts.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "output_dir": {"type": "string"},
                },
                "required": ["master_file", "output_dir"],
            },
            _tool_solve_snapshot,
        )
    )
    reg.register(
        Tool(
            "sweep_hosting_capacity",
            "Run a PV hosting-capacity sweep on one feeder; returns the hosting "
            "capacity and per-level violation counts.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "penetrations": {"type": "array", "items": {"type": "number"}},
                },
                "required": ["master_file", "output_dir"],
            },
            _tool_sweep_hosting_capacity,
        )
    )
    reg.register(
        Tool(
            "write_report",
            "Render the Plotly HTML + markdown report for a completed run directory.",
            {
                "type": "object",
                "properties": {
                    "run_dir": {"type": "string"},
                    "use_llm": {"type": "boolean"},
                },
                "required": ["run_dir"],
            },
            _tool_write_report,
        )
    )
    reg.register(
        Tool(
            "locational_hc_map",
            "Compute per-bus locational hosting capacity across every candidate bus "
            "on a feeder; slow (parallel solves per bus), use for LLM-driven runs only.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "hi": {"type": "number"},
                },
                "required": ["master_file", "output_dir"],
            },
            _tool_locational_hc_map,
        )
    )
    reg.register(
        Tool(
            "controls_comparison",
            "Compare hosting capacity with voltage controls (regulators/cap banks) "
            "active vs disabled.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "penetrations": {"type": "array", "items": {"type": "number"}},
                },
                "required": ["master_file"],
            },
            _tool_controls_comparison,
        )
    )
    reg.register(
        Tool(
            "sensitivity_sweep",
            "Run a coarse hosting-capacity sensitivity sweep over threshold/assumption "
            "variations (voltage bounds, flicker step, thermal limits).",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "output_dir": {"type": "string"},
                },
                "required": ["master_file", "output_dir"],
            },
            _tool_sensitivity_sweep,
        )
    )
    reg.register(
        Tool(
            "run_timeseries",
            "Run a 24-step (or custom) quasi-static time-series (QSTS) at a given PV "
            "penetration and summarize voltage/violation extremes.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "n_steps": {"type": "integer"},
                    "penetration_pct": {"type": "number"},
                },
                "required": ["master_file", "output_dir"],
            },
            _tool_run_timeseries,
        )
    )
    reg.register(
        Tool(
            "crosscheck_powerflow",
            "Independently validate an OpenDSS snapshot solve against a pandapower "
            "Newton-Raphson power flow; returns bus-voltage agreement.",
            {
                "type": "object",
                "properties": {"master_file": {"type": "string"}},
                "required": ["master_file"],
            },
            _tool_crosscheck_powerflow,
        )
    )
    reg.register(
        Tool(
            "private_wire_study",
            "Run a private-wire (DPPA) grid-impact study: a new 22 kV line from a "
            "point of connection to remote PV (+ optional BESS).",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "poc": {"type": "string"},
                    "distance_km": {"type": "number"},
                    "remote_pv_kw": {"type": "number"},
                    "remote_bess_kw": {"type": "number"},
                    "remote_bess_kwh": {"type": "number"},
                    "scenario": {"type": "string"},
                    "output_dir": {"type": "string"},
                },
                "required": ["master_file", "poc"],
            },
            _tool_private_wire_study,
        )
    )
    reg.register(
        Tool(
            "tea_study",
            "Run fixture-replayed REopt techno-economic scenarios (EVN baseline, "
            "rooftop PV+BESS, private-wire near/far) for a feeder.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "scenario": {"type": "string"},
                    "from_run": {"type": "string"},
                    "output_dir": {"type": "string"},
                },
                "required": ["master_file"],
            },
            _tool_tea_study,
        )
    )
    reg.register(
        Tool(
            "validate_replication",
            "Measure replication agreement (voltage RMSE, violation-set Jaccard, "
            "loading/loss error) against a partner snapshot directory.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "partner_dir": {"type": "string"},
                    "output_dir": {"type": "string"},
                },
                "required": ["master_file", "partner_dir"],
            },
            _tool_validate_replication,
        )
    )
    reg.register(
        Tool(
            "protection_report",
            "Report per-bus fault-current impact of PV penetration (baseline vs "
            "PV-scaled Isc, delta, rating, flagged) using an in-place fault study.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "penetrations": {"type": "array", "items": {"type": "number"}},
                },
                "required": ["master_file"],
            },
            _tool_protection_report,
        )
    )
    reg.register(
        Tool(
            "stochastic_hc",
            "Quantify hosting-capacity uncertainty via Monte-Carlo PV siting; "
            "returns the P10/P50/P90 distribution over random load-bus subsets.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "penetrations": {"type": "array", "items": {"type": "number"}},
                    "n_trials": {"type": "integer"},
                    "seed": {"type": "integer"},
                },
                "required": ["master_file"],
            },
            _tool_stochastic_hc,
        )
    )
    reg.register(
        Tool(
            "smart_inverter_hc",
            "Compare hosting capacity with plain PV vs IEEE 1547-2018 smart-inverter "
            "(volt-var or volt-watt) PV.",
            {
                "type": "object",
                "properties": {
                    "master_file": {"type": "string"},
                    "mode": {"type": "string"},
                },
                "required": ["master_file"],
            },
            _tool_smart_inverter_hc,
        )
    )
    return reg


class Agent:
    def __init__(self, registry: ToolRegistry | None = None, provider: str = "none") -> None:
        self.registry = registry or build_default_registry()
        self.provider: str = provider

    def run(
        self, goal: str, root: Path | None = None, output_dir: Path = Path("runs/agent")
    ) -> str:
        """Plan and execute. Returns the path to the written markdown report."""
        if self.provider == "none":
            return self._run_scripted(goal, root, Path(output_dir))
        if self.provider == "anthropic":
            return self._run_anthropic(goal, Path(output_dir))
        if self.provider == "openai-compatible":
            return self._run_openai(goal, Path(output_dir))
        raise ValueError(f"unknown provider: {self.provider}")

    # ----------------------------------------------------------------- #
    # Deterministic plan — no LLM. Discovers, solves, sweeps, compares.
    # ----------------------------------------------------------------- #
    def _run_scripted(self, goal: str, root: Path | None, output_dir: Path) -> str:
        if root is None:
            raise ValueError("provider='none' needs a model root (pass --root)")
        output_dir.mkdir(parents=True, exist_ok=True)
        feeders = self.registry.call("discover_feeders", root=str(root))
        if not feeders:
            raise ValueError(f"no feeders found under {root}")

        rows = []
        for f in feeders:
            run_dir = str(output_dir / f["station"] / f["feeder"])
            snap = self.registry.call(
                "solve_snapshot", master_file=f["master_file"], output_dir=run_dir
            )
            hca = self.registry.call(
                "sweep_hosting_capacity", master_file=f["master_file"], output_dir=run_dir
            )
            self.registry.call("write_report", run_dir=run_dir, use_llm=False)
            rows.append((f, snap, hca, Path(run_dir)))

        return self._write_comparison(goal, output_dir, rows)

    def _write_comparison(self, goal: str, output_dir: Path, rows: list) -> str:
        lines = [
            "# dss-grid agent report",
            "",
            f"**Goal:** {goal}",
            f"**Date:** {date.today().isoformat()}",
            "**Provider:** none (deterministic plan)",
            "",
            "## Per-feeder comparison",
            "",
            "| Station | Feeder | Losses % | Under-V | Over-V | Xfmr | Line | "
            "min p.u. | HC (SG) | HC (OF) |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for f, snap, hca, *_ in rows:
            minv = snap["min_pu_voltage"]
            lines.append(
                (
                    "| {st} | {fd} | {pl:.2f} | {uv} | {ov} | {x} | {ln} | {mn} | "
                    "{hcsg:g}% | {hcof:g}% |"
                ).format(
                    st=f["station"],
                    fd=f["feeder"],
                    pl=snap["pct_losses"],
                    uv=snap["n_undervoltages"],
                    ov=snap["n_overvoltages"],
                    x=snap["n_transformer_overloads"],
                    ln=snap["n_line_overloads"],
                    mn=f"{minv:.3f}" if minv is not None else "n/a",
                    hcsg=hca.get("hosting_capacity_sg_pct", hca["hosting_capacity_pct"]),
                    hcof=hca.get("hosting_capacity_of_pct", hca["hosting_capacity_pct"]),
                )
            )

        tea_narration = self._collect_tea_narration(rows)
        if tea_narration:
            lines += ["", "## Techno-economic analysis", "", tea_narration]

        lines += ["", "## Interpretation", "", self._compare_prose(rows), ""]
        out = output_dir / "REPORT.md"
        out.write_text("\n".join(lines), encoding="utf-8")
        return str(out)

    @staticmethod
    def _collect_tea_narration(rows: list) -> str:
        import csv as _csv

        all_results: list[dict[str, Any]] = []
        breakeven_km: float | None = None
        for *_, run_dir in rows:
            tea_csv = Path(run_dir) / "tea_results.csv"
            if tea_csv.exists():
                with open(tea_csv, encoding="utf-8") as fh:
                    all_results.extend(_csv.DictReader(fh))
            sweep_csv = Path(run_dir) / "tea_sweep.csv"
            if sweep_csv.exists():
                with open(sweep_csv, encoding="utf-8") as fh:
                    for row in _csv.DictReader(fh):
                        bk = row.get("breakeven_km")
                        if bk and bk not in ("", "None", "nan"):
                            try:
                                breakeven_km = float(bk)
                            except ValueError:
                                pass
        if not all_results:
            return ""
        return narrate_tea(all_results, breakeven_km)

    @staticmethod
    def _compare_prose(rows: list) -> str:
        def hc_sg(hca: dict[str, Any]) -> float:
            return hca.get("hosting_capacity_sg_pct", hca["hosting_capacity_pct"])

        def hc_of(hca: dict[str, Any]) -> float:
            return hca.get("hosting_capacity_of_pct", hca["hosting_capacity_pct"])

        best = max(rows, key=lambda r: hc_sg(r[2]))
        worst = min(rows, key=lambda r: hc_sg(r[2]))
        parts = []
        for f, snap, hca, *_ in rows:
            total = (
                snap["n_undervoltages"]
                + snap["n_overvoltages"]
                + snap["n_transformer_overloads"]
                + snap["n_line_overloads"]
            )
            state = (
                "violation-free at base case" if total == 0 else f"{total} base-case violation(s)"
            )
            parts.append(
                f"Feeder {f['feeder']} ({f['station']}): {state}, "
                f"hosting capacity {hc_sg(hca):g}% (SG) / {hc_of(hca):g}% (OF)."
            )
        summary = (
            f" Highest PV headroom (SG): feeder {best[0]['feeder']} "
            f"({hc_sg(best[2]):g}%); lowest: feeder {worst[0]['feeder']} "
            f"({hc_sg(worst[2]):g}%)."
        )
        return " ".join(parts) + summary

    # ----------------------------------------------------------------- #
    # LLM-backed loops (require the [agent] extra + credentials)
    # ----------------------------------------------------------------- #
    def _run_anthropic(self, goal: str, output_dir: Path) -> str:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("provider='anthropic' requires ANTHROPIC_API_KEY to be set.")
        import anthropic

        output_dir.mkdir(parents=True, exist_ok=True)
        client = anthropic.Anthropic()
        model = os.environ.get("DSS_GRID_MODEL", DEFAULT_ANTHROPIC_MODEL)
        tools = self.registry.schemas()
        messages: list[dict[str, Any]] = [{"role": "user", "content": goal}]
        final_text = ""
        for _ in range(16):  # hard cap on tool-use turns
            resp = client.messages.create(
                model=model,
                max_tokens=2048,
                system=SYSTEM_PROMPT,
                tools=tools,
                messages=messages,
            )
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                final_text = "".join(
                    b.text for b in resp.content if getattr(b, "type", "") == "text"
                )
                break
            tool_results = []
            for block in resp.content:
                if getattr(block, "type", "") == "tool_use":
                    try:
                        out = self.registry.call(block.name, **block.input)
                        content = json.dumps(out, default=str)
                    except Exception as exc:  # surface tool errors to the model
                        content = json.dumps({"error": str(exc)})
                    tool_results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": content}
                    )
            messages.append({"role": "user", "content": tool_results})
        out = output_dir / "REPORT.md"
        out.write_text(f"# dss-grid agent report\n\n**Goal:** {goal}\n\n{final_text}\n", "utf-8")
        return str(out)

    def _run_openai(self, goal: str, output_dir: Path) -> str:
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("provider='openai-compatible' requires OPENAI_API_KEY to be set.")
        from openai import OpenAI

        output_dir.mkdir(parents=True, exist_ok=True)
        client = OpenAI(base_url=os.environ.get("OPENAI_BASE_URL"))
        model = os.environ.get("DSS_GRID_MODEL", DEFAULT_OPENAI_MODEL)
        tools = [
            {
                "type": "function",
                "function": {
                    "name": s["name"],
                    "description": s["description"],
                    "parameters": s["input_schema"],
                },
            }
            for s in self.registry.schemas()
        ]
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": goal},
        ]
        final_text = ""
        for _ in range(16):
            resp = client.chat.completions.create(model=model, tools=tools, messages=messages)
            msg = resp.choices[0].message
            messages.append(msg.model_dump(exclude_none=True))
            if not msg.tool_calls:
                final_text = msg.content or ""
                break
            for call in msg.tool_calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    out = self.registry.call(call.function.name, **args)
                    content = json.dumps(out, default=str)
                except Exception as exc:
                    content = json.dumps({"error": str(exc)})
                messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
        out = output_dir / "REPORT.md"
        out.write_text(f"# dss-grid agent report\n\n**Goal:** {goal}\n\n{final_text}\n", "utf-8")
        return str(out)


def narrate_run(n_under, n_over, n_xfmr, n_line, min_v, max_v, hosting) -> str:
    """LLM-generated one-paragraph interpretation for ``write_markdown_report``.

    Uses Anthropic when ``ANTHROPIC_API_KEY`` is set; otherwise raises so the
    caller falls back to deterministic prose.
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("no LLM provider configured")
    import anthropic

    client = anthropic.Anthropic()
    model = os.environ.get("DSS_GRID_MODEL", DEFAULT_ANTHROPIC_MODEL)
    facts = (
        f"undervoltage_buses={n_under}, overvoltage_buses={n_over}, "
        f"transformer_overloads={n_xfmr}, line_overloads={n_line}, "
        f"min_pu={min_v}, max_pu={max_v}, hosting_capacity_pct={hosting}"
    )
    resp = client.messages.create(
        model=model,
        max_tokens=300,
        messages=[
            {
                "role": "user",
                "content": (
                    "Write a concise 2-3 sentence engineering interpretation of this "
                    f"distribution feeder snapshot. Facts: {facts}"
                ),
            }
        ],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def narrate_tea(results: list[dict[str, Any]], breakeven_km: float | None = None) -> str:
    """Deterministic TEA narration suitable for offline reports and agent context."""
    if not results:
        return "No techno-economic results are available."
    best = max(results, key=lambda row: float(row.get("npv_usd", 0.0)))
    crossing = (
        f" The private-wire breakeven distance is {breakeven_km:.1f} km."
        if breakeven_km is not None
        else " No breakeven crossing was found in the tested distance range."
    )
    return (
        f"{best.get('scenario', 'The leading scenario')} has the highest recomputed NPV at "
        f"USD {float(best.get('npv_usd', 0.0)):,.0f}.{crossing} Results compare DER against "
        "the EVN baseline and exclude grid-upgrade deferral value."
    )
