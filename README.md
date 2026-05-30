# dss-grid

[![CI](https://github.com/tah-allotrope/dss-grid/actions/workflows/ci.yml/badge.svg)](https://github.com/tah-allotrope/dss-grid/actions/workflows/ci.yml)

Agentic, open-source replication of the **UDICO 22 kV hosting-capacity analysis** originally performed by a technical partner using OpenDSS + Python.

This repository re-implements that workflow with a cleaner, modular, agent-friendly architecture so analyses can be re-run, parametrically swept, and interpreted with minimal human glue code.

> **Status:** feature-complete v1 — all seven plan phases implemented and tested
> (snapshot, discovery + parallel batch, PV hosting-capacity sweep, Plotly + markdown
> reporting, provider-agnostic agent, and an independent pandapower cross-check that
> agrees with OpenDSS to <0.5%). See [`plans/2026-05-25_dss-grid-replication.md`](plans/2026-05-25_dss-grid-replication.md)
> and the per-phase reports under [`reports/`](reports/).

---

## What the partner built (and what we're replicating)

The reference work (`ref/UDICO Hosting Capacity Analysis/`, kept local only — see `.gitignore`) contains:

- A single-line diagram of the 22 kV grid at KCN Nhon Trach (Vietnam) — `SO DO LUOI DIEN 22KV KCN NHON TRACH.pdf`.
- A Vietnam Techno-Economic Analysis (TEA) framework — `Vietnam_TEA Framework_Final.docx`.
- OpenDSS models for `TuyHaStation3T` with feeders `475` and `477`, including `LineCodes.dss`, `Lines.dss`, `Transformers.dss`, `Loads.dss`, `PVSystems.dss`, `Reactor.dss`, and `Master.dss`.
- Two Python drivers using `opendssdirect.py`:
  - `ip_feeder.py` — single-feeder snapshot analysis (voltage / transformer / line violations + p.u. voltage stats).
  - `run_opendss_analysys.py` — peak-day and full timeseries analysis with multiprocessing across substations/feeders, with NREL SMART-DS dataset support.

The partner outputs (CSVs and PNGs) live under `ref/.../analysis/`.

## What changes in this replication

| Concern | Partner reference | This repo |
|---|---|---|
| OpenDSS driver | `opendssdirect.py` | `opendssdirect.py` (kept — best-in-class open source) |
| Cross-check engine | none | `pandapower` (pure-Python, second opinion on power flow) |
| Config & scenarios | hard-coded `sys.argv` positions | Pydantic models + YAML scenario files |
| Feeder discovery | manual paths | `discover.py` walks any tree, finds `Master.dss`, builds a feeder graph |
| Parallelism | raw `multiprocessing.Pool` | `concurrent.futures` with progress (rich) and per-scenario isolation |
| Reporting | CSVs + matplotlib PNGs | CSVs + matplotlib PNGs + Plotly HTML dashboard + LLM-written markdown narrative |
| CLI | none | `dss-grid` Typer CLI: `discover`, `solve`, `batch`, `hca`, `report`, `agent`, `crosscheck` |
| Agentic layer | none | `agent.py` orchestrator: plans scenario sweeps, calls tools, summarizes findings (provider-agnostic — Claude API, local model via OpenAI-compatible endpoint, or no LLM) |
| Tests | none | `pytest` unit + a bundled synthetic feeder + ref-gated partner-CSV regression; ruff + mypy + GitHub Actions CI |

## Open-source stack (all free)

- [**OpenDSS**](https://www.epri.com/pages/sa/opendss) (EPRI) via [`opendssdirect.py`](https://github.com/dss-extensions/OpenDSSDirect.py)
- [`pandapower`](https://www.pandapower.org/) (Fraunhofer IEE / Univ. Kassel)
- [`NREL ditto`](https://github.com/NREL/ditto) for optional model translation (CYME, PSS/E, GridLAB-D ↔ OpenDSS)
- [`pydantic`](https://docs.pydantic.dev/) + [`typer`](https://typer.tiangolo.com/) + [`rich`](https://rich.readthedocs.io/)
- Optional: [`plotly`](https://plotly.com/python/) for interactive HTML dashboards
- Optional agent providers: Anthropic Claude API or any OpenAI-compatible local model (e.g. via `ollama`/`vllm`) — neither required for the core analyzer

## Quick start

> **Note:** install on Python 3.11–3.12; the OpenDSS backend wheels do not yet
> cover 3.14.

```bash
# install (use a 3.11/3.12 virtual env)
pip install -e ".[dev,report]"

# discover feeders under any directory of OpenDSS models
dss-grid discover ./models

# run a snapshot solve + violation checks on one feeder (writes partner-compatible CSVs)
dss-grid solve ./models/TuyHaStation3T/475/Master.dss --output-dir runs/475

# solve every feeder under a tree in parallel
dss-grid batch ./models/TuyHaStation3T --output-dir runs/batch

# run a PV hosting-capacity sweep (0%, 25%, 50%, 100%, 150% penetration)
dss-grid hca ./models/TuyHaStation3T/475/Master.dss --sweep 0,25,50,100,150

# generate an interactive Plotly HTML + markdown report for a completed run
dss-grid report runs/475

# independently validate the power flow with pandapower
dss-grid crosscheck ./models/TuyHaStation3T/475/Master.dss

# let an agent plan the whole study from a one-line goal (deterministic; no API key)
dss-grid agent "compare hosting capacity of feeders 475 and 477" \
  --root ./models/TuyHaStation3T

# ...or drive it with an LLM
dss-grid agent "which feeder can host the most PV?" --root ./models --provider anthropic
```

## Repo layout

```
dss-grid/
├── .github/workflows/ci.yml            # ruff + mypy + pytest on 3.11 / 3.12
├── plans/                              # multi-phase implementation plan
├── reports/                            # per-phase HTML reports
├── src/dss_grid/
│   ├── config.py                       # Pydantic scenario / project config
│   ├── discover.py                     # walk tree, find Master.dss, build feeder index
│   ├── solver.py                       # OpenDSS solve wrapper + multi-feeder orchestration
│   ├── checks.py                       # voltage / xfmr / line violations + blown fuses
│   ├── hosting_capacity.py             # PV penetration sweep
│   ├── crosscheck.py                   # independent pandapower power-flow validation
│   ├── reporter.py                     # CSV + Plotly HTML + markdown narrative
│   ├── cli.py                          # Typer entry point
│   └── agent.py                        # provider-agnostic agent orchestrator
├── tests/                              # unit + bundled mini-feeder + ref-gated regression
│   └── fixtures/mini/                  # synthetic feeder so CI needs no partner data
├── ref/                                # partner reference materials (gitignored)
├── REPORT.md                           # human-readable replication report
├── activeContext.md                    # session checklist (per CLAUDE.md convention)
└── pyproject.toml
```

## License

MIT — see [LICENSE](LICENSE).

## Provenance

Replicates work originally delivered by a technical partner on the UDICO 22 kV distribution network in KCN Nhon Trach, Vietnam. Partner materials in `ref/` remain the property of their authors and are not redistributed by this repository.
