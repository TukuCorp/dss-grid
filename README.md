# dss-grid

Agentic, open-source replication of the **UDICO 22 kV hosting-capacity analysis** originally performed by a technical partner using OpenDSS + Python.

This repository re-implements that workflow with a cleaner, modular, agent-friendly architecture so analyses can be re-run, parametrically swept, and interpreted with minimal human glue code.

> **Status:** scaffold + plan only. No analyzer code is implemented yet — see [`plans/2026-05-25_dss-grid-replication.md`](plans/2026-05-25_dss-grid-replication.md) for the full multi-phase plan.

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
| CLI | none | `dss-grid` Typer CLI: `discover`, `solve`, `hca`, `report`, `agent` |
| Agentic layer | none | `agent.py` orchestrator: plans scenario sweeps, calls tools, summarizes findings (provider-agnostic — Claude API, local model via OpenAI-compatible endpoint, or no LLM) |
| Tests | none | `pytest` smoke tests against a tiny IEEE test feeder |

## Open-source stack (all free)

- [**OpenDSS**](https://www.epri.com/pages/sa/opendss) (EPRI) via [`opendssdirect.py`](https://github.com/dss-extensions/OpenDSSDirect.py)
- [`pandapower`](https://www.pandapower.org/) (Fraunhofer IEE / Univ. Kassel)
- [`NREL ditto`](https://github.com/NREL/ditto) for optional model translation (CYME, PSS/E, GridLAB-D ↔ OpenDSS)
- [`pydantic`](https://docs.pydantic.dev/) + [`typer`](https://typer.tiangolo.com/) + [`rich`](https://rich.readthedocs.io/)
- Optional: [`plotly`](https://plotly.com/python/) for interactive HTML dashboards
- Optional agent providers: Anthropic Claude API or any OpenAI-compatible local model (e.g. via `ollama`/`vllm`) — neither required for the core analyzer

## Quick start (planned — not yet implemented)

```bash
# install
uv sync                                  # or: pip install -e ".[dev,report]"

# discover feeders under any directory of OpenDSS models
dss-grid discover ./models

# run a snapshot solve + violation checks on one feeder
dss-grid solve ./models/TuyHaStation3T/Master.dss

# run a PV hosting-capacity sweep (0%, 25%, 50%, 100%, 150% penetration)
dss-grid hca ./models/TuyHaStation3T/Master.dss --sweep 0,25,50,100,150

# generate an HTML + markdown report
dss-grid report ./runs/<run-id>

# let an agent plan the whole study from a one-line goal
dss-grid agent "compare hosting capacity of feeder 475 vs 477 with 30% PV growth"
```

## Repo layout

```
dss-grid/
├── plans/                              # multi-phase implementation plan
├── src/dss_grid/                       # source package (scaffolded, not implemented)
│   ├── config.py                       # Pydantic scenario / project config
│   ├── discover.py                     # walk tree, find Master.dss, build feeder index
│   ├── solver.py                       # OpenDSS solve wrapper (snapshot + timeseries)
│   ├── checks.py                       # voltage / xfmr / line violations + blown fuses
│   ├── hosting_capacity.py             # PV penetration sweep
│   ├── reporter.py                     # CSV + Plotly HTML + markdown narrative
│   ├── cli.py                          # Typer entry point
│   └── agent.py                        # provider-agnostic agent orchestrator
├── tests/                              # pytest smoke tests
├── ref/                                # partner reference materials (gitignored)
├── REPORT.md                           # human-readable replication report
├── activeContext.md                    # session checklist (per CLAUDE.md convention)
└── pyproject.toml
```

## License

MIT — see [LICENSE](LICENSE) (to be added when first implementation lands).

## Provenance

Replicates work originally delivered by a technical partner on the UDICO 22 kV distribution network in KCN Nhon Trach, Vietnam. Partner materials in `ref/` remain the property of their authors and are not redistributed by this repository.
