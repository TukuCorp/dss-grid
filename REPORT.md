# dss-grid — Replication Report

**Source work reviewed:** `ref/UDICO Hosting Capacity Analysis/` (partner deliverable)
**Date:** 2026-05-25
**Repo:** [github.com/tah-allotrope/dss-grid](https://github.com/tah-allotrope/dss-grid)

---

## 1. What the partner delivered

A hosting-capacity / violations study of the **22 kV UDICO distribution network** around Tuy Ha substation (KCN Nhon Trach, Vietnam):

- **Grid model** — OpenDSS files for `TuyHaStation3T` with two outgoing feeders:
  - **475** — 17 industrial loads (~18.6 MVA total, MCI 2.6 MVA being the largest), 2 rooftop PV systems totaling 1.676 MW at MAYMAC.
  - **477** — 1 load (DAIDAT, 810 kVA) plus two reactors modeled as closed switches.
- **Drivers** — two Python scripts using `opendssdirect.py`:
  - `ip_feeder.py` (287 lines) — single-feeder snapshot analysis.
  - `run_opendss_analysys.py` (916 lines) — batch analysis across SMART-DS-shaped substation/feeder trees with peak-day and full timeseries modes, parquet-based load profile reads, multiprocessing.
- **Outputs** — partner-generated CSVs and PNGs under `analysis/`:
  - `peak_voltages.csv`, `peak_over_voltages.csv`, `peak_under_voltages.csv`
  - `peak_transformer_overloads.csv`, `peak_line_overloads.csv`
  - `Summary_data.csv` (total losses, total power, % losses)
  - `de-energized_nodes.csv`
  - `pu_voltages_histogram.png`, `pu_voltages_percentiles.png`
- **Methodology** — `Vietnam_TEA Framework_Final.docx` techno-economic framework.

**One anomaly worth flagging in the partner's output:** `ref/.../TuyHaStation3T/analysis/peak_voltages.csv` reports values in **volts**, not per-unit (e.g. `175.94` at `tbd-l` on a 380 V base, `12534` at `tuyha3tbus` on a 22 kV base, `63508` at the 110 kV source). The header is labelled "OpenDSS Value (p.u.)" but the units don't match. Looks like `dss.Bus.PuVoltage()` was multiplied by the base kV somewhere, or `Set Voltagebases` / `Calcvoltagebases` wasn't invoked on the top-level `Master.dss` (only on the per-feeder masters). Worth verifying in Phase 1 before claiming a faithful replication.

## 2. Why a replication

Two reasons:

1. **You want to own this analysis.** The partner code is a single 916-line script with hard-coded paths, `sys.argv`-positional config, no tests, no CLI, and tight coupling to NREL SMART-DS directory layouts. It works, but it's not extensible.
2. **You want more agentic support.** The partner code outputs CSVs and expects a human to interpret them. A modern stack can plan scenario sweeps, run them in parallel, and write the narrative summary itself.

## 3. The replication stack — all free / open source

| Layer | Choice | Why |
|---|---|---|
| Power-flow engine | **OpenDSS** via `opendssdirect.py` | Same engine the partner uses; gold-standard open-source distribution-system solver from EPRI. Keeping it means our results stay comparable. |
| Cross-check engine | **pandapower** | Pure-Python NR power flow. Independent second opinion on bus voltages — catches model bugs and OpenDSS quirks. |
| Model translation (optional) | **NREL ditto** | If you ever need to read CYME, PSS/E, or GridLAB-D models. |
| Config | **Pydantic v2** | Replaces fragile `sys.argv` positional config with typed YAML/JSON. |
| CLI | **Typer + Rich** | One `dss-grid` binary with `discover`, `solve`, `hca`, `report`, `agent` subcommands. |
| Reports | **Plotly + Jinja2** | Interactive HTML dashboards alongside the partner's PNG outputs. |
| Agent | **Provider-agnostic** | `provider="none"` = deterministic script (no LLM). `provider="anthropic"` = Claude API. `provider="openai-compatible"` = any local model (Ollama, vLLM, …). User picks. |
| Tests | **pytest** | Smoke tests against IEEE 13-bus, then partner CSV diff tests. |
| Lint / types | **ruff + mypy** | |
| CI | **GitHub Actions** | Free for public repos. |

**Deliberately not used:** LangChain / LangGraph / LlamaIndex (too much weight for a 200-line agent loop), Streamlit / Dash (no GUI in v1), proprietary tools.

## 4. What ships in this commit

This is a **scaffold + plan** commit, per the scope you picked:

```
dss-grid/
├── .gitignore                   # ref/ stays local
├── README.md                    # public-facing intro
├── REPORT.md                    # this document
├── pyproject.toml               # dependencies declared, all pinned to open-source
├── plans/
│   └── 2026-05-25_dss-grid-replication.md   # full 8-phase plan with risks
├── src/dss_grid/
│   ├── __init__.py
│   ├── config.py                # Pydantic models (✅ functional)
│   ├── discover.py              # stub
│   ├── solver.py                # stub
│   ├── checks.py                # stub — port targets cited inline
│   ├── hosting_capacity.py      # stub — NEW vs partner
│   ├── reporter.py              # stub
│   ├── cli.py                   # Typer wired, commands raise NotImplementedError
│   └── agent.py                 # ToolRegistry + Agent class skeleton
└── tests/
    └── test_smoke.py            # package imports, CLI wires up, config constructs
```

**Functional today:** package imports, `dss-grid --help` works, Pydantic config models construct, `pytest tests/test_smoke.py` passes (after `pip install -e .`).

**Not implemented (deferred to phases below):** the analyzer itself.

## 5. Plan summary (full version in `plans/`)

| Phase | Days | Deliverable |
|---|---|---|
| 0 — Scaffold | done | This commit |
| 1 — Reproduce snapshot | ~1 | `dss-grid solve <Master.dss>` produces partner-compatible CSVs to ≤1e-4 |
| 2 — Discovery + multi-feeder | ~1 | `dss-grid discover ./models` indexes any tree |
| 3 — PV hosting capacity | ~1 | NEW: `dss-grid hca` sweep, the analysis the partner code can't do |
| 4 — Reporter | ~1 | Plotly HTML + markdown narrative |
| 5 — Agent layer | ~2 | `dss-grid agent "<goal>"` end-to-end |
| 6 — pandapower cross-check | ~1 | Independent power-flow validation |
| 7 — Polish | ~1 | CI, mypy clean, IEEE 13-bus tests |

Total: ~8 working days to feature-complete v1.

## 6. Key skills invoked

- **AskUserQuestion** — clarified repo visibility, ref/ handling, and scope before doing anything irreversible.
- **TaskCreate / TaskUpdate** — tracked the five scaffolding steps end-to-end.
- Direct file reads / writes — no subagents needed since the ref/ tree is small enough to inspect in the main loop.

(Skill calls deliberately kept minimal — the codebase is small, and spawning research subagents would have re-read the same files I already had in context.)

## 7. Open questions for you

1. **Unit anomaly in partner `peak_voltages.csv`** (volts vs per-unit). Confirm whether to reproduce the partner's exact numerical output (anomaly preserved) or fix to true per-unit. My recommendation: fix, but emit a `partner_compat_voltages.csv` alongside the corrected one for diffing.
2. **LLM provider preference for the agent layer** when we get to Phase 5 — Claude API (`anthropic`), local model via Ollama, or stay `provider="none"`?
3. **Timeseries scope** — do you need the NREL SMART-DS load-profile parquet ingestion path the partner built (relevant only if you have BSTOCK / ResStock / ComStock data), or is snapshot + HC sweep enough?
4. **License** — MIT is declared in `pyproject.toml`; want a different one before this goes public?

## 8. Next step on your side

If you're happy with this scaffold, the next session can pick up at **Phase 1** — porting the four violation-check functions from `ref/.../ip_feeder.py:8-107` into `src/dss_grid/checks.py` and verifying against the partner's CSVs.
