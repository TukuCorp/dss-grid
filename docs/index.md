# dss-grid

Open-source hosting-capacity studies for distribution feeders, built on OpenDSS. It sweeps solar
penetration, tests each level against voltage, thermal, protection, power-quality and loss
criteria, and writes a 15-section study report.

Start with the [report workflow](report-workflow.md).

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
dss-grid solve   ./models/.../Master.dss --output-dir runs/feeder-a
dss-grid batch   ./models --output-dir runs/batch
dss-grid crosscheck ./models/.../Master.dss

# --- hosting capacity ---
dss-grid hca      ./models/.../Master.dss --sweep 0,25,50,100,150
dss-grid hca-map  ./models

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
[LICENSE](https://github.com/TukuCorp/dss-grid/blob/main/LICENSE).
