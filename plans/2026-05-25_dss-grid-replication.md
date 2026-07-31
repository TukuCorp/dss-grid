---
status: "complete — bulk-corrected 2026-07-31 per directive: plan predates 2026-07-20 and is presumed fully implemented (NOT individually verified against git/code evidence)"
---

# Plan: dss-grid — agentic replication of UDICO 22 kV hosting-capacity analysis

**Date:** 2026-05-25
**Owner:** tah-allotrope
**Status:** complete — all seven phases shipped (snapshot repro, discovery, HC sweep, reporter, agent, pandapower crosscheck, CI/lint/LICENSE polish); reports/2026-05-30-phase-1..7 + 2026-05-30-final-dss-grid-replication.html.

---

## 1. Context

A technical partner delivered a hosting-capacity / violation study for the 22 kV UDICO distribution network around the Tuy Ha substation (KCN Nhon Trach, Vietnam). The deliverables (`ref/UDICO Hosting Capacity Analysis/`) include:

- **Grid data**: single-line diagram PDF (`SO DO LUOI DIEN 22KV KCN NHON TRACH.pdf`) and OpenDSS files for `TuyHaStation3T` with two outgoing 22 kV feeders (`475`, `477`). The `475` feeder has 17 loads totaling ~18.6 MVA spanning a daisy chain MCI → AKZ → SHINCHANG → … → TBD, plus two rooftop PV systems (~1.7 MW). The `477` feeder is short — one load (DAIDAT, 810 kVA) and two reactors modeled as closed switches.
- **Analysis code** (`opendss/`):
  - `ip_feeder.py` — single-feeder snapshot solve + voltage/transformer/line violation checks + p.u. voltage stats + histograms.
  - `run_opendss_analysys.py` — peak-day and full timeseries analysis with `multiprocessing.Pool`, designed for NREL SMART-DS-shaped trees with `scenarios/<scenario>/opendss[_no_loadshapes]/<substation>/<feeder>/Master.dss`.
- **Outputs** (`analysis/`): CSVs (peak voltages, over/under voltages, transformer/line overloads, de-energized nodes, summary) and PNGs (p.u. voltage histogram and percentiles).
- **Methodology doc**: `Vietnam_TEA Framework_Final.docx` (techno-economic framework).

### What the partner code does well
- Uses `opendssdirect.py` — the right open-source binding.
- Parallelizes timeseries reads with `multiprocessing.Pool`.
- Cleanly separates four violation types: voltage (over/under), transformer loading, line loading, blown fuses.
- Outputs CSVs that downstream tools can ingest.

### Where the partner code is hard to reuse
- Single 916-line script with module-level globals, `sys.argv`-positional config, and tight coupling to the NREL SMART-DS directory layout.
- Hard-coded paths in `ip_feeder.py` (`/Users/hross2/...`).
- No tests, no CLI, no scenario definition, no PV penetration sweep.
- No interpretation layer — outputs raw CSVs; a human still has to read them.
- `multiprocessing.Pool` + matplotlib `Agg` is fragile on Windows.

## 2. Goal

Ship `dss-grid`: an open-source, modular, agent-friendly Python package that:

1. Reproduces every numerical result the partner code produces, against the same OpenDSS inputs.
2. Adds a PV hosting-capacity sweep (the partner code computes violations but never sweeps PV penetration).
3. Exposes a single CLI (`dss-grid`) over all functionality.
4. Adds an LLM-agnostic agent layer that can plan a study from a natural-language goal, call the analyzer tools, and write a narrative report.
5. Keeps the entire stack free / open-source. Optional LLM providers are pluggable (Claude API, OpenAI-compatible local model, or none).

## 3. Non-goals

- Reproducing the NREL SMART-DS preprocessing pipeline (load profile parquet ingestion). Out of scope for v1; add later if needed.
- A GUI. CLI + HTML report only.
- Real-time SCADA integration.

## 4. Architecture

```
                  ┌────────────────────────────────────────┐
   YAML / CLI ──► │           dss_grid.config              │  Pydantic models
                  └─────────────┬──────────────────────────┘
                                ▼
                  ┌────────────────────────────────────────┐
   directory ───► │       dss_grid.discover                │  walk → FeederIndex
                  └─────────────┬──────────────────────────┘
                                ▼
                  ┌────────────────────────────────────────┐
                  │       dss_grid.solver                  │  opendssdirect.py
                  │   (snapshot + timeseries + reset)      │  + pandapower xcheck
                  └─────────────┬──────────────────────────┘
                                ▼
              ┌─────────────────┴──────────────────┐
              ▼                                    ▼
  ┌────────────────────┐              ┌────────────────────────┐
  │  dss_grid.checks   │              │ dss_grid.hosting_      │
  │  (V/I violations,  │              │ capacity (PV sweep)    │
  │   blown fuses)     │              │                        │
  └─────────┬──────────┘              └──────────┬─────────────┘
            └─────────────┬──────────────────────┘
                          ▼
               ┌────────────────────────┐
               │   dss_grid.reporter    │  CSV + Plotly HTML + md
               └──────────┬─────────────┘
                          ▼
               ┌────────────────────────┐
               │    dss_grid.agent      │  optional LLM-driven plan
               └────────────────────────┘
```

## 5. Phases

### Phase 0 — Scaffold (this PR)
- [x] `pyproject.toml` with deps pinned to open-source libraries
- [x] `.gitignore` excludes `ref/`
- [x] Empty src modules with type stubs + docstrings + `NotImplementedError`
- [x] Tests directory with a smoke test placeholder
- [x] README + plan + REPORT.md
- [x] Initial git commit + push to `tah-allotrope/dss-grid`

### Phase 1 — Reproduce partner snapshot analysis (~1 day)
**Goal:** `dss-grid solve ref/UDICO.../TuyHaStation3T/Master.dss` produces CSVs byte-for-byte (modulo float jitter) identical to `ref/.../analysis/`.

- Implement `config.SnapshotConfig` (master_file, output_dir, voltage bounds, loading bounds).
- Implement `solver.solve_snapshot()` — Redirect Master, Solve, return a `SolveResult` with circuit handle reference.
- Implement `checks.check_voltage_violations()`, `check_transformer_overloads()`, `check_line_overloads()`, `check_blown_fuses()` — port logic verbatim from `ip_feeder.py:8-107`, but pure functions taking the `opendssdirect` module as a dependency for testability.
- Implement `reporter.write_snapshot_csvs()` — emit the same six CSVs the partner produces.
- Test by diffing against `ref/.../TuyHaStation3T/analysis/*.csv`.

### Phase 2 — Discovery + multi-feeder orchestration (~1 day)
- `discover.find_feeders(root)` — walk tree, return `[FeederRef(substation, feeder, master_file)]` for every `Master.dss` found. Heuristic: a `Master.dss` whose parent has sibling `Master.dss` files under `Loads.dss`-bearing subdirs is a "station"; leaves are "feeders".
- `solver.solve_all()` — `concurrent.futures.ProcessPoolExecutor` over discovered feeders (OpenDSS is not threadsafe; one process per feeder).
- Rich progress bar.

### Phase 3 — PV hosting-capacity sweep (~1 day)
- `hosting_capacity.sweep(master_file, penetrations=[0,25,50,100,150,200])` —
  for each penetration `p`:
    1. Reset circuit, Redirect Master.
    2. Scale every `PVSystem`'s `Pmpp` by `p/100` (or synthesize PVSystems at every load bus if none exist, sized as `p/100 × load_kVA`).
    3. Solve.
    4. Run all four violation checks.
    5. Record `{penetration, n_overvoltages, n_undervoltages, n_xfmr_overloads, n_line_overloads, max_pu_voltage, min_pu_voltage}`.
- The "hosting capacity" is the highest penetration with zero violations (binary-search-able later).

### Phase 4 — Reporter (~1 day)
- `reporter.write_html_report(run_dir)` — Plotly:
  - Histogram of bus p.u. voltages (replaces `pu_voltages_histogram.png`)
  - Percentile bar chart (replaces `pu_voltages_percentiles.png`)
  - Bus-distance vs voltage scatter (NEW)
  - HC sweep curve: violations vs PV penetration (NEW)
- `reporter.write_markdown_report(run_dir)` — Jinja2 template; values filled from CSVs. If `--llm` flag set, the prose narrative paragraph is generated by an LLM (see Phase 5).

### Phase 5 — Agent layer (~2 days)
- `agent.ToolRegistry` exposes the analyzer functions as JSON-schema'd tools (`solve_snapshot`, `discover_feeders`, `sweep_hosting_capacity`, `read_csv`, `write_report`).
- `agent.Agent(provider="anthropic"|"openai"|"none")` — provider-agnostic loop:
  - System prompt: "You are a distribution-system analyst. Given a goal, plan and execute a study using these tools."
  - Default `provider="none"` runs a deterministic scripted plan (so the agent layer adds zero hard dependencies if user doesn't want an LLM).
- `provider="anthropic"` uses `anthropic` SDK; `provider="openai"` uses any OpenAI-compatible base URL (Ollama, vLLM, etc.).
- One worked example: `dss-grid agent "compare hosting capacity of feeders 475 and 477"`.

### Phase 6 — Cross-check with pandapower (~1 day)
- `solver.solve_pandapower()` — convert OpenDSS circuit (via `ditto` or by parsing the same `.dss` files) into a pandapower net, run NR power flow, diff bus voltage magnitudes against OpenDSS. Surface any diff > 0.5%.
- Purpose: catch model-error and OpenDSS-quirk bugs.

### Phase 7 — Polish (~1 day)
- `pytest` coverage on all checks against a small test feeder (IEEE 13-bus is bundled in OpenDSS tests).
- Ruff + mypy clean.
- GitHub Actions CI: install + lint + test.
- LICENSE file.

## 6. Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| OpenDSS `opendssdirect.py` Windows wheel install issues | Medium | Pin to a known-good version; document the `pip install opendssdirect.py` fallback. |
| Partner CSVs are NOT byte-identical due to OpenDSS solver tolerance | Medium | Compare with relative tolerance 1e-4 instead of exact match. |
| `pandapower` cross-check shows divergence in models with reactors-as-switches | Low–Medium | Document the modeling difference (Reactor in OpenDSS ≠ switch in pandapower); cross-check only on power-flow-equivalent elements. |
| Agent layer pulls in too much (LangChain, etc.) | High if unchecked | Hand-roll a 200-line agent loop; no LangChain. Optional deps gated behind `[agent]` extra. |
| Partner data redistribution | High | `.gitignore` excludes `ref/`. Document provenance only. |

## 7. Definition of done

- `dss-grid solve <Master.dss>` reproduces partner CSVs to ≤1e-4 relative error on all numeric columns.
- `dss-grid hca <Master.dss>` produces an HC sweep table + HTML chart.
- `dss-grid agent "<goal>"` runs end-to-end with `provider="none"` and writes a markdown report under `runs/<timestamp>/REPORT.md`.
- `pytest` green; ruff + mypy clean; CI passing.
- README quick-start works on a fresh clone.

## 8. Out-of-scope follow-ups (track as issues, don't build)

- NREL SMART-DS load-profile parquet ingestion (the partner's `run_opendss_analysys.py` timeseries path).
- ditto-based importers for CYME / PSS/E / GridLAB-D models.
- Web UI (Streamlit/Dash).
- Storage / DER siting optimization.
- Co-simulation with HELICS.
