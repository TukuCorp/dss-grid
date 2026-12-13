# dss-grid

Open-source hosting-capacity studies for distribution feeders. Give it an OpenDSS model; it runs the power-flow studies and writes a 15-section report on how much solar the feeder can take, where, and what limits it.

The method follows NREL's hosting-capacity analysis (HCA) framework: sweep solar penetration, test each level against voltage, thermal, protection, power-quality and loss criteria, and report the first one that fails.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset=".github/assets/architecture-light.svg">
  <img alt="Architecture diagram" src=".github/assets/architecture-light.svg">
</picture>

## Install

Python 3.11 or 3.12. OpenDSS wheels do not cover 3.14 yet.

```bash
git clone https://github.com/TukuCorp/dss-grid.git
cd dss-grid
pip install -e ".[dev,report,deck,tea]"
```

For the locked environment, run `uv sync --all-extras` and prefix commands with `uv run`.

## Produce a report

This runs offline on a synthetic 22 kV feeder included in the repository.

```bash
FEEDER=tests/fixtures/branched/Master.dss

dss-grid crosscheck  $FEEDER --output-dir runs/report
dss-grid sensitivity $FEEDER --config examples/study-report.yaml --output-dir runs/report
dss-grid timeseries  $FEEDER --config examples/study-report.yaml --output-dir runs/report
dss-grid protection  $FEEDER --output-dir runs/report
dss-grid study examples/study-report.yaml --deck
dss-grid report runs/report
```

Run `study` after the first four commands: it records the scenarios and limits the report prints, and picks up their results.

| Output in `runs/report/` | What it is |
|---|---|
| `STUDY_REPORT.md` | The 15-section report |
| `report.html` | Interactive charts |
| `study_deck.pptx` | One slide per chart |
| `manifest.json` | Input hashes, versions and settings |

To study your own feeder, copy `examples/study-report.yaml` and point `master_file` at your `Master.dss`. [docs/report-workflow.md](docs/report-workflow.md) shows which command fills which section.

## Commands

The CLI exposes 20 top-level subcommands plus 1 command group (`runs`).

| Command | Purpose |
|---|---|
| `discover`, `solve`, `batch` | Find feeders and run power flow, one or many |
| `hca`, `hca-map`, `stochastic` | Hosting capacity by feeder, by bus, and over random PV sites |
| `controls`, `smart-inverter`, `sensitivity`, `timeseries` | How controls, inverters, limits and time of day change the result |
| `protection` | Fault-current change with solar |
| `private-wire`, `tea` | Direct-line solar and storage, and REopt economics |
| `crosscheck`, `validate` | Compare with pandapower, or with a reference run |
| `study`, `report`, `charts` | One-config study and its outputs |
| `runs list`, `runs diff` | Run history; `diff` exits 2 on a regression |
| `agent`, `mcp` | Scripted or LLM-driven runs, and an MCP server over the same tool registry (20 tools) |

Every hosting-capacity path uses the same two load cases (1.0 and 0.3) and the same solar ladder (0 to 200% of connected load), and reports the lowest result.

## Limits

- Results are screening-level. They do not replace a utility interconnection study.
- **Known issue:** per-bus capacity (`hca-map`, report section 7.2) and `private-wire` (section 12) give three-phase units the line-to-neutral voltage, so they place about 2.5 times the solar or storage requested. The private-wire line impedance is also scaled by length twice. Do not quote those two sections yet. Feeder-level results are not affected.
- The protection and loss criteria stay off until you supply interrupting ratings and a loss threshold.
- Daily profiles are synthetic unless you supply measured ones.
- Offline `tea` replays placeholder responses. For real economics, set `NREL_API_KEY` to call the REopt API.

## Data

The repository contains only synthetic feeders and the public IEEE 13-node test feeder. Client models, results and reports are git-ignored. Keep yours in `ref/` or `models/`, and never commit them.

## Development

```bash
python -m pytest -q
ruff check src tests
mypy
```

Docs are in [docs/](docs/index.md): [CLI](docs/cli.md), [study config](docs/study-config.md), [methodology](docs/methodology.md).

## Licence

MIT. The IEEE 13-node feeder keeps its [own licence](tests/fixtures/ieee13/LICENSE-NOTICE.md). This is an independent project, not affiliated with or endorsed by NREL or EPRI.
