# dss-grid

[![CI](https://github.com/tah-allotrope/dss-grid/actions/workflows/ci.yml/badge.svg)](https://github.com/tah-allotrope/dss-grid/actions/workflows/ci.yml)

Agentic, open-source replication of the **UDICO 22 kV hosting-capacity analysis** originally performed by a technical partner using OpenDSS + Python.

This repository re-implements that workflow with a cleaner, modular, agent-friendly architecture so analyses can be re-run, parametrically swept, and interpreted with minimal human glue code.

> **Status:** actively developed. Plans 1–4 of the NREL/UDICO replication plus the
> Task 3 techno-economic layer are implemented and tested: snapshot + violation checks,
> discovery + parallel batch, PV **and** load hosting-capacity sweeps (single-bus, exact,
> and per-bus locational), all five NREL/EPRI-DRIVE binding criteria (voltage, thermal,
> protection, flicker, losses) plus the operating-envelope (reverse-flow) screen,
> smart-inverter (IEEE 1547-2018 volt-var/volt-watt) HC uplift, QSTS time series,
> voltage-control comparison, sensitivity sweeps, stochastic (Monte-Carlo) hosting-capacity
> uncertainty, a private-wire / DPPA + BESS grid-impact study, a fixture-replayed REopt
> techno-economic analysis, measured replication validation against partner data, a run
> registry, Plotly + markdown + study reporting, a client-ready slide deck builder, a
> provider-agnostic agent with an MCP server, and an independent pandapower cross-check that
> agrees with OpenDSS to <0.5%. ICA-SG/ICA-OF hosting capacities are reported as the
> **minimum across evaluated scenarios** — the binding operating scenario decides (the
> conservative ICA convention). See the [`plans/`](plans/) directory and the per-phase reports
> under [`reports/`](reports/); see [`docs/`](docs/) (`mkdocs serve`) for the CLI reference and
> study-config schema.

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
- [`pydantic`](https://docs.pydantic.dev/) + [`typer`](https://typer.tiangolo.com/) + [`rich`](https://rich.readthedocs.io/)
- Optional: [`plotly`](https://plotly.com/python/) for interactive HTML dashboards
- Optional agent providers: Anthropic Claude API or any OpenAI-compatible local model (e.g. via `ollama`/`vllm`) — neither required for the core analyzer

## Quick start

> **Note:** install on Python 3.11–3.12; the OpenDSS backend wheels do not yet
> cover 3.14.

```bash
# install (use a 3.11/3.12 virtual env)
pip install -e ".[dev,report]"
```

The CLI exposes 20 top-level subcommands plus 1 command group (`runs`) (`dss-grid --help`):

```bash
# --- discovery & power flow ---
dss-grid discover ./models                          # walk a tree, list (station, feeder, master)
dss-grid solve   ./models/.../Master.dss --output-dir runs/475   # snapshot solve + violation CSVs
dss-grid batch   ./models/TuyHaStation3T --output-dir runs/batch # solve every feeder in parallel
dss-grid crosscheck ./models/.../Master.dss         # independent pandapower power-flow validation

# --- hosting capacity ---
dss-grid hca      ./models/.../Master.dss --sweep 0,25,50,100,150   # PV hosting-capacity sweep
dss-grid hca-map  ./models/TuyHaStation3T           # per-bus locational HC map across all feeders
dss-grid controls ./models/.../Master.dss           # HC with voltage controls active vs disabled
dss-grid sensitivity ./models/.../Master.dss        # threshold/assumption sensitivity sweep
dss-grid timeseries  ./models/.../Master.dss --n-steps 24   # 24-step QSTS with synthetic shapes

# --- private wire (DPPA) & techno-economics ---
dss-grid private-wire ./models/.../Master.dss --poc <bus> --distance-km 10 --remote-pv-kw 5000
dss-grid tea ./models/.../Master.dss --scenario all --output-dir runs/tea   # REopt TEA (fixture replay)
dss-grid tea ./models/.../Master.dss --load-profile load.csv --pv-profile pvwatts.json
                                                     # TEA on a real measured load + solar shape

# --- unified study & reporting ---
dss-grid study examples/study.yaml                  # HCA + private-wire + TEA from one YAML config
dss-grid study examples/study.yaml --deck           # ...and also build a client-ready .pptx deck
dss-grid report runs/475                            # Plotly HTML + markdown + study report
dss-grid charts runs/475                            # slide-ready PNGs for presentations

# --- validation ---
dss-grid validate ./models/.../Master.dss ./ref/.../analysis --output-dir runs/validate
                                                     # measured agreement vs a partner snapshot dir
dss-grid protection ./models/.../Master.dss --sweep 0,50,100 --output-dir runs/protection
                                                     # PV-aware fault-current / protection impact by bus
dss-grid smart-inverter ./models/.../Master.dss --mode volt-var
                                                     # HC uplift from IEEE 1547-2018 volt-var/volt-watt

# --- uncertainty ---
dss-grid stochastic ./models/.../Master.dss --sweep 0,25,50,100 --n-trials 50 --seed 0
                                                     # Monte-Carlo PV-siting HC distribution (P10/P50/P90)

# --- agent ---
# deterministic plan (no API key):
dss-grid agent "compare hosting capacity of feeders 475 and 477" --root ./models/TuyHaStation3T
# ...or drive it with an LLM:
dss-grid agent "which feeder can host the most PV?" --root ./models --provider anthropic

# --- run registry ---
dss-grid runs list runs                             # tabulate every run under runs/ from its manifest.json
dss-grid runs diff runs/study-a runs/study-b         # explain why two runs' results differ; exit 2 on regression

# --- MCP server ---
dss-grid mcp                                        # serve the full tool registry over MCP stdio
```

### Operating envelope & penetration ladder

Every hosting-capacity surface — `dss-grid hca`, `dss-grid study`, the agent tool
`sweep_hosting_capacity`, and the MCP server — sweeps the same operating envelope
(`peak` at `load_mult=1.0` plus `min_load` at `load_mult=0.3`) over the same penetration
ladder (`0/25/50/100/150/200` % of connected load kVA) and reports the minimum across
scenarios. Both defaults are single-sourced in `dss_grid.criteria` (`DEFAULT_SCENARIOS`,
`DEFAULT_PENETRATIONS_PCT`); `tests/test_surface_parity.py` fails if any surface returns
a different headline number.

### Private-wire BESS dispatch

The private-wire (DPPA) study's remote BESS is dispatched by `--bess-dispatch
<charging|idling|discharging>` (default **`charging`**): in a back-feed screen, an export-limiting
battery *charges at rated power* during the PV peak — the worst case for the constraint being
screened. Earlier versions left the battery idling (a `State=`-less `Storage`), so `--size-bess`
bisected against a battery that was never absorbing export and reported a fraction of the true
requirement. The resolved dispatch posture is recorded in the run's `manifest.json` `config`
block. `idling` reproduces the legacy behavior exactly (no `State=` token); `PrivateWireConfig`
(and therefore `examples/study.yaml`) exposes `bess_dispatch` as well.

### Reproducible runs

The repo is [uv](https://docs.astral.sh/uv/)-managed with a committed `uv.lock`. To run
against the exact locked dependency set:

```bash
uv sync --extra dev --extra report      # materialize the locked environment
uv run dss-grid <subcommand> ...        # run inside it
uv run python -m pytest -q              # full test suite (~80 s; runs real OpenDSS solves)
```

> **Note:** if a global `PYTHONPATH` is set in your shell it can shadow packaged
> dependencies (e.g. `pydantic_core`). Clear it for the command —
> `PYTHONPATH= uv run python -m pytest -q` — if you hit an import error at collection.

### Releases

Pushing a **single** `v*` tag triggers `.github/workflows/release.yml`, which runs the full test
suite and, only if it passes, builds the sdist + wheel and attaches them to a GitHub Release —
there is no PyPI publish step. Two rules learned the hard way (six tags were pushed before any
release existed):

- **One tag per push.** A single `git push` containing more than three tags creates no workflow
  events at all, so the releases silently never happen. Push tags one at a time
  (`git push origin vX.Y.Z`) and confirm a `Release` workflow run appears
  (`gh run list --workflow=Release --limit 1`).
- **Never tag a red commit.** The `release` job `needs: test`; a tag at a commit whose tests fail
  produces a failed release run and no artifacts.

The workflow can also be driven manually from the Actions tab or
`gh workflow run Release --ref vX.Y.Z` (`workflow_dispatch`) — the fallback when a tag push
produced no event. CI additionally runs `scripts/check_version_tag.py` (`version-tag` job), which
fails when `pyproject.toml`'s version does not match the newest `v*` tag reachable from `HEAD`, so
a version bumped in-tree but never tagged is now a visible failure rather than a silent gap. To
publish to PyPI manually:

```bash
uv build                # writes dist/*.whl and dist/*.tar.gz
uv publish               # requires a configured PyPI token
```

### Docs site

`docs/` (built via `mkdocs.yml`) covers the CLI reference and the `dss-grid study` YAML schema:

```bash
pip install -e ".[docs]"
mkdocs serve             # live-reloading local preview at http://127.0.0.1:8000
mkdocs build --strict    # same check CI runs
```

## Validation

`dss-grid validate <master_file> <partner_dir>` turns the replication claim into a measured,
reported number instead of a pass/fail assertion buried in a dev-only test. It solves
`master_file`, writes the same snapshot CSVs `dss-grid solve` writes, and diffs them against a
partner-produced snapshot directory (any directory containing `peak_voltages.csv`,
`peak_under_voltages.csv`, `peak_over_voltages.csv`, `peak_transformer_overloads.csv`,
`peak_line_overloads.csv`, and `Summary_data.csv` in the same format `dss-grid solve` produces):

```bash
dss-grid validate ./models/.../Master.dss ./ref/.../analysis --output-dir runs/validate
```

It writes `runs/validate/validation.json` (per-bus voltage RMSE and max-abs-error, a
violation-set Jaccard agreement score, transformer/line loading error, and summary-loss relative
error, each checked against a documented tolerance) plus a human-readable `VALIDATION.md`, and
exits non-zero when any tolerance is exceeded.

Because the partner's UDICO CSVs (`ref/`) are proprietary and git-ignored, CI cannot compare
against them directly. Instead, `tests/fixtures/validation/udico_fingerprint.json` (feeder 475)
and `udico_fingerprint_477.json` (feeder 477) commit **license-safe fingerprints** — the computed
agreement *metrics* plus SHA-256 hashes of the partner files, never the partner's data itself —
and `tests/test_validation.py` regression-guards agreement on both feeders whenever `ref/` is
present locally, so a future refactor that silently drifts the replication is caught immediately.

## Protection

`dss-grid protection <master_file>` runs an **in-place** fault-current study (the circuit's PV
scaling is preserved, unlike a fresh `Clear`/`Redirect`ed solve) at both the lowest and highest
swept penetration levels, and reports each bus's baseline vs PV-scaled fault current, the delta,
and whether it exceeds an optional interrupting rating:

```bash
dss-grid protection ./models/.../Master.dss --sweep 0,50,100 --output-dir runs/protection
```

Interrupting ratings (bus/device name → kA) are read from an optional sidecar
`<master_dir>/interrupting_ratings.yaml`. With no ratings supplied, the criterion is
**informational only** — every bus is reported unflagged, matching `dss-grid hca`'s default
behavior of leaving the protection criterion off (rather than flagging every energized bus, as an
earlier version of this criterion did whenever ratings were unknown).

## Smart inverters & losses

`dss-grid smart-inverter <master_file> --mode volt-var` (or `--mode volt-watt`) compares hosting
capacity with plain PV against PV under an IEEE 1547-2018 `InvControl` curve, quantifying the HC
uplift smart-inverter functions unlock:

```bash
dss-grid smart-inverter ./models/.../Master.dss --mode volt-var --output-dir runs/smart-inverter
```

Volt-var reactive-power injection and volt-watt active-power curtailment are applied to every
PVSystem on the circuit; `smart_inverter.csv` reports plain-vs-smart ICA-SG/ICA-OF hosting
capacity and the delta. Separately, `sweep()` (and therefore `dss-grid hca`/`study`) can bind on
**losses** as a fifth criterion — a sample is flagged when its losses exceed its scenario's
baseline (minimum-penetration) losses by more than `losses_max_increase_pct` percent — via
`StudyConfig.losses_max_increase_pct` / `HostingCapacityConfig.losses_max_increase_pct`, default
`None` (criterion off, matching every other optional criterion in this tool).

## Uncertainty

`dss-grid stochastic <master_file>` quantifies hosting-capacity uncertainty with Monte-Carlo PV
siting instead of a single deterministic placement:

```bash
dss-grid stochastic ./models/.../Master.dss --sweep 0,25,50,100 --n-trials 50 --seed 0
```

For each of `--n-trials` trials it draws a random subset of load buses, places synthesized PV
totaling each swept level split evenly across that subset, solves, and records the largest
violation-free level. It reports the P10/P50/P90 of that per-trial distribution — a credibility
step beyond a single-siting HC number — and writes `stochastic_hca.csv` (one row per trial) plus
`stochastic.json`. Repeated runs with the same `--seed` are byte-identical
(`random.Random(seed)`, never the global RNG). Every trial is checked against exactly the
criteria in `dss_grid.hosting_capacity.STOCHASTIC_CRITERIA` (overvoltage, undervoltage,
transformer/line overload, and reverse flow) — recorded in `stochastic.json` as
`criteria_evaluated` so a reader can see which criteria the P50 is measured against; protection,
flicker, and losses are excluded because each needs an extra solve or a per-scenario baseline that
would multiply per-trial cost. Solves are memoized in a content-addressed cache
(`--cache-dir`, default `runs/.solve-cache`) keyed on the model's input hashes, the swept level,
the chosen bus subset, and the voltage/thermal bounds, so repeated (model, level, subset) draws
across trials or runs are never re-solved.

## Run registry

Every run directory produced by a command that takes an `--output-dir` carries a `manifest.json`
(input file hashes, working-tree dirty flag, resolved config, dss-grid version, git commit) —
universally since v1.15.0; before that, only `study`, `validate`, `protection`, and `stochastic`
wrote one. `dss-grid runs` turns that provenance into an actionable index instead of a pile of
directories:

```bash
dss-grid runs list runs                              # tabulate every run under runs/
dss-grid runs diff runs/study-a runs/study-b          # explain what changed between two runs
```

`runs list` reads each subdirectory's `manifest.json` (degrading to a name-only row when one is
absent — e.g. a directory populated by a pre-v1.15.0 command run) and shows the command, dss-grid
version, headline HC numbers,
validation pass/fail, and stochastic P50, sorted by creation time. `runs diff` compares two run
directories' manifests and reports which input files changed, which config keys changed, and
whether the dss-grid version or git commit differed — then flags the case that matters most:
**identical inputs, config, and version, yet a different result**, exiting with code `2` so it
can gate a CI step or a script.

The study report (`dss-grid report` / `dss-grid study`) also folds in whichever of
`validation.json`, `protection.csv`, and `stochastic.json` exist beside the run's other outputs,
as additional sections — so replication agreement, protection impact, and hosting-capacity
uncertainty appear in the client-facing `STUDY_REPORT.md` whenever those commands were run first.

## MCP server
`dss-grid mcp` serves the entire agent tool registry (20 tools — discovery, snapshot solve,
hosting-capacity sweeps, locational HC mapping, voltage-control comparison, sensitivity sweeps,
QSTS time series, pandapower cross-check, private-wire studies, TEA scenarios, replication
validation, protection impact, stochastic HC, and smart-inverter HC uplift) over the Model Context
Protocol's stdio transport, so any MCP client — Claude Code, Claude Desktop, or any other MCP
host — can drive a full study without an LLM-provider integration in this repo. Requires the
`[mcp]` extra:

```bash
pip install 'dss-grid[mcp]'
```

Client config:

```json
{"command": "dss-grid", "args": ["mcp"]}
```

**Trust boundary:** solving a caller-supplied model executes the OpenDSS script it contains
(`Redirect`-ed ``.dss`` files can run arbitrary OpenDSS commands) — treat models from untrusted
sources as untrusted input, the same way you would treat any "point this tool at a file" utility.
Pass `--root` to confine every declared path argument to a directory tree, rejecting any
that resolve outside it (test-enforced) — this does not make solving an
arbitrary supplied model safe:

```bash
dss-grid mcp --root ./models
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
│   ├── hosting_capacity/               # PV penetration sweep (pure-move package)
│   │   ├── placement.py                # PV/BESS/load placement + candidate buses
│   │   ├── aggregate.py                # ICA-SG/ICA-OF aggregation (S1 rule)
│   │   ├── sweep.py                    # system-wide, load, and hourly sweeps
│   │   ├── locational.py               # per-bus exact search + locational map
│   │   └── comparisons.py              # stochastic / controls / smart-inverter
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

Third-party models: `tests/fixtures/ieee13/` vendors the IEEE 13 Node Test
Feeder from `dss-extensions/electricdss-tst` under its original BSD-3-Clause
licence (MIT-compatible; copyright notice, licence text, and disclaimer
retained verbatim in `tests/fixtures/ieee13/LICENSE-NOTICE.md`). The model
files are committed byte-identical to upstream and unchanged by this repo;
only `Master.dss` (a one-line redirect) and `study.yaml` (screening bounds)
are this repo's own. The repo's own `LICENSE` (MIT) continues to cover this
repo's own code.
