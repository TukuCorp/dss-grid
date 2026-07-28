---
title: "dss-grid Post-v1.0.0 — Study Integrity, Agent Parity + MCP, Physics Fidelity, Distribution"
date: "2026-07-11"
status: "superseded — PHASE-01/02 shipped under it as v1.1.0 (61123cf, 6721638); PHASE-03..06 were renumbered into and delivered by plans/2026-07-17-protection-stochastic-backlog-execution-plan.md as v1.9.0–v1.11.0. All of its scope now exists in the codebase."
request: "Multi-phase implementation plan from research/2026-07-11-dss-grid-post-v1-brainstorm.md — dss-grid post-v1.0.0: flagship study-driver integrity sprint (v1.1.0), agent parity + MCP server (v1.2.0), smart-inverter HC uplift and fidelity work (v1.3.0+), distribution polish."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-11-dss-grid-post-v1-brainstorm.md"
---

# Plan: dss-grid Post-v1.0.0 — Study Integrity, Agent Parity + MCP, Physics Fidelity, Distribution

## Objective
Take `dss-grid` from a structurally complete v1.0.0 to a semantically coherent, agent-drivable,
higher-fidelity v1.3.0. First make the flagship `dss-grid study study.yaml` command actually honor
its own config and chain its sub-studies (v1.1.0), then bring the agent tool registry to parity
with the library and expose it as an MCP server (v1.2.0), then add smart-inverter hosting-capacity
uplift, a losses criterion, and QSTS-shaped TEA profiles (v1.3.0), and finally polish
distribution (deck flag, release workflow, docs).

## Context Snapshot
- **Current state:** `main` @ `c56379c`, version 1.0.0. 176 tests pass in ~109 s
  (`PYTHONPATH= uv run python -m pytest -q` → `176 passed`). The unified study driver
  (`src/dss_grid/studies.py:run_study`) exists but ignores `StudyConfig.voltage/loading/scenarios`,
  never chains HCA/private-wire results into TEA (`from_run` not passed), and discards the legacy
  hosting-capacity number it computes. `read_run_inputs` (`src/dss_grid/tea.py:257`) returns a
  *percentage* as `hca_cap_kw`, which `build_rooftop_scenario` feeds into REopt `PV.max_kw` as
  kilowatts. `run_private_wire_study` hard-codes voltage bases `[22.0, 0.4]` despite
  `PrivateWireConfig.voltage_bases_kv` existing. `HCSample.pct_losses` actually stores kW. The
  agent registry exposes only 4 tools and uses the legacy single-number `hosting_capacity()`. No
  MCP surface. No `InvControl`/volt-var anywhere. No git tags despite CHANGELOG compare links. No
  second example feeder. CI installs via `pip` and never exercises the committed `uv.lock`. REopt
  live polling has no timeout.
- **Desired state:** `study.yaml` fields all take effect; HCA → private-wire → TEA chained through
  one run directory with correct kW units; agent registry exposes ~11 tools incl. private-wire and
  TEA; `dss-grid mcp` serves the registry over stdio; `sweep()` supports IEEE-1547 volt-var /
  volt-watt smart-inverter modes and an optional losses criterion (NREL criterion #5); TEA uses
  diurnal-shaped 8760 profiles; a second non-22 kV example feeder proves generalization; tags
  v0.1.0/v1.0.0/v1.1.0/v1.2.0/v1.3.0 exist; CI has a uv-locked job and a fast test tier;
  `dss-grid study --deck` emits a PPTX; a release workflow and minimal docs site exist.
- **Key repo surfaces:** `src/dss_grid/{studies.py,tea.py,hosting_capacity.py,agent.py,cli.py,
  config.py,solver.py,private_wire.py,reopt_client.py,reporting/csv.py}`, `examples/study.yaml`,
  `tests/`, `.github/workflows/ci.yml`, `pyproject.toml`, `CHANGELOG.md`.
- **Out of scope:** live REopt calls in CI (fixture replay stays); Monte-Carlo/stochastic HC
  (listed as a future alternative); PyPI publishing automation beyond a documented manual command
  (see ASM-007); rewriting the deterministic agent loop; any change to default numeric thresholds.

## Environment & Conventions
- **Stack:** Python 3.11–3.12 (OpenDSS wheels do not cover 3.14). uv-managed virtualenv at `.venv`
  with a committed `uv.lock`. Core deps: `opendssdirect.py`, `pandapower`, `numpy`, `pandas`,
  `scipy`, `networkx`, `matplotlib`, `pydantic>=2`, `typer`, `rich`, `pyyaml`. Extras: `[report]`
  (plotly, kaleido, jinja2), `[agent]` (anthropic, openai, instructor), `[tea]` (httpx), `[dev]`
  (pytest, pytest-cov, ruff, mypy). Build backend: hatchling. Console script: `dss-grid` →
  `dss_grid.cli:app` (Typer; function names with underscores surface as dash-named commands, e.g.
  `hca_map` → `hca-map`).
- **Setup:** `uv sync --extra dev --extra report` (add `--extra agent --extra tea` when working on
  those areas). Fallback without uv: `pip install -e ".[dev,report]"` in a 3.11/3.12 venv.
- **Build / Run:** `PYTHONPATH= uv run dss-grid <subcommand> ...`
- **Test:** Full suite: `PYTHONPATH= uv run python -m pytest -q` (~110 s; real OpenDSS solves —
  not a hang). Single test:
  `PYTHONPATH= uv run python -m pytest -q tests/test_study_driver.py::test_run_study_produces_report`.
  Lint: `PYTHONPATH= uv run ruff check src tests`. Types: `PYTHONPATH= uv run mypy`.
  - **CRITICAL ENV TRAP:** on the authoring Windows host a global `PYTHONPATH` points at an
    unrelated site-packages and shadows `pydantic_core`, breaking collection. Prefix every
    command with `PYTHONPATH= ` (bash) or `$env:PYTHONPATH=''; ` (PowerShell). CI (Linux) is
    unaffected.
- **Conventions & traps:** ruff line length 100, rules `E,F,I,B,UP,RUF`;
  `from __future__ import annotations` heads every module; mypy runs over `src` only
  (`files = ["src"]`, `ignore_missing_imports=false` with per-module overrides in
  `pyproject.toml` — new untyped imports need an override entry). pytest uses
  `addopts = "-ra --strict-markers"` — any new marker MUST be registered in
  `[tool.pytest.ini_options]` before use. Currency: USD with VND tariffs, FX default
  25,000 VND/USD. Voltage p.u. bounds default 1.05/0.95. Version lives in BOTH
  `pyproject.toml` (`[project] version`) and `src/dss_grid/__init__.py` (`__version__`).
- **Repo map:**
  - `src/dss_grid/` — library + CLI. `cli.py` (16 Typer commands), `studies.py` (library
    orchestration: `run_tea_study`, `run_private_wire_study`, `run_study`), `hosting_capacity.py`
    (sweep/exact/locational/load HC + controls/sensitivity), `solver.py` (snapshot + QSTS),
    `checks.py` (violation checks), `private_wire.py`, `tea.py`, `reopt_client.py`,
    `crosscheck.py` (pandapower), `agent.py` (Tool/ToolRegistry/Agent), `config.py` (Pydantic
    models incl. `StudyConfig`), `reporting/` (csv/figures/narrative/study/meta) with
    `reporter.py` as a re-export façade.
  - `tests/` — per-phase tests; `tests/fixtures/mini/Master.dss` (synthetic 22 kV feeder);
    `tests/fixtures/reopt/*.json` (canned REopt responses); `tests/conftest.py` (FakeTextCommand,
    run_meta fixture); `tests/test_golden_mini_feeder.py` pins golden literals.
  - `examples/study.yaml` — the unified-study example config.
  - `.github/workflows/ci.yml` — ruff + mypy + pytest matrix on 3.11/3.12 (pip-based).
  - `present/` — PPTX deck template + `build_deck.py`/`append_*.py` scripts using `python-pptx`
    (python-pptx is NOT currently a project dependency; the scripts rely on an ad-hoc install).

## Research Inputs
- From `research/2026-07-11-dss-grid-post-v1-brainstorm.md`:
  - `StudyConfig.voltage/loading/scenarios` are dead config: `run_study`
    (`src/dss_grid/studies.py:216-266`) calls `analyze_snapshot(cfg.master_file)` and
    `sweep(cfg.master_file, cfg.hca_penetrations_pct)` without any bounds/scenarios, though both
    accept them (`solver.py:141`, `hosting_capacity.py:153`).
  - The unified study never chains: `run_tea_study` is called without `from_run=cfg.output_dir`,
    so TEA uses hard-coded defaults (1,000 kW load / 1,000 kW HCA cap) instead of the results
    computed in the same run.
  - Percent-as-kW bug: `read_run_inputs` sets `hca_cap_kw` from the `"PV penetration (%)"` column
    (`tea.py:274`) and `build_rooftop_scenario` feeds it to REopt `PV.max_kw` (`tea.py:111`).
  - `run_private_wire_study` hard-codes `voltage_bases_kv = [22.0, 0.4]` (`studies.py:167`)
    despite `PrivateWireConfig.voltage_bases_kv` (`config.py:88`).
  - `HCSample.pct_losses` is assigned raw kW (`hosting_capacity.py:245`, `:668`); only those two
    assignment sites exist — safe to rename.
  - Agent registry has exactly 4 tools (`agent.py:135-198`) and returns the legacy
    `hosting_capacity(samples)`; the `ToolRegistry` already stores `{name, description,
    input_schema, fn}` — the exact MCP tool shape.
  - No `InvControl`/volt-var/volt-watt anywhere in `src/` — smart-inverter HC uplift is greenfield
    and reuses the `controls_comparison` pattern (`hosting_capacity.py:765`).
  - Losses are tracked per sample but excluded from `total_violations` — NREL §1.1.1 criterion #5
    (increased losses) never binds.
  - TEA profiles are a flat 24-h load and hard-coded PV bell (`studies.py:47-52`) while
    `solver.py` already has diurnal synthetic shapes (`_synthetic_load_shape`,
    `_synthetic_pv_shape`).
  - No git tags exist; `CHANGELOG.md` links to `v0.1.0`/`v1.0.0` tags that 404. Second example
    feeder promised by the previous plan's PHASE-05 was never delivered. CI never exercises
    `uv.lock`. `REoptClient._live_solve` polls `while True` with no timeout
    (`reopt_client.py:72-85`). Root droppings: untracked `.oc_cmd.sh`, `phase3-5_cmd.txt`,
    `present/dss-grid-hosting-capacity.pptx.bak`.

## Assumptions and Constraints
- **ASM-001:** `hca_cap_kw` must mean kilowatts. — **BINDING DEFAULT:** add a `pv_kw` field to
  `HCSample` (sum of installed PVSystem `Pmpp` after placement), write it as a `"PV (kW)"` column
  in `hosting_capacity.csv`, and have `read_run_inputs` prefer that column; keep the old
  percentage fallback for run dirs produced by older versions.
- **ASM-002:** `HCSample.pct_losses` disposition. — **BINDING DEFAULT:** rename the field to
  `losses_kw` (truthful) rather than computing a percentage; only the two assignment sites in
  `hosting_capacity.py` reference it, verified by
  `grep -rn "pct_losses" src/dss_grid/hosting_capacity.py`.
- **ASM-003:** Second example feeder. — **BINDING DEFAULT:** a hand-authored synthetic 4.16 kV /
  0.48 kV feeder (full DSS text in PHASE-02), not IEEE-13 (avoids download/licensing questions
  and keeps CI hermetic). 60 Hz base frequency to be deliberately non-UDICO.
- **ASM-004:** Historical tag placement. — **BINDING DEFAULT:** tag `v0.1.0` at the newest commit
  authored on 2026-05-30 (find via `git log --format="%h %ad %s" --date=short | grep 2026-05-30 | head -1`),
  `v1.0.0` at `c56379c`; annotate both with the matching CHANGELOG heading text.
- **ASM-005:** MCP SDK and server style. — **BINDING DEFAULT:** the official `mcp` Python package
  (`mcp>=1.2`) using the **low-level** `mcp.server.Server` API (not FastMCP decorators), because
  tools are bridged generically from the existing `ToolRegistry` at runtime.
- **ASM-006:** Smart-inverter curves. — **BINDING DEFAULT:** IEEE 1547-2018 Category B default
  volt-var curve (X = 0.92/0.98/1.02/1.08 p.u., Y = +0.44/0/0/−0.44 of rated kVA) and a volt-watt
  curve (X = 1.06/1.10, Y = 1.0/0.0). Exact OpenDSS commands in `## Specification`.
- **ASM-007:** Release/distribution mechanics. — **BINDING DEFAULT:** the release workflow builds
  sdist+wheel and attaches them to a GitHub Release on tag push; PyPI publication stays a
  documented manual command (`uv publish`) because no PyPI credentials/trusted-publisher config
  can be assumed. Docs are built (`mkdocs build --strict`) in CI but not auto-deployed.
- **ASM-008:** Slow-test threshold. — **BINDING DEFAULT:** mark a test module `slow` when the
  module's total runtime exceeds 5 s in `PYTHONPATH= uv run python -m pytest -q --durations=25`;
  the fast tier `-m "not slow"` must finish in under 30 s.
- **ASM-009:** `run_study` sub-study execution order. — **BINDING DEFAULT:** snapshot → HCA →
  private-wire → TEA, with `from_run=cfg.output_dir` on TEA, so `read_run_inputs` can harvest both
  `hosting_capacity.csv` (run root) and the `private-wire/` subdirectory.
- **CON-001:** Zero behavior change for default configs: the golden regression
  (`tests/test_golden_mini_feeder.py`) must pass unmodified through PHASE-01..04. New criteria
  (losses) and modes (smart inverter) must default OFF.
- **CON-002:** `dss_grid.reporter` must keep re-exporting `write_snapshot_csvs`, `write_hca_csv`,
  `write_run_meta`, `write_locational_hca_csv`, `write_controls_comparison_csv`,
  `write_timeseries_csv`, `write_sensitivity_csv`, `write_html_report`, `write_markdown_report`,
  `write_study_report`, `write_chart_pngs`, `CRITERIA_CITATIONS`, `_binding_from_rows`,
  `_narrative`, `_fig_hc_map` — tests import these (some private) from the façade.
- **CON-003:** CI and tests make no network calls. REopt stays fixture/transport-faked; MCP and
  agent tests must not require API keys.
- **CON-004:** Existing `hosting_capacity.csv` column names (`"PV penetration (%)"`, `"Total
  violations"`, `"Scenario"`, ...) are load-bearing (read back by `read_run_inputs` and figure
  builders). New columns are additive only; never rename existing ones.
- **DEC-001:** Release train fixed by the brief: PHASE-01+02 ship v1.1.0; PHASE-03+04 ship
  v1.2.0; PHASE-05 ships v1.3.0; PHASE-06 is distribution polish (no version bump required,
  v1.3.1 if a bump is needed for the deck extra).
- **DEC-002:** The kW fix reads installed PV size from OpenDSS (sum of `Pmpp`) rather than
  recomputing `penetration_pct/100 × Σ load kVA`, so it is correct for both the
  scale-existing-PV path and the synthesize path.

## Specification

**1. Installed PV kW per HC sample (PHASE-01).** After PV placement and the first `Solve` inside
`sweep()` (`hosting_capacity.py`, directly after `losses_kw` is read):

```
pv_kw = Σ_i Pmpp_i   for every name i in _existing_pv_names(dss)
```

where `Pmpp_i` = `dss.PVsystems.Pmpp()` with `dss.PVsystems.Name(i)` selected first, in kW.
At 0 % penetration synthesized PVs may have `Pmpp = 0`; the sum is then 0.0 — correct.

**2. `hca_cap_kw` harvesting (PHASE-01).** In `read_run_inputs`, given the feasible subset
`feasible = frame[frame["Total violations"] == 0]`:
- if column `"PV (kW)"` exists: `hca_cap_kw = max(feasible["PV (kW)"])`
- else (legacy run dirs): keep current behavior `hca_cap_kw = max(feasible["PV penetration (%)"])`.

**3. Losses criterion (PHASE-05).** Per scenario within one `sweep()` call, let `L0` = `losses_kw`
of the sample at the *minimum* penetration in `penetrations_pct` (the baseline). For each sample
`s` in that scenario, when the sweep is called with `losses_max_increase_pct = X` (a float,
percent; `None` disables the criterion entirely):

```
s.n_losses_violations = 1   if  L0 > 0  and  s.losses_kw > L0 × (1 + X / 100)
                        0   otherwise
```

`n_losses_violations` is added to the `HCSample.total_violations` property sum. Default
`X = None` ⇒ every sample gets 0 ⇒ existing behavior and golden literals unchanged.

**4. Smart-inverter OpenDSS commands (PHASE-05).** Issued inside `sweep()` immediately after PV
placement, before the first `Solve`, when `inverter_control` is not `"none"`:

- `inverter_control="volt-var"`:
  ```
  New XYCurve.dssgrid_vv1547b npts=4 Xarray=(0.92,0.98,1.02,1.08) Yarray=(0.44,0,0,-0.44)
  New InvControl.dssgrid_vv mode=VOLTVAR voltage_curvex_ref=rated vvc_curve1=dssgrid_vv1547b eventlog=no
  Set MaxControlIter=100
  ```
- `inverter_control="volt-watt"`:
  ```
  New XYCurve.dssgrid_vw1547 npts=2 Xarray=(1.06,1.10) Yarray=(1.0,0.0)
  New InvControl.dssgrid_vw mode=VOLTWATT voltage_curvex_ref=rated voltwatt_curve=dssgrid_vw1547 eventlog=no
  Set MaxControlIter=100
  ```
X-axis units: p.u. voltage. volt-var Y: reactive power as a fraction of inverter rated kVA
(positive = injection). volt-watt Y: active-power limit as a fraction of rated. An unrecognized
`inverter_control` value raises `ValueError`.

**5. TEA daily profiles (PHASE-05).** Replace the flat profile in `run_tea_study` with
energy-conserving diurnal shapes. With `m_h` = `synthetic_load_shape(24)[h]` and
`mean(m) = (Σ_h m_h)/24`:

```
load_24[h] = load_kw × m_h / mean(m)        (kW, h = 0..23)
pv_24[h]   = synthetic_pv_shape(24)[h]      (per-unit, 0..1)
```

The `/ mean(m)` normalization keeps daily load energy equal to `24 × load_kw` kWh, matching the
old flat profile's energy so NPV changes reflect *shape*, not magnitude.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Study-driver integrity: thread config, chain HCA→TEA, fix kW/percent + losses-field units, thread voltage bases | None | Fixed `studies.py`/`tea.py`/`hosting_capacity.py`/`reporting/csv.py`; new integrity tests |
| PHASE-02 | v1.1.0 release hardening: REopt timeout, 4.16 kV example feeder, repo hygiene, tags, uv-locked CI job, fast test tier | PHASE-01 | `examples/feeder-4160/`, updated CI, CHANGELOG 1.1.0, tags v0.1.0/v1.0.0/v1.1.0 |
| PHASE-03 | Agent tool-registry parity with the library (11 tools, envelope HC metrics) | PHASE-02 | Expanded `agent.py` registry + updated scripted report; tests |
| PHASE-04 | `dss-grid mcp` stdio server bridging the registry; v1.2.0 | PHASE-03 | `src/dss_grid/mcp_server.py`, `[mcp]` extra, CLI command, CHANGELOG 1.2.0, tag v1.2.0 |
| PHASE-05 | Physics fidelity: smart-inverter HC uplift, losses criterion, QSTS-shaped TEA profiles; v1.3.0 | PHASE-04 | `smart_inverter_comparison`, `losses_max_increase_pct`, shaped TEA profiles, CHANGELOG 1.3.0, tag v1.3.0 |
| PHASE-06 | Distribution polish: `study --deck`, release workflow, minimal docs site | PHASE-05 | `src/dss_grid/deck.py`, `.github/workflows/release.yml`, `mkdocs.yml` + `docs/` |

## Detailed Phases

### PHASE-01 - Study-Driver Integrity
**Goal**
Make `dss-grid study study.yaml` honor every field it validates, chain HCA/private-wire results
into TEA through the run directory, and fix the two unit defects (percent-as-kW hand-off,
kW-in-`pct_losses`). Zero behavior change for default configs (CON-001).

**Tasks**
- [x] TASK-01-01: In `hosting_capacity.py`, rename `HCSample.pct_losses` → `losses_kw` and add
  field `pv_kw: float = 0.0`; update the two construction sites; compute `pv_kw` per
  Specification §1 inside `sweep()`.
- [x] TASK-01-02: In `reporting/csv.py::write_hca_csv`, add column `"PV (kW)"` (value
  `getattr(s, "pv_kw", 0.0)`) after `"PV penetration (%)"`; leave all existing columns unchanged.
- [x] TASK-01-03: In `tea.py::read_run_inputs`, implement Specification §2, and additionally
  harvest the `private-wire/` subdirectory: after reading root files, if
  `run_dir / "private-wire" / "run_meta.json"` or `run_dir / "private-wire" / "private_wire.csv"`
  exists, apply the same meta/CSV extraction to them (subdirectory values override root values).
- [x] TASK-01-04: In `studies.py::run_study`, thread config into the engines: pass
  `upper_pu=cfg.voltage.upper_pu, lower_pu=cfg.voltage.lower_pu,
  transformer_max_pu=cfg.loading.transformer_max_pu, line_max_pu=cfg.loading.line_max_pu` to
  `analyze_snapshot`, and those four plus
  `scenarios=[{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]` and
  `voltage_step_pct=cfg.voltage.voltage_step_pct` to `sweep`.
- [x] TASK-01-05: In `run_study`, replace the discarded `hosting_capacity(samples)` call with
  `hc_sg = hosting_capacity_sg(samples)` / `hc_of = hosting_capacity_of(samples)` and record both
  in the run meta: extend the existing `write_run_meta(cfg.output_dir, ...)` call's `extra` dict
  with `{"hc_sg_pct": hc_sg, "hc_of_pct": hc_of}` (move the `write_run_meta` call after the sweep,
  keeping key `"command": "study"`).
- [x] TASK-01-06: In `run_study`, keep order snapshot → HCA → private-wire → TEA (ASM-009) and
  pass `from_run=cfg.output_dir` to `run_tea_study`.
- [x] TASK-01-07: Add parameter `voltage_bases_kv: list[float] | None = None` to
  `run_private_wire_study`; when `None` default to `[22.0, 0.4]`; use it at the current
  hard-code site and record `"voltage_bases_kv": voltage_bases_kv` in that function's
  `write_run_meta` extra. In `run_study`, pass `voltage_bases_kv=pw.voltage_bases_kv`.
- [x] TASK-01-08: Create `tests/test_post_v1_study_integrity.py` with the Test Specs below.
- [x] TASK-01-09: Run full suite, ruff, mypy — all green; the golden test passes unmodified.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (modify): `HCSample` field rename `pct_losses` → `losses_kw`
  (keep default 0.0) plus new field `pv_kw: float = 0.0`; in `sweep()` compute `pv_kw` right after
  `losses_kw = dss.Circuit.Losses()[0] / 1000.0` (before the flicker irradiance=0 edits, so Pmpp
  is untouched) and pass both into the `HCSample(...)` constructor; in `load_sweep()` change only
  the keyword name (`losses_kw=losses_kw`). Touch nothing else.
- `src/dss_grid/reporting/csv.py` (modify): `write_hca_csv` row dict gains
  `"PV (kW)": getattr(s, "pv_kw", 0.0)`. No other writer changes.
- `src/dss_grid/tea.py` (modify): `read_run_inputs` per Specification §2 + private-wire
  subdirectory harvesting (TASK-01-03). Leave every scenario builder unchanged in this phase.
- `src/dss_grid/studies.py` (modify): `run_study` threading/chaining (TASK-01-04..06);
  `run_private_wire_study` gains `voltage_bases_kv` parameter (TASK-01-07). Leave
  `run_tea_study`'s profile construction alone (changed in PHASE-05).
- `tests/test_post_v1_study_integrity.py` (create): see Test Specs.

**Function Signatures**
- `run_private_wire_study(master_file: Path, *, poc: str, distance_km: float = 10.0,
  remote_pv_kw: float = 0.0, remote_bess_kw: float = 0.0, remote_bess_kwh: float = 0.0,
  allow_export: bool = False, scenario: str = "near", substation_sc_mva: float = 350.0,
  substation_xr_ratio: float = 9.0, size_bess: bool = False,
  output_dir: Path = Path("runs/private-wire"), voltage_bases_kv: list[float] | None = None)
  -> dict[str, Any]` — unchanged return shape (`baseline_kw`, `augmented_kw`, `csv_path`).
- `HCSample` dataclass — `losses_kw: float = 0.0` (renamed), `pv_kw: float = 0.0` (new);
  `total_violations` property unchanged in this phase.
- No other public signatures change (`run_study(cfg) -> Path`, `read_run_inputs(run_dir) ->
  dict[str, float]` keep their shapes).

**Test Specs**
(All in `tests/test_post_v1_study_integrity.py`; monkeypatch targets work because `run_study`
imports lazily inside the function body, reading module attributes at call time.)
- `test_run_study_threads_bounds_and_scenarios(monkeypatch, tmp_path)`: monkeypatch
  `dss_grid.solver.analyze_snapshot` and `dss_grid.hosting_capacity.sweep` with recording fakes
  (fake sweep returns `[]`; fake analyze returns a minimal object with the attributes
  `write_snapshot_csvs` needs — simplest is to also monkeypatch
  `dss_grid.reporting.csv.write_snapshot_csvs` and `write_hca_csv` to no-ops and
  `dss_grid.reporting.study.write_study_report` to return `tmp_path / "STUDY_REPORT.md"` after
  touching it). Build `StudyConfig(project_name="t", master_file=Path("tests/fixtures/mini/Master.dss"),
  output_dir=tmp_path, voltage={"upper_pu": 1.04, "lower_pu": 0.96},
  loading={"transformer_max_pu": 0.9, "line_max_pu": 0.8},
  scenarios={"scenarios": [{"name": "only", "load_mult": 0.5}]})`. Run `run_study(cfg)` → the
  recorded `sweep` kwargs contain `upper_pu == 1.04`, `lower_pu == 0.96`,
  `transformer_max_pu == 0.9`, `line_max_pu == 0.8`,
  `scenarios == [{"name": "only", "load_mult": 0.5}]`; recorded `analyze_snapshot` kwargs contain
  the same four bounds.
- `test_run_study_chains_tea(monkeypatch, tmp_path)`: monkeypatch
  `dss_grid.studies.run_tea_study` with a recording fake; run `run_study` with
  `tea=TEAConfig(scenario="baseline")` on the mini feeder → the fake was called with
  `from_run == tmp_path` (the study output dir).
- `test_read_run_inputs_prefers_pv_kw_column(tmp_path)`: write
  `tmp_path/"hosting_capacity.csv"` with columns `PV penetration (%),PV (kW),Total violations`
  and rows `0.0,0.0,0` / `50.0,150.0,0` / `100.0,300.0,2` → `read_run_inputs(tmp_path)["hca_cap_kw"]
  == 150.0` (max feasible kW, not 50.0 %).
- `test_read_run_inputs_legacy_fallback(tmp_path)`: same CSV without the `PV (kW)` column →
  `hca_cap_kw == 50.0` (old behavior preserved).
- `test_read_run_inputs_private_wire_subdir(tmp_path)`: create
  `tmp_path/"private-wire"/private_wire.csv` with a final row containing
  `Remote PV (kW)=5000.0, Remote BESS (kW)=1000.0, Remote BESS (kWh)=2000.0` →
  `read_run_inputs(tmp_path)` returns `remote_pv_kw == 5000.0`.
- `test_hcsample_pv_kw_populated()`: `sweep(Path("tests/fixtures/mini/Master.dss"), [0.0, 100.0])`
  → the 100 % sample has `pv_kw > 0.0` and `losses_kw > 0.0`; the 0 % sample has `pv_kw == 0.0`.
- `test_private_wire_voltage_bases_recorded(tmp_path)`: `run_private_wire_study(mini, poc="src",
  distance_km=5.0, remote_pv_kw=100.0, output_dir=tmp_path, voltage_bases_kv=[22.0, 0.4])` →
  `json.loads((tmp_path/"run_meta.json").read_text())["voltage_bases_kv"] == [22.0, 0.4]`.

**Dependencies**
- None (first phase).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → 0 failed (176 prior + new tests).
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py` passes unmodified.
- [ ] `grep -n "pct_losses" src/dss_grid/hosting_capacity.py` returns nothing.
- [ ] `grep -n "from_run=cfg.output_dir" src/dss_grid/studies.py` returns one hit.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` both green.

**Phase Risks**
- **RISK-01-01:** Reading `Pmpp` for many PVs could slow the sweep. Mitigation: it is one API
  call per PV per level — negligible next to a solve; verify suite runtime stays ~110 s.
- **RISK-01-02:** `run_study` with a TEA section still requires REopt responses.
  `REoptClient` raises `FixtureMissingError` offline with no cache. Tests must monkeypatch
  `dss_grid.reopt_client.REoptClient` or `dss_grid.studies.run_tea_study` (as specced); never
  call the real thing in CI (CON-003).

### PHASE-02 - v1.1.0 Release Hardening
**Goal**
Bound the REopt live poll, prove generalization with a second (non-22 kV, 60 Hz) example feeder,
clean the repo, create the missing git tags, add a uv-locked CI job, introduce a fast test tier,
and release v1.1.0.

**Tasks**
- [x] TASK-02-01: Add `max_wait_seconds: float = 600.0` to `REoptClient.__init__`; in
  `_live_solve`, record `start = time.monotonic()` before the poll loop and raise
  `TimeoutError(f"REopt run {run_uuid} exceeded {self.max_wait_seconds}s")` when exceeded.
- [x] TASK-02-02: Create `examples/feeder-4160/Master.dss` with exactly this content:
  ```
  ! Synthetic 4.16 kV feeder — demonstrates non-UDICO voltage bases (60 Hz, 4.16/0.48 kV).
  Clear
  Set DefaultBaseFrequency=60

  New Circuit.demo4160 basekv=4.16 pu=1.0 phases=3 bus1=src R1=0.0001 X1=0.0001 R0=0.0001 X0=0.0001

  New Line.l1 bus1=src bus2=mid phases=3 R1=0.15 X1=0.25 C1=3.0 length=1.5 units=km normamps=300

  New Transformer.t1 phases=3 windings=2 buses=[mid, lv] conns=[wye, wye] kvs=[4.16, 0.48] kvas=[300, 300] xhl=5 %loadloss=1

  New Load.load1 phases=3 bus1=lv conn=wye kv=0.48 kw=150 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2

  Set Voltagebases=[4.16, 0.48]
  Calcvoltagebases
  ```
- [x] TASK-02-03: Create `examples/study-4160.yaml`: `project_name: "4.16 kV demo study"`,
  `master_file: "examples/feeder-4160/Master.dss"`, `output_dir: "runs/study-4160"`,
  `hca_penetrations_pct: [0.0, 50.0, 100.0]`, and a `private_wire:` block with
  `master_file: "examples/feeder-4160/Master.dss"`, `output_dir: "runs/study-4160/private-wire"`,
  `point_of_connection: "src"`, `line_length_km: 2.0`, `remote_pv_kw: 50.0`,
  `scenario: "near"`, `allow_export: false`, `voltage_bases_kv: [4.16, 0.48]`. No `tea:` block
  (keeps the example offline-runnable).
- [x] TASK-02-04: Add `tests/test_second_feeder.py` per Test Specs.
- [x] TASK-02-05: Repo hygiene: delete `.oc_cmd.sh`, `phase3-5_cmd.txt`,
  `present/dss-grid-hosting-capacity.pptx.bak`; append to `.gitignore`:
  `*.pptx.bak`, `.oc_cmd.sh`, `*_cmd.txt`.
- [x] TASK-02-06: Register the `slow` pytest marker in `pyproject.toml`
  (`markers = ["slow: heavy multi-solve OpenDSS tests (deselect with -m \"not slow\")"]` under
  `[tool.pytest.ini_options]`); measure with
  `PYTHONPATH= uv run python -m pytest -q --durations=25` and add
  `pytestmark = pytest.mark.slow` to every module exceeding 5 s total (ASM-008 — expected
  candidates: `test_plan2_phase1_exact_hc.py`, `test_plan2_phase2_locational.py`,
  `test_plan2_phase3_load_hc.py`, `test_plan3_phase3_sensitivity.py`,
  `test_plan3_phase5_controls.py`, `test_plan4_phase3_bess_sizing.py`,
  `test_golden_mini_feeder.py` — trust the measurement, not this list).
- [x] TASK-02-07: Add a `test-locked` job to `.github/workflows/ci.yml` (Python 3.12):
  `astral-sh/setup-uv@v5` → `uv sync --frozen --extra dev --extra report` →
  `uv run ruff check src tests` → `uv run mypy` → `uv run python -m pytest -q`. Keep the existing
  pip matrix job unchanged.
- [x] TASK-02-08: Bump version to `1.1.0` in `pyproject.toml` and `src/dss_grid/__init__.py`;
  add a `## [1.1.0] - <date>` CHANGELOG section covering PHASE-01+02 (Added: PV kW column,
  4.16 kV example, uv-locked CI, slow marker; Fixed: study config threading, HCA→TEA chaining,
  percent-as-kW, losses-field rename, voltage-base threading, REopt poll timeout); fix the
  compare links.
- [x] TASK-02-09: Commit, then create annotated tags: `v0.1.0` (ASM-004), `v1.0.0` at `c56379c`,
  `v1.1.0` at the release commit; `git push origin main --tags`.

**File Changes**
- `src/dss_grid/reopt_client.py` (modify): timeout per TASK-02-01; nothing else.
- `examples/feeder-4160/Master.dss` (create), `examples/study-4160.yaml` (create).
- `tests/test_second_feeder.py` (create).
- `.gitignore` (modify): three appended patterns.
- `pyproject.toml` (modify): version + `markers`.
- `src/dss_grid/__init__.py` (modify): `__version__ = "1.1.0"`.
- `.github/workflows/ci.yml` (modify): add `test-locked` job only.
- `CHANGELOG.md` (modify): 1.1.0 section + link refs.
- Several `tests/test_*.py` (modify): add `pytestmark = pytest.mark.slow` per measurement.

**Function Signatures**
- `REoptClient.__init__(self, cache_dir: Path, *, api_key: str | None = None,
  transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None, poll_seconds: float = 2.0,
  max_wait_seconds: float = 600.0) -> None` — new keyword, default preserves construction sites.

**Test Specs**
- `tests/test_second_feeder.py::test_run_study_on_4160_feeder(tmp_path)`: load
  `examples/study-4160.yaml` via `load_study_config`, override `output_dir=tmp_path` (and the
  private-wire `output_dir` to `tmp_path/"private-wire"`), run `run_study` → `STUDY_REPORT.md`
  exists; `json.loads((tmp_path/"private-wire"/"run_meta.json").read_text())["voltage_bases_kv"]
  == [4.16, 0.48]`; run-root `run_meta.json` contains numeric keys `hc_sg_pct` and `hc_of_pct`.
- `tests/test_second_feeder.py::test_reopt_poll_timeout()`: construct
  `REoptClient(tmp_path, api_key="fake", poll_seconds=0.01, max_wait_seconds=0.05)` and
  monkeypatch `httpx.Client` with a stub whose `post` returns `{"run_uuid": "u1"}` and whose
  `get` always returns status `"running"` → `client.solve({"x": 1})` raises `TimeoutError`
  within ~0.1 s. (Requires `httpx` installed — guard with `pytest.importorskip("httpx")`.)
- Fast tier check: `PYTHONPATH= uv run python -m pytest -q -m "not slow"` → 0 failed, wall time
  < 30 s.

**Dependencies**
- PHASE-01 (voltage-base threading and `hc_sg_pct`/`hc_of_pct` meta keys are asserted here).

**Exit Criteria**
- [ ] Full suite green; fast tier `-m "not slow"` green in < 30 s.
- [ ] `git tag` lists `v0.1.0`, `v1.0.0`, `v1.1.0`; `git ls-files | grep -c "pptx.bak"` → 0.
- [ ] CI passes on both jobs (pip matrix + `test-locked`).
- [ ] `PYTHONPATH= uv run dss-grid study examples/study-4160.yaml` completes and prints the
  report path (manual, no TEA section so fully offline).

**Phase Risks**
- **RISK-02-01:** The 4.16 kV fixture may show violations at 50–100 % PV (fine) or fail to
  converge (not fine). Mitigation: the test asserts report existence and meta keys, not specific
  HC numbers; if OpenDSS reports non-convergence, raise line `normamps` or lower load `kw` in the
  fixture and note it in the test docstring.
- **RISK-02-02:** Mis-tagged `v0.1.0`. Mitigation: annotate the tag with the CHANGELOG 0.1.0 text
  and the note "retro-tagged 2026-07-11"; tags are movable before pushing — verify with
  `git show v0.1.0 --stat` first.

### PHASE-03 - Agent Tool-Registry Parity
**Goal**
Expand `build_default_registry()` from 4 to 11 tools so the agent (all three providers) can drive
the whole platform, and upgrade HC reporting to the ICA-SG/ICA-OF operating envelope.

**Tasks**
- [x] TASK-03-01: Upgrade `_tool_sweep_hosting_capacity` to return
  `{"hosting_capacity_pct": sg, "hosting_capacity_sg_pct": sg, "hosting_capacity_of_pct": of,
  "samples": [...], "output_dir": ...}` using `hosting_capacity_sg/of` (keep the legacy key
  pointing at the SG value so existing consumers keep working).
- [x] TASK-03-02: Add 7 new tool wrappers (signatures below), each importing lazily inside the
  function like the existing four, returning only JSON-serializable data.
- [x] TASK-03-03: Register all tools in `build_default_registry()` with one-sentence descriptions
  and JSON schemas mirroring each wrapper's parameters (`required` = params without defaults).
- [x] TASK-03-04: Update `Agent._write_comparison` table to add `HC (SG)` and `HC (OF)` columns
  (values from `hosting_capacity_sg_pct`/`hosting_capacity_of_pct`), and `_compare_prose` to rank
  by `hosting_capacity_sg_pct`. Update `SYSTEM_PROMPT` to mention private-wire, TEA, timeseries,
  controls, sensitivity, locational-map, and crosscheck tools.
- [x] TASK-03-05: Update `tests/test_phase5_agent.py` fakes to include the two new keys in the
  fake sweep result (the scripted-plan test drives `_write_comparison`).
- [x] TASK-03-06: Add `tests/test_agent_registry_parity.py` per Test Specs.

**File Changes**
- `src/dss_grid/agent.py` (modify): tool wrappers + registry + comparison table + prompt. Leave
  the provider loops (`_run_anthropic`, `_run_openai`) and `narrate_*` functions untouched.
- `tests/test_phase5_agent.py` (modify): extend fake sweep-tool return dicts only.
- `tests/test_agent_registry_parity.py` (create).

**Function Signatures**
- `_tool_locational_hc_map(master_file: str, output_dir: str, hi: float = 10000.0) -> dict` —
  runs `locational_hosting_capacity`, writes `locational_hca.csv`, returns
  `{"n_buses": int, "min_hc_kva": float, "max_hc_kva": float, "csv": str}`.
- `_tool_controls_comparison(master_file: str, penetrations: list[float] | None = None) -> dict`
  — returns the `controls_comparison` dict verbatim (already JSON-safe).
- `_tool_sensitivity_sweep(master_file: str, output_dir: str) -> dict` — runs
  `sensitivity_sweep`, writes `sensitivity.csv` via `write_sensitivity_csv`, returns
  `{"n_variations": int, "rows": list[dict]}`.
- `_tool_run_timeseries(master_file: str, output_dir: str, n_steps: int = 24,
  penetration_pct: float = 100.0) -> dict` — runs `solve_timeseries`, writes `timeseries.csv`,
  returns `{"n_steps": int, "max_violation_steps": int, "min_pu_voltage": float,
  "max_pu_voltage": float}`.
- `_tool_crosscheck_powerflow(master_file: str) -> dict` — runs
  `dss_grid.crosscheck.solve_pandapower`, returns `{"n_exceedances": len(result.exceedances()),
  "buses_compared": int}` (inspect `CrossCheckResult` fields for the bus count attribute; use
  whatever the dataclass exposes).
- `_tool_private_wire_study(master_file: str, poc: str, distance_km: float = 10.0,
  remote_pv_kw: float = 0.0, remote_bess_kw: float = 0.0, remote_bess_kwh: float = 0.0,
  scenario: str = "near", output_dir: str = "runs/agent/private-wire") -> dict` — delegates to
  `studies.run_private_wire_study`, returns its dict.
- `_tool_tea_study(master_file: str, scenario: str = "all", from_run: str | None = None,
  output_dir: str = "runs/agent/tea") -> dict` — delegates to `studies.run_tea_study`, returns
  `{"scenarios": [...rows...]}` (rows are already dicts).
- Registered tool names (exact): `discover_feeders`, `solve_snapshot`, `sweep_hosting_capacity`,
  `locational_hc_map`, `controls_comparison`, `sensitivity_sweep`, `run_timeseries`,
  `crosscheck_powerflow`, `private_wire_study`, `tea_study`, `write_report`.

**Test Specs**
- `test_registry_has_full_toolset()`: `set(build_default_registry().names())` equals the exact
  11-name set above.
- `test_registry_schemas_are_wellformed()`: every entry of `registry.schemas()` has non-empty
  `name`, `description`, and `input_schema["type"] == "object"`, and every name in
  `input_schema["required"]` is a key of `input_schema["properties"]`.
- `test_sweep_tool_returns_envelope(tmp_path)`:
  `_tool_sweep_hosting_capacity("tests/fixtures/mini/Master.dss", str(tmp_path), [0.0, 50.0])`
  → keys `hosting_capacity_sg_pct`, `hosting_capacity_of_pct`, `hosting_capacity_pct` all present;
  `hosting_capacity_pct == hosting_capacity_sg_pct`.
- `test_private_wire_tool_smoke(tmp_path)`:
  `_tool_private_wire_study("tests/fixtures/mini/Master.dss", "src", distance_km=2.0,
  remote_pv_kw=50.0, output_dir=str(tmp_path))` → dict has float `baseline_kw`/`augmented_kw`.
- Existing `tests/test_phase5_agent.py` passes after fake updates (scripted run end-to-end).

**Dependencies**
- PHASE-02 (releases sequencing only; no code dependency beyond PHASE-01's studies signatures).

**Exit Criteria**
- [ ] Full suite green; ruff + mypy green.
- [ ] `PYTHONPATH= uv run python -c "from dss_grid.agent import build_default_registry as b; print(sorted(b().names()))"`
  prints the 11 names.
- [ ] `PYTHONPATH= uv run dss-grid agent "assess feeder" --root tests/fixtures` (scripted, no
  key) writes `runs/agent/REPORT.md` containing the `HC (SG)` column (manual).

**Phase Risks**
- **RISK-03-01:** `locational_hc_map` uses `ProcessPoolExecutor` — slow on the mini feeder but
  bounded (few buses). Do NOT add it to the scripted plan's per-feeder loop; it is exposed for
  LLM-driven runs only.
- **RISK-03-02:** `tea_study` without seeded fixtures raises `FixtureMissingError`. That is
  correct behavior — the error string is surfaced to the LLM via the existing try/except in the
  provider loops. Do not swallow it in the wrapper.

### PHASE-04 - MCP Server (v1.2.0)
**Goal**
Expose the tool registry as a Model Context Protocol stdio server (`dss-grid mcp`) so any MCP
host can drive the analyzer; release v1.2.0.

**Tasks**
- [x] TASK-04-01: Add optional dependency group `mcp = ["mcp>=1.2"]` to `pyproject.toml`; add
  `"mcp.*"` to the mypy `ignore_missing_imports` override list.
- [x] TASK-04-02: Create `src/dss_grid/mcp_server.py` (ASM-005): `build_server(registry)` creates
  `mcp.server.Server("dss-grid")`, registers a `list_tools` handler returning one
  `mcp.types.Tool(name=t["name"], description=t["description"], inputSchema=t["input_schema"])`
  per `registry.schemas()` entry, and a `call_tool(name, arguments)` handler returning
  `[mcp.types.TextContent(type="text", text=json.dumps(registry.call(name, **(arguments or {})),
  default=str))]`; exceptions are caught and returned as
  `[TextContent(type="text", text=json.dumps({"error": str(exc)}))]`. `serve_stdio()` runs the
  server over `mcp.server.stdio.stdio_server()` with `asyncio.run`.
- [x] TASK-04-03: Add a `mcp` command to `cli.py` that imports `serve_stdio` inside the function;
  on `ImportError` raise `typer.BadParameter("Install the MCP extra: pip install 'dss-grid[mcp]'")`.
- [x] TASK-04-04: README: add an "MCP server" subsection under the agent section with the client
  config snippet (`{"command": "dss-grid", "args": ["mcp"]}`) and the extras install line.
- [x] TASK-04-05: Create `tests/test_mcp_server.py` (guard: `pytest.importorskip("mcp")`).
- [x] TASK-04-06: Bump version to `1.2.0` (both files), CHANGELOG 1.2.0 section (Added: 7 new
  agent tools, envelope HC in agent, MCP server + extra), commit, tag `v1.2.0`, push with tags.

**File Changes**
- `pyproject.toml` (modify): `[project.optional-dependencies] mcp`, mypy override, version.
- `src/dss_grid/mcp_server.py` (create): ~90 lines per TASK-04-02.
- `src/dss_grid/cli.py` (modify): add the `mcp` command only.
- `src/dss_grid/__init__.py` (modify): `__version__ = "1.2.0"`.
- `README.md` (modify): MCP subsection + command count update (16 → 17).
- `CHANGELOG.md` (modify): 1.2.0 section.
- `tests/test_mcp_server.py` (create).

**Function Signatures**
- `build_server(registry: ToolRegistry | None = None) -> "Server"` — returns a configured
  low-level MCP `Server`; `None` uses `build_default_registry()`.
- `serve_stdio(registry: ToolRegistry | None = None) -> None` — blocks serving stdio; returns on
  client disconnect.

**Test Specs**
- `test_server_lists_registry_tools()`: with `mcp` installed, call the registered list-tools
  handler (invoke the decorated coroutine via `asyncio.run`) → returned tool names equal
  `build_default_registry().names()` (11 names), and every `inputSchema` is a dict with
  `type == "object"`.
- `test_call_tool_returns_json_error_for_unknown()`: `asyncio.run(call_handler("nope", {}))` →
  single `TextContent` whose text parses to a dict containing key `"error"`.
- CI note: `mcp` is not in the default CI extras, so these tests skip in the pip matrix job;
  add `--extra mcp` to the `test-locked` job's `uv sync` line so they run there.

**Dependencies**
- PHASE-03 (serves the expanded registry).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run --extra mcp python -m pytest -q tests/test_mcp_server.py` → all pass.
- [ ] `PYTHONPATH= uv run dss-grid mcp` starts and waits on stdio (manual: Ctrl-C to exit).
- [ ] `git tag` lists `v1.2.0`; suite/lint/type gates green.

**Phase Risks**
- **RISK-04-01:** `mcp` SDK API drift between minor versions. Mitigation: pin `mcp>=1.2` and use
  only the stable low-level surface (`Server`, `stdio_server`, `types.Tool`,
  `types.TextContent`); consult the installed package's own docstrings if imports fail.

### PHASE-05 - Physics Fidelity (v1.3.0)
**Goal**
Add smart-inverter (IEEE 1547-2018 volt-var / volt-watt) hosting-capacity comparison, an optional
losses criterion completing NREL's five criteria, and diurnal-shaped TEA profiles; release v1.3.0.

**Tasks**
- [x] TASK-05-01: Extend `sweep()` with `inverter_control: str = "none"` — after PV placement,
  issue the Specification §4 commands for `"volt-var"` / `"volt-watt"`; `"none"` issues nothing;
  anything else raises `ValueError`. (InvControl applies to all PVSystems by default when no
  `DERList` is given — rely on that.)
- [x] TASK-05-02: Extend `sweep()` with `losses_max_increase_pct: float | None = None`
  implementing Specification §3 as a per-scenario post-pass before returning; add
  `n_losses_violations: int = 0` to `HCSample` and include it in the `total_violations` property.
  Add a `"Losses violations"` column to `write_hca_csv` (`getattr(s, "n_losses_violations", 0)`).
- [x] TASK-05-03: Add `smart_inverter_comparison(master_file, penetrations_pct=None,
  mode="volt-var")` to `hosting_capacity.py`, mirroring `controls_comparison`: two sweeps
  (`inverter_control="none"` vs `mode`), same two scenarios, returning
  `{"hc_plain_sg", "hc_smart_sg", "hc_plain_of", "hc_smart_of", "delta_sg", "delta_of", "mode"}`.
- [x] TASK-05-04: Add a `smart_inverter` CLI command (surfaces as `smart-inverter`) mirroring the
  existing `controls` command: args `master_file: Path`, `--mode volt-var`,
  `--output-dir runs/smart-inverter`; renders a rich table and writes
  `smart_inverter.csv` via a new `write_smart_inverter_csv(result_dir: Path,
  result: dict[str, Any]) -> Path` in `reporting/csv.py` (one row per key).
- [x] TASK-05-05: Add public `synthetic_load_shape(n_steps: int) -> list[float]` and
  `synthetic_pv_shape(n_steps: int) -> list[float]` wrappers in `solver.py` (delegating to the
  private functions); rewrite `run_tea_study`'s profile block per Specification §5.
- [x] TASK-05-06: Add `losses_max_increase_pct: float | None = None` to `StudyConfig` AND
  `HostingCapacityConfig` in `config.py`; thread it from `run_study` into `sweep`.
- [x] TASK-05-07: Add `smart_inverter_hc` as a 12th agent tool
  (`_tool_smart_inverter_hc(master_file: str, mode: str = "volt-var") -> dict` returning the
  comparison dict) and register it; update the parity test's expected name set to 12.
- [x] TASK-05-08: Tests per Test Specs; bump version `1.3.0` (both files); CHANGELOG 1.3.0;
  commit, tag `v1.3.0`, push with tags.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (modify): `sweep` params + InvControl block + losses
  post-pass; `HCSample.n_losses_violations`; `smart_inverter_comparison`. Leave
  `exact_hosting_capacity`/`locational_hosting_capacity` untouched.
- `src/dss_grid/reporting/csv.py` (modify): `"Losses violations"` column;
  `write_smart_inverter_csv`.
- `src/dss_grid/solver.py` (modify): two public shape wrappers only.
- `src/dss_grid/studies.py` (modify): TEA profile block (Spec §5); thread
  `losses_max_increase_pct` in `run_study`.
- `src/dss_grid/config.py` (modify): the new optional field on both models.
- `src/dss_grid/cli.py` (modify): `smart_inverter` command.
- `src/dss_grid/agent.py` (modify): 12th tool.
- `tests/test_smart_inverter.py` (create), `tests/test_losses_criterion.py` (create),
  `tests/test_tea_profiles.py` (create); `tests/test_agent_registry_parity.py` (modify: 12 names).
- `CHANGELOG.md`, `pyproject.toml`, `src/dss_grid/__init__.py` (modify): release bookkeeping.

**Function Signatures**
- `sweep(master_file: Path, penetrations_pct: list[float], synthesize_pv_if_missing: bool = True,
  upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0,
  line_max_pu: float = 1.0, dss: Any | None = None, scenarios: list | None = None,
  voltage_step_pct: float = 0.03, control_mode: str = "default",
  inverter_control: str = "none", losses_max_increase_pct: float | None = None)
  -> list[HCSample]` — two appended keyword params, defaults preserve behavior.
- `smart_inverter_comparison(master_file: Path, penetrations_pct: list[float] | None = None,
  mode: str = "volt-var") -> dict[str, Any]` — plain-vs-smart SG/OF HC and deltas.
- `write_smart_inverter_csv(result_dir: Path, result: dict[str, Any]) -> Path` — writes
  `smart_inverter.csv`, returns its path.
- `synthetic_load_shape(n_steps: int) -> list[float]` / `synthetic_pv_shape(n_steps: int) ->
  list[float]` — public wrappers returning the diurnal multiplier lists.

**Test Specs**
- `test_sweep_issues_invcontrol_commands()`: run `sweep(mini, [50.0],
  inverter_control="volt-var", dss=<real dss>)` then assert via a wrapper: simplest robust check
  is `sweep(...)` followed by `dss.Circuit.SetActiveClass("InvControl")` /
  `dss.ActiveClass.AllNames()` containing `"dssgrid_vv"`. Alternative if flaky: monkeypatch
  `dss_grid.solver._command` to record strings and assert one starts with
  `"New InvControl.dssgrid_vv"`.
- `test_sweep_rejects_unknown_inverter_control()`: `sweep(mini, [0.0],
  inverter_control="bogus")` → raises `ValueError`.
- `test_smart_inverter_comparison_keys()`: result on the mini feeder has all 7 keys; every HC
  value is a `float`; `delta_sg == hc_smart_sg - hc_plain_sg`.
- `test_losses_criterion_flags_increase()`: build `HCSample` post-pass directly — call `sweep(mini,
  [0.0, 100.0], losses_max_increase_pct=0.0)` → the 100 % sample has
  `n_losses_violations == 1` if its `losses_kw` exceeds the 0 % sample's (assert conditionally on
  the actual relation, or use threshold `1e9` → always 0). Deterministic pair:
  `losses_max_increase_pct=1e9` → all samples 0; `losses_max_increase_pct=-100.0` → every
  non-baseline sample with `losses_kw > 0` flagged 1.
- `test_losses_criterion_default_off()`: `sweep(mini, [0.0, 100.0])` → every sample
  `n_losses_violations == 0` and golden test still passes.
- `test_tea_profiles_shaped(monkeypatch, tmp_path)`: monkeypatch
  `dss_grid.reopt_client.REoptClient` with a fake class capturing `solve_many` payloads and
  returning minimal canned responses (reuse the response shape from
  `tests/fixtures/reopt/baseline.json`); run `run_tea_study(mini, scenario="baseline",
  output_dir=tmp_path)` → captured payload's load profile (first 24 values) is non-constant
  (`len(set(round(v, 6) for v in first24)) > 1`) and sums to `24 × 1000.0` within 1e-6 relative
  tolerance.
- `test_study_yaml_accepts_losses_field(tmp_path)`: `StudyConfig(master_file=mini,
  output_dir=tmp_path, losses_max_increase_pct=5.0)` validates and `run_study` (with sweeps
  monkeypatched as in PHASE-01 tests) receives `losses_max_increase_pct == 5.0`.

**Dependencies**
- PHASE-04 (release sequencing; agent-tool test count changes from 11 → 12).

**Exit Criteria**
- [ ] Full suite + golden green; ruff + mypy green.
- [ ] `PYTHONPATH= uv run dss-grid smart-inverter tests/fixtures/mini/Master.dss` prints a table
  and writes `runs/smart-inverter/smart_inverter.csv` (manual).
- [ ] `git tag` lists `v1.3.0`.

**Phase Risks**
- **RISK-05-01:** InvControl can prevent snapshot convergence on some feeders. Mitigation:
  `Set MaxControlIter=100` is part of the spec; the sweep already records `converged` per sample
  — a non-converged smart sample is data, not a crash.
- **RISK-05-02:** Changing TEA profiles changes REopt request hashes, invalidating any seeded
  `reopt_cache` directories users have. Mitigation: CHANGELOG "Changed" entry stating caches
  re-key; tests use transport/class fakes, not hash-keyed caches (verified: only
  `tests/test_tea_foundation.py` touches `REoptClient`, via `transport=`).
- **RISK-05-03:** The mini feeder binds at 0 % (golden), so smart-vs-plain deltas there are 0.
  Tests therefore assert structure/arithmetic, not positive uplift; positive-uplift demonstration
  belongs to real feeders (manual).

### PHASE-06 - Distribution & Deliverable Polish
**Goal**
One command to a client deck (`dss-grid study --deck`), a tag-triggered release workflow, and a
minimal docs site built in CI.

**Tasks**
- [x] TASK-06-01: Add extras `deck = ["python-pptx>=0.6.23"]` and `docs = ["mkdocs-material>=9.5"]`
  to `pyproject.toml`; add `"pptx.*"` to the mypy override list.
- [x] TASK-06-02: Create `src/dss_grid/deck.py` with `build_study_deck(run_dir, output=None,
  template=None)`: renders PNGs via `dss_grid.reporter.write_chart_pngs(run_dir, run_dir /
  "charts")` (skip gracefully if the `[report]` extra is missing — catch `ImportError` and reuse
  any PNGs already in `run_dir/"charts"`); builds a 16:9 PPTX with python-pptx: slide 1 = title
  (project name from `run_meta.json` if present, else run dir name, plus ISO date), then one
  slide per PNG sorted by filename (title = filename stem with underscores → spaces, image
  full-width). `output=None` → `run_dir / "study_deck.pptx"`. `template` (an existing .pptx) is
  opened as the base presentation when provided.
- [x] TASK-06-03: Add `--deck / --no-deck` (default `--no-deck`) to the `study` CLI command;
  when set, call `build_study_deck` after `run_study` and print the deck path; on `ImportError`
  raise `typer.BadParameter("Install the deck extra: pip install 'dss-grid[deck]'")`.
- [x] TASK-06-04: Create `.github/workflows/release.yml`: trigger `on: push: tags: ["v*"]`;
  job: checkout → setup-python 3.12 → `python -m pip install build` → `python -m build` →
  `softprops/action-gh-release@v2` with `files: dist/*`. No PyPI step (ASM-007); document manual
  publishing in README ("Releases" subsection: `uv publish` after `uv build`).
- [x] TASK-06-05: Create `mkdocs.yml` (site_name "dss-grid", theme material, nav: Home,
  CLI Reference, Study Config) and `docs/index.md` (from README's intro + Quick Start),
  `docs/cli.md` (the 17 commands with one-line descriptions), `docs/study-config.md`
  (every `StudyConfig` field: name, type, default, meaning — transcribe from `config.py`).
  Add a `docs` CI job: `pip install mkdocs-material && mkdocs build --strict`.
- [x] TASK-06-06: Create `tests/test_deck.py` per Test Specs; run gates; CHANGELOG "Unreleased"
  (or 1.3.1 if released) entries.

**File Changes**
- `pyproject.toml` (modify): two extras + mypy override.
- `src/dss_grid/deck.py` (create).
- `src/dss_grid/cli.py` (modify): `--deck` flag on `study` only.
- `.github/workflows/release.yml` (create), `.github/workflows/ci.yml` (modify: docs job).
- `mkdocs.yml`, `docs/index.md`, `docs/cli.md`, `docs/study-config.md` (create).
- `README.md` (modify): Releases + docs pointers.
- `tests/test_deck.py` (create).

**Function Signatures**
- `build_study_deck(run_dir: Path, output: Path | None = None, template: Path | None = None)
  -> Path` — returns the written .pptx path.

**Test Specs**
- `tests/test_deck.py` (guard `pytest.importorskip("pptx")`):
  `test_build_deck_from_pngs(tmp_path)`: create `tmp_path/"charts"` with two 10×10-pixel PNGs
  written via matplotlib (`plt.figure(); plt.savefig(p)`); write a minimal
  `run_meta.json` (`{"master_file": "x.dss"}`); monkeypatch
  `dss_grid.deck.write_chart_pngs`-equivalent path by pre-populating charts (the ImportError
  fallback path also covers this) → `build_study_deck(tmp_path)` returns an existing
  `study_deck.pptx`; `pptx.Presentation(path)` opens it and `len(prs.slides) == 3` (title + 2).
- `test_deck_flag_requires_extra(monkeypatch)`: simulate missing pptx by monkeypatching
  `builtins.__import__` to raise for `"pptx"` → CLI `study --deck` on a config errors with the
  install hint (use `typer.testing.CliRunner`).

**Dependencies**
- PHASE-05 (final phase; deck consumes charts incl. new smart-inverter CSV if present).

**Exit Criteria**
- [ ] Full suite green (deck tests run where `[deck]` installed; add `--extra deck --extra mcp`
  to the `test-locked` CI job's sync line).
- [ ] `mkdocs build --strict` succeeds in CI.
- [ ] Pushing any `v*` tag produces a GitHub Release with `dist/*.whl` and `dist/*.tar.gz`
  attached (verify on the v1.3.0 or a `v1.3.1` tag).

**Phase Risks**
- **RISK-06-01:** `kaleido` PNG export is flaky headless. Mitigation: deck builder treats "no
  PNGs produced" as an empty-but-valid deck (title slide only) and prints a warning rather than
  raising.

## Gotchas
- **PYTHONPATH pollution (authoring host):** always prefix commands with `PYTHONPATH= ` or
  collection fails on `pydantic_core`. Environmental, not a repo bug. CI unaffected.
- **`--strict-markers` is on:** using `pytest.mark.slow` before registering it in
  `[tool.pytest.ini_options] markers` fails the whole suite (PHASE-02 order matters).
- **Lazy imports enable monkeypatching:** `run_study`/`run_tea_study` import inside the function
  body, so `monkeypatch.setattr("dss_grid.hosting_capacity.sweep", fake)` and
  `monkeypatch.setattr("dss_grid.reopt_client.REoptClient", Fake)` take effect at call time.
  Patch the *source* module attribute, not `dss_grid.studies`.
- **REopt cache keys are request-hashes:** `REoptClient` caches by
  `sha256(json.dumps(payload, sort_keys=True))`. Any payload change (PHASE-01 chaining, PHASE-05
  profiles) re-keys the cache. Offline runs with a TEA section need a seeded cache or a faked
  client; there is no fixture auto-discovery.
- **`hosting_capacity.csv` columns are load-bearing:** `read_run_inputs` and figure builders read
  `"PV penetration (%)"`, `"Total violations"`, `"Scenario"` by exact string. Only add columns.
- **Tests import private reporter symbols** (`_binding_from_rows`, `_narrative`, `_fig_hc_map`,
  `CRITERIA_CITATIONS`) from `dss_grid.reporter` — the façade's re-export list must not shrink.
- **Typer command naming:** function `smart_inverter` surfaces as `smart-inverter`; underscores
  in flags become dashes. Match README text to the dashed forms.
- **`_synthesize_pv(dss, 0.0)` at 0 % penetration** creates zero-size PV; summing `Pmpp` there
  must tolerate 0.0 (Spec §1 does).
- **`total_violations` is a property, not a stored field** — adding `n_losses_violations` to the
  dataclass automatically flows into every consumer that uses the property; consumers that sum
  fields manually (`agent.py::_compare_prose` sums 4 snapshot counts) are snapshot-level and
  unaffected.
- **Golden literals are platform-pinned** (`tests/test_golden_mini_feeder.py`, captured on
  Windows/py3.12): they assert `analyze_snapshot`/`sweep` defaults. Any new `sweep` parameter
  must default to a no-op or the golden breaks — that is the alarm working as designed.
- **The mini feeder binds at 0 % PV** (hosting capacity 0.0 by design): don't write tests
  expecting positive HC or positive smart-inverter uplift on it.
- **InvControl needs control iterations:** without `Set MaxControlIter=100` OpenDSS may report
  "Max control iterations exceeded"; the command is part of Spec §4, not optional.
- **Version lives in two files** (`pyproject.toml`, `src/dss_grid/__init__.py`) — bump both every
  release phase or the packaged metadata lies.
- **Windows paths in YAML/tests:** keep all example-config paths repo-relative with forward
  slashes; `Path` comparisons in tests should compare `Path` objects, not strings.

## Verification Strategy
- **TEST-001 (every phase):** `PYTHONPATH= uv run python -m pytest -q` → `0 failed, 0 errors`
  (baseline 176 passed in ~109 s; count grows each phase).
- **TEST-002 (every phase):** `PYTHONPATH= uv run ruff check src tests` → `All checks passed!`
  and `PYTHONPATH= uv run mypy` → `Success: no issues found`.
- **TEST-003 (PHASE-01):** `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py tests/test_post_v1_study_integrity.py`
  → all pass; golden file untouched (`git diff --stat tests/test_golden_mini_feeder.py` → empty).
- **TEST-004 (PHASE-02):** `PYTHONPATH= uv run python -m pytest -q -m "not slow"` → 0 failed in
  < 30 s wall.
- **TEST-005 (PHASE-02):** `PYTHONPATH= uv run dss-grid study examples/study-4160.yaml` → prints
  `Study complete.` and `runs/study-4160/private-wire/run_meta.json` contains
  `"voltage_bases_kv": [4.16, 0.48]`.
- **TEST-006 (PHASE-03):** `PYTHONPATH= uv run python -c "from dss_grid.agent import build_default_registry as b; ns=sorted(b().names()); print(len(ns), ns)"`
  → `11 [...]` (12 after PHASE-05).
- **TEST-007 (PHASE-04):** `PYTHONPATH= uv run --extra mcp python -m pytest -q tests/test_mcp_server.py`
  → all pass.
- **TEST-008 (PHASE-05):** `PYTHONPATH= uv run dss-grid smart-inverter tests/fixtures/mini/Master.dss`
  → exits 0, writes `runs/smart-inverter/smart_inverter.csv` with 7 metric rows.
- **TEST-009 (PHASE-06):** `PYTHONPATH= uv run --extra docs mkdocs build --strict` → exits 0.
- **MANUAL-001 (PHASE-02):** open the GitHub repo's tags page after pushing — `v0.1.0`, `v1.0.0`,
  `v1.1.0` visible and the CHANGELOG compare links resolve.
- **MANUAL-002 (PHASE-04):** register the server in an MCP host config as
  `{"command": "dss-grid", "args": ["mcp"]}` and confirm the 11/12 tools list.
- **MANUAL-003 (PHASE-06):** push a `v*` tag; confirm the GitHub Release carries `dist/*.whl` and
  `dist/*.tar.gz`.
- **OBS-001 (PHASE-02 onward):** CI shows three green jobs (pip matrix ×2, `test-locked`), plus
  `docs` after PHASE-06.

## Risks and Alternatives
- **RISK-001:** Behavioral drift while threading config could silently change client-facing
  numbers. Mitigation: default values of every threaded parameter equal today's hard-codes, and
  the golden regression gates every phase (CON-001).
- **RISK-002:** Suite runtime creep as HC tests multiply. Mitigation: the PHASE-02 `slow` tier
  keeps the inner loop < 30 s; new OpenDSS-heavy test modules must carry
  `pytestmark = pytest.mark.slow` from birth.
- **RISK-003:** `mcp`/`python-pptx` version churn breaks optional surfaces. Mitigation: both are
  optional extras with import-time guards and skip-guarded tests; core install never imports them.
- **ALT-001:** Compute `hca_cap_kw` as `penetration_pct/100 × Σ load kVA` instead of summing
  installed `Pmpp`. Rejected: wrong for feeders with pre-existing PV where scaling applies to
  existing Pmpp, and it duplicates sizing logic the DSS model already holds (DEC-002).
- **ALT-002:** FastMCP decorator API for the server. Rejected: decorators need statically-typed
  functions; the registry is dynamic, so the low-level `Server` with list/call handlers is the
  natural bridge (ASM-005).
- **ALT-003:** IEEE-13 as the second feeder. Rejected for hermeticity: a hand-authored 4.16 kV
  fixture needs no download and its convergence is controlled (ASM-003).
- **ALT-004:** Monte-Carlo stochastic HC in PHASE-05. Deferred: high compute cost and new
  reporting surface; smart-inverter uplift delivers more client value per unit effort. Revisit
  after v1.3.0.

## Suggested Next Step
Execute PHASE-01. Its exit criteria (config threading proven by recording-fake tests, chaining
via `from_run`, kW-correct hand-off, unchanged golden) are independently verifiable, and every
later phase builds on the corrected `studies.py` surface. Release v1.1.0 only after PHASE-02's
tags and CI jobs are green.
