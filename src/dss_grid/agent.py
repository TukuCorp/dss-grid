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
from typing import Annotated, Any, Literal

from dss_grid.run_artifacts import RunArtifacts

Provider = Literal["none", "anthropic", "openai-compatible"]

PathArg = Annotated[str, "dss-grid:path"]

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
    path_args: tuple[str, ...] = ()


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
def _tool_discover_feeders(root: PathArg) -> list[dict[str, Any]]:
    from dss_grid.discover import find_feeders

    return [
        {"station": f.station, "feeder": f.feeder, "master_file": str(f.master_file)}
        for f in find_feeders(Path(root))
    ]


def _tool_solve_snapshot(master_file: PathArg, output_dir: PathArg) -> dict:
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
    master_file: PathArg, output_dir: PathArg, penetrations: list[float] | None = None
) -> dict:
    from dss_grid.runs import HcaRun

    # Goes through the run module like every other path (v3.1.0): before
    # that this ran on library-default thresholds with its own hard-coded
    # ladder and wrote no provenance at all.
    result = HcaRun(
        master_file=Path(master_file),
        output_dir=Path(output_dir),
        penetrations_pct=penetrations,
    ).execute()
    samples = result.samples
    hc_sg = result.hc_sg_pct
    hc_of = result.hc_of_pct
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


def _tool_write_report(run_dir: PathArg, use_llm: bool = False) -> dict:
    from dss_grid.reporter import write_html_report, write_markdown_report

    html = write_html_report(Path(run_dir))
    md = write_markdown_report(Path(run_dir), use_llm=use_llm)
    return {"html": str(html), "markdown": str(md)}


def _tool_locational_hc_map(master_file: PathArg, output_dir: PathArg, hi: float = 10000.0) -> dict:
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


def _tool_controls_comparison(
    master_file: PathArg, penetrations: list[float] | None = None
) -> dict:
    from dss_grid.hosting_capacity import controls_comparison
    return controls_comparison(Path(master_file), penetrations_pct=penetrations)


def _tool_sensitivity_sweep(master_file: PathArg, output_dir: PathArg) -> dict:
    from dss_grid.hosting_capacity import sensitivity_sweep
    from dss_grid.reporter import write_sensitivity_csv

    rows = sensitivity_sweep(Path(master_file))
    write_sensitivity_csv(Path(output_dir), rows)
    return {"n_variations": len(rows), "rows": rows}


def _tool_run_timeseries(
    master_file: PathArg, output_dir: PathArg, n_steps: int = 24, penetration_pct: float = 100.0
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


def _tool_crosscheck_powerflow(master_file: PathArg) -> dict:
    from dss_grid.crosscheck import solve_pandapower

    result = solve_pandapower(Path(master_file))
    return {
        "n_exceedances": len(result.exceedances()),
        "buses_compared": len(result.comparison),
    }


def _tool_private_wire_study(
    master_file: PathArg,
    poc: str,
    distance_km: float = 10.0,
    remote_pv_kw: float = 0.0,
    remote_bess_kw: float = 0.0,
    remote_bess_kwh: float = 0.0,
    scenario: str = "near",
    bess_dispatch: str = "charging",
    output_dir: PathArg = "runs/agent/private-wire",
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
    master_file: PathArg,
    scenario: str = "all",
    from_run: PathArg | None = None,
    output_dir: PathArg = "runs/agent/tea",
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
    master_file: PathArg, partner_dir: PathArg, output_dir: PathArg = "runs/agent/validate"
) -> dict:
    from dss_grid.validation import validate

    return validate(Path(master_file), Path(partner_dir), Path(output_dir))


def _tool_protection_report(
    master_file: PathArg,
    output_dir: PathArg = "runs/agent/protection",
    penetrations: list[float] | None = None,
) -> dict:
    from dss_grid.criteria import Screen
    from dss_grid.hosting_capacity import protection_report
    from dss_grid.protection import parse_interrupting_ratings
    from dss_grid.reporter import write_protection_csv

    pens = penetrations or [0.0, 50.0, 100.0]
    ratings = parse_interrupting_ratings(Path(master_file))
    rows = protection_report(
        Path(master_file),
        pens,
        screen=Screen.defaults().merged(interrupting_ratings=ratings or None),
    )
    csv_path = write_protection_csv(Path(output_dir), rows)
    n_flagged = sum(1 for r in rows if r["Flagged"])
    return {"n_buses": len(rows), "n_flagged": n_flagged, "csv": str(csv_path)}


def _tool_stochastic_hc(
    master_file: PathArg,
    penetrations: list[float] | None = None,
    n_trials: int = 20,
    seed: int = 0,
) -> dict:
    from dataclasses import asdict

    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    pens = penetrations or [0.0, 25.0, 50.0, 100.0]
    result = stochastic_hosting_capacity(Path(master_file), pens, n_trials=n_trials, seed=seed)
    return asdict(result)


def _tool_smart_inverter_hc(master_file: PathArg, mode: str = "volt-var") -> dict:
    from dss_grid.hosting_capacity import smart_inverter_comparison

    return smart_inverter_comparison(Path(master_file), mode=mode)


def _tool_run_study(config_file: PathArg) -> dict:
    from dss_grid.config import load_study_config
    from dss_grid.studies import run_study

    cfg = load_study_config(Path(config_file))
    report = run_study(cfg, config_path=Path(config_file))
    hc_sg = hc_of = None
    snapshot_path = RunArtifacts(Path(cfg.output_dir)).path("snapshot")
    if snapshot_path.exists():
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
        hc_sg = payload.get("hc_sg_pct")
        hc_of = payload.get("hc_of_pct")
    return {
        "report": str(report),
        "output_dir": str(cfg.output_dir),
        "hosting_capacity_sg_pct": hc_sg,
        "hosting_capacity_of_pct": hc_of,
    }


def _tool_batch_solve(root: PathArg, output_dir: PathArg = "runs/batch") -> list[dict[str, Any]]:
    from dss_grid.discover import find_feeders
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    rows: list[dict[str, Any]] = []
    for f in find_feeders(Path(root)):
        run_dir = Path(output_dir) / f.station / f.feeder
        analysis = analyze_snapshot(f.master_file)
        write_snapshot_csvs(run_dir, analysis)
        r = analysis.result
        rows.append(
            {
                "station": f.station,
                "feeder": f.feeder,
                "converged": r.converged,
                "losses_kw": r.losses_kw,
                "pct_losses": r.pct_losses,
                "n_undervoltages": len(analysis.undervoltages),
                "n_overvoltages": len(analysis.overvoltages),
                "n_transformer_overloads": len(analysis.transformer_overloads),
                "n_line_overloads": len(analysis.line_overloads),
            }
        )
    return rows


def _tool_write_charts(
    run_dir: PathArg, output_dir: PathArg = "present/assets/charts"
) -> dict:
    from dss_grid.reporter import write_chart_pngs

    pngs = write_chart_pngs(Path(run_dir), Path(output_dir))
    return {"charts": [str(p) for p in pngs], "n_charts": len(pngs)}


def _tool_runs_list(runs_root: PathArg = "runs") -> list[dict[str, Any]]:
    from dss_grid.runs_registry import scan_runs

    records = scan_runs(Path(runs_root))
    records.sort(key=lambda r: r.created_utc or "", reverse=True)
    return [
        {
            "run_dir": r.path.name,
            "command": r.command,
            "created_utc": r.created_utc,
            "dss_grid_version": r.dss_grid_version,
            "hc_sg_pct": r.hc_sg_pct,
            "hc_of_pct": r.hc_of_pct,
            "validation_passed": r.validation_passed,
            "stochastic_p50_pct": r.stochastic_p50_pct,
        }
        for r in records
    ]


def _tool_runs_diff(run_a: PathArg, run_b: PathArg) -> dict:
    from dss_grid.runs_registry import diff_runs

    diff = diff_runs(Path(run_a), Path(run_b))
    return {
        "input_changes": diff.input_changes,
        "config_changes": diff.config_changes,
        "version_change": diff.version_change,
        "commit_change": diff.commit_change,
        "result_deltas": {k: list(v) for k, v in diff.result_deltas.items()},
        "regression": diff.same_inputs_different_results,
    }


def _schema_from_signature(fn: Callable[..., Any]) -> dict[str, Any]:
    """Derive the tool JSON Schema from ``fn``'s type annotations (v2.4.0).

    Maps ``str``→``string``, ``int``→``integer``, ``float``→``number``,
    ``bool``→``boolean``, ``list[float]``→``{"type": "array", "items":
    {"type": "number"}}``; ``X | None`` unwraps to ``X``. A parameter without
    a default is listed in ``required``. Raises ``TypeError`` naming the
    offending function and parameter when an annotation cannot be resolved —
    an unresolvable annotation must fail loudly here rather than as a confusing
    traceback inside the MCP child process later (RISK-05-01).
    """
    import inspect
    import typing

    hints: dict[str, Any]
    try:
        hints = typing.get_type_hints(fn)
    except Exception as exc:
        raise TypeError(
            f"_schema_from_signature({fn.__name__}): cannot resolve type hints ({exc})"
        ) from exc

    properties: dict[str, Any] = {}
    required: list[str] = []
    for param_name, param in inspect.signature(fn).parameters.items():
        if param_name in {"self", "cls"}:
            continue
        hint = hints.get(param_name)
        if hint is None:
            raise TypeError(
                f"_schema_from_signature({fn.__name__}): parameter {param_name!r} "
                "has no resolvable type annotation"
            )
        # Unwrap ``X | None`` / Optional[X].
        args = typing.get_args(hint)
        if typing.get_origin(hint) is not None and type(None) in args:
            rest = [a for a in args if a is not type(None)]
            hint = rest[0] if rest else hint
        origin = typing.get_origin(hint)
        if origin is list or origin is list:
            items = typing.get_args(hint)
            item_type = items[0] if items else None
            item_schema = (
                {"type": "number"}
                if item_type is float or item_type is int
                else {"type": "string"}
                if item_type is str
                else {"type": "object"}
            )
            properties[param_name] = {"type": "array", "items": item_schema}
        elif hint is str:
            properties[param_name] = {"type": "string"}
        elif hint is int:
            properties[param_name] = {"type": "integer"}
        elif hint is float:
            properties[param_name] = {"type": "number"}
        elif hint is bool:
            properties[param_name] = {"type": "boolean"}
        elif hint is dict or dict in getattr(hint, "__mro__", []):
            properties[param_name] = {"type": "object"}
        else:
            raise TypeError(
                f"_schema_from_signature({fn.__name__}): parameter {param_name!r} "
                f"has unsupported annotation {hint!r}"
            )
        if param.default is inspect.Parameter.empty:
            required.append(param_name)
    return {"type": "object", "properties": properties, "required": required}


def _path_args_from_signature(fn: Callable[..., Any]) -> tuple[str, ...]:
    """Return the ordered parameter names of ``fn`` annotated ``PathArg``.

    Uses ``typing.get_type_hints(fn, include_extras=True)`` so the
    ``Annotated[str, "dss-grid:path"]`` marker is preserved (plain
    ``get_type_hints(fn)`` unwraps it to ``str``).  Raises ``TypeError``
    naming the function when hints cannot be resolved — matching
    :func:`_schema_from_signature`'s loud-failure contract.
    """

    import inspect
    import types
    import typing

    try:
        hints = typing.get_type_hints(fn, include_extras=True)
    except Exception as exc:  # pragma: no cover - exercised via TypeError path
        raise TypeError(
            f"_path_args_from_signature({fn.__name__}): cannot resolve type hints ({exc})"
        ) from exc

    def _is_path_annotated(hint: Any) -> bool:
        if typing.get_origin(hint) is Annotated:
            return "dss-grid:path" in typing.get_args(hint)[1:]
        origin = typing.get_origin(hint)
        if origin is typing.Union or origin is types.UnionType:
            return any(_is_path_annotated(a) for a in typing.get_args(hint))
        return False

    result: list[str] = []
    for param_name, _param in inspect.signature(fn).parameters.items():
        if param_name in {"self", "cls"}:
            continue
        hint = hints.get(param_name)
        if hint is None:
            continue
        if _is_path_annotated(hint):
            result.append(param_name)
    return tuple(result)


def build_default_registry() -> ToolRegistry:
    """Register the analyzer functions as agent tools.

    Every input schema is derived from the tool function's own signature via
    :func:`_schema_from_signature`, so the schema can never drift from what
    the implementation actually accepts (v2.4.0).
    """
    reg = ToolRegistry()

    def _register(name: str, description: str, fn: Callable[..., Any]) -> None:
        reg.register(Tool(name, description, _schema_from_signature(fn), fn, _path_args_from_signature(fn)))  # noqa: E501
    _register(
        "discover_feeders",
        "List every (station, feeder, master_file) under a model root directory.",
        _tool_discover_feeders,
    )
    _register(
        "solve_snapshot",
        "Solve one feeder snapshot and write partner-compatible CSVs; returns "
        "loss and violation counts.",
        _tool_solve_snapshot,
    )
    _register(
        "sweep_hosting_capacity",
        "Run a PV hosting-capacity sweep on one feeder; returns the hosting "
        "capacity and per-level violation counts.",
        _tool_sweep_hosting_capacity,
    )
    _register(
        "write_report",
        "Render the Plotly HTML + markdown report for a completed run directory.",
        _tool_write_report,
    )
    _register(
        "locational_hc_map",
        "Compute per-bus locational hosting capacity across every candidate bus "
        "on a feeder; slow (parallel solves per bus), use for LLM-driven runs only.",
        _tool_locational_hc_map,
    )
    _register(
        "controls_comparison",
        "Compare hosting capacity with voltage controls (regulators/cap banks) "
        "active vs disabled.",
        _tool_controls_comparison,
    )
    _register(
        "sensitivity_sweep",
        "Run a coarse hosting-capacity sensitivity sweep over threshold/assumption "
        "variations (voltage bounds, flicker step, thermal limits).",
        _tool_sensitivity_sweep,
    )
    _register(
        "run_timeseries",
        "Run a 24-step (or custom) quasi-static time-series (QSTS) at a given PV "
        "penetration and summarize voltage/violation extremes.",
        _tool_run_timeseries,
    )
    _register(
        "crosscheck_powerflow",
        "Independently validate an OpenDSS snapshot solve against a pandapower "
        "Newton-Raphson power flow; returns bus-voltage agreement.",
        _tool_crosscheck_powerflow,
    )
    _register(
        "private_wire_study",
        "Run a private-wire (DPPA) grid-impact study: a new 22 kV line from a "
        "point of connection to remote PV (+ optional BESS).",
        _tool_private_wire_study,
    )
    _register(
        "tea_study",
        "Run fixture-replayed REopt techno-economic scenarios (EVN baseline, "
        "rooftop PV+BESS, private-wire near/far) for a feeder.",
        _tool_tea_study,
    )
    _register(
        "validate_replication",
        "Measure replication agreement (voltage RMSE, violation-set Jaccard, "
        "loading/loss error) against a partner snapshot directory.",
        _tool_validate_replication,
    )
    _register(
        "protection_report",
        "Report per-bus fault-current impact of PV penetration (baseline vs "
        "PV-scaled Isc, delta, rating, flagged) using an in-place fault study.",
        _tool_protection_report,
    )
    _register(
        "stochastic_hc",
        "Quantify hosting-capacity uncertainty via Monte-Carlo PV siting; "
        "returns the P10/P50/P90 distribution over random load-bus subsets.",
        _tool_stochastic_hc,
    )
    _register(
        "smart_inverter_hc",
        "Compare hosting capacity with plain PV vs IEEE 1547-2018 smart-inverter "
        "(volt-var or volt-watt) PV.",
        _tool_smart_inverter_hc,
    )
    _register(
        "run_study",
        "Run a unified study from a YAML config path (HCA + private-wire + TEA "
        "+ any enabled composed analyses); returns the report path and headline "
        "hosting capacities.",
        _tool_run_study,
    )
    _register(
        "batch_solve",
        "Discover every feeder under a model root and snapshot-solve each one; "
        "returns one summary row per feeder.",
        _tool_batch_solve,
    )
    _register(
        "write_charts",
        "Render a run directory's headline figures as slide-ready PNG charts.",
        _tool_write_charts,
    )
    _register(
        "runs_list",
        "List every recorded run directory under a runs root from their "
        "manifest.json provenance.",
        _tool_runs_list,
    )
    _register(
        "runs_diff",
        "Diff two recorded run directories; flags regression=true when identical "
        "inputs/config/version produced different results.",
        _tool_runs_diff,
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
        out = RunArtifacts(output_dir).path("report_md")
        out.write_text("\n".join(lines), encoding="utf-8")
        return str(out)

    @staticmethod
    def _collect_tea_narration(rows: list) -> str:
        import csv as _csv

        all_results: list[dict[str, Any]] = []
        breakeven_km: float | None = None
        for *_, run_dir in rows:
            tea_csv = RunArtifacts(Path(run_dir)).path("tea_results")
            if tea_csv.exists():
                with open(tea_csv, encoding="utf-8") as fh:
                    all_results.extend(_csv.DictReader(fh))
            sweep_csv = RunArtifacts(Path(run_dir)).path("tea_sweep")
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
        out = RunArtifacts(output_dir).path("report_md")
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
        out = RunArtifacts(output_dir).path("report_md")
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
