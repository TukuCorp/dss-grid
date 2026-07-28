---
title: "Plan 2 — Locational & Exact Hosting Capacity"
date: "2026-06-16"
status: "complete — place_pv_at_bus/exact_hosting_capacity/locational_hosting_capacity/load_hosting_capacity + write_locational_hca_csv + _fig_hc_map + `dss-grid hca-map` all shipped (commits 5d36d66..22640a3, reports/2026-06-17-plan2-complete.html)."
request: "Deepen dss-grid hosting capacity from one number per feeder into a per-bus/per-section locational HC map with exact (binary-search) thresholds, and add load-side (EV) hosting capacity alongside generation HC."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-06-16_full-grid-report-scope.md"
  - "reports/2026-06-16-full-grid-report-gap-analysis.md"
---

# Plan: Locational & Exact Hosting Capacity

## Objective
Turn HC from a single feeder-level number into the deliverable utilities actually consume: a **per-bus locational HC map** (centralized DER capacity at each candidate bus), an **exact HC value** via binary search instead of a discrete sweep grid, and a **load (EV) hosting-capacity** result mirroring the generation sweep. Depends on Plan 1's complete criteria/scenario layer so each locational result is evaluated against every NREL criterion.

## NREL Framework Reconciliation (2026-06-16)
NREL recommends **fixed-location / iterative (centralized)** analysis for this project because the IP's install location is pre-selected (§1.1.3) — "most similar to an interconnection analysis." So:
- **Lead with the single-point result:** PHASE-01 (exact / binary-search HC at the candidate interconnection point(s)) is the **core NREL-aligned deliverable**. The full per-bus locational map (PHASE-02) is a **value-add**, run only when no point is fixed or to inform broader planning. The locational-map gap is re-rated MEDIUM accordingly.
- All phases stay; the sequencing simply prioritizes single-point exact HC over the network-wide map.

## Context Snapshot
- **Current state:** `hosting_capacity()` returns one float for the whole feeder ([hosting_capacity.py:140](src/dss_grid/hosting_capacity.py)); `_synthesize_pv` injects PV at *every* load bus at once ([hosting_capacity.py:59](src/dss_grid/hosting_capacity.py)); penetration is a discrete list ([cli.py:121](src/dss_grid/cli.py)); only generation (PV) HC exists.
- **Desired state:** A per-bus sweep yields each bus's centralized HC; a binary-search routine returns the exact threshold; a load-side sweep yields EV/load HC; a map-style figure colors buses by HC using `Buscoords.dss` coordinates.
- **Key repo surfaces:** [hosting_capacity.py](src/dss_grid/hosting_capacity.py), [solver.py](src/dss_grid/solver.py) (`solve_all` process pool, `bus_pu_voltages` distances), [reporter.py](src/dss_grid/reporter.py) (`_fig_distance_scatter`), [cli.py](src/dss_grid/cli.py), [discover.py](src/dss_grid/discover.py).
- **Out of scope:** New criteria (Plan 1); the study-grade report document, QSTS, regulator modeling (Plan 3).

## Research Inputs
- `research/2026-06-16_full-grid-report-scope.md` — EPRI DRIVE reports both *distributed* and *centralized/locational* HC; CA ICA publishes a per-section map gated into Rule 21 Screen M (≤90% of available capacity). Justifies per-bus HC + map as the headline deliverable.
- `reports/2026-06-16-full-grid-report-gap-analysis.md` — GAP-05/07/08; reusable assets (`_synthesize_pv` single-bus restriction, `bus_pu_voltages` distances, `_fig_distance_scatter`).

## Assumptions and Constraints
- **ASM-001:** "Candidate buses" = buses with a load or a three-phase primary node; configurable filter to bound runtime.
- **ASM-002:** Binary search assumes monotonic violation onset with penetration at a single bus (true for the steady-state/thermal criteria; documented caveat for non-monotone protection/flicker — fall back to a fine linear scan there).
- **CON-001:** Per-bus × scenario × criteria is the heaviest compute in the project; must reuse the `ProcessPoolExecutor` pattern in `solve_all` ([solver.py:164](src/dss_grid/solver.py)).
- **DEC-001:** One commit + HTML report per phase; ruff + mypy clean; 3.12 venv.
- **CON-002:** Depends on Plan 1 — locational HC calls the unified all-criteria evaluator; do not start until Plan 1 PHASE-04 is merged.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Single-bus DER placement + binary-search exact HC | Plan 1 complete | `place_pv_at_bus`, `exact_hosting_capacity` (bisection) |
| PHASE-02 | Per-bus locational HC sweep (parallel) | PHASE-01 | `locational_hosting_capacity` → per-bus HC table CSV |
| PHASE-03 | Load (EV) hosting capacity | PHASE-01 | `_synthesize_load`, load-side sweep, undervoltage/thermal binding |
| PHASE-04 | Locational HC map figure + CLI | PHASE-02..03 | `_fig_hc_map`, `dss-grid hca-map` command |

## Detailed Phases

### PHASE-01 - Single-Bus Placement + Exact (Binary-Search) HC
**Goal**
Place DER at one chosen bus and find the exact maximum violation-free size via bisection.

**Tasks**
- [x] TASK-01-01: Refactor `_synthesize_pv` ([hosting_capacity.py:59](src/dss_grid/hosting_capacity.py)) to expose `place_pv_at_bus(dss, bus, kva, kv, phases)` that adds a single PVSystem at one bus (the existing all-bus loop becomes a caller).
- [x] TASK-01-02: Add `exact_hosting_capacity(master_file, bus, *, lo=0, hi, tol_kva, evaluate)` performing bisection on DER size at `bus`, where `evaluate` is Plan 1's all-criteria/all-scenario checker; return the largest size with zero violations.
- [x] TASK-01-03: Add a non-monotone guard: if a coarse scan shows violations clearing then reappearing, fall back to fine linear scan and record the caveat.
- [x] TASK-01-04: Tests with a fake `dss` whose violation onset is a known function of size → bisection converges to the threshold within tol.

**Files / Surfaces**
- `src/dss_grid/hosting_capacity.py` — `place_pv_at_bus`, `exact_hosting_capacity`.

**Dependencies**
- Plan 1 (the unified all-criteria evaluator and scenario loop).

**Exit Criteria**
- [ ] `exact_hosting_capacity` returns a value matching a hand-computed threshold on the mini fixture (`tests/fixtures/mini`).
- [ ] Non-monotone fallback exercised by a test; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-01-01:** Bisection mis-converges if violation onset is non-monotone. Mitigation: the coarse-scan guard (TASK-01-03).

### PHASE-02 - Per-Bus Locational HC Sweep
**Goal**
Compute centralized HC at every candidate bus and emit a per-bus HC table.

**Tasks**
- [x] TASK-02-01: Add `locational_hosting_capacity(master_file, buses=None, max_workers=None)` iterating candidate buses, calling `exact_hosting_capacity` per bus, parallelized with the `ProcessPoolExecutor` pattern from `solve_all` ([solver.py:164](src/dss_grid/solver.py)).
- [x] TASK-02-02: Candidate-bus selection helper (load buses / primary nodes) with a config filter.
- [x] TASK-02-03: `write_locational_hca_csv(run_dir, results)` in [reporter.py](src/dss_grid/reporter.py): columns `bus, distance_km, x, y, hc_kva, binding_criterion`; pull `distance`/coords from `bus_pu_voltages` + `Buscoords.dss`.
- [x] TASK-02-04: Tests on the mini fixture: per-bus HC table has one row per candidate bus, values bounded by the feeder-level HC.

**Files / Surfaces**
- `src/dss_grid/hosting_capacity.py` — `locational_hosting_capacity`.
- `src/dss_grid/reporter.py` — `write_locational_hca_csv`.

**Dependencies**
- PHASE-01.

**Exit Criteria**
- [ ] Per-bus HC CSV generated for 475 with one row per candidate bus and a binding criterion each.
- [ ] Parallel run completes; tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-02-01:** Runtime O(buses × bisection-steps × scenarios). Mitigation: process pool + bisection (few solves/bus) + candidate filter.

### PHASE-03 - Load (EV) Hosting Capacity
**Goal**
Mirror the generation sweep for load growth, bound by undervoltage and thermal overload.

**Tasks**
- [x] TASK-03-01: Add `_synthesize_load(dss, factor)` mirroring `_synthesize_pv` ([hosting_capacity.py:59](src/dss_grid/hosting_capacity.py)) — add incremental load at each candidate bus.
- [x] TASK-03-02: Add `load_sweep` / `load_hosting_capacity` reusing the scenario+criteria machinery; binding criteria are undervoltage ([checks.py:17](src/dss_grid/checks.py)) and thermal ([checks.py:44,87](src/dss_grid/checks.py)).
- [x] TASK-03-03: Tests: increasing load drives undervoltage/thermal violations and a finite load HC on the mini fixture.

**Files / Surfaces**
- `src/dss_grid/hosting_capacity.py` — `_synthesize_load`, `load_hosting_capacity`.

**Dependencies**
- PHASE-01 (placement + evaluator reuse).

**Exit Criteria**
- [ ] `load_hosting_capacity` returns a finite kVA bound by undervoltage/thermal on 475.
- [ ] Tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-03-01:** Load HC most relevant at peak (not min-load) — opposite envelope from PV. Mitigation: select the binding scenario per HC type (PV→min-load, load→peak).

### PHASE-04 - Locational HC Map Figure + CLI
**Goal**
Visualize per-bus HC as a map and expose it via the CLI.

**Tasks**
- [x] TASK-04-01: Add `_fig_hc_map(df)` to [reporter.py](src/dss_grid/reporter.py) — scatter on `x,y` (or distance fallback) colored by `hc_kva`; extend `_fig_distance_scatter` styling.
- [x] TASK-04-02: Wire the map into `write_html_report` ([reporter.py:349](src/dss_grid/reporter.py)) and `write_chart_pngs` ([reporter.py:401](src/dss_grid/reporter.py)) when a locational CSV is present.
- [x] TASK-04-03: Add `dss-grid hca-map <master_file>` command to [cli.py](src/dss_grid/cli.py) running `locational_hosting_capacity` + writing CSV/figure.
- [x] TASK-04-04: Generate the 475 locational map; record in `activeContext.md` + phase HTML report.

**Files / Surfaces**
- `src/dss_grid/reporter.py`, `src/dss_grid/cli.py`.

**Dependencies**
- PHASE-02, PHASE-03.

**Exit Criteria**
- [ ] `dss-grid hca-map ref/.../475/Master.dss` writes a per-bus CSV + an HC map figure.
- [ ] Map renders in HTML and as a PNG; tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-04-01:** Some buses lack coords in `Buscoords.dss`. Mitigation: fall back to electrical distance on the x-axis; flag missing coords.

## Verification Strategy
- **TEST-001:** `pytest -q` — new bisection, locational, and load-HC tests on `tests/fixtures/mini` plus existing suite green.
- **TEST-002:** `ruff check . && mypy src` clean.
- **MANUAL-001:** `dss-grid hca-map` on 475 — confirm per-bus HC varies with distance and the map renders.
- **OBS-001:** Per-phase HTML report + single commit.

## Risks and Alternatives
- **RISK-001:** Per-bus compute dominates total project runtime. Mitigation: process pool + bisection + candidate filter; document expected runtime.
- **ALT-001:** Stochastic Monte-Carlo siting instead of deterministic per-bus. Rejected for now — heavier and not required for a deterministic study-grade report (research brief ranks it a later rigor tier).

## Grill Me
1. **Q-001:** Which buses are "candidates" for locational HC — all primary buses, load buses only, or a sampled subset?
   - **Recommended default:** Load buses + three-phase primary nodes, with a config cap on count to bound runtime.
   - **Why this matters:** Sets compute cost and map density.
   - **If answered differently:** A full-bus sweep increases fidelity and runtime; a sampled subset trades resolution for speed.
2. **Q-002:** Should locational HC and the map be produced per-feeder, or aggregated across all discovered feeders into one network map?
   - **Recommended default:** Per-feeder first (475, 477); aggregation is a later add using `discover.find_feeders`.
   - **Why this matters:** Affects the figure surface and CLI shape.
   - **If answered differently:** A network-wide map requires merging coordinate frames across feeders.

## Suggested Next Step
Complete Plan 1 first. Then answer the Grill Me questions and execute PHASE-01.
