---
title: "Plan 4 — Private Wire (DPPA) Grid-Impact Analysis & BESS Sizing"
date: "2026-06-16"
status: "complete — place_bess_at_bus, private_wire.build_private_wire, check_backfeed, size_bess_for_constraints and `dss-grid private-wire` all shipped (commits eaf6aef..25b1819, reports/2026-06-18-plan4-final-report.md)."
request: "Implement NREL Task 2 (Vietnam Industrial Park Energy Assessments §1.4-1.7): model a new 22 kV private wire connecting the UDICO IP feeder to a nearby solar+BESS farm, assess the feeder grid impact, size the battery, and enforce Vietnam/EVN's no-back-feed constraint."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-06-16_full-grid-report-scope.md"
  - "reports/2026-06-16-full-grid-report-gap-analysis.md"
---

# Plan: Private Wire (DPPA) Grid-Impact Analysis & BESS Sizing

## Objective
Realize the **second NREL task** the original gap/plan pipeline missed: analyze connecting the IP feeder to a nearby solar-plus-BESS facility via a new **22 kV private wire** (enabled by Vietnam's DPPA decree for 22 kV loads consuming ≥220 MWh/month). Model the new line + remote source in OpenDSS, run the hosting-capacity/grid-impact checks from Plans 1–2 on the augmented circuit, **size the BESS** to keep the feeder within limits, and enforce the **no-back-feed constraint** (renewable generation must never exceed IP load unless EVN permits export).

## Context Snapshot
- **Current state:** `dss-grid` models the existing IP feeder only (475/477). No storage element handling (HC sweep is PV-only, [hosting_capacity.py:59](src/dss_grid/hosting_capacity.py)); no facility for adding a private line + remote generation; no back-feed constraint (Plan 1 adds the reverse-flow *check*, this plan adds the *constraint logic + mitigation*).
- **Desired state:** A configurable "private-wire scenario" augments the OpenDSS model with a new 22 kV line and a remote solar+BESS source; the grid-impact checks run on it; a BESS-sizing routine finds the smallest battery that holds the feeder within criteria and prevents back-feed; results feed the report.
- **Key repo surfaces:** [solver.py](src/dss_grid/solver.py) (`_command`, `analyze_snapshot`), [checks.py](src/dss_grid/checks.py) (criteria), [hosting_capacity.py](src/dss_grid/hosting_capacity.py) (sweep/sizing patterns), [config.py](src/dss_grid/config.py), [cli.py](src/dss_grid/cli.py). Reference: `ref/.../Storage.dss` (a SMART-DS sample storage element) and NREL §1.4–1.7.
- **Out of scope:** The financial "is it worth it" question — that is Plan 5 (capacity expansion). This plan answers the *engineering* feasibility + sizing.

## Research Inputs
- `research/2026-06-16_full-grid-report-scope.md` (NREL reconciliation) — NREL §1.5: near (tens of km) → direct 22 kV connection anywhere on the feeder; far (hundreds of km) → 110/22 kV substation interconnection or a lumped-equivalent model; HC is higher closer to the substation; back-feed must be prevented unless EVN allows it.
- `reports/2026-06-16-full-grid-report-gap-analysis.md` — GAP-14 (private wire) + GAP-15 (BESS/storage).

## Assumptions and Constraints
- **ASM-001:** Default case is the **near** scenario (direct 22 kV line) per NREL §1.5; the line is modeled as added `Line` + remote `PVSystem` + `Storage` elements via `_command`. The **far** scenario (substation/lumped-equivalent) is a config option.
- **ASM-002:** Back-feed is **disallowed** by default (conservative Vietnam/EVN assumption); the BESS-sizing objective is to absorb excess PV so net feeder import stays ≥ 0.
- **CON-001:** OpenDSS `Storage` dispatch in snapshot mode is a fixed charge/discharge state; true dispatch optimization is Plan 5's territory — here BESS is sized by sweeping its kWh/kW until criteria + back-feed hold.
- **DEC-001:** One commit + HTML report per phase; ruff + mypy clean; 3.12 venv.
- **CON-002:** Depends on Plan 1 (reverse-flow check + criteria) and Plan 2 (single-point/iterative HC at the interconnection bus).

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | OpenDSS `Storage` element support in solver/checks | Plan 1 | `Storage` parsing + state-of-charge handling; storage-aware criteria |
| PHASE-02 | Private-wire scenario builder (near + far) | PHASE-01 | `build_private_wire(model, line, remote_pv, remote_bess)` augmentation |
| PHASE-03 | Back-feed constraint + BESS sizing | PHASE-01..02 | `size_bess_for_constraints` (sweep kW/kWh until criteria + no back-feed) |
| PHASE-04 | CLI + report integration | PHASE-03 | `dss-grid private-wire` command; report section |

## Detailed Phases

### PHASE-01 - OpenDSS Storage Element Support
**Goal**
Teach the solver/checks about `Storage` elements so a BESS can be modeled.

**Tasks**
- [x] TASK-01-01: Add storage discovery to [solver.py](src/dss_grid/solver.py)/[checks.py](src/dss_grid/checks.py): enumerate `Storage` elements, read kW/kWh/%stored, include their injection in power-balance and reverse-flow reads.
- [x] TASK-01-02: Add `place_bess_at_bus(dss, bus, kw, kwh, state)` mirroring `place_pv_at_bus` (Plan 2 PHASE-01) — `New Storage.<name> bus1=<bus> kWrated=<kw> kWhrated=<kwh> %stored=<s> dispatchmode=...`.
- [x] TASK-01-03: Validate against `ref/.../Storage.dss` (the SMART-DS sample) that storage solves and contributes the expected sign of power.
- [x] TASK-01-04: Tests with a fake `dss` exposing a `Storage` element charging/discharging.

**Files / Surfaces**
- `src/dss_grid/solver.py`, `src/dss_grid/checks.py`, `src/dss_grid/hosting_capacity.py`.

**Dependencies**
- Plan 1 (reverse-flow read).

**Exit Criteria**
- [ ] A `Storage` element solves and its charge/discharge correctly shifts net feeder power; tests pass; ruff + mypy clean; phase report + commit.

**Phase Risks**
- **RISK-01-01:** OpenDSS storage dispatch modes are subtle (default/follow/loadlevel). Mitigation: use an explicit fixed `%stored` + `kW` for snapshot; document.

### PHASE-02 - Private-Wire Scenario Builder
**Goal**
Augment the feeder model with a new private line and a remote solar+BESS source.

**Tasks**
- [x] TASK-02-01: Add `build_private_wire(dss, *, point_of_connection, line_length_km, line_code, remote_pv_kw, remote_bess_kw, remote_bess_kwh)` issuing `New Line.privatewire ...` + remote `PVSystem`/`Storage` at the far end via `_command`.
- [x] TASK-02-02: Implement the **near** case (direct 22 kV line at a chosen POC bus). Add a config flag + stub for the **far** case (110/22 kV interconnect or lumped-equivalent impedance) with a documented `NotImplementedError`/lumped-Z placeholder.
- [x] TASK-02-03: Add a `PrivateWireConfig` Pydantic model to [config.py](src/dss_grid/config.py) (POC bus, distance, line code, remote PV/BESS sizes).
- [x] TASK-02-04: Tests: building the private wire adds the expected elements and the augmented circuit solves.

**Files / Surfaces**
- `src/dss_grid/hosting_capacity.py` or a new `private_wire.py`; `src/dss_grid/config.py`.

**Dependencies**
- PHASE-01.

**Exit Criteria**
- [ ] Near-case private wire builds + solves on 475; grid-impact checks (Plans 1–2) run on the augmented circuit; tests pass; ruff + mypy clean; phase report + commit.

**Phase Risks**
- **RISK-02-01:** Far-case modeling (new substation) needs creative lumped-equivalents (NREL §1.5). Mitigation: ship near-case fully; far-case as a documented config stub with a Grill Me.

### PHASE-03 - Back-Feed Constraint + BESS Sizing
**Goal**
Find the smallest BESS that keeps the feeder within criteria and prevents back-feed.

**Tasks**
- [x] TASK-03-01: Add `check_backfeed(dss, allow_export=False)` to [checks.py](src/dss_grid/checks.py): flag when net feeder power exports to the grid (reuse Plan 1 reverse-flow read); parameterized by the EVN export policy.
- [x] TASK-03-02: Add `size_bess_for_constraints(model, poc, pv_kw, ...)` sweeping BESS kW/kWh (reuse the bisection from Plan 2 PHASE-01) until all criteria + back-feed hold across the worst-case scenario (min net load / max DER from Plan 1).
- [x] TASK-03-03: Tests on the mini fixture: oversized PV violates back-feed; a sized BESS clears it.

**Files / Surfaces**
- `src/dss_grid/checks.py`, `src/dss_grid/hosting_capacity.py`/`private_wire.py`.

**Dependencies**
- PHASE-01, PHASE-02.

**Exit Criteria**
- [ ] For a given remote PV size, `size_bess_for_constraints` returns a battery kW/kWh that holds the feeder within all criteria with no back-feed; tests pass; ruff + mypy clean; phase report + commit.

**Phase Risks**
- **RISK-03-01:** Snapshot BESS sizing ignores energy/time (kWh adequacy needs timeseries). Mitigation: size kW here; refine kWh with Plan 3 QSTS + Plan 5 dispatch; document the limitation.

### PHASE-04 - CLI + Report Integration
**Goal**
Expose the private-wire analysis and fold it into the study document.

**Tasks**
- [x] TASK-04-01: Add `dss-grid private-wire <master_file> --poc <bus> --distance-km <d> --remote-pv-kw <p> [--allow-export]` to [cli.py](src/dss_grid/cli.py).
- [x] TASK-04-02: Emit a private-wire result CSV + a figure (feeder power with/without BESS); wire into `write_html_report`/`write_markdown_report` and the NREL-shaped "Private Wire" report section (Plan 3).
- [x] TASK-04-03: Run the near-case on 475; record sized BESS + binding criterion in `activeContext.md` + phase report.

**Files / Surfaces**
- `src/dss_grid/cli.py`, `src/dss_grid/reporter.py`.

**Dependencies**
- PHASE-03; Plan 3 report skeleton (or emit standalone until Plan 3 lands).

**Exit Criteria**
- [ ] `dss-grid private-wire` runs end-to-end on 475 and produces a sized BESS + report section; tests pass; ruff + mypy clean; phase report + commit.

**Phase Risks**
- **RISK-04-01:** Report coupling if Plan 3 isn't done yet. Mitigation: emit a standalone private-wire report; merge into the master document when Plan 3 lands.

## Verification Strategy
- **TEST-001:** `pytest -q` — storage, private-wire build, back-feed, and BESS-sizing tests plus existing suite green.
- **TEST-002:** `ruff check . && mypy src` clean.
- **MANUAL-001:** `dss-grid private-wire ref/.../475/Master.dss --poc <bus> --distance-km 10 --remote-pv-kw 5000` — confirm a sized BESS prevents back-feed and holds criteria.
- **OBS-001:** Per-phase HTML report + single commit.

## Risks and Alternatives
- **RISK-001:** Real remote-facility distance/size unknown → modeling assumptions dominate. Mitigation: Grill Me captures them; treat as cited assumptions with sensitivity (Plan 3).
- **ALT-001:** Skip storage modeling and prevent back-feed by capping PV size only. Rejected — NREL explicitly frames BESS as the primary back-feed mitigation (§1.5), and BESS sizing is the deliverable.

## Grill Me
1. **Q-001:** What is the actual distance and capacity of the nearby solar (+planned BESS) facility, and the intended point of connection on the IP feeder?
   - **Recommended default:** Near case (~10 km, direct 22 kV) at the feeder head; remote PV sized to the IP peak load; BESS undetermined (the output we solve for).
   - **Why this matters:** Selects near-vs-far modeling and sets the whole scenario.
   - **If answered differently:** A far facility pulls in PHASE-02's substation/lumped-equivalent path and raises modeling effort.
2. **Q-002:** Will EVN permit any back-feed/export from the IP feeder, or must net export be strictly zero?
   - **Recommended default:** Strictly no export (conservative) — BESS sized to absorb all excess PV.
   - **Why this matters:** Directly sets the BESS-sizing constraint and HC.
   - **If answered differently:** Allowing limited export relaxes BESS size and changes the binding result.

## Suggested Next Step
Complete Plans 1–2 first (criteria + single-point HC). Then answer the Grill Me questions and execute PHASE-01. Feeds Plan 5 (is the private wire worth it?).
