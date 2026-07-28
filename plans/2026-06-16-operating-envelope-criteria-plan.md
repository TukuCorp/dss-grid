---
title: "Plan 1 — Operating-Envelope & Criteria Completeness"
date: "2026-06-16"
status: "complete — Scenario/load_mult, check_reverse_power_flow, fault study, check_voltage_fluctuation and binding-criterion HC (SG/OF) all shipped (commits 7d1820a..752167b, reports/2026-06-17-plan1-complete.html)."
request: "Elevate dss-grid from a single-snapshot HCA to a full study-grade report: add the minimum-load operating-envelope scenario and the missing limiting criteria (reverse-power-flow/ICA-OF, protection/fault-current, voltage-fluctuation/flicker) so hosting capacity is reported as the binding criterion across the operating envelope."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-06-16_full-grid-report-scope.md"
  - "reports/2026-06-16-full-grid-report-gap-analysis.md"
---

# Plan: Operating-Envelope & Criteria Completeness

## Objective
Make `dss-grid`'s hosting-capacity result analytically sound by (1) solving the binding **minimum-load / maximum-generation** operating point in addition to peak, and (2) completing the limiting-criteria set with **reverse-power-flow (ICA-OF)**, **protection / fault-current**, and **voltage-fluctuation / flicker** checks. After this plan, HC is reported as the worst case across NREL's named scenarios and criteria — the foundation Plans 2–5 build on.

## NREL Framework Reconciliation (2026-06-16)
This plan realizes the criteria/scenario scope in NREL's "Vietnam Industrial Park Energy Assessments" (§1.1). Adjustments vs. the original draft:
- **Criteria = NREL's five** (§1.1.1): voltage, thermal, **power quality** (flicker is a *sub-item* here — PHASE-03), **protection / fault-current** (PHASE-02), and **power losses** (`dss-grid` already computes `pct_losses` in [solver.py:71](src/dss_grid/solver.py); add a threshold test in PHASE-01 — near-free, was GAP-18).
- **Back-feed (PHASE-01) is a Vietnam/EVN *constraint*, not ICA-OF:** "generation must never exceed IP load unless EVN allows back-feed" (§1.5). Implement the reverse-flow check, but surface it as a constraint that feeds BESS sizing (Plan 4), not a standalone criterion.
- **Scenarios (ASM-001):** use NREL's named set — **minimum daytime load, maximum DER output, minimum net load, maximum load** (§1.1.2) — not a single min-load multiplier. Min-load + max-DER is the binding PV-HC case.

## Context Snapshot
- **Current state:** Only one operating point (peak) is solved ([solver.py:58](src/dss_grid/solver.py) `solve_snapshot`, [hosting_capacity.py:108](src/dss_grid/hosting_capacity.py) `sweep`). Criteria are thermal + steady-state voltage + fuses ([checks.py](src/dss_grid/checks.py)). Reverse flow is only mentioned narratively in [activeContext.md](activeContext.md); no protection or flicker analysis exists.
- **Desired state:** A scenario dimension (`peak`, `min_load`, configurable `load_mult`) wraps every check; `checks.py` gains `check_reverse_power_flow`, `check_fault_current_violations`, `check_voltage_fluctuation`; `HCSample` and `hosting_capacity()` report ICA-SG vs ICA-OF HC and the binding criterion; CLI `hca`/`solve` surface the new results.
- **Key repo surfaces:** [checks.py](src/dss_grid/checks.py), [solver.py](src/dss_grid/solver.py), [hosting_capacity.py](src/dss_grid/hosting_capacity.py), [config.py](src/dss_grid/config.py), [cli.py](src/dss_grid/cli.py), [reporter.py](src/dss_grid/reporter.py), tests under `tests/`.
- **Out of scope:** Per-bus locational HC and exact binary-search HC (Plan 2); the study-grade report document, QSTS, and regulator modeling (Plan 3).

## Research Inputs
- `research/2026-06-16_full-grid-report-scope.md` — establishes the six limiting criteria and that EPRI DRIVE evaluates "peak and minimum loading"; ICA splits **ICA-SG** (thermal/voltage/protection) from **ICA-OF** (reverse flow). Drives this plan's scenario + criteria scope and the SG/OF split.
- `reports/2026-06-16-full-grid-report-gap-analysis.md` — GAP-01/02/03/04 with severities and reusable-asset map; this plan is the realization of its Sprint 1.

## Assumptions and Constraints
- **ASM-001:** Minimum load is modeled with OpenDSS `Set LoadMult=<x>`; default `min_load_mult = 0.3` (cited EPRI convention) made a config field, not hard-coded.
- **ASM-002:** The UDICO model may lack relay/breaker interrupting ratings; the protection criterion reports computed fault currents and flags where ratings are unknown rather than failing.
- **CON-001:** OpenDSS is a process-global singleton ([solver.py:1-8](src/dss_grid/solver.py)); all new solves reuse the existing single-active-circuit pattern and `_command`.
- **DEC-001:** Repo convention — one git commit + one `/report <phase>` HTML artifact per phase; ruff + mypy clean; tests on the 3.12 venv (`.venv`). 3.14 lacks OpenDSS wheels ([activeContext.md](activeContext.md)).
- **CON-002:** New checks follow the `checks.py` pure-function pattern (inject `dss`, return a dict/list) so they are unit-testable with a fake `dss`.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Operating-envelope scenarios (peak + min-load) and reverse-flow / ICA-OF criterion | None | `Scenario` config + load-mult solve; `check_reverse_power_flow`; SG vs OF HC fields |
| PHASE-02 | Protection / fault-current criterion | PHASE-01 | Fault-study solve wrapper; `check_fault_current_violations`; ratings model |
| PHASE-03 | Voltage-fluctuation / flicker criterion | PHASE-01 | `check_voltage_fluctuation` (paired DER on/off delta-V) |
| PHASE-04 | Unify criteria → binding-criterion HC; CLI/report surface; 475/477 re-run | PHASE-01..03 | Updated `sweep`/`hosting_capacity`; CLI columns; binding-criterion output |

## Detailed Phases

### PHASE-01 - Operating-Envelope Scenarios + Reverse-Flow (ICA-OF)
**Goal**
Introduce a scenario dimension so every solve can run at peak and minimum load, and add the reverse-power-flow criterion that defines ICA-OF.

**Tasks**
- [x] TASK-01-01: Add `class Scenario` + `class ScenarioConfig` to [config.py](src/dss_grid/config.py) with `name` and `load_mult` (defaults: `peak=1.0`, `min_load=0.3`); add `scenarios: list[Scenario]` to `SnapshotConfig`/`HostingCapacityConfig`.
- [x] TASK-01-02: In [solver.py](src/dss_grid/solver.py), add a `load_mult` parameter threaded into `solve_snapshot`/`analyze_snapshot` that issues `Set LoadMult=<x>` via `_command` before `Solve`; default 1.0 preserves current behavior.
- [x] TASK-01-03: Add `check_reverse_power_flow(dss)` to [checks.py](src/dss_grid/checks.py): read signed real power at the feeder head (substation transformer / circuit `TotalPower`), return `{element: kW}` for any element with net export (sign reversal vs base).
- [x] TASK-01-04: Extend `HCSample` ([hosting_capacity.py:16](src/dss_grid/hosting_capacity.py)) with `scenario: str`, `reverse_flow: bool`; have `sweep` loop over scenarios × penetrations; add `hosting_capacity_sg()` (no reverse-flow) and `hosting_capacity_of()` (with reverse-flow).
- [x] TASK-01-05: Tests in `tests/` for the load-mult solve and `check_reverse_power_flow` (fake `dss` returning a known export case).

**Files / Surfaces**
- `src/dss_grid/config.py` — new scenario models.
- `src/dss_grid/solver.py` — `load_mult` plumbing via `_command`.
- `src/dss_grid/checks.py` — `check_reverse_power_flow`.
- `src/dss_grid/hosting_capacity.py` — scenario loop + SG/OF HC.

**Dependencies**
- None (first phase).

**Exit Criteria**
- [ ] `sweep` produces samples tagged by scenario; min-load run measurably differs from peak on 475/477.
- [ ] `hosting_capacity_sg` ≥ `hosting_capacity_of` on a feeder that reverses flow under PV.
- [ ] New tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-01-01:** `LoadMult` interacts with load `daily`/`duty` shapes. Mitigation: this plan is snapshot — confirm shapes are inert in snapshot mode; document.

### PHASE-02 - Protection / Fault-Current Criterion
**Goal**
Add a fault-study pass and a protection criterion comparing DER-influenced fault currents against device interrupting capability.

**Tasks**
- [x] TASK-02-01: Add `fault_study(dss)` helper to [solver.py](src/dss_grid/solver.py): `Set Mode=Faultstudy` + `Solve`, collect per-bus `Isc` (`dss.Bus.Isc()`), restore snapshot mode after.
- [x] TASK-02-02: Add `check_fault_current_violations(dss, ratings=None)` to [checks.py](src/dss_grid/checks.py): compute base vs with-DER bus fault current; flag buses where with-DER fault current exceeds a provided interrupting rating, OR flag "rating unknown" when `ratings` is absent.
- [x] TASK-02-03: Add an optional `interrupting_ratings` mapping to config (bus/device → kA); document that UDICO data may not supply it.
- [x] TASK-02-04: Wire the protection criterion into `sweep`/`HCSample` (`n_protection_violations`).
- [x] TASK-02-05: Tests with a fake `dss` exposing `Bus.Isc()` for a known over-duty case and an unknown-rating case.

**Files / Surfaces**
- `src/dss_grid/solver.py` — `fault_study` mode wrapper.
- `src/dss_grid/checks.py` — `check_fault_current_violations`.
- `src/dss_grid/config.py` — optional ratings map.

**Dependencies**
- PHASE-01 (scenario loop and `HCSample` extension points).

**Exit Criteria**
- [ ] Fault-study runs on 475/477 and returns per-bus `Isc`; protection criterion reports either violations or a documented "ratings unknown" state.
- [ ] Snapshot mode is correctly restored after the fault study (subsequent power-flow checks unaffected).
- [ ] Tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-02-01:** Reactors-as-switches on 477 distort fault paths (known model quirk, plan §6 of `2026-05-25`). Mitigation: special-case and document; cross-check `Isc` magnitude sanity.

### PHASE-03 - Voltage-Fluctuation / Flicker Criterion
**Goal**
Add the power-quality leg of the voltage criterion: the voltage step when DER connects/disconnects.

**Tasks**
- [x] TASK-03-01: Add `check_voltage_fluctuation(dss, der_on_pu, der_off_pu, max_step=0.03)` to [checks.py](src/dss_grid/checks.py): take two per-bus pu-voltage dicts (DER on / DER off), return buses whose |delta| exceeds the configurable step.
- [x] TASK-03-02: In `sweep`, for each penetration produce the paired solve (DER on vs DER off at the same load) reusing `bus_pu_voltages` ([solver.py:82](src/dss_grid/solver.py)); record `n_flicker_violations` on `HCSample`.
- [x] TASK-03-03: Add `voltage_step_pct` to `VoltageBounds` in [config.py](src/dss_grid/config.py) (default 0.03).
- [x] TASK-03-04: Tests: two synthetic voltage dicts with a 4% step → one violation at 3% threshold.

**Files / Surfaces**
- `src/dss_grid/checks.py` — `check_voltage_fluctuation`.
- `src/dss_grid/hosting_capacity.py` — paired on/off solve in the sweep.
- `src/dss_grid/config.py` — `voltage_step_pct`.

**Dependencies**
- PHASE-01 (sweep scenario loop).

**Exit Criteria**
- [ ] Flicker criterion flags ≥3% steps on a synthesized high-PV case; clean at low PV.
- [ ] Tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-03-01:** Doubling solves (on/off) per penetration raises runtime. Mitigation: acceptable at snapshot scale; Plan 2's process-pool covers scale-out.

### PHASE-04 - Unify Criteria → Binding-Criterion HC + Surface
**Goal**
Report HC as the worst case across all six criteria and both scenarios, and surface the binding criterion through the CLI and run CSVs.

**Tasks**
- [x] TASK-04-01: Update `hosting_capacity()` family ([hosting_capacity.py:140](src/dss_grid/hosting_capacity.py)) to evaluate all criteria across all scenarios; add a `binding_criterion(samples)` returning which criterion first bound HC.
- [x] TASK-04-02: Extend `write_hca_csv` ([reporter.py:137](src/dss_grid/reporter.py)) with the new columns (scenario, reverse_flow, n_protection, n_flicker, binding_criterion).
- [x] TASK-04-03: Update the `hca` CLI table ([cli.py:118](src/dss_grid/cli.py)) to show ICA-SG HC, ICA-OF HC, and the binding criterion; keep existing columns.
- [x] TASK-04-04: Re-run 475 and 477; record new HC numbers and the binding criterion in `activeContext.md` and the phase HTML report.

**Files / Surfaces**
- `src/dss_grid/hosting_capacity.py`, `src/dss_grid/reporter.py`, `src/dss_grid/cli.py`.

**Dependencies**
- PHASE-01, PHASE-02, PHASE-03.

**Exit Criteria**
- [ ] `dss-grid hca <Master.dss>` prints ICA-SG HC, ICA-OF HC, and binding criterion for 475/477.
- [ ] HCA CSV contains all six-criteria columns; full test suite green; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-04-01:** New columns break the existing chart/report readers ([reporter.py](src/dss_grid/reporter.py) `_read_run_csvs`). Mitigation: additive columns only; keep old column names.

## Verification Strategy
- **TEST-001:** `pytest -q` on the 3.12 venv — all existing 37 tests plus the new criterion tests pass.
- **TEST-002:** `ruff check . && mypy src` clean (repo gate).
- **MANUAL-001:** `dss-grid hca ref/.../475/Master.dss` and `.../477/Master.dss` — confirm min-load run differs from peak and the binding criterion is reported.
- **OBS-001:** Each phase emits an HTML report via `/report <phase>` and a single commit, matching the repo's per-phase convention.

## Risks and Alternatives
- **RISK-001:** Scope creep into per-bus HC (Plan 2's territory). Mitigation: this plan keeps HC feeder-level; only the *criteria and scenarios* expand.
- **ALT-001:** Fold all four criteria into one phase. Rejected — per-phase commit/report convention and independent testability favor one criterion per phase.

## Grill Me
1. **Q-001:** What minimum-load multiplier should be the default for the min-load scenario?
   - **Recommended default:** `0.3` (30% of peak), the common EPRI/ICA convention, exposed as a config field.
   - **Why this matters:** Min-load is where PV overvoltage/reverse-flow HC binds; the multiplier directly sets the reported HC.
   - **If answered differently:** A measured UDICO min-load fraction replaces the default and is cited in the report's assumptions.
2. **Q-002:** Do we have (or can we obtain) breaker/fuse interrupting ratings for the UDICO devices?
   - **Recommended default:** Assume not; the protection criterion reports computed fault currents and flags "rating unknown" as a documented limitation.
   - **Why this matters:** Without ratings, the protection criterion informs but cannot strictly *bind* HC.
   - **If answered differently:** Provided ratings make protection a true binding criterion in `hosting_capacity_*`.

## Suggested Next Step
Answer the two Grill Me questions, then execute PHASE-01. Plan 1 must land before Plans 2–3, which depend on the completed criteria layer.
