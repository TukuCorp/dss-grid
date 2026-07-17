# CLI Reference

`dss-grid` exposes 20 top-level subcommands plus a `runs` command group. Run `dss-grid --help` or
`dss-grid <command> --help` for full option lists.

## Discovery & power flow

| Command | Description |
|---|---|
| `dss-grid discover` | Walk `root` and list every discovered (station, feeder, master_file). |
| `dss-grid batch` | Discover every feeder under `root` and solve them all in parallel. |
| `dss-grid solve` | Snapshot solve + violation checks. Writes partner-compatible CSVs. |
| `dss-grid crosscheck` | Independent pandapower power-flow cross-check of OpenDSS bus voltages. |

## Hosting capacity

| Command | Description |
|---|---|
| `dss-grid hca` | PV hosting-capacity sweep across operating-envelope scenarios. |
| `dss-grid hca-map` | Per-bus locational HC map across all discovered feeders (aggregated). |
| `dss-grid controls` | Compare hosting capacity with voltage controls active vs disabled. |
| `dss-grid sensitivity` | Run a threshold/assumption sensitivity sweep and write CSV + study report. |
| `dss-grid timeseries` | Run a 24-step QSTS with synthetic load/PV shapes and write per-step CSV. |
| `dss-grid protection` | Report fault-current/protection impact of PV penetration, bus by bus. |
| `dss-grid smart-inverter` | Compare hosting capacity with plain PV vs IEEE 1547-2018 smart-inverter PV. |
| `dss-grid stochastic` | Monte-Carlo PV-siting hosting-capacity distribution (P10/P50/P90). |

## Private wire (DPPA) & techno-economics

| Command | Description |
|---|---|
| `dss-grid private-wire` | Model a new private wire + remote solar/BESS and run grid-impact checks. |
| `dss-grid tea` | Run fixture-replayed REopt techno-economic scenarios. |

## Unified study

| Command | Description |
|---|---|
| `dss-grid study` | Run a unified study from a YAML config (HCA + private-wire + TEA). Pass `--deck` to also build a `.pptx` deck. |

## Reporting

| Command | Description |
|---|---|
| `dss-grid report` | Render Plotly HTML + markdown report for a completed run. |
| `dss-grid charts` | Render a run's headline figures as slide-ready PNGs (for presentations). |

## Validation

| Command | Description |
|---|---|
| `dss-grid validate` | Measure replication agreement against a partner snapshot directory. |

## Run registry

| Command | Description |
|---|---|
| `dss-grid runs list` | Tabulate every run directory under `ROOT` from its `manifest.json`. |
| `dss-grid runs diff` | Explain why two run directories' results differ (or flag a regression); exits code 2 on "same inputs, different results". |

## Agent & MCP

| Command | Description |
|---|---|
| `dss-grid agent` | Run the orchestrator agent: plan → execute tools → write report. |
| `dss-grid mcp` | Serve the agent tool registry over MCP stdio (for any MCP client). Requires the `[mcp]` extra. |
