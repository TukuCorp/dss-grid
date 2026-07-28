---
title: "dss-grid v1.6→v1.11 — Land Protection, Stochastic HC, Run Registry, Agent/MCP Parity, Physics Fidelity, Distribution"
date: "2026-07-17"
status: "complete — all six phases shipped as v1.6.0–v1.11.0 (tags present; commits 199026a, 938ef96, 861ca4f, e21be3b, a98e726, 5514e00; reports/2026-07-18-final-full-plan-completion.html). Only TASK-06-07 (PVWatts cache) is unmet — its ASM-008 precondition, a PVWATTS_API_KEY, was unavailable."
request: "Create a multi-phase implementation plan from research/2026-07-17-dss-grid-next-moves-brainstorm.md (finish in-flight PHASE-04 protection criterion, PHASE-05 stochastic HC + solve cache, .gitattributes/provenance hash fix, renumbered 2026-07-11 backlog execution, run registry, report integration, hygiene)"
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-17-dss-grid-next-moves-brainstorm.md"
---

# Plan: dss-grid v1.6→v1.11 — Land Protection, Stochastic HC, Run Registry, Agent/MCP Parity, Physics Fidelity, Distribution

## Objective
Carry `dss-grid` from v1.5.0 to a complete, distributable DER-study platform in six releases:
finish the **half-implemented, uncommitted protection criterion** sitting in the working tree
(v1.6.0), add **stochastic hosting capacity + a content-addressed solve cache** (v1.7.0), turn the
new provenance layer into an active tool with a **run registry and report integration** (v1.8.0),
give the agent **full tool parity and an MCP stdio server** (v1.9.0), close the last physics gap
with **smart-inverter volt-var/volt-watt and a losses criterion** (v1.10.0), and ship
**deck/release/docs distribution polish** (v1.11.0). A cross-cutting integrity defect — run-manifest
SHA-256 hashes are platform-dependent because the repo lacks `.gitattributes` — is fixed in the
first phase.

## Context Snapshot
- **Current state:** `main` @ `7f8c6e9`, version **1.5.0**, tags `v0.1.0 v1.0.0 v1.1.0 v1.4.0
  v1.5.0`. ~6,700 LOC in `src/dss_grid/` (24 modules), 16 Typer CLI commands, ~190 tests.
  Shipped: typed result envelopes + `manifest.json` provenance (`results.py`), measured
  validation + committed UDICO fingerprint (`validation.py`, feeder 475 only), real solar/load
  profile ingestion (`profiles.py`). **The working tree contains uncommitted, partial protection
  work:** `src/dss_grid/checks.py` (new `flag_unknown: bool = False` keyword — done),
  `src/dss_grid/protection.py` (new module, 74 lines — done), `src/dss_grid/solver.py`
  (`fault_study_in_place` + `_collect_fault_currents` refactor — done),
  `tests/test_phase2_protection.py` (one call updated — done). **Not done:** `sweep()` still calls
  the circuit-rebuilding `fault_study(master_file, dss=dss)` at `hosting_capacity.py:233`
  (protection is inert to PV and flags every bus), no config threading, no `protection` CLI
  command, no golden re-capture, no `tests/test_protection_criterion.py`, no release. Also absent:
  any solve cache, stochastic HC, run registry, MCP server, `InvControl` (grep: zero matches),
  losses criterion, docs site, release workflow. Agent registry has exactly 4 tools
  (`agent.py:73-133`). No `.gitattributes` exists (every diff on Windows prints
  `LF will be replaced by CRLF`).
- **Desired state:** six tagged releases v1.6.0 … v1.11.0, each independently shippable, ending
  with: a PV-aware, ratings-aware, default-OFF protection criterion + `dss-grid protection`;
  `dss-grid stochastic` P10/P50/P90 HC over a persistent solve cache; `dss-grid runs list` /
  `dss-grid runs diff` over `manifest.json`; validation/protection/stochastic artifacts folded
  into the study report; a 14-tool agent registry served over `dss-grid mcp`; IEEE 1547-2018
  volt-var/volt-watt HC comparison + losses as the fifth binding criterion; `study --deck`, a
  tag-triggered GitHub release workflow, and an mkdocs site; platform-independent manifest hashes.
- **Key repo surfaces:** `src/dss_grid/{hosting_capacity.py,solver.py,checks.py,protection.py,
  studies.py,config.py,cli.py,agent.py,results.py,validation.py,profiles.py,
  reporting/{csv.py,figures.py,study.py,meta.py,__init__.py},reporter.py}`, `tests/`,
  `tests/fixtures/mini/Master.dss`, `tests/fixtures/validation/udico_fingerprint.json`,
  `examples/{study.yaml,study-4160.yaml,feeder-4160/}`, `.github/workflows/ci.yml`,
  `pyproject.toml`, `CHANGELOG.md`, `README.md`, `activeContext.md`.
- **Out of scope:** an interactive web surface (viewer/SPA over `runs/`); network-level DER
  co-siting (CADET analogue); a DPPA policy-data engine; live REopt or PVWatts calls in CI
  (fixture/cache replay stays mandatory); Monte-Carlo TEA (NPV/IRR distributions — deferred until
  stochastic HC proves the trial machinery); changing default numeric thresholds of existing
  criteria; back-filling the skipped v1.2.0/v1.3.0 tags.

## Environment & Conventions
- **Stack:** Python 3.11–3.12 only (OpenDSS backend wheels do not cover 3.13/3.14). uv-managed
  virtualenv at `.venv` with a committed `uv.lock`. Core deps: `opendssdirect.py`, `pandapower`,
  `numpy`, `pandas`, `scipy`, `networkx`, `matplotlib`, `pydantic>=2`, `typer`, `rich`, `pyyaml`.
  Optional extras: `report` (plotly, kaleido, jinja2), `agent` (anthropic, openai, instructor),
  `tea` (httpx), `dev` (pytest, pytest-cov, ruff, mypy). Build backend: hatchling. Console script:
  `dss-grid` → `dss_grid.cli:app` (Typer renders underscores as dashes: function `hca_map` ⇒
  command `hca-map`).
- **Setup:** `uv sync --extra dev --extra report --extra tea` (add `--extra agent` only when
  touching agent provider code). Fallback: `pip install -e ".[dev,report,tea]"` in a 3.11/3.12 venv.
- **Build / Run:** `PYTHONPATH= uv run dss-grid <subcommand> ...`
- **Test:** full suite `PYTHONPATH= uv run python -m pytest -q` (~3 min; real OpenDSS solves —
  slow is normal). Fast tier: `PYTHONPATH= uv run python -m pytest -q -m "not slow"` (<30 s).
  Single test: `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py::test_golden_hosting_capacity_sweep`.
  Lint: `PYTHONPATH= uv run ruff check src tests`. Types: `PYTHONPATH= uv run mypy`.
  - **CRITICAL ENV TRAP:** on the authoring Windows host a global `PYTHONPATH` shadows
    `pydantic_core` and breaks collection. Prefix every command with `PYTHONPATH= ` (bash) or
    `$env:PYTHONPATH=''; ` (PowerShell). Linux CI is unaffected.
- **Conventions & traps:** ruff line length 100, rules `E,F,I,B,UP,RUF`;
  `from __future__ import annotations` heads every module; mypy covers `src` only with
  `ignore_missing_imports=false` — every new stub-less third-party import needs a
  `[[tool.mypy.overrides]]` entry in `pyproject.toml`. pytest `addopts = "-ra --strict-markers"`;
  only the `slow` marker is registered — register any new marker before use. Version lives in BOTH
  `pyproject.toml` (`[project] version`) and `src/dss_grid/__init__.py` (`__version__`) — keep in
  lockstep (the manifest writer reads `__version__`). Currency USD with VND tariffs (default FX
  25,000 VND/USD). Voltage bounds default 1.05/0.95 p.u. Fault currents in kA. All persisted JSON:
  UTF-8, `json.dumps(..., indent=2, default=str)`. Every `cli.py` command and `studies.py`
  function imports its dependencies lazily *inside* the function body — follow that pattern; the
  monkeypatch tests rely on it.
- **Repo map:**
  - `src/dss_grid/hosting_capacity.py` (883 ln) — `HCSample`, `sweep()` (protection call at :233),
    `hosting_capacity_sg/of`, exact/locational/load HC, `controls_comparison`.
  - `src/dss_grid/solver.py` — `analyze_snapshot`, `solve_timeseries`, `fault_study`,
    `fault_study_in_place` (uncommitted), shape helpers.
  - `src/dss_grid/checks.py` — violation checks incl. `check_fault_current_violations`
    (uncommitted `flag_unknown` keyword).
  - `src/dss_grid/protection.py` (uncommitted) — `parse_interrupting_ratings`,
    `fault_current_contribution`, `check_protection_impact`.
  - `src/dss_grid/results.py` — `SCHEMA_VERSION`, `sha256_file`, `collect_input_files`,
    `git_commit`, `write_manifest`, `dump_result_json`.
  - `src/dss_grid/validation.py` — `ValidationMetrics`, `compare_snapshot`, `validate`,
    `write_fingerprint`, `check_fingerprint`, `DEFAULT_TOLERANCES`.
  - `src/dss_grid/config.py` — pydantic models; `HostingCapacityConfig.interrupting_ratings`
    already exists (:58); `StudyConfig` at :136.
  - `src/dss_grid/agent.py` — `ToolRegistry`, `build_default_registry()` (4 tools), provider
    loops, `narrate_*`.
  - `src/dss_grid/cli.py` — 16 commands: tea, study, discover, batch, solve, hca, hca-map,
    private-wire, crosscheck, controls, timeseries, sensitivity, report, charts, validate, agent.
  - `src/dss_grid/reporting/` — `csv.py`, `figures.py`, `study.py`, `narrative.py`, `meta.py`;
    `reporter.py` is a re-export façade (additive-only contract).
  - `tests/` — `test_golden_mini_feeder.py` pins goldens (HC literals at :56-57 are `== 0.0`);
    `tests/fixtures/mini/Master.dss` synthetic feeder; `tests/fixtures/reopt/*.json` canned REopt.

## Research Inputs
- From `research/2026-07-17-dss-grid-next-moves-brainstorm.md`:
  - The uncommitted working-tree diff is a faithful partial execution of the protection phase of
    `plans/2026-07-15-dss-grid-next-frontier-plan.md` (tasks 04-01..04-03 done, 04-04..04-09 not);
    it is **not shippable alone** — the `checks.py` default change silently zeroes protection
    violations in `sweep()` without the compensating golden re-capture, so the remainder must land
    in the same release.
  - **New integrity defect:** `results.py` hashes checked-out bytes of `.dss` inputs; without
    `.gitattributes` the same committed fixture yields different SHA-256 on Windows (CRLF) vs
    Linux CI (LF), breaking cross-machine manifest comparability. Fix via `.gitattributes`
    normalization, not by normalizing inside `sha256_file` (the hash must describe the bytes
    OpenDSS actually parsed). The UDICO fingerprint is unaffected (`ref/` is git-ignored).
  - The 2026-07-11 backlog (agent parity → MCP → smart-inverter/losses → polish) is still correct
    but its reserved v1.2/v1.3 numbers were consumed; renumber onto v1.9.0+ and keep tags
    monotonic. Agent parity got easier: tools can now return `json.load`-ed typed envelopes
    instead of re-parsing CSVs.
  - Best new item not in prior plans: a **run registry** (`dss-grid runs list` / `runs diff`) over
    the now-existing `manifest.json` + typed envelopes (~150 LOC), turning provenance from passive
    audit trail into an active regression-hunting tool.
  - Features that don't reach the client-facing report/deck "don't exist" for this project's
    audience — fold validation.json, protection.csv, and stochastic bands into the study report.
  - Conditional credibility items: a feeder-477 fingerprint (needs the proprietary `ref/` tree)
    and a committed real-site PVWatts 8760 cache for Nhơn Trạch (needs a PVWatts API key) — both
    must self-skip cleanly when prerequisites are absent.
  - Hygiene: `activeContext.md` three releases stale; seven root droppings (`.make_report.py`,
    `.probe.py`, `.xc.py`, `.report_phase{2..7}.py`, `.report_final.py`); README advertises
    `ditto` which is never imported; README command count drifts.
- From `plans/2026-07-15-dss-grid-next-frontier-plan.md` (protection + stochastic specs, lifted
  so this plan is self-contained): the protection binding rule (Specification §1 below), the
  Monte-Carlo siting model (§3), the solve-cache key scheme (§4), CON-001 (mini-feeder golden HC
  binds at 0% *solely because* the protection stub flags every bus).
- From `plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md` (lifted): the 11-tool
  parity list and wrapper signatures, the MCP server design, the exact IEEE 1547-2018 InvControl
  command blocks (§5), the losses-criterion formula (§6).

## Assumptions and Constraints
- **ASM-001:** The uncommitted working-tree changes (`checks.py`, `solver.py`, `protection.py`,
  `tests/test_phase2_protection.py`) are intentional in-progress work. — **BINDING DEFAULT:**
  keep them exactly as they stand and complete the remaining tasks on top; do not revert or
  rewrite them. If the working tree has since been cleaned, re-create them per PHASE-01's File
  Changes (the full intended content is specified there).
- **ASM-002:** Version/tag train. — **BINDING DEFAULT:** PHASE-01 → `v1.6.0`, PHASE-02 →
  `v1.7.0`, PHASE-03 → `v1.8.0`, PHASE-04 → `v1.9.0`, PHASE-05 → `v1.10.0`, PHASE-06 → `v1.11.0`.
  Never create `v1.2.*`/`v1.3.*`. Each release: bump both version files, add a dated
  `CHANGELOG.md` section, commit, `git tag -a vX.Y.0 -m "vX.Y.0"`.
- **ASM-003:** Protection baseline fault level when `penetrations_pct` is unsorted. — **BINDING
  DEFAULT:** the baseline is the fault study at `min(penetrations_pct)`; capture it when the loop
  reaches that level. For any level processed *before* the minimum has been seen (unsorted input),
  use that level's own `faults_pen` as `faults_base` (delta = 0 for that sample). Inputs are
  ascending in all shipped callers, so this branch is a safety net only.
- **ASM-004:** Where the in-place fault study runs inside `sweep()`. — **BINDING DEFAULT:**
  immediately after `pv_kw` is summed and `der_on_v` is captured, and **before** the flicker block
  that issues `Edit PVSystem.<name> irradiance=0` — otherwise the fault study would see zeroed PV
  and the criterion would again be blind to DER contribution.
- **ASM-005:** Monte-Carlo siting model for stochastic HC. — **BINDING DEFAULT:** for each of
  `n_trials` trials, draw subset size `k` uniformly from `1..len(load_buses)`, draw a
  uniform-random `k`-subset of load buses, place synthesized PV totaling the level's
  `penetration_pct` split evenly across the subset, solve, and record whether the trial level is
  violation-free. Use `random.Random(seed)` (never the global RNG or numpy default). A trial's HC
  is the largest violation-free penetration on the swept ladder.
- **ASM-006:** Run-registry module name and headline metrics. — **BINDING DEFAULT:** module
  `src/dss_grid/runs_registry.py` (avoid confusion with the `runs/` data directory). Headline
  metrics per run, each `None` when its source file is absent: `hc_sg_pct`/`hc_of_pct` from
  `run_meta.json` (fallback: recompute from `hosting_capacity.json`), `validation_passed` from
  `validation.json`, `p50_pct` from `stochastic.json`.
- **ASM-007:** MCP SDK. — **BINDING DEFAULT:** optional dependency group `mcp = ["mcp>=1.2"]`;
  use only the stable low-level surface (`mcp.server.Server`, `mcp.server.stdio.stdio_server`,
  `mcp.types.Tool`, `mcp.types.TextContent`). Add `"mcp.*"` to the mypy overrides.
- **ASM-008:** Conditional artifacts needing local-only resources. — **BINDING DEFAULT:** the
  feeder-477 fingerprint task executes only when `ref/UDICO Hosting Capacity Analysis/` exists
  locally; the real-site PVWatts cache task executes only when env var `PVWATTS_API_KEY` is set.
  When the prerequisite is absent, skip the task, leave a one-line note in the phase's CHANGELOG
  entry ("pending: requires ref/ | PVWATTS_API_KEY"), and do not fail the phase.
- **ASM-009:** Root droppings disposition. — **BINDING DEFAULT:** delete `.make_report.py`,
  `.probe.py`, `.xc.py`, `.report_phase2.py` … `.report_phase7.py`, `.report_final.py` (their
  HTML outputs are already committed under `reports/`); add `.report_*.py`, `.probe.py`, `.xc.py`
  to `.gitignore` so re-generated one-shots never land again.
- **CON-001:** `tests/test_golden_mini_feeder.py` asserts `hosting_capacity_sg(samples) == 0.0`
  and `hosting_capacity_of(samples) == 0.0` (lines 56-57) — the mini feeder binds at 0% **solely
  because the protection stub flags every bus**. PHASE-01 intentionally changes this and MUST
  re-capture exactly those two literals in the same commit, with a docstring note. If ANY other
  golden literal shifts, stop and investigate before shipping.
- **CON-002:** CI and tests make **no network calls** (REopt fixture-replayed; PVWatts
  cache-only; MCP tests in-process). New tests must not require API keys.
- **CON-003:** Existing CSV outputs and column names (`"PV penetration (%)"`, `"PV (kW)"`,
  `"Total violations"`, `"Scenario"`, `"Bus"`, `"OpenDSS Value (p.u.)"`, `"Name"`,
  `"Loading (p.u.)"`, TEA/private-wire columns) are load-bearing (re-read by `read_run_inputs`,
  figure builders, ref-gated comparison). New files are additive; never rename or drop an
  existing column or CSV.
- **CON-004:** `dss_grid.reporter` must keep re-exporting every current public name. New
  functions may be added to the façade; nothing existing may be removed.
- **DEC-001:** Protection defaults OFF: no interrupting ratings supplied ⇒ 0 protection
  violations (the sole intended cause of the golden HC change). Ratings thread through the
  existing `HostingCapacityConfig.interrupting_ratings` field plus a sidecar
  `interrupting_ratings.yaml` next to `Master.dss`.
- **DEC-002:** Hashes describe on-disk bytes. Cross-platform hash stability comes from
  `.gitattributes` checkout normalization, not from normalizing inside `sha256_file`.

## Specification

**§1 — Protection binding rule (PHASE-01).** Within one `sweep()` scenario, `faults_base[b]` =
per-bus max Isc in kA from `fault_study_in_place(dss)` at the baseline penetration
(`min(penetrations_pct)`, ASM-003); `faults_pen[b]` = same at the current level (fault study runs
at the ASM-004 point, PV scaling intact). With interrupting ratings `Rt[b]` (kA) and optional
coordination margin `margin_pct` (percent):

```
violation(b) = (b ∈ Rt) AND (
                 faults_pen[b] > Rt[b]
                 OR ( margin_pct is not None
                      AND faults_base[b] > 0
                      AND faults_pen[b] > faults_base[b] × (1 + margin_pct/100)
                      AND faults_pen[b] > Rt[b] × (1 − margin_pct/100) ) )
n_protection_violations = Σ_b violation(b)
```

Symbols: `b` a bus name; `Rt` the ratings dict (kA); `faults_*` fault-current dicts (kA);
`margin_pct` erosion threshold in percent. Empty/absent `Rt` ⇒ 0 (criterion OFF). This is already
implemented in the uncommitted `protection.check_protection_impact`; `sweep()` must call it.

**§2 — Protection CSV row (PHASE-01).** One row per bus that appears in the fault study at the
maximum penetration: `Bus`, `Baseline Isc (kA)` (at min penetration), `Max-penetration Isc (kA)`,
`Delta (kA)` (= max-pen − baseline), `Rating (kA)` (empty string when unrated), `Flagged`
(`True`/`False` per §1 at max penetration).

**§3 — Stochastic HC (PHASE-02).** Per ASM-005, over ladder `P = penetrations_pct` and trials
`t = 1..n_trials`: `hc_t = max { p ∈ P : trial t at level p has zero violations }` (0.0 if none).
Report `p10_pct`, `p50_pct`, `p90_pct` = 10th/50th/90th percentiles of `{hc_t}` via
`statistics.quantiles(trial_hc, n=10, method="inclusive")` indices 0, 4, 8 — or equivalently
numpy `percentile(..., [10, 50, 90], method="linear")`; pick ONE and pin it in a determinism test.

**§4 — Solve-cache key (PHASE-02).** `key = sha256( ",".join(sorted(input_hashes)) + "|" +
json.dumps(params, sort_keys=True, default=str) )` hex digest, where `input_hashes` are the
64-hex SHA-256 of every model input file (from `results.collect_input_files` + `sha256_file`) and
`params` is the full solve-defining parameter dict (penetration, load_mult, bounds, control mode,
chosen bus subset, …). Cache value: one JSON object per key in `<cache_dir>/<key>.json`.

**§5 — Smart-inverter OpenDSS commands (PHASE-05).** Issued inside `sweep()` immediately after PV
placement, before the first `Solve`, when `inverter_control != "none"`:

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

X-axis: p.u. voltage. volt-var Y: reactive power as fraction of rated kVA (positive = injection).
volt-watt Y: active-power limit as fraction of rated. Unrecognized value ⇒ `ValueError`.
(InvControl applies to all PVSystems when no `DERList` is given.)

**§6 — Losses criterion (PHASE-05).** Per scenario, `L0` = `losses_kw` of the sample at the
minimum penetration. For each sample `s`, when `losses_max_increase_pct = X` (percent; `None`
disables):

```
s.n_losses_violations = 1  if  L0 > 0  and  s.losses_kw > L0 × (1 + X/100)
                        0  otherwise
```

`n_losses_violations` joins the `HCSample.total_violations` sum. Default `X = None` ⇒ all zeros ⇒
goldens unchanged.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Land the in-flight protection criterion (PV-aware, ratings-aware, default-OFF) + `.gitattributes` hash fix + hygiene; **v1.6.0** | None | PV-aware `sweep`, `dss-grid protection`, re-captured golden, `.gitattributes`, clean root |
| PHASE-02 | Stochastic HC (P10/P50/P90) + content-addressed solve cache; **v1.7.0** | PHASE-01 | `stochastic_hosting_capacity`, `solve_cache.py`, `dss-grid stochastic` |
| PHASE-03 | Run registry + fold validation/protection/stochastic into the study report; **v1.8.0** | PHASE-02 | `runs_registry.py`, `dss-grid runs list|diff`, report sections + band figure |
| PHASE-04 | Agent tool-registry parity (4 → 14 tools, typed envelopes) + MCP stdio server; **v1.9.0** | PHASE-03 | expanded `agent.py`, `mcp_server.py`, `dss-grid mcp`, `[mcp]` extra |
| PHASE-05 | Smart-inverter volt-var/volt-watt HC + losses criterion (5th NREL criterion); **v1.10.0** | PHASE-04 | `inverter_control`/`losses_max_increase_pct` in `sweep`, `dss-grid smart-inverter`, 15th agent tool |
| PHASE-06 | Distribution: `study --deck`, release workflow, mkdocs site, conditional 477 fingerprint + PVWatts site cache; **v1.11.0** | PHASE-05 | `deck.py`, `release.yml`, `docs/` + `mkdocs.yml` |

## Detailed Phases

### PHASE-01 - Protection Criterion Landing + Provenance Hash Fix + Hygiene (v1.6.0)
**Goal**
Complete and ship the half-implemented protection work: `sweep()` runs an in-place, PV-aware
fault study and applies Specification §1 with ratings threaded from config; expose
`dss-grid protection`; re-capture the mini-feeder golden HC (which binds at 0% today only because
of the stub); make manifest hashes platform-independent; clear hygiene debt.

**Tasks**
- [x] TASK-01-01: Verify the uncommitted baseline (ASM-001):
  `git diff --stat` shows `src/dss_grid/checks.py`, `src/dss_grid/solver.py`,
  `tests/test_phase2_protection.py`; `src/dss_grid/protection.py` exists untracked. If missing,
  recreate: `checks.check_fault_current_violations` gains keyword-only `flag_unknown: bool =
  False` (with `ratings=None and not flag_unknown` ⇒ return `{}`; `flag_unknown=True` restores
  the legacy −1.0 flagging); `solver.py` gains `_collect_fault_currents(dss)` (reads per-bus max
  `dss.Bus.Isc()` magnitude in kA off a solved circuit) and `fault_study_in_place(dss)` (sets
  `Mode=Faultstudy`, solves, collects, restores `Mode=SnapShot` in a `finally`); `protection.py`
  provides `parse_interrupting_ratings`, `fault_current_contribution`, `check_protection_impact`
  per the signatures below; the test calls `check_fault_current_violations(fc, ratings=None,
  flag_unknown=True)`.
- [x] TASK-01-02: In `hosting_capacity.py::sweep`, append trailing keywords
  `interrupting_ratings: dict[str, float] | None = None`,
  `protection_margin_pct: float | None = None`. Replace the two lines
  `fault_currents = fault_study(master_file, dss=dss)` /
  `n_prot_violations = len(check_fault_current_violations(fault_currents))` with: run
  `fault_study_in_place(dss)` at the ASM-004 point (after `pv_kw`/`der_on_v` capture, BEFORE the
  flicker `irradiance=0` block); maintain a per-scenario `faults_base` captured at
  `min(penetrations_pct)` (ASM-003); set `n_prot_violations =
  check_protection_impact(faults_base, faults_pen, interrupting_ratings,
  margin_pct=protection_margin_pct)`. Import `fault_study_in_place` and `check_protection_impact`
  in the existing lazy-import line. Remove the now-unused `fault_study` import from `sweep` only.
- [x] TASK-01-03: Config threading: add `protection_margin_pct: float | None = None` to
  `HostingCapacityConfig` AND `StudyConfig`; add
  `interrupting_ratings: dict[str, float] = Field(default_factory=dict)` to `StudyConfig`
  (`HostingCapacityConfig` already has it at `config.py:58`). In `studies.py::run_study`, pass
  both into every `sweep(...)` call. Empty dict ⇒ pass `None` for ratings.
- [x] TASK-01-04: Add `write_protection_csv(run_dir: Path, rows: list[dict[str, Any]]) -> Path`
  to `reporting/csv.py` writing `protection.csv` with the §2 columns; re-export it from
  `reporting/__init__.py` and the `reporter.py` façade (CON-004, additive).
- [x] TASK-01-05: Add a `protection` CLI command:
  `dss-grid protection MASTER_FILE --sweep 0,50,100 --margin-pct FLOAT --output-dir
  runs/protection`. It loads ratings via `protection.parse_interrupting_ratings(master_file)`
  (sidecar `interrupting_ratings.yaml` beside the master, `{}` when absent), runs `sweep` with
  the in-place fault machinery, builds §2 rows from baseline/max-penetration fault studies,
  writes `protection.csv` + `manifest.json` (via `results.write_manifest`,
  `command="protection"`), and prints a rich table. Lazy imports inside the function.
- [x] TASK-01-06: Re-capture the golden (CON-001): run
  `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py -x`, observe the new
  `hosting_capacity_sg/of` values, update ONLY the two literals at
  `tests/test_golden_mini_feeder.py:56-57`, and append to the test docstring: "HC literals
  updated 2026-07-17: protection criterion fixed (stub flagged every bus when ratings unknown);
  mini feeder now binds on <observed criterion> at <observed level>%."
- [x] TASK-01-07: Create `tests/test_protection_criterion.py` per Test Specs.
- [x] TASK-01-08: Create `.gitattributes` at repo root:
  ```
  *.dss text eol=lf
  *.py  text eol=lf
  *.csv text eol=lf
  *.json text eol=lf
  *.yaml text eol=lf
  *.yml text eol=lf
  *.md  text eol=lf
  *.toml text eol=lf
  ```
  then `git add --renormalize .` and commit the renormalization separately from code changes
  (message: "chore: normalize line endings via .gitattributes (stable manifest hashes)").
- [x] TASK-01-09: Hygiene: delete the nine root droppings and extend `.gitignore` per ASM-009;
  update `activeContext.md` to describe the current state (v1.6.0, this plan's phase list, the
  protection landing); README: remove the `ditto` bullet from the open-source stack list, update
  the command count 16 → 17, add one Quick-start line for `dss-grid protection`.
- [x] TASK-01-10: Add `tests/test_cli_surface.py` with a drift guard: assert
  `len(app.registered_commands)` equals the count documented in README (parse the README line
  `The CLI exposes N subcommands` for `N`). Update N in every later phase that adds a command.
- [x] TASK-01-11: Release v1.6.0 per ASM-002 (CHANGELOG: Fixed — protection criterion no longer
  flags every bus, fault study now PV-aware/in-place, manifest hashes platform-stable; Added —
  `dss-grid protection`, config threading, `.gitattributes`; Removed — root droppings, README
  ditto claim). Run full gates first (Exit Criteria).

**File Changes**
- `src/dss_grid/checks.py` (modify, partially done): `flag_unknown` keyword only; nothing else.
- `src/dss_grid/solver.py` (modify, partially done): `_collect_fault_currents` +
  `fault_study_in_place`; `fault_study` itself stays for fresh-solve callers.
- `src/dss_grid/protection.py` (create, done in working tree): the three functions listed below.
- `src/dss_grid/hosting_capacity.py` (modify): `sweep` keywords + in-place fault study per
  TASK-01-02; leave `exact_hosting_capacity`/`locational_hosting_capacity` untouched.
- `src/dss_grid/config.py` (modify): two `protection_margin_pct` fields + `StudyConfig.interrupting_ratings`.
- `src/dss_grid/studies.py` (modify): thread the two params into `sweep` calls inside `run_study`.
- `src/dss_grid/reporting/csv.py`, `src/dss_grid/reporting/__init__.py`, `src/dss_grid/reporter.py`
  (modify): `write_protection_csv` + re-exports.
- `src/dss_grid/cli.py` (modify): `protection` command only.
- `tests/test_phase2_protection.py` (modify, done in working tree): one call gains `flag_unknown=True`.
- `tests/test_golden_mini_feeder.py` (modify): the two HC literals + docstring note; NOTHING else.
- `tests/test_protection_criterion.py`, `tests/test_cli_surface.py` (create).
- `.gitattributes` (create), `.gitignore` (modify), root droppings (delete), `activeContext.md`,
  `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/dss_grid/__init__.py` (modify).

**Function Signatures**
- `check_fault_current_violations(fault_currents: dict[str, float], ratings: dict[str, float] | None = None, *, flag_unknown: bool = False) -> dict[str, float]` — violating buses → kA (or −1.0 sentinel in legacy mode).
- `fault_study_in_place(dss: Any) -> dict[str, float]` — `{bus: max_Isc_kA}` on the currently loaded circuit; always restores snapshot mode.
- `parse_interrupting_ratings(master_file: Path) -> dict[str, float]` — sidecar YAML mapping bus→kA, `{}` when the file is absent.
- `fault_current_contribution(faults_base: dict[str, float], faults_pen: dict[str, float]) -> dict[str, float]` — per-bus delta kA.
- `check_protection_impact(faults_base: dict[str, float], faults_pen: dict[str, float], ratings: dict[str, float] | None, *, margin_pct: float | None = None) -> int` — §1 violation count.
- `sweep(..., interrupting_ratings: dict[str, float] | None = None, protection_margin_pct: float | None = None) -> list[HCSample]` — trailing keywords only; all existing behavior with defaults.
- `write_protection_csv(run_dir: Path, rows: list[dict[str, Any]]) -> Path` — writes `protection.csv`, returns its path.

**Test Specs**
- `check_fault_current_violations({"a": 5.0, "b": 12.0})` (defaults) → `{}`.
- `check_fault_current_violations({"a": 5.0, "b": 0.0}, flag_unknown=True)` → `{"a": -1.0}`.
- `check_protection_impact({"a": 1.0}, {"a": 5.0}, {"a": 4.0})` → `1`; with ratings `{"a": 6.0}` → `0`.
- `check_protection_impact({"a": 2.0}, {"a": 3.5}, {"a": 4.0}, margin_pct=50.0)` → `0`;
  `check_protection_impact({"a": 2.0}, {"a": 3.1}, {"a": 3.0}, margin_pct=0.0)` → `1`.
- `sweep(tests/fixtures/mini/Master.dss, [0.0, 100.0])` → every sample
  `n_protection_violations == 0` (default OFF).
- `sweep(mini, [0.0, 100.0], interrupting_ratings={"<bus>": 0.001})` where `<bus>` is any bus
  returned by `fault_study(mini)` → the 100% sample has `n_protection_violations >= 1`
  (a 1-ampere rating always trips).
- After `Clear` + `Redirect(mini)` + `Solve` on a loaded `dss`:
  `set(fault_study_in_place(dss)) == set(fault_study(mini))` (same bus keys).
- CLI: `dss-grid protection tests/fixtures/mini/Master.dss --output-dir <tmp>` exits 0 and writes
  `protection.csv` whose header is exactly
  `Bus,Baseline Isc (kA),Max-penetration Isc (kA),Delta (kA),Rating (kA),Flagged`.
- Golden: `test_golden_hosting_capacity_sweep` passes with exactly the two updated literals.

**Dependencies**
- None (first phase; builds on the uncommitted working tree per ASM-001).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → 0 failed.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` → clean.
- [ ] `grep -n "fault_study(" src/dss_grid/hosting_capacity.py` shows no
  `fault_study(master_file, dss=dss)` call inside `sweep` (in-place variant used).
- [ ] `git diff tests/test_golden_mini_feeder.py` (pre-commit) touches only the two HC literals
  and the docstring.
- [ ] Fresh clone check for hash stability: `git stash -u 2>/dev/null; python - <<'EOF'
  from pathlib import Path; from dss_grid.results import sha256_file
  print(sha256_file(Path("tests/fixtures/mini/Master.dss")))
  EOF` prints the same digest on a Linux checkout (compare against CI by adding a one-line echo
  of that digest to any test log, or verify locally that the file contains no `\r`:
  `python -c "import pathlib;print(b'\r' in pathlib.Path('tests/fixtures/mini/Master.dss').read_bytes())"`
  → `False`).
- [ ] `git tag` lists `v1.6.0`; `.gitattributes` committed; root droppings gone.

**Phase Risks**
- **RISK-01-01:** Golden re-capture masking an unrelated regression. Mitigation: CON-001 — only
  two literals may move; any other shift is a stop-and-investigate.
- **RISK-01-02:** Renormalization produces a large mechanical diff that buries the code change.
  Mitigation: TASK-01-08 commits renormalization separately.
- **RISK-01-03:** In-place fault study placement (ASM-004) is subtle — placed after the flicker
  block it silently measures zero-irradiance PV. Mitigation: the placement is pinned by ASM-004
  and exercised by the 1-ampere-rating test (PV contribution must register at 100%).

### PHASE-02 - Stochastic Hosting Capacity + Content-Addressed Solve Cache (v1.7.0)
**Goal**
Quantify HC uncertainty with Monte-Carlo PV siting (P10/P50/P90 per Specification §3) over a
persistent solve cache (§4), exposed as `dss-grid stochastic`.

**Tasks**
- [x] TASK-02-01: Create `src/dss_grid/solve_cache.py`: class `SolveCache(cache_dir: Path, *,
  disabled: bool = False)` with `key(input_hashes: list[str], params: dict[str, Any]) -> str`
  (§4), `get(key: str) -> dict[str, Any] | None`, `put(key: str, value: dict[str, Any]) -> None`;
  one JSON file per key under `cache_dir`; `disabled=True` makes `get` return `None` and `put` a
  no-op. No OpenDSS imports.
- [x] TASK-02-02: In `hosting_capacity.py`, add `StochasticHCResult` dataclass
  (`penetrations_pct: list[float]`, `n_trials: int`, `seed: int`, `p10_pct: float`,
  `p50_pct: float`, `p90_pct: float`, `trial_hc_pct: list[float]`) and
  `stochastic_hosting_capacity(...)` per ASM-005/§3, accepting an optional `cache: SolveCache |
  None` keyed on (model input hashes via `results.collect_input_files`+`sha256_file`, penetration,
  sorted bus subset, bounds).
- [x] TASK-02-03: Add `write_stochastic_csv(run_dir: Path, result: StochasticHCResult) -> Path`
  (`stochastic_hca.csv`: columns `Trial`, `HC (%)`) to `reporting/csv.py` and a percentile-band
  figure builder `_fig_stochastic_hc(df)` to `reporting/figures.py` (horizontal P10/P50/P90
  markers over a trial histogram); re-export the CSV writer via the façade.
- [x] TASK-02-04: Add a `stochastic` CLI command: `dss-grid stochastic MASTER_FILE --sweep
  0,25,50,100 --n-trials 50 --seed 0 --cache-dir runs/.solve-cache --output-dir runs/stochastic`
  → writes `stochastic_hca.csv`, `stochastic.json` (via `results.dump_result_json(run_dir,
  "stochastic", asdict(result))`), `manifest.json`, prints P10/P50/P90 in a rich table.
- [x] TASK-02-05: Create `tests/test_solve_cache.py` and `tests/test_stochastic_hc.py`; mark the
  heavy test module-level `pytestmark = pytest.mark.slow` except one fast low-trial determinism
  test.
- [x] TASK-02-06: README: command count 17 → 18 (update the `tests/test_cli_surface.py` constant),
  short "Uncertainty" subsection. Release v1.7.0 per ASM-002.

**File Changes**
- `src/dss_grid/solve_cache.py` (create).
- `src/dss_grid/hosting_capacity.py` (modify): `StochasticHCResult` + `stochastic_hosting_capacity`;
  do not alter `sweep`'s existing signature beyond PHASE-01's keywords.
- `src/dss_grid/reporting/csv.py`, `reporting/figures.py`, `reporting/__init__.py`,
  `src/dss_grid/reporter.py` (modify): writer + figure + re-exports.
- `src/dss_grid/cli.py` (modify): `stochastic` command only.
- `tests/test_solve_cache.py`, `tests/test_stochastic_hc.py` (create).
- `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/dss_grid/__init__.py`,
  `tests/test_cli_surface.py` (modify): bookkeeping.

**Function Signatures**
- `SolveCache.key(input_hashes: list[str], params: dict[str, Any]) -> str` — §4 hex digest; param-order independent.
- `SolveCache.get(key: str) -> dict[str, Any] | None` — cached solve summary or `None`.
- `SolveCache.put(key: str, value: dict[str, Any]) -> None` — persists JSON under `cache_dir`.
- `stochastic_hosting_capacity(master_file: Path, penetrations_pct: list[float], *, n_trials: int = 50, seed: int = 0, cache: SolveCache | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0) -> StochasticHCResult` — Monte-Carlo HC distribution per ASM-005/§3.
- `write_stochastic_csv(run_dir: Path, result: StochasticHCResult) -> Path` — writes `stochastic_hca.csv`.

**Test Specs**
- `SolveCache(tmp_path)`: `get(k)` → `None`; after `put(k, {"min_pu": 0.98})`, `get(k)` →
  `{"min_pu": 0.98}`; a second `SolveCache(tmp_path)` also returns it (persisted).
- `c.key(["h1"], {"a": 1, "b": 2}) == c.key(["h1"], {"b": 2, "a": 1})`; differs from
  `c.key(["h2"], {"a": 1, "b": 2})`.
- `SolveCache(tmp_path, disabled=True)`: `put` then `get` → `None`; `tmp_path` stays empty.
- Determinism (fast, unmarked): `stochastic_hosting_capacity(mini, [0.0, 50.0], n_trials=4,
  seed=0)` twice → identical `trial_hc_pct` lists and equal `p50_pct`.
- Ordering (slow): `n_trials=20` over ladder `[0.0, 25.0, 50.0, 100.0]` →
  `p10_pct <= p50_pct <= p90_pct` and every `trial_hc_pct` value ∈ `{0.0, 25.0, 50.0, 100.0}`.
- CLI path writes `stochastic.json` with `["result"]["p50_pct"]` a float, plus `manifest.json`.

**Dependencies**
- PHASE-01 (protection default-OFF must be in place — otherwise every stochastic trial binds at
  0% on any feeder, exactly as the golden did).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_solve_cache.py tests/test_stochastic_hc.py` → all pass.
- [ ] `PYTHONPATH= uv run dss-grid stochastic tests/fixtures/mini/Master.dss --sweep 0,50 --n-trials 5 --seed 0 --output-dir runs/stochastic`
  prints ordered P10 ≤ P50 ≤ P90; a second identical invocation prints identical values.
- [ ] `git tag` lists `v1.7.0`; full suite + ruff + mypy green.

**Phase Risks**
- **RISK-02-01:** Monte-Carlo over real solves is slow. Mitigation: `slow` marker on heavy tests;
  the cache collapses duplicate (subset, penetration) draws; `n_trials` is CLI-tunable.
- **RISK-02-02:** Percentile method ambiguity breaks determinism across platforms. Mitigation:
  §3 pins one method; the determinism test asserts exact equality of repeated runs.

### PHASE-03 - Run Registry + Report Integration (v1.8.0)
**Goal**
Make provenance actionable: `dss-grid runs list` tabulates every run directory from its
`manifest.json`; `dss-grid runs diff A B` explains *why* two runs differ (inputs, config,
version, results). Fold the v1.4–v1.7 artifacts (validation, protection, stochastic) into the
client-facing study report.

**Tasks**
- [x] TASK-03-01: Create `src/dss_grid/runs_registry.py` (ASM-006): `RunRecord` dataclass
  (`path: Path`, `command: str | None`, `created_utc: str | None`, `git_commit: str | None`,
  `dss_grid_version: str | None`, `input_hashes: dict[str, str]` mapping file basename→sha256,
  `hc_sg_pct: float | None`, `hc_of_pct: float | None`, `validation_passed: bool | None`,
  `stochastic_p50_pct: float | None`); `scan_runs(runs_root)` walks one level of subdirectories,
  building a `RunRecord` for each dir containing `manifest.json` (dirs without one are listed
  with all-`None` metadata and `command=None`); `diff_runs(a, b)` returns a `RunDiff` dataclass
  with `input_changes: list[str]` (basenames added/removed/hash-changed), `config_changes:
  list[str]` (dot-path keys whose values differ, from a recursive dict comparison of the two
  manifests' `config` blocks), `version_change: str | None` (`"1.6.0 -> 1.7.0"` style),
  `commit_change: str | None`, `result_deltas: dict[str, tuple[float | None, float | None]]`
  (for `hc_sg_pct`, `hc_of_pct`, `stochastic_p50_pct`), and property
  `same_inputs_different_results: bool` (True when `input_changes`, `config_changes`, and
  `version_change` are all empty/None but any `result_deltas` pair differs — the regression
  signal).
- [x] TASK-03-02: Add a Typer sub-app: `runs_app = typer.Typer(help="Inspect recorded runs")`,
  `app.add_typer(runs_app, name="runs")`, with `runs list ROOT` (default `runs/`; rich table of
  RunRecords sorted by `created_utc` descending) and `runs diff DIR_A DIR_B` (prints the RunDiff
  sections; exits with code 2 — distinct from error 1 — when `same_inputs_different_results`).
- [x] TASK-03-03: Report integration in `reporting/study.py`: extend the study report builder so
  that, for the given `run_dir`, each of these sections is appended **only when its source file
  exists**: (a) "Replication validation" — from `validation.json`: overall PASS/FAIL, voltage
  RMSE (p.u.), max abs error (p.u.), violation Jaccard, loss relative error, each vs its
  tolerance; (b) "Protection impact" — from `protection.csv`: row count, number flagged, top-5
  buses by `Delta (kA)` as a markdown table; (c) "Hosting-capacity uncertainty" — from
  `stochastic.json`: P10/P50/P90 sentence + the `_fig_stochastic_hc` figure when the `[report]`
  extra is importable. Read current section-assembly conventions from `reporting/study.py` before
  editing and mirror them; do not alter any existing section's text or order.
- [x] TASK-03-04: Create `tests/test_runs_registry.py` and extend the existing study-report test
  module (or create `tests/test_report_integration.py`) per Test Specs.
- [x] TASK-03-05: README: document `runs list`/`runs diff` (counted as one `runs` group; update
  the drift-guard test to account for `app.registered_groups` accordingly). Release v1.8.0 per
  ASM-002.

**File Changes**
- `src/dss_grid/runs_registry.py` (create): no OpenDSS imports — pure JSON/CSV reading.
- `src/dss_grid/cli.py` (modify): the `runs` sub-app only.
- `src/dss_grid/reporting/study.py` (modify): three conditional sections; existing content untouched.
- `tests/test_runs_registry.py`, `tests/test_report_integration.py` (create).
- `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/dss_grid/__init__.py`,
  `tests/test_cli_surface.py` (modify): bookkeeping.

**Function Signatures**
- `scan_runs(runs_root: Path) -> list[RunRecord]` — one record per immediate subdirectory, manifest-backed when available.
- `diff_runs(a: Path, b: Path) -> RunDiff` — structured explanation of input/config/version/result differences; raises `FileNotFoundError` if either dir lacks `manifest.json`.
- `RunDiff.same_inputs_different_results: bool` — property; the regression signal defined in TASK-03-01.

**Test Specs**
- `scan_runs` over a tmp root with two fabricated run dirs (hand-written `manifest.json` +
  `run_meta.json` containing `hc_sg_pct: 50.0`) and one bare dir → 3 records; the bare dir's
  record has `command is None`.
- `diff_runs(a, b)` where `b`'s manifest differs only in one input hash → `input_changes ==
  ["Master.dss"]` (basename), `config_changes == []`, `same_inputs_different_results is False`.
- `diff_runs(a, b)` with identical manifests but `run_meta.json` `hc_sg_pct` 50.0 vs 25.0 →
  `same_inputs_different_results is True`; CLI `runs diff` exits 2.
- Report: a tmp run dir containing a fabricated `validation.json` (`passed: true`, metrics all
  0.0) → generated study markdown contains the string `Replication validation` and `PASS`;
  the same dir *without* `validation.json` → the section is absent.
- `runs list` on `runs/` after any study run → exit 0, table renders (smoke).

**Dependencies**
- PHASE-02 (`stochastic.json` shape); PHASE-01 (`protection.csv` shape).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_runs_registry.py tests/test_report_integration.py` → all pass.
- [ ] `PYTHONPATH= uv run dss-grid runs list runs` renders a table over the repo's committed
  `runs/` tree without error.
- [ ] `git tag` lists `v1.8.0`; full suite + ruff + mypy green.

**Phase Risks**
- **RISK-03-01:** Legacy run dirs (pre-v1.4.0) have no `manifest.json`. Mitigation: `scan_runs`
  degrades to name-only records; `diff_runs` raises a clear `FileNotFoundError` instead of
  guessing.
- **RISK-03-02:** `reporting/study.py` internals are not specified here. Mitigation: TASK-03-03
  mandates reading the module first and adding strictly conditional, appended sections; the
  existing report tests must pass unmodified.

### PHASE-04 - Agent Tool-Registry Parity + MCP Server (v1.9.0)
**Goal**
Expand `build_default_registry()` from 4 to **14** tools (the 11 planned in the 2026-07-11
backlog plus `validate_replication`, `protection_report`, `stochastic_hc`), returning typed JSON
(reading the `*.json` envelopes where available instead of re-parsing CSVs), and expose the
registry as an MCP stdio server (`dss-grid mcp`).

**Tasks**
- [x] TASK-04-01: Upgrade `_tool_sweep_hosting_capacity` to return
  `{"hosting_capacity_pct": sg, "hosting_capacity_sg_pct": sg, "hosting_capacity_of_pct": of,
  "samples": [...], "output_dir": ...}` via `hosting_capacity_sg/of` (legacy key kept, pointing
  at SG).
- [x] TASK-04-02: Add 10 new lazy-importing tool wrappers (signatures below), each returning only
  JSON-serializable data; register all 14 in `build_default_registry()` with one-sentence
  descriptions and JSON schemas whose `required` lists exactly the parameters without defaults.
  Exact registered names: `discover_feeders`, `solve_snapshot`, `sweep_hosting_capacity`,
  `locational_hc_map`, `controls_comparison`, `sensitivity_sweep`, `run_timeseries`,
  `crosscheck_powerflow`, `private_wire_study`, `tea_study`, `write_report`,
  `validate_replication`, `protection_report`, `stochastic_hc`.
- [x] TASK-04-03: Update `Agent._write_comparison` to add `HC (SG)` / `HC (OF)` columns and
  `_compare_prose` to rank by `hosting_capacity_sg_pct`; extend `SYSTEM_PROMPT` to mention the
  new tool families. Update `tests/test_phase5_agent.py` fakes with the two new sweep keys.
- [x] TASK-04-04: Add extra `mcp = ["mcp>=1.2"]` to `pyproject.toml` (+ mypy override `"mcp.*"`).
  Create `src/dss_grid/mcp_server.py`: `build_server(registry=None)` builds
  `mcp.server.Server("dss-grid")` with a `list_tools` handler (one `mcp.types.Tool(name=...,
  description=..., inputSchema=t["input_schema"])` per registry entry) and a
  `call_tool(name, arguments)` handler returning
  `[mcp.types.TextContent(type="text", text=json.dumps(registry.call(name, **(arguments or {})), default=str))]`,
  with exceptions caught and returned as `{"error": str(exc)}` text content;
  `serve_stdio(registry=None)` runs it over `mcp.server.stdio.stdio_server()` via `asyncio.run`.
- [x] TASK-04-05: Add the `mcp` CLI command (lazy import; on `ImportError` raise
  `typer.BadParameter("Install the MCP extra: pip install 'dss-grid[mcp]'")`). README: "MCP
  server" subsection with client config `{"command": "dss-grid", "args": ["mcp"]}`; command
  count → 19-equivalent per the drift guard.
- [x] TASK-04-06: Add `--extra mcp` to the `test-locked` CI job's `uv sync` line in
  `.github/workflows/ci.yml` (pip matrix job unchanged; MCP tests skip there via importorskip).
- [x] TASK-04-07: Create `tests/test_agent_registry_parity.py` and `tests/test_mcp_server.py`
  per Test Specs. Release v1.9.0 per ASM-002.

**File Changes**
- `src/dss_grid/agent.py` (modify): tool wrappers + registry + comparison + prompt; leave
  `_run_anthropic`/`_run_openai` provider loops and `narrate_*` untouched.
- `src/dss_grid/mcp_server.py` (create): ~90 lines per TASK-04-04.
- `src/dss_grid/cli.py` (modify): `mcp` command only.
- `pyproject.toml` (modify): `[project.optional-dependencies] mcp`, mypy override, version.
- `.github/workflows/ci.yml` (modify): one `--extra mcp` addition.
- `tests/test_agent_registry_parity.py`, `tests/test_mcp_server.py` (create);
  `tests/test_phase5_agent.py` (modify: fake sweep dicts only).
- `README.md`, `CHANGELOG.md`, `src/dss_grid/__init__.py`, `tests/test_cli_surface.py` (modify).

**Function Signatures**
- `_tool_locational_hc_map(master_file: str, output_dir: str, hi: float = 10000.0) -> dict` — `{"n_buses", "min_hc_kva", "max_hc_kva", "csv"}`.
- `_tool_controls_comparison(master_file: str, penetrations: list[float] | None = None) -> dict` — the `controls_comparison` dict verbatim.
- `_tool_sensitivity_sweep(master_file: str, output_dir: str) -> dict` — `{"n_variations", "rows"}`.
- `_tool_run_timeseries(master_file: str, output_dir: str, n_steps: int = 24, penetration_pct: float = 100.0) -> dict` — `{"n_steps", "max_violation_steps", "min_pu_voltage", "max_pu_voltage"}`.
- `_tool_crosscheck_powerflow(master_file: str) -> dict` — `{"n_exceedances", "buses_compared"}` (use whatever bus-count attribute `CrossCheckResult` exposes).
- `_tool_private_wire_study(master_file: str, poc: str, distance_km: float = 10.0, remote_pv_kw: float = 0.0, remote_bess_kw: float = 0.0, remote_bess_kwh: float = 0.0, scenario: str = "near", output_dir: str = "runs/agent/private-wire") -> dict` — delegates to `studies.run_private_wire_study`.
- `_tool_tea_study(master_file: str, scenario: str = "all", from_run: str | None = None, output_dir: str = "runs/agent/tea") -> dict` — `{"scenarios": [...]}`.
- `_tool_validate_replication(master_file: str, partner_dir: str, output_dir: str = "runs/agent/validate") -> dict` — the `validation.validate(...)` return dict (`{"metrics", "passed", "tolerances"}`).
- `_tool_protection_report(master_file: str, output_dir: str = "runs/agent/protection", penetrations: list[float] | None = None) -> dict` — `{"n_buses", "n_flagged", "csv"}` from the PHASE-01 machinery.
- `_tool_stochastic_hc(master_file: str, penetrations: list[float] | None = None, n_trials: int = 20, seed: int = 0) -> dict` — `dataclasses.asdict(StochasticHCResult)`.
- `build_server(registry: ToolRegistry | None = None) -> Server` — configured MCP server (`None` ⇒ default registry).
- `serve_stdio(registry: ToolRegistry | None = None) -> None` — blocks serving stdio.

**Test Specs**
- `set(build_default_registry().names())` equals the exact 14-name set in TASK-04-02.
- Every `registry.schemas()` entry: non-empty `name`/`description`,
  `input_schema["type"] == "object"`, every `required` name ∈ `properties`.
- `_tool_sweep_hosting_capacity("tests/fixtures/mini/Master.dss", str(tmp_path), [0.0, 50.0])` →
  has all three HC keys; `hosting_capacity_pct == hosting_capacity_sg_pct`.
- `_tool_stochastic_hc("tests/fixtures/mini/Master.dss", [0.0, 50.0], n_trials=3, seed=0)` →
  dict with float `p50_pct` and `len(trial_hc_pct) == 3`.
- MCP (`pytest.importorskip("mcp")`): list-tools handler (invoked via `asyncio.run`) returns the
  14 names with dict `inputSchema`s; `call_tool("nope", {})` → single `TextContent` whose text
  parses to a dict containing `"error"`.
- Existing `tests/test_phase5_agent.py` passes after the fake-dict update.

**Dependencies**
- PHASE-01..03 (tools wrap `protection`, `stochastic`, `validate`; envelopes read where present).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -c "from dss_grid.agent import build_default_registry as b; print(len(b().names()))"` prints `14`.
- [ ] `PYTHONPATH= uv run --extra mcp python -m pytest -q tests/test_mcp_server.py` → all pass.
- [ ] `PYTHONPATH= uv run dss-grid agent "assess feeder" --root tests/fixtures` (scripted, no API
  key) writes `runs/agent/REPORT.md` containing an `HC (SG)` column.
- [ ] `git tag` lists `v1.9.0`; full suite + ruff + mypy green.

**Phase Risks**
- **RISK-04-01:** `mcp` SDK API drift. Mitigation: `mcp>=1.2` pin + only the stable low-level
  surface (ASM-007).
- **RISK-04-02:** `locational_hc_map` uses `ProcessPoolExecutor` and is slow. Do NOT add it to the
  scripted plan's per-feeder loop; expose it for LLM-driven runs only.
- **RISK-04-03:** `tea_study` without seeded fixtures raises `FixtureMissingError` — correct
  behavior; the provider loops already surface tool errors to the LLM. Do not swallow it.

### PHASE-05 - Physics Fidelity: Smart Inverters + Losses Criterion (v1.10.0)
**Goal**
Add IEEE 1547-2018 volt-var / volt-watt smart-inverter HC comparison (Specification §5) and the
losses criterion (§6) completing NREL's five binding criteria. (The 2026-07-11 backlog's third
item — diurnal TEA profiles — already shipped in v1.5.0 via `profiles.py` and is NOT redone here.)

**Tasks**
- [x] TASK-05-01: Extend `sweep()` with `inverter_control: str = "none"` — after PV placement and
  before the first `Solve`, issue the §5 command block; `"none"` issues nothing; any other value
  raises `ValueError`.
- [x] TASK-05-02: Extend `sweep()` with `losses_max_increase_pct: float | None = None` (§6);
  add field `n_losses_violations: int = 0` to `HCSample` and include it in the
  `total_violations` property sum; append a `"Losses violations"` column in
  `reporting/csv.py::write_hca_csv` via `getattr(s, "n_losses_violations", 0)` (append-only —
  CON-003 protects existing columns, adding a new trailing column is allowed and must be
  tolerated by `read_run_inputs`, which reads by name).
- [x] TASK-05-03: Add `smart_inverter_comparison(master_file, penetrations_pct=None,
  mode="volt-var")` mirroring `controls_comparison`: two sweeps (`inverter_control="none"` vs
  `mode`), returning `{"hc_plain_sg", "hc_smart_sg", "hc_plain_of", "hc_smart_of", "delta_sg",
  "delta_of", "mode"}`.
- [x] TASK-05-04: Add CLI command `smart_inverter` (renders as `smart-inverter`): args
  `master_file: Path`, `--mode volt-var`, `--output-dir runs/smart-inverter`; writes
  `smart_inverter.csv` via new `write_smart_inverter_csv(result_dir: Path, result: dict[str,
  Any]) -> Path` in `reporting/csv.py` (one row per key) and prints a rich table.
- [x] TASK-05-05: Add `losses_max_increase_pct: float | None = None` to `HostingCapacityConfig`
  and `StudyConfig`; thread from `run_study` into `sweep`.
- [x] TASK-05-06: Add 15th agent tool `smart_inverter_hc`
  (`_tool_smart_inverter_hc(master_file: str, mode: str = "volt-var") -> dict` returning the
  comparison dict); update the parity test's expected set to 15 names.
- [x] TASK-05-07: Create `tests/test_smart_inverter.py` and `tests/test_losses_criterion.py` per
  Test Specs; verify the golden passes UNMODIFIED (both new criteria default off). Release
  v1.10.0 per ASM-002; README command count update.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (modify): two `sweep` keywords + InvControl block + losses
  post-pass + `HCSample.n_losses_violations` + `smart_inverter_comparison`; leave
  `exact_hosting_capacity`/`locational_hosting_capacity` untouched.
- `src/dss_grid/reporting/csv.py` (modify): `"Losses violations"` column + `write_smart_inverter_csv`.
- `src/dss_grid/config.py` (modify): the new optional field on both models.
- `src/dss_grid/studies.py` (modify): thread `losses_max_increase_pct`.
- `src/dss_grid/cli.py` (modify): `smart_inverter` command.
- `src/dss_grid/agent.py` (modify): 15th tool.
- `tests/test_smart_inverter.py`, `tests/test_losses_criterion.py` (create);
  `tests/test_agent_registry_parity.py` (modify: 15 names).
- `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/dss_grid/__init__.py`,
  `tests/test_cli_surface.py` (modify).

**Function Signatures**
- `sweep(..., inverter_control: str = "none", losses_max_increase_pct: float | None = None) -> list[HCSample]` — two more trailing keywords; defaults preserve behavior exactly.
- `smart_inverter_comparison(master_file: Path, penetrations_pct: list[float] | None = None, mode: str = "volt-var") -> dict[str, Any]` — plain-vs-smart SG/OF HC and deltas.
- `write_smart_inverter_csv(result_dir: Path, result: dict[str, Any]) -> Path` — writes `smart_inverter.csv`.
- `_tool_smart_inverter_hc(master_file: str, mode: str = "volt-var") -> dict` — the comparison dict.

**Test Specs**
- `sweep(mini, [50.0], inverter_control="volt-var", dss=<real dss>)` → afterwards
  `dss.Circuit.SetActiveClass("InvControl")`; `dss.ActiveClass.AllNames()` contains
  `"dssgrid_vv"` (fallback if flaky: monkeypatch `dss_grid.solver._command` to record strings and
  assert one starts with `"New InvControl.dssgrid_vv"`).
- `sweep(mini, [0.0], inverter_control="bogus")` → raises `ValueError`.
- `smart_inverter_comparison(mini)` → all 7 keys present, HC values floats,
  `delta_sg == hc_smart_sg - hc_plain_sg`.
- Losses determinism pair: `losses_max_increase_pct=1e9` → every sample
  `n_losses_violations == 0`; `losses_max_increase_pct=-100.0` → every non-baseline sample with
  `losses_kw > 0` has `n_losses_violations == 1`.
- Default-off: `sweep(mini, [0.0, 100.0])` → all `n_losses_violations == 0`; golden passes
  unmodified.
- `StudyConfig(master_file=mini, output_dir=tmp, losses_max_increase_pct=5.0)` validates; a
  monkeypatched `run_study` receives `losses_max_increase_pct == 5.0` in its `sweep` call.

**Dependencies**
- PHASE-04 (agent parity test count moves 14 → 15).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run dss-grid smart-inverter tests/fixtures/mini/Master.dss` prints a table
  and writes `runs/smart-inverter/smart_inverter.csv`.
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py` passes with NO
  edits in this phase.
- [ ] `git tag` lists `v1.10.0`; full suite + ruff + mypy green.

**Phase Risks**
- **RISK-05-01:** InvControl can prevent snapshot convergence on some feeders.
  `Set MaxControlIter=100` is part of §5; a non-converged smart sample is data (the sweep records
  `converged`), not a crash.
- **RISK-05-02:** The mini feeder may bind at a level where smart-vs-plain deltas are 0 — tests
  assert structure/arithmetic, not positive uplift; uplift demonstration belongs to real feeders.

### PHASE-06 - Distribution & Deliverable Polish (v1.11.0)
**Goal**
One command from study to client deck (`dss-grid study --deck`), a tag-triggered GitHub release
workflow, an mkdocs site built in CI, and the two conditional credibility artifacts (feeder-477
fingerprint, real-site PVWatts cache) when their local prerequisites exist.

**Tasks**
- [x] TASK-06-01: Add extras `deck = ["python-pptx>=0.6.23"]` and `docs = ["mkdocs-material>=9.5"]`
  to `pyproject.toml`; mypy override `"pptx.*"`.
- [x] TASK-06-02: Create `src/dss_grid/deck.py` with `build_study_deck(run_dir: Path, output:
  Path | None = None, template: Path | None = None) -> Path`: render PNGs via the reporter's
  chart-PNG writer into `run_dir/charts` (on `ImportError` of the `[report]` extra, reuse any
  PNGs already present); build a 16:9 PPTX — slide 1 title (project name from `run_meta.json`
  else dir name, plus ISO date), then one slide per PNG sorted by filename (title = stem with
  underscores→spaces, image full-width). `output=None` ⇒ `run_dir/"study_deck.pptx"`; `template`
  opens an existing .pptx as base. Zero PNGs ⇒ title-only deck + printed warning, not an error.
- [x] TASK-06-03: Add `--deck/--no-deck` (default `--no-deck`) to the `study` command; on
  `ImportError` raise `typer.BadParameter("Install the deck extra: pip install 'dss-grid[deck]'")`.
- [x] TASK-06-04: Create `.github/workflows/release.yml`: `on: push: tags: ["v*"]`; job:
  checkout → setup-python 3.12 → `python -m pip install build` → `python -m build` →
  `softprops/action-gh-release@v2` with `files: dist/*`. No PyPI publish; README "Releases"
  subsection documents manual `uv build` + `uv publish`.
- [x] TASK-06-05: Create `mkdocs.yml` (site_name `dss-grid`, theme material; nav: Home, CLI
  Reference, Study Config) + `docs/index.md` (README intro + Quick start), `docs/cli.md` (every
  command with a one-line description), `docs/study-config.md` (every `StudyConfig` field: name,
  type, default, meaning — transcribed from `config.py`). Add a `docs` CI job:
  `pip install mkdocs-material && mkdocs build --strict`.
- [x] TASK-06-06 (conditional, ASM-008): if `ref/UDICO Hosting Capacity Analysis/` exists — run
  `dss-grid validate` against the feeder-477 partner snapshot dir and commit
  `tests/fixtures/validation/udico_fingerprint_477.json` via `validation.write_fingerprint`;
  extend `tests/test_validation.py` with a 477 regression test that self-skips when either the
  ref tree or the fingerprint file is absent (mirror the existing 475 test).
- [ ] TASK-06-07 (conditional, ASM-008): if `PVWATTS_API_KEY` is set — fetch and commit the
  Nhơn Trạch 8760 per-unit cache via `profiles.pvwatts_pv_profile(10.72, 106.95,
  cache_dir=Path("examples/profiles"))` (confirm coordinates against the partner single-line
  diagram first; `TEAConfig` defaults `latitude=10.72, longitude=106.95` at `config.py:120-121`),
  and reference it from `examples/study.yaml` so the documented default study runs on the real
  solar resource.
- [x] TASK-06-08: Create `tests/test_deck.py` per Test Specs; release v1.11.0 per ASM-002; update
  `activeContext.md` to the completed state.

**File Changes**
- `pyproject.toml` (modify): two extras + override + version.
- `src/dss_grid/deck.py` (create); `src/dss_grid/cli.py` (modify: `--deck` flag on `study` only).
- `.github/workflows/release.yml` (create); `.github/workflows/ci.yml` (modify: docs job;
  `--extra deck` on the test-locked sync line).
- `mkdocs.yml`, `docs/index.md`, `docs/cli.md`, `docs/study-config.md` (create).
- `tests/fixtures/validation/udico_fingerprint_477.json` (create — conditional),
  `examples/profiles/pvwatts_10.72_106.95_2020.json` (create — conditional),
  `examples/study.yaml` (modify — conditional), `tests/test_validation.py` (modify — conditional).
- `tests/test_deck.py` (create); `README.md`, `CHANGELOG.md`, `src/dss_grid/__init__.py`,
  `activeContext.md` (modify).

**Function Signatures**
- `build_study_deck(run_dir: Path, output: Path | None = None, template: Path | None = None) -> Path` — returns the written .pptx path.

**Test Specs**
- `tests/test_deck.py` (guard `pytest.importorskip("pptx")`): create `tmp_path/charts` with two
  small matplotlib-saved PNGs + minimal `run_meta.json` → `build_study_deck(tmp_path)` returns an
  existing `study_deck.pptx`; `pptx.Presentation(path)` opens with `len(prs.slides) == 3`.
- Deck flag without pptx installed: CLI `study --deck` errors with the install-hint message
  (simulate via monkeypatched failing import, `typer.testing.CliRunner`).
- Docs: `mkdocs build --strict` exits 0 locally with the `docs` extra installed.
- Conditional tests self-skip cleanly: on a machine with neither `ref/` nor the 477 fingerprint,
  `PYTHONPATH= uv run python -m pytest -q tests/test_validation.py` reports skips, not failures.

**Dependencies**
- PHASE-05 (final phase; deck consumes all prior artifacts; docs describe the full CLI).

**Exit Criteria**
- [ ] Full suite + ruff + mypy green with `--extra deck --extra mcp` synced.
- [ ] `mkdocs build --strict` succeeds in CI.
- [ ] Pushing the `v1.11.0` tag produces a GitHub Release with `dist/*.whl` and `dist/*.tar.gz`.
- [ ] `git tag` lists `v1.11.0`; `activeContext.md` reflects completion.

**Phase Risks**
- **RISK-06-01:** kaleido PNG export is flaky headless — the deck builder treats "no PNGs" as a
  valid title-only deck with a warning, never a crash.
- **RISK-06-02:** Conditional tasks silently skipped and forgotten. Mitigation: ASM-008 requires
  a "pending" note in the CHANGELOG entry whenever a conditional task is skipped.

## Gotchas
- **PYTHONPATH pollution (authoring Windows host):** always prefix commands with `PYTHONPATH= `
  (bash) / `$env:PYTHONPATH=''; ` (PowerShell) or pytest collection fails on `pydantic_core`.
  Environmental, not a repo bug; Linux CI unaffected.
- **The golden mini-feeder HC is 0.0 *because of the protection stub*, not physics.** The two
  `== 0.0` literals at `tests/test_golden_mini_feeder.py:56-57` change once and only once, in
  PHASE-01. Every later phase must leave that file untouched.
- **Fault-study placement:** `sweep()`'s flicker check sets every PVSystem `irradiance=0` and
  re-solves before the current fault-study line — an in-place fault study placed after that block
  measures a PV-dead circuit. Place it per ASM-004 or the criterion is silently blind to DER.
- **The uncommitted diff is load-bearing:** committing only `checks.py`'s new default
  (`flag_unknown=False`) without PHASE-01's sweep/golden work makes `n_protection_violations`
  drop to 0 everywhere and breaks the golden. Ship PHASE-01 atomically.
- **Version lives in two files** (`pyproject.toml`, `src/dss_grid/__init__.py`); a mismatch makes
  every `manifest.json`'s `dss_grid_version` lie.
- **Units:** fault currents kA (converted from A in `_collect_fault_currents`); HC CSV carries
  both `"PV penetration (%)"` and `"PV (kW)"` — never interchange; TEA currency USD, VND tariffs
  at `fx_vnd_per_usd` (default 25,000); PVWatts profiles are per-unit of system capacity; load
  profiles kW; interrupting ratings kA.
- **Line endings after PHASE-01:** `.gitattributes` normalizes checkouts to LF. Never "fix"
  hashes by normalizing inside `sha256_file` (DEC-002) — the manifest must describe the bytes
  OpenDSS parsed.
- **Typer naming:** command function `smart_inverter` surfaces as `smart-inverter`; the `runs`
  group is `app.add_typer(...)`, which does NOT appear in `app.registered_commands` — the
  drift-guard test must count groups separately.
- **mypy strictness:** `ignore_missing_imports=false`; every new stub-less import (`mcp.*`,
  `pptx.*`) needs a `[[tool.mypy.overrides]]` entry BEFORE CI runs.
- **No network in tests, ever** (CON-002): REopt fixture-replayed, PVWatts cache-only, MCP tested
  in-process.
- **Lazy imports:** all new CLI commands and tool wrappers import dependencies inside the
  function body — several tests monkeypatch at call time and rely on it.

## Verification Strategy
- **TEST-001 (every phase):** `PYTHONPATH= uv run python -m pytest -q` → `0 failed`.
- **TEST-002 (every phase):** `PYTHONPATH= uv run ruff check src tests` → no output;
  `PYTHONPATH= uv run mypy` → `Success`.
- **TEST-003 (fast tier stays fast):** `PYTHONPATH= uv run python -m pytest -q -m "not slow"` →
  `0 failed` in < 60 s.
- **TEST-004 (PHASE-01 golden discipline):** `git diff HEAD~1 -- tests/test_golden_mini_feeder.py`
  on the PHASE-01 release commit shows only the two HC literals + docstring lines.
- **MANUAL-001 (PHASE-01):** `PYTHONPATH= uv run dss-grid protection tests/fixtures/mini/Master.dss --output-dir runs/protection`
  → `runs/protection/protection.csv` exists; with no ratings sidecar every `Flagged` is `False`.
- **MANUAL-002 (PHASE-01 hash stability):**
  `python -c "import pathlib;print(b'\r' in pathlib.Path('tests/fixtures/mini/Master.dss').read_bytes())"`
  → `False` after renormalization.
- **MANUAL-003 (PHASE-02):** run the `stochastic` CLI twice with `--seed 0` → byte-identical
  printed P10/P50/P90.
- **MANUAL-004 (PHASE-03):** `PYTHONPATH= uv run dss-grid runs list runs` renders; `dss-grid runs
  diff` on two fabricated dirs with equal manifests and different `hc_sg_pct` exits with code 2.
- **MANUAL-005 (PHASE-04):** `PYTHONPATH= uv run dss-grid mcp` starts and blocks on stdio
  (Ctrl-C to exit).
- **MANUAL-006 (PHASE-06):** push tag `v1.11.0` → GitHub Release appears with wheel + sdist.
- **OBS-001 (release train):** after each phase `git tag` shows exactly the ASM-002 sequence so
  far; `CHANGELOG.md` has a dated section per tag; both version files match the tag.

## Risks and Alternatives
- **RISK-001:** The PHASE-01 golden re-capture is the only intended numeric behavior change in
  the whole plan; everything later defaults OFF. Any golden drift in phases 02–06 is a regression
  by definition — investigate, never re-capture again.
- **RISK-002:** Conditional artifacts (477 fingerprint, PVWatts site cache) depend on local-only
  resources; the plan cannot force them. Mitigation: ASM-008 skip-with-note protocol keeps phases
  shippable and the debt visible.
- **RISK-003:** Changing REopt-request-affecting defaults would invalidate user caches. This plan
  deliberately never changes TEA default profiles (PHASE-05 note) — the v1.5.0 profile flags
  remain opt-in.
- **ALT-001:** Normalize line endings inside `sha256_file` instead of `.gitattributes`. Rejected:
  the manifest must attest the exact bytes OpenDSS parsed (DEC-002); checkout normalization fixes
  the root cause.
- **ALT-002:** Build the run registry as a SQLite index instead of scanning JSON. Rejected: the
  corpus is dozens of directories; a scan is instant, dependency-free, and can't drift from the
  files on disk.
- **ALT-003:** Ship MCP before agent parity. Rejected: the MCP server serves the registry; parity
  first means the server is born useful and tested against its full surface.
- **ALT-004:** Fold PHASE-03's report integration into each producing phase. Rejected: one
  integration pass against a stable set of artifact schemas avoids touching
  `reporting/study.py` three times.

## Suggested Next Step
Execute **PHASE-01**. It is the only phase whose starting state is a dirty working tree — verify
the ASM-001 baseline first (`git diff --stat` matches the four listed files), complete
TASK-01-02 onward, and confirm the golden re-capture touches exactly two literals before tagging
`v1.6.0`. Each subsequent phase begins only after the previous phase's exit criteria pass.
