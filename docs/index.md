# dss-grid

Agentic, open-source replication of the **UDICO 22 kV hosting-capacity analysis** originally
performed by a technical partner using OpenDSS + Python.

This repository re-implements that workflow with a cleaner, modular, agent-friendly architecture
so analyses can be re-run, parametrically swept, and interpreted with minimal human glue code.

Plans 1-4 of the NREL/UDICO replication plus the Task 3 techno-economic layer are implemented and
tested: snapshot + violation checks, discovery + parallel batch, PV **and** load hosting-capacity
sweeps (single-bus, exact, and per-bus locational), all five NREL/EPRI-DRIVE binding criteria
(voltage, thermal, protection, flicker, losses) plus the operating-envelope (reverse-flow) screen,
smart-inverter (IEEE 1547-2018 volt-var/volt-watt) HC uplift, QSTS time series, voltage-control
comparison, sensitivity sweeps, stochastic (Monte-Carlo) hosting-capacity uncertainty, a
private-wire / DPPA + BESS grid-impact study, a fixture-replayed REopt techno-economic analysis,
measured replication validation against partner data, a run registry, Plotly + markdown + study
reporting, a provider-agnostic agent with an MCP server, and an independent pandapower cross-check
that agrees with OpenDSS to <0.5%.

See the [`plans/`](https://github.com/tah-allotrope/dss-grid/tree/main/plans) directory and the
per-phase reports under
[`reports/`](https://github.com/tah-allotrope/dss-grid/tree/main/reports) for the full
implementation history.

## Open-source stack (all free)

- [**OpenDSS**](https://www.epri.com/pages/sa/opendss) (EPRI) via
  [`opendssdirect.py`](https://github.com/dss-extensions/OpenDSSDirect.py)
- [`pandapower`](https://www.pandapower.org/) (Fraunhofer IEE / Univ. Kassel)
- [`pydantic`](https://docs.pydantic.dev/) + [`typer`](https://typer.tiangolo.com/) +
  [`rich`](https://rich.readthedocs.io/)
- Optional: [`plotly`](https://plotly.com/python/) for interactive HTML dashboards, and
  [`python-pptx`](https://python-pptx.readthedocs.io/) for slide decks
- Optional agent providers: Anthropic Claude API or any OpenAI-compatible local model (e.g. via
  `ollama`/`vllm`) — neither required for the core analyzer
- Optional: the [Model Context Protocol](https://modelcontextprotocol.io/) for a stdio server
  bridging the full tool registry to any MCP client

## Quick start

!!! note
    Install on Python 3.11-3.12; the OpenDSS backend wheels do not yet cover 3.14.

```bash
# install (use a 3.11/3.12 virtual env)
pip install -e ".[dev,report]"
```

See the [CLI Reference](cli.md) for every subcommand, and
[Study Config](study-config.md) for the unified `dss-grid study` YAML schema.

```bash
# --- discovery & power flow ---
dss-grid discover ./models
dss-grid solve   ./models/.../Master.dss --output-dir runs/475
dss-grid batch   ./models/TuyHaStation3T --output-dir runs/batch
dss-grid crosscheck ./models/.../Master.dss

# --- hosting capacity ---
dss-grid hca      ./models/.../Master.dss --sweep 0,25,50,100,150
dss-grid hca-map  ./models/TuyHaStation3T

# --- unified study ---
dss-grid study examples/study.yaml --deck
```

## Repo map

```text
src/dss_grid/
├── hosting_capacity/     # PV penetration sweep (pure-move package)
│   ├── placement.py      # PV/BESS/load placement + candidate buses
│   ├── aggregate.py      # ICA-SG/ICA-OF aggregation (S1 rule)
│   ├── sweep.py          # system-wide, load, and hourly sweeps
│   ├── locational.py     # per-bus exact search + locational map
│   └── comparisons.py    # stochastic / controls / smart-inverter / sensitivity
├── protection.py         # protection / fault-current criterion + protection_report
├── engine.py             # DssSession — the only door into OpenDSS
└── criteria.py           # the single criteria registry + S1 aggregation
```

### Reproducible runs

The repo is [uv](https://docs.astral.sh/uv/)-managed with a committed `uv.lock`. To run against
the exact locked dependency set:

```bash
uv sync --extra dev --extra report
uv run dss-grid <subcommand> ...
uv run python -m pytest -q
```

## License

MIT — see
[LICENSE](https://github.com/tah-allotrope/dss-grid/blob/main/LICENSE).
