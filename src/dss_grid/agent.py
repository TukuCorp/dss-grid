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
    "natural-language interpretation."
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
    from dss_grid.hosting_capacity import hosting_capacity, sweep
    from dss_grid.reporter import write_hca_csv

    pens = penetrations or [0, 25, 50, 100, 150, 200]
    samples = sweep(Path(master_file), pens)
    write_hca_csv(Path(output_dir), samples)
    return {
        "hosting_capacity_pct": hosting_capacity(samples),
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
            "min p.u. | Hosting capacity |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for f, snap, hca, *_ in rows:
            minv = snap["min_pu_voltage"]
            lines.append(
                "| {st} | {fd} | {pl:.2f} | {uv} | {ov} | {x} | {ln} | {mn} | {hc:g}% |".format(
                    st=f["station"],
                    fd=f["feeder"],
                    pl=snap["pct_losses"],
                    uv=snap["n_undervoltages"],
                    ov=snap["n_overvoltages"],
                    x=snap["n_transformer_overloads"],
                    ln=snap["n_line_overloads"],
                    mn=f"{minv:.3f}" if minv is not None else "n/a",
                    hc=hca["hosting_capacity_pct"],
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
        best = max(rows, key=lambda r: r[2]["hosting_capacity_pct"])
        worst = min(rows, key=lambda r: r[2]["hosting_capacity_pct"])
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
                f"hosting capacity {hca['hosting_capacity_pct']:g}%."
            )
        summary = (
            f" Highest PV headroom: feeder {best[0]['feeder']} "
            f"({best[2]['hosting_capacity_pct']:g}%); lowest: feeder {worst[0]['feeder']} "
            f"({worst[2]['hosting_capacity_pct']:g}%)."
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
