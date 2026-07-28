---
title: "Plan 5 — Capacity-Expansion / Techno-Economic Analysis (REopt-based)"
date: "2026-06-16"
status: "superseded — replaced by plans/2026-07-05-task3-tea-reopt-integration-plan.md, which shipped Task 3 TEA against the hosted REopt v3 API instead of the local reopt-pysam checkout."
request: "Realize NREL Task 3 (Vietnam Industrial Park Energy Assessments §1.6): add a least-cost capacity-expansion / techno-economic lens (NREL's CADET-equivalent) to decide when the private wire pays off vs. more onsite solar+storage, using the existing REopt/PySAM checkout since CADET is unreleased."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-06-16_full-grid-report-scope.md"
  - "reports/2026-06-16-full-grid-report-gap-analysis.md"
---

# Plan: Capacity-Expansion / Techno-Economic Analysis (REopt-based)

## Objective
Add the **financial / least-cost** lens NREL describes in §1.6 — the "TEA" the framework is named for. Where Plans 1–4 answer *can* the feeder host the DER, this plan answers *should* it, and *at what size/price*: the least-cost mix of onsite solar+storage vs. the private-wire project, including the cost of unserved load (IP outage productivity loss). NREL's tool for this (**CADET**) is unreleased, so this plan uses the **REopt/PySAM** checkout already on disk (`Downloads/reopt-pysam/`) as the open-source optimizer, coupled to `dss-grid`'s power-flow feasibility from Plans 1–4.

## Context Snapshot
- **Current state:** `dss-grid` is purely power-flow / engineering; it has **no economic model** (no costs, tariffs, or optimization). NREL §1.6 explicitly calls for a distribution capacity-expansion optimization (CADET) that `dss-grid` does not attempt. A REopt project exists at `Downloads/reopt-pysam/` (REopt.jl + PySAM: `src`, `scenarios`, `data`, `examples`, `NREL_API.env`).
- **Desired state:** A bridge that (a) takes `dss-grid`'s feeder HC / private-wire feasibility envelope as constraints, (b) runs REopt to find the least-cost DER + BESS sizing under those constraints and a tariff, and (c) sweeps the private-wire project cost to find the **critical price** at which building it becomes optimal — NREL's stated deliverable (§1.6).
- **Key repo surfaces:** `dss-grid` [hosting_capacity.py](src/dss_grid/hosting_capacity.py) (HC envelope), Plan 4 private-wire output; **external** `Downloads/reopt-pysam/` (the optimizer).
- **Out of scope:** Rebuilding REopt; full multi-year production-cost modeling. This plan *couples* `dss-grid` to REopt, it does not re-implement either.

## Research Inputs
- `research/2026-06-16_full-grid-report-scope.md` (NREL reconciliation) — NREL §1.6: CADET is an optimization model that meets demand at least cost; sweep private-wire cost to find where the model chooses to build it; needs financial inputs (cost of unserved load, equipment upgrade costs) + timeseries solar/load. CADET source is unreleased → NREL involvement otherwise needed.
- `reports/2026-06-16-full-grid-report-gap-analysis.md` — GAP-16 (capacity expansion / TEA), MEDIUM, REopt/PySAM noted as the open path.

## Assumptions and Constraints
- **ASM-001:** REopt (via the `Downloads/reopt-pysam/` checkout or the REopt API with `NREL_API.env`) is the optimizer; `dss-grid` supplies the *feeder feasibility envelope* (max hostable PV/BESS per Plans 1–4) as REopt size constraints.
- **ASM-002:** Timeseries solar + load are required for REopt; reuse Plan 3's QSTS profiles (real if available, else synthetic, clearly labeled).
- **CON-001:** This couples two separate projects; the integration is a **bridge module / script**, not a merge. Keep `dss-grid`'s optional dependency surface clean (gate behind an extra, e.g. `[tea]`).
- **CON-002:** REopt.jl needs a Julia runtime; the PySAM/REopt-API path is the lighter dependency. Prefer the API path unless local Julia is already set up in `reopt-pysam`.
- **DEC-001:** One commit + HTML report per phase; ruff + mypy clean; 3.12 venv.
- **CON-003:** Depends on Plans 1–4 (HC envelope + private-wire feasibility) and Plan 3 (timeseries profiles).

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Inspect the REopt checkout; choose API vs local; define the bridge contract | Plans 1-4 | `tea/` bridge scaffold; documented REopt entry point |
| PHASE-02 | Export `dss-grid` feasibility envelope → REopt constraints | PHASE-01 | `envelope_to_reopt(hc_result) -> reopt_inputs` |
| PHASE-03 | Run REopt least-cost sizing under feeder constraints | PHASE-02 | Optimal onsite PV+BESS sizing + cost |
| PHASE-04 | Private-wire critical-cost sweep + recommendation | PHASE-03 | Cost-sweep curve; "build the wire above $X" finding; report section |

## Detailed Phases

### PHASE-01 - REopt Bridge Scaffold
**Goal**
Decide the integration path and define the bridge contract without committing heavy deps.

**Tasks**
- [ ] TASK-01-01: Inspect `Downloads/reopt-pysam/` (`README.md`, `pyproject.toml`, `src/`, `examples/`, `scenarios/`) to determine whether it runs REopt.jl locally, calls the REopt API (`NREL_API.env`), or uses PySAM; record the chosen entry point.
- [ ] TASK-01-02: Create a `tea/` bridge module (or `src/dss_grid/tea.py` behind a `[tea]` extra) with a documented contract: inputs (load profile, tariff, tech costs, feeder size limits), output (optimal sizing + cost).
- [ ] TASK-01-03: A smoke run reproducing one existing `reopt-pysam` example to confirm the toolchain works on this machine.

**Files / Surfaces**
- New `src/dss_grid/tea.py` (or `tea/`); reads from `Downloads/reopt-pysam/`.

**Dependencies**
- Plans 1–4 (for later phases); none blocking for the scaffold.

**Exit Criteria**
- [ ] One REopt example runs locally (API or Julia/PySAM); bridge contract documented; phase report + commit.

**Phase Risks**
- **RISK-01-01:** REopt.jl/Julia setup is heavy. Mitigation: prefer the REopt **API** path with the existing `NREL_API.env`; fall back to a documented manual step.

### PHASE-02 - Feasibility Envelope → REopt Constraints
**Goal**
Turn `dss-grid`'s HC results into REopt size constraints so the optimizer can't pick an infeasible (grid-violating) build.

**Tasks**
- [ ] TASK-02-01: Add `envelope_to_reopt(hc_result, private_wire_result)` mapping the max hostable onsite PV / BESS (Plans 1–4) to REopt `max_kw` / `max_kwh` constraints.
- [ ] TASK-02-02: Encode the back-feed constraint (Plan 4) as a REopt no-export / net-metering setting.
- [ ] TASK-02-03: Tests: a tight HC envelope produces correspondingly tight REopt size caps.

**Files / Surfaces**
- `src/dss_grid/tea.py`.

**Dependencies**
- PHASE-01; Plans 1–4 results.

**Exit Criteria**
- [ ] `dss-grid` HC/private-wire results convert into valid REopt inputs that respect feeder limits; tests pass; ruff + mypy clean; phase report + commit.

**Phase Risks**
- **RISK-02-01:** REopt sites DER at a single node; `dss-grid` HC is feeder/locational. Mitigation: use the binding (most-limiting) HC as the cap; document the abstraction.

### PHASE-03 - Least-Cost Sizing Under Constraints
**Goal**
Run REopt to find the economically optimal PV+BESS build within the feeder envelope.

**Tasks**
- [ ] TASK-03-01: Assemble REopt inputs: timeseries load + solar (Plan 3 QSTS), a Vietnam tariff/electricity price, tech capital/O&M costs, and the **cost of unserved load** (NREL §1.6).
- [ ] TASK-03-02: Run REopt; capture optimal onsite PV kW, BESS kW/kWh, NPV/LCOE, and resilience metrics.
- [ ] TASK-03-03: Tests/fixture: a canned input set yields a deterministic optimal sizing (mock REopt response if the API is unavailable in CI).

**Files / Surfaces**
- `src/dss_grid/tea.py`, `src/dss_grid/reporter.py`.

**Dependencies**
- PHASE-02; Plan 3 timeseries.

**Exit Criteria**
- [ ] REopt returns an optimal onsite PV+BESS sizing + cost under the feeder envelope; results captured to CSV; phase report + commit.

**Phase Risks**
- **RISK-03-01:** Vietnam tariff/cost data sparse. Mitigation: parameterize and cite; run sensitivity (Plan 3).

### PHASE-04 - Private-Wire Critical-Cost Sweep + Recommendation
**Goal**
Deliver NREL's headline §1.6 result: the price at which the private wire becomes the least-cost choice.

**Tasks**
- [ ] TASK-04-01: Add `private_wire_breakeven(...)` sweeping the assumed private-wire project cost; at each cost, re-run REopt (onsite-only vs onsite+wire) and record which is cheaper.
- [ ] TASK-04-02: Add `_fig_breakeven(df)` to [reporter.py](src/dss_grid/reporter.py) — cost vs. optimal-choice crossover; add a `dss-grid tea` CLI command.
- [ ] TASK-04-03: Write the NREL-shaped "Capacity Expansion" report section (Plan 3) with the critical cost + recommendation.

**Files / Surfaces**
- `src/dss_grid/tea.py`, `src/dss_grid/reporter.py`, `src/dss_grid/cli.py`.

**Dependencies**
- PHASE-03.

**Exit Criteria**
- [ ] `dss-grid tea ...` produces a breakeven cost ("build the wire above $X") + figure + report section; tests pass; ruff + mypy clean; phase report + commit.

**Phase Risks**
- **RISK-04-01:** Result hinges on many uncertain financial inputs. Mitigation: present as a breakeven/sensitivity, not a point estimate; label assumptions.

## Verification Strategy
- **TEST-001:** `pytest -q` — bridge contract, envelope-conversion, and breakeven tests (REopt mocked in CI) plus existing suite green.
- **TEST-002:** `ruff check . && mypy src` clean; the `[tea]` extra keeps REopt deps optional.
- **MANUAL-001:** `dss-grid tea ...` on 475 — confirm a breakeven cost and recommendation are produced.
- **OBS-001:** Per-phase HTML report + single commit.

## Risks and Alternatives
- **RISK-001:** Coupling two evolving projects (`dss-grid` + `reopt-pysam`) is fragile. Mitigation: a thin, well-tested bridge contract; pin the REopt entry point; gate behind `[tea]`.
- **RISK-002:** NREL notes CADET may *require NREL involvement*; REopt is single-site, not a full distribution capacity-expansion model. Mitigation: scope this as a **single-site techno-economic** approximation (honest about the difference from CADET's network optimization); document the gap.
- **ALT-001:** Wait for CADET's public release. Rejected — unreleased and timeline-uncertain; REopt delivers the core breakeven answer now.

## Grill Me
1. **Q-001:** Should the TEA run via the REopt **web API** (using `Downloads/reopt-pysam/NREL_API.env`) or a **local REopt.jl/PySAM** install?
   - **Recommended default:** REopt API — lighter dependency, no Julia toolchain, key already present.
   - **Why this matters:** Sets PHASE-01's integration path and CI strategy.
   - **If answered differently:** Local REopt.jl enables offline/custom runs but adds a Julia dependency and setup phase.
2. **Q-002:** What financial inputs are available — Vietnam IP electricity tariff, PV/BESS capital costs, and the cost of unserved load (outage productivity loss)?
   - **Recommended default:** Use cited public benchmarks (Vietnam C&I tariff, regional PV/BESS costs) as parameterized assumptions with sensitivity.
   - **Why this matters:** These drive the optimal sizing and the breakeven cost — the core outputs.
   - **If answered differently:** Real IP cost data turns the breakeven from illustrative into decision-grade.
3. **Q-003:** Is a **single-site** REopt techno-economic approximation acceptable, or is a true network capacity-expansion (CADET-style) result required?
   - **Recommended default:** Single-site REopt approximation now; flag CADET as a future upgrade needing NREL.
   - **Why this matters:** Bounds scope and sets expectations on fidelity.
   - **If answered differently:** Requiring CADET-grade results means waiting on NREL / CADET's release.

## Suggested Next Step
Complete Plans 1–4 first (the feeder feasibility envelope + private-wire feasibility). Then answer the Grill Me questions and execute PHASE-01 (inspect the REopt checkout, pick the integration path).
