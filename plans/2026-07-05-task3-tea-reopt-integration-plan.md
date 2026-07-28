---
title: "Task 3 TEA via REopt API + Far-Case Private Wire"
date: "2026-07-05"
status: "complete — reopt_client.py, tea.py (scenarios, recompute, breakeven sweep, tornado), tea_defaults.yaml, far-case Thevenin private wire, TEA report/deck/agent integration all shipped (commits 41b8f3b, 2837f46); only TASK-05-07's runs/tea-final/ artifact is unverifiable (runs/ is gitignored)."
request: "task3-tea-reopt-integration (from /brainstorm: take this repo to the next level)"
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-05_task3-tea-reopt-integration-brainstorm.md"
  - "research/2026-06-16_full-grid-report-scope.md"
---

# Plan: Task 3 TEA via REopt API + Far-Case Private Wire

## Objective
Build NREL Task 3 — the capacity-expansion / techno-economic analysis — as a `dss-grid tea` command driven by the hosted NREL REopt API, producing study-grade NPV/LCOE/IRR/payback/bill-savings results for a four-scenario matrix (EVN baseline, park-level rooftop PV+BESS, private-wire near case, private-wire far case) plus a breakeven-distance sweep, integrated into STUDY_REPORT.md, the deck, and agent narration. Along the way, replace the far-case `NotImplementedError` stub in `private_wire.py` with a lumped 110 kV source equivalent, and refresh the stale `activeContext.md`. This completes the three-task NREL/UDICO replication scope (Tasks 1 and 2 are done).

## Context Snapshot
- **Current state:** `src/dss_grid/` (~4,600 LOC, 13 Typer commands, ~153 tests, ruff+mypy-clean CI on Py 3.11/3.12) has no economics module. HCA (`hosting_capacity.py`) yields feeder-level and per-bus MW caps; `private_wire.py` builds the near-case 22 kV line and bisection-sizes a BESS under a no-export constraint, but `scenario='far'` raises `NotImplementedError` (line ~129). QSTS uses 24-step synthetic shapes. `reporter.py` (1,448 LOC) renders CSVs, Plotly HTML, `STUDY_REPORT.md`, and deck PNGs from `runs/<name>/`. The superseded draft `plans/2026-06-16-capacity-expansion-tea-plan.md` sketched a REopt bridge; this plan replaces it with the decisions resolved in the 2026-07-05 brainstorm. `activeContext.md` is stale (predates Plans 1–4 completion).
- **Desired state:** `reopt_client.py` (submit/poll/cache/fixture-replay against the REopt v3 stable API) + `tea.py` (scenario assembly, wire-capex adder, metrics extraction, sweeps, internal cashflow recompute) + `TEAConfig` in `config.py`, a cited `tea_defaults.yaml` of Vietnam financial inputs, a `tea` CLI command, TEA sections/figures in reports and deck, TEA narration in `agent.py`, working far-case private wire, and a refreshed `activeContext.md`.
- **Key repo surfaces:** `src/dss_grid/config.py`, `src/dss_grid/cli.py`, `src/dss_grid/private_wire.py`, `src/dss_grid/reporter.py`, `src/dss_grid/agent.py`, new `src/dss_grid/tea.py` + `src/dss_grid/reopt_client.py` + `src/dss_grid/data/tea_defaults.yaml`, `pyproject.toml` (new `[tea]` extra), `tests/`, `runs/<name>/`, `present/`, `activeContext.md`.
- **Out of scope:** Real measured timeseries ingestion; third-party PPA/ESCO financing and DPPA contract-price modeling; Monte Carlo; web UI; DER-siting optimization; unbalanced cross-check; per-tenant TEA; hard numeric parity with NREL's draft (follow-up once their numbers exist); key-gated live API tests in CI.

## Research Inputs
- `research/2026-07-05_task3-tea-reopt-integration-brainstorm.md` — governs everything: 34 resolved decisions (DEC-001…DEC-034) fixing the engine (hosted REopt API), test strategy (recorded fixtures), scenario matrix, sizing authority (REopt within HCA caps), VN inputs (cited defaults + overrides), TOU tariff, currency, taxes (VN CIT levelized for REopt, exact schedule in recompute), module layout, CLI/config shape, far-case design (lumped 110 kV Thevenin), sequencing, and tolerances (±2% warn / ±5% fail).
- `research/2026-06-16_full-grid-report-scope.md` — NREL §1.6 framing: the headline deliverable is the private-wire breakeven ("build the wire above/below $X or beyond N km"); CADET is unreleased so a single-site REopt approximation is the honest open path (document the fidelity gap).

## Assumptions and Constraints
- **ASM-001:** The hosted REopt API (v3 stable, developer.nrel.gov, free `NREL_API_KEY`) accepts Vietnam lat/lon with custom tariffs; if its internal PV model can't resolve the site, explicit PVWatts/NSRDB-derived 8760 PV profiles are supplied instead (NSRDB/Himawari covers KCN Nhon Trach).
- **ASM-002:** O&M, PV degradation (~0.5%/yr), BESS efficiency/replacement-year defaults come from cited regional references gathered in the PHASE-01 research pass — not interrogated per-value.
- **ASM-003:** EVN 22 kV industrial TOU prices and the DPPA decree framework are publicly documentable; exact tenant contracts are unnecessary at park-level aggregation.
- **CON-001:** CI stays offline — no REopt calls in GitHub Actions; every CI-path test replays recorded JSON fixtures. Fixtures must derive from the synthetic mini feeder or be scrubbed of partner data (`ref/` stays gitignored).
- **CON-002:** Python 3.11–3.12, hatchling, ruff+mypy clean, flat-module convention (no subpackages). New HTTP dependency gated behind a `[tea]` extra in `pyproject.toml`.
- **CON-003:** REopt solves take ~1–5 min and the API is rate-limited → caching + concurrent submit/poll are mandatory; distance sweep defaults to ~8–12 points.
- **CON-004:** REopt accepts only a constant tax rate → VN CIT incentives are levelized to an NPV-equivalent constant rate for REopt; the internal recompute models the exact year-by-year holiday/reduction schedule and is the authoritative reported number (DEC-026/027).
- **DEC-001:** Engine is the hosted REopt API exclusively; no REopt.jl/Julia, no PySAM backend (brainstorm DEC-004; supersedes the 2026-06-16 draft plan's open Q-001).
- **DEC-002:** REopt optimizes sizes with grid physics as constraints: HCA feeder cap as `max_kw`, bisection BESS size as floor, `can_export`/export limit = 0 for no-backfeed (DEC-007/013).
- **DEC-003:** USD internally at a pinned, run-meta-recorded FX rate; dual USD/VND display for tariff-derived report figures (DEC-011).
- **DEC-004:** Data handoff is file-based: `tea --from-run <dir>` parses existing HCA/private-wire run CSVs + `run_meta.json`; TEA writes to its own `runs/<name>/` like every other command (DEC-019/020).
- **DEC-005:** Far case = new 22 kV bay at the 110/22 kV substation modeled as a Thevenin source equivalent (config-overridable short-circuit MVA + X/R); it gets a full TEA scenario including the distance sweep with a substation-interconnection cost adder (DEC-029/030).

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | TEA foundation: REopt client, TEAConfig, cited VN defaults, 8760 synthesis | None | `reopt_client.py`, `TEAConfig`, `data/tea_defaults.yaml`, profile builder, fixtures |
| PHASE-02 | Core scenarios + guard: baseline & rooftop TEA, cashflow recompute, `tea` CLI | PHASE-01 | `tea.py` scenarios, recompute validator, `dss-grid tea`, TEA CSVs |
| PHASE-03 | Private-wire economics: wire capex model, near-case TEA, breakeven-distance sweep | PHASE-02 | $/km model, sweep results, NPV-vs-km curve data |
| PHASE-04 | Far-case private wire: lumped 110 kV equivalent + far-case TEA scenario | PHASE-03 | Working `scenario='far'`, far-case grid checks + TEA |
| PHASE-05 | Polish: tornado sensitivity, report/deck/agent integration, activeContext refresh | PHASE-04 | Tornado chart, STUDY_REPORT TEA section, deck slides, TEA narration |

## Detailed Phases

### PHASE-01 - TEA Foundation (client, config, defaults, profiles)
**Goal**
Everything the scenarios need but no economics yet: a tested REopt API client with caching and fixture replay, the `TEAConfig` model, a cited Vietnam defaults file, and the 24-step→8760 profile synthesizer.

**Tasks**
- [x] TASK-01-01: Research pass → `src/dss_grid/data/tea_defaults.yaml`: EVN 22 kV industrial 3-period TOU tariff (VND, with decision/vintage cited), pinned VND/USD rate (source + date), PV/BESS capex & O&M (regional cited), discount rate (~10%), tariff escalation, VN CIT schedule (20% standard; renewables holiday/reduction years), PV degradation, BESS replacement year, 22 kV overhead line $/km, substation-bay interconnection cost. Every entry carries a `source:` URL/citation comment.
- [x] TASK-01-02: Add `TEAConfig` to `src/dss_grid/config.py` mirroring `PrivateWireConfig`: financial params defaulting from `tea_defaults.yaml`, `analysis_years: int = 25`, tariff schedule, FX rate, sweep ranges, scenario selection; loader helper that merges YAML defaults with overrides.
- [x] TASK-01-03: Write `src/dss_grid/reopt_client.py`: build request → SHA-hash → check disk cache (`<output_dir>/reopt_cache/<hash>.json`) → else POST to REopt v3 stable (`NREL_API_KEY` env var), poll `run_uuid` until optimal/error, store response in cache. Concurrent submit+poll for batches with a rich progress display (mirror the `solver.py` multi-feeder orchestration spirit). Fixture-replay mode: when no key is set, cache hits are served and cache misses raise a clear error naming the missing fixture.
- [x] TASK-01-04: Add `build_8760_profiles()` (in `tea.py` or a small helper section of it): tile the existing 24-step load/PV shapes into 8760 with weekday/weekend structure and monthly PV scaling for the site lat/lon; unit-tested for length, energy conservation vs the 24-step base, and non-negativity.
- [x] TASK-01-05: Add `tea = ["httpx"]` extra to `pyproject.toml` (plus anything the client needs); keep core install REopt-free.
- [x] TASK-01-06: Tests: client cache round-trip (fake transport, no network), hash stability, fixture-replay error path, TEAConfig defaults/override merge, 8760 builder. Record the first real fixtures later in PHASE-02 when scenarios exist.

**Files / Surfaces**
- `src/dss_grid/reopt_client.py` — new.
- `src/dss_grid/config.py` — add `TEAConfig` + defaults loader.
- `src/dss_grid/data/tea_defaults.yaml` — new, cited VN inputs (ship inside the package so hatchling includes it).
- `pyproject.toml` — `[tea]` extra.
- `tests/test_tea_client.py`, `tests/test_tea_config.py` — new.

**Dependencies**
- None (external: a free `NREL_API_KEY` from developer.nrel.gov for local fixture recording — not needed for CI).

**Exit Criteria**
- [ ] `pytest -q` green offline; `ruff check . && mypy src` clean.
- [ ] `tea_defaults.yaml` exists with a citation on every value; TEAConfig loads and overrides it.
- [ ] Client demonstrably caches: second identical request performs zero HTTP calls (asserted via fake transport).

**Phase Risks**
- **RISK-01-01:** REopt API may reject non-US lat/lon or URDB-less custom tariffs. Mitigation: TASK-01-03 includes one manual live probe with a Vietnam location + custom `ElectricTariff.tou_energy_rates_per_kwh`-style input before the interface hardens; if PV modeling fails for the site, switch to supplying explicit `production_factor_series` (ASM-001).
- **RISK-01-02:** VN tariff/capex research stalls on sourcing. Mitigation: regional SEA benchmarks as clearly-labeled placeholders; Grill Me Q-001 pins the authoritative vintage.

### PHASE-02 - Core Scenarios + Validation Guard (baseline, rooftop, CLI)
**Goal**
First real economics: the EVN grid-only baseline and the park-level rooftop PV+BESS scenario run end-to-end through REopt, guarded by an independent cashflow recompute, exposed via `dss-grid tea`.

**Tasks**
- [x] TASK-02-01: `tea.py` scenario builders: `build_baseline_scenario(cfg, profiles)` (no techs, tariff only) and `build_rooftop_scenario(cfg, profiles, hca_caps)` — REopt JSON with full TOU tariff, `PV.max_kw` = feeder HCA cap, BESS enabled, `can_export`=off, levelized CIT rate, USD conversion at the pinned rate.
- [x] TASK-02-02: `--from-run` ingestion: parse an HCA run dir (`runs/<name>/` CSVs + `run_meta.json`) to extract the feeder-level cap (and later, private-wire results); explicit config values override parsed ones only if set.
- [x] TASK-02-03: `TEAResult` dataclass + `extract_metrics()`: NPV, LCOE, IRR, simple payback, year-1 bill savings & fraction (vs baseline), optimal sizes, dispatch summary. IRR/payback computed from the recompute cashflow (REopt does not return IRR for direct ownership).
- [x] TASK-02-04: Internal cashflow recompute (`recompute_cashflow()` in `tea.py`): year-by-year cashflow from REopt's returned dispatch + our TOU tariff + exact VN CIT schedule (holiday → 50% → full); assert NPV/LCOE within ±2% of REopt's reported values (warn) / ±5% (fail). This is the authoritative reported number per DEC-027.
- [x] TASK-02-05: `tea` command in `cli.py`: `dss-grid tea MASTER_FILE --scenario baseline|rooftop|private-wire|far|all --from-run DIR --output-dir runs/tea [--sweep-distance]` — writes `tea_results.csv`, `tea_cashflow.csv`, `run_meta.json` in the established pattern.
- [x] TASK-02-06: Record real REopt fixtures for baseline + rooftop on the mini feeder (scrubbed); commit under `tests/fixtures/reopt/`.
- [x] TASK-02-07: Tests: scenario-builder assembly (caps, no-export, TOU mapping, tax rate — pure JSON assertions, no API), fixture-replay E2E for both scenarios, recompute vs hand-computed toy cashflow (spreadsheet-verified constants in the test), tolerance-guard trip test, CLI smoke via `CliRunner`.

**Files / Surfaces**
- `src/dss_grid/tea.py` — new (scenarios, metrics, recompute).
- `src/dss_grid/cli.py` — new `tea` command.
- `tests/fixtures/reopt/*.json` — recorded fixtures.
- `tests/test_tea_scenarios.py`, `tests/test_tea_cashflow.py`, `tests/test_tea_cli.py` — new.

**Dependencies**
- PHASE-01 (client, config, profiles). One live recording session with `NREL_API_KEY`.

**Exit Criteria**
- [ ] `dss-grid tea <mini master> --scenario rooftop --from-run <hca run>` produces `tea_results.csv` with all five metrics, offline from fixtures.
- [ ] Recompute agrees with REopt within ±2% on the recorded fixtures; toy-case unit tests pin the finance math.
- [ ] Suite green offline; ruff+mypy clean.

**Phase Risks**
- **RISK-02-01:** Recompute can't hit ±2% because REopt's internal conventions (mid-year discounting, degradation stacking) differ. Mitigation: tolerance is warn-at-2/fail-at-5 by design; document any persistent gap's cause in the run meta rather than chasing exact parity.
- **RISK-02-02:** REopt's optimum sits at a cap boundary making results insensitive to economics (cap too tight on mini feeder). Mitigation: fixture scenarios sized so the unconstrained optimum is interior for at least one test case.

### PHASE-03 - Private-Wire Economics + Breakeven-Distance Sweep
**Goal**
NREL's §1.6 headline: near-case private-wire economics with wire capex, and the NPV-vs-distance curve whose zero-crossing is the breakeven length.

**Tasks**
- [x] TASK-03-01: Wire capex model in `tea.py`: `wire_capex_usd(length_km, cfg)` = $/km × length (+ fixed termination cost), values from `tea_defaults.yaml`, injected into REopt as a project capital-cost adder; documented and config-overridable.
- [x] TASK-03-02: `build_private_wire_scenario(cfg, profiles, pw_run)`: PV size from the private-wire run, BESS floor = bisection result (`Storage.min_kw/min_kwh`), no-export, wire capex adder; `--from-run` accepts a Plan 4 run dir.
- [x] TASK-03-03: `breakeven_distance_sweep()`: ~8–12 distance points (configurable range in TEAConfig), one REopt call each (cached, submitted concurrently), producing `tea_sweep.csv` (distance, wire capex, NPV, LCOE); zero-crossing interpolated and recorded in run meta as `breakeven_km`.
- [x] TASK-03-04: Fixtures + tests: assembly tests for the wire adder and BESS floor, fixture-replay E2E for one near-case run and a 3-point mini sweep, unit test for the crossing interpolation (including no-crossing edge cases: always-positive / always-negative NPV).

**Files / Surfaces**
- `src/dss_grid/tea.py` — wire model, scenario, sweep.
- `src/dss_grid/cli.py` — wire flags (`--sweep-distance`, range overrides).
- `tests/fixtures/reopt/`, `tests/test_tea_private_wire.py` — new.

**Dependencies**
- PHASE-02; an existing Plan 4 near-case run dir (e.g. `runs/plan4-final`) for real-feeder use.

**Exit Criteria**
- [ ] `dss-grid tea ... --scenario private-wire --sweep-distance` yields `tea_sweep.csv` + `breakeven_km` (or an explicit "no crossing in range" marker) offline from fixtures.
- [ ] Sweep re-run with warm cache performs zero HTTP calls.

**Phase Risks**
- **RISK-03-01:** REopt has no first-class "custom capex adder" field; mapping wire cost into its cost structure (e.g., PV installed-cost adjustment or offgrid/other capex fields) may distort per-kW economics. Mitigation: prefer a fixed-cost field if the schema offers one; otherwise apply wire capex outside REopt in the recompute/NPV assembly (dispatch unaffected by a fixed cost, so this is exact) and document that path.

### PHASE-04 - Far-Case Private Wire (grid + TEA)
**Goal**
Replace the `NotImplementedError` at `private_wire.py:129` with a lumped 110 kV Thevenin-equivalent far case, run the standard grid-impact checks, and add it to the TEA matrix.

**Tasks**
- [x] TASK-04-01: Extend `PrivateWireConfig` with far-case fields: `substation_sc_mva: float`, `substation_xr_ratio: float` (defaults per Grill Me Q-002), and implement `_build_far_private_wire()`: new 22 kV bus fed by a Vsource/equivalent with those parameters, private wire from that bay to the remote PV+BESS, POC coupling per the original Plan 4 intent.
- [x] TASK-04-02: Wire `scenario='far'` through `build_private_wire()`, the `private-wire` CLI command, and `size_bess_for_constraints()`/`check_backfeed` so far-case runs produce the same CSV shapes as near-case runs.
- [x] TASK-04-03: `build_far_scenario()` in `tea.py`: near-case economics + substation-bay interconnection cost adder; include far case in the distance sweep (its curve uses the far cost structure).
- [x] TASK-04-04: Tests: far-case builder on the mini feeder (elements created, solvable, checks run), far-vs-near voltage-stiffness sanity (stiffer source → smaller voltage deviation at the remote bus), TEA far-scenario assembly + fixture-replay E2E.

**Files / Surfaces**
- `src/dss_grid/private_wire.py` — implement far case, remove the stub.
- `src/dss_grid/config.py` — far-case fields on `PrivateWireConfig`.
- `src/dss_grid/cli.py` — accept `--scenario far` on `private-wire`; `tea --scenario far`.
- `src/dss_grid/tea.py` — far scenario.
- `tests/test_private_wire_far.py`, `tests/test_tea_far.py` — new.

**Dependencies**
- PHASE-03 (TEA machinery); independent of it for the grid-side work, so grid tasks can start earlier if convenient.

**Exit Criteria**
- [ ] `dss-grid private-wire <mini master> --scenario far ...` runs checks and writes standard CSVs; no `NotImplementedError` remains in the module.
- [ ] `dss-grid tea ... --scenario far` produces metrics offline from fixtures.

**Phase Risks**
- **RISK-04-01:** Assumed short-circuit parameters could flip which criterion binds. Mitigation: parameters are config fields flagged "assumed" in run meta and report; Grill Me Q-002 requests real values; sensitivity to SC MVA can ride the tornado if it proves decisive.

### PHASE-05 - Sensitivity, Reporting, Deck, Agent, Hygiene
**Goal**
Make the TEA study-grade and visible: tornado sensitivity, STUDY_REPORT/HTML/PNG integration, deck slides, agent narration, and the `activeContext.md` refresh.

**Tasks**
- [x] TASK-05-01: `tornado_sensitivity()` in `tea.py`: one-at-a-time ± ranges (from TEAConfig) over tariff escalation, PV capex, BESS capex, discount rate, FX rate; one cached REopt call per variation; writes `tea_tornado.csv`.
- [x] TASK-05-02: Reporter figures: `_fig_tea_metrics()` (scenario comparison bars), `_fig_breakeven_distance()` (NPV vs km with zero-crossing annotation), `_fig_tea_tornado()`, `_fig_tea_dispatch_day()` (one representative day from REopt dispatch); wire into `write_html_report()`, `write_chart_pngs()`, and the CSV readers in `_read_run_csvs()`.
- [x] TASK-05-03: STUDY_REPORT TEA section in `write_study_report()`: metrics table (USD with VND-equivalents for tariff-derived figures), assumptions table sourced from `tea_defaults.yaml` citations, breakeven statement, explicit fidelity note (single-site REopt approximation vs CADET network optimization; pre-existing template stubs replaced with real content).
- [x] TASK-05-04: `agent.py`: extend the deterministic narration plan (and LLM path) to summarize TEA results when TEA CSVs are present in the run dir.
- [x] TASK-05-05: Regenerate the deck under `present/` including the new TEA PNGs (breakeven curve + tornado + metrics comparison slides).
- [x] TASK-05-06: Rewrite `activeContext.md`: Plans 1–4 complete (per git log), this plan active, review/results section per the project's task-management convention.
- [ ] TASK-05-07: Full-matrix run on the real 475 feeder (`--scenario all --sweep-distance` from `runs/plan3-final`/`plan4-final` inputs) → `runs/tea-final/`; verify report renders end-to-end.

**Files / Surfaces**
- `src/dss_grid/tea.py`, `src/dss_grid/reporter.py`, `src/dss_grid/agent.py` — extensions.
- `present/` — regenerated deck; `activeContext.md` — refresh.
- `tests/test_tea_tornado.py`, `tests/test_reporter_tea.py` — new; extend existing agent tests.

**Dependencies**
- PHASE-04 (full scenario matrix). Live API access for the real-feeder final run.

**Exit Criteria**
- [ ] `runs/tea-final/` contains `STUDY_REPORT.md` + `report.html` + PNGs covering all scenarios, tornado, and breakeven curve; deck regenerated.
- [ ] `activeContext.md` accurately reflects repo state.
- [ ] Full suite green offline; ruff+mypy clean.

**Phase Risks**
- **RISK-05-01:** Tornado (~10 runs) + sweep (~12) + scenarios (~4) approach API rate limits in one session. Mitigation: cache means only new points hit the API; stagger submissions; the client honors 429 backoff.

## Verification Strategy
- **TEST-001:** `pytest -q` offline (CI path): client cache/fixture tests, scenario-assembly assertions, fixture-replay E2E per scenario type, recompute toy-case units, sweep interpolation edge cases, far-case builder tests, CLI smoke.
- **TEST-002:** `ruff check . && mypy src` clean on 3.11 and 3.12 (existing CI workflow, `[tea]` extra installed in the test matrix).
- **TEST-003:** Recompute guard: every REopt result asserted within ±2% (warn) / ±5% (fail) NPV/LCOE — runs automatically inside `tea` execution, not only in tests.
- **MANUAL-001:** One live-API probe early in PHASE-01 (Vietnam lat/lon + custom TOU) to de-risk ASM-001 before the interface hardens.
- **MANUAL-002:** Spreadsheet hand-check of one full cashflow (rooftop base case) against `tea_cashflow.csv`; keep the spreadsheet values as the toy-case test constants.
- **MANUAL-003:** PHASE-05 full-matrix run on feeder 475; read STUDY_REPORT TEA section for coherence, units, and dual-currency display.
- **OBS-001:** Per-phase commit + HTML phase report (existing project convention); `run_meta.json` records FX rate, tariff vintage, fixture-vs-live provenance, and cache hit counts for reproducibility.

## Risks and Alternatives
- **RISK-001:** REopt API schema drift breaks recorded fixtures silently (no live CI test by DEC-025). Mitigation: pin the API version in the client; re-record fixtures whenever the client changes; document a manual `--refresh-fixtures` recording procedure.
- **RISK-002:** Single-site REopt is not CADET's network capacity-expansion — results could be misread as network-optimal. Mitigation: explicit fidelity note in the report (TASK-05-03); grid feasibility enforced via HCA caps, which is the defensible coupling.
- **RISK-003:** VN financial inputs dominate result credibility. Mitigation: citation-per-value defaults file, tornado shows driver sensitivity, Grill Me Q-001 pins vintages.
- **ALT-001:** Local REopt.jl / `Downloads/reopt-pysam/` checkout — rejected (Julia toolchain weight, drift from NREL's own hosted path; brainstorm DEC-004 supersedes the old draft plan).
- **ALT-002:** Homegrown TEA engine — rejected as engine; survives as the slim validation recompute (DEC-022).
- **ALT-003:** Fixed sizes from the grid study without economic sizing — rejected; REopt-within-caps explores smaller-but-more-profitable builds (DEC-007).

## Grill Me
1. **Q-001:** Which EVN retail tariff decision (vintage/year) and which VND/USD rate should be pinned as the citable baseline in `tea_defaults.yaml`?
   - **Recommended default:** Latest published EVN tariff decision at build time; State Bank of Vietnam central rate on the recording date; both cited with URLs.
   - **Why this matters:** Every economic output scales with these; NREL cross-checks fail if vintages differ.
   - **If answered differently:** Swap the YAML values and re-run — architecture unchanged, fixtures re-recorded.
2. **Q-002:** Far-case substation: what short-circuit MVA and X/R should the lumped 110 kV equivalent default to absent UDICO data?
   - **Recommended default:** ~250–500 MVA fault level, X/R ≈ 8–10 (typical VN 110/22 kV), flagged "assumed" in report + run meta.
   - **Why this matters:** Sets voltage stiffness at the far POC → which criterion binds in PHASE-04 checks.
   - **If answered differently:** Config-field change only; re-run far-case checks and TEA.
3. **Q-003:** Does NREL's Task 3 framing include grid-upgrade-deferral value or a utility capacity-expansion comparison beyond DER-vs-tariff economics?
   - **Recommended default:** Ship DER-vs-baseline now; add deferral valuation only if NREL's draft includes it.
   - **Why this matters:** Could add a scenario class and new inputs (upgrade costs, load-growth trajectory).
   - **If answered differently:** New post-PHASE-05 phase; current architecture (scenario builders + recompute) accommodates it without rework.

## Suggested Next Step
Answer the Grill Me questions (or accept the defaults), get a free `NREL_API_KEY` from developer.nrel.gov, then begin PHASE-01 — starting with MANUAL-001, the live Vietnam-location API probe, since it de-risks the whole integration.
