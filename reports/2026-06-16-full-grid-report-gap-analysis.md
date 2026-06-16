# Gap Analysis: From Preliminary HCA to a Full Study-Grade Grid-Analytic Report

**Date:** 2026-06-16
**Scope:** Elevate `dss-grid` from a preliminary single-snapshot hosting-capacity study of the 22 kV UDICO / TuyHaStation3T network into a full, study-grade distribution grid-analytic report matching the analytical completeness of EPRI DRIVE, CA-IOU Integration Capacity Analysis (Rule 21), and IEEE 1547-2018.
**Grounding:** [research/2026-06-16_full-grid-report-scope.md](research/2026-06-16_full-grid-report-scope.md)
**Status:** Draft for Review

---

## Executive Summary

`dss-grid` is an engineering-grade, well-tested OpenDSS analyzer (37 tests, CI, pandapower cross-check) that already nails **2.5 of the six industry HC criteria** — thermal loading and steady-state voltage at a single peak snapshot, plus fuse state — and adds a discrete PV penetration sweep the partner code never had. Against a *full report*, the gaps are **scenario coverage** (only peak load is solved; the binding minimum-load / max-generation case is never run), **criteria completeness** (no protection/fault-current, no voltage-fluctuation/flicker, only implicit reverse-power-flow), **locational resolution** (HC is one number per feeder, not a per-bus/per-section map), and **document rigor** (the reporter emits figures + a deterministic paragraph, not a methodology-and-provenance study). There are **2 CRITICAL** and **4 HIGH** gaps; none require a ground-up rewrite — every gap extends an existing module. Recommendation: sequence into **three multi-phase plans** — (1) operating-envelope + criteria completeness, (2) locational & exact HC depth, (3) study-grade report + time-series rigor.

---

## Current Capabilities (What We Have)

| Capability | Status | Key Surfaces |
|---|---|---|
| Snapshot power-flow solve (losses, total power, convergence) | Mature | [solver.py:58](src/dss_grid/solver.py) `solve_snapshot`, `analyze_snapshot` |
| Thermal loading — line (`NormalAmps`) & transformer (kVA/kV) | Working (peak only) | [checks.py:44](src/dss_grid/checks.py) `check_transformer_overloads`, `check_line_overloads` |
| Steady-state voltage (±5% pu, per-node) | Working (peak only) | [checks.py:17](src/dss_grid/checks.py) `check_voltage_violations` |
| Blown-fuse / de-energized detection | Working | [checks.py:118](src/dss_grid/checks.py), [solver.py:82](src/dss_grid/solver.py) `bus_pu_voltages` |
| PV hosting-capacity sweep (discrete iterative; scale or synthesize PV) | Working | [hosting_capacity.py:89](src/dss_grid/hosting_capacity.py) `sweep`, `hosting_capacity` |
| Multi-feeder discovery + parallel solve | Working | [discover.py](src/dss_grid/discover.py), [solver.py:164](src/dss_grid/solver.py) `solve_all` |
| Independent pandapower NR cross-check | Working | [crosscheck.py:136](src/dss_grid/crosscheck.py) `solve_pandapower` |
| Plotly HTML + markdown report + slide PNGs | Working | [reporter.py](src/dss_grid/reporter.py) `write_html_report`, `write_markdown_report`, `write_chart_pngs` |
| Provider-agnostic orchestration agent | Working | [agent.py:197](src/dss_grid/agent.py) `Agent`, `ToolRegistry` |
| Typed config (Pydantic) + Typer CLI | Working | [config.py](src/dss_grid/config.py), [cli.py](src/dss_grid/cli.py) |
| Time-series / QSTS solve | Missing (stub) | [solver.py:192](src/dss_grid/solver.py) `solve_timeseries` → `NotImplementedError` |
| Protection / fault-current analysis | Missing | — |
| Voltage-fluctuation / flicker criterion | Missing | — |
| Locational (per-bus) HC map | Missing | — |
| Study-grade report skeleton (methodology/provenance/sensitivity) | Missing | reporter emits figures + deterministic narrative only |

---

## Target State

> A defensible, study-grade hosting-capacity report for the UDICO 22 kV network that (1) evaluates all **six limiting criteria** — thermal, steady-state voltage, voltage fluctuation/flicker, protection/fault-current, reverse-power-flow/operational-flexibility, safety/reliability — and reports HC as the *binding* criterion; (2) spans the **operating envelope including the minimum-load / maximum-generation case**; (3) reports HC **locationally** (per-bus / per-section), not one number per feeder; (4) optionally runs **time-series / QSTS**; and (5) ships as a **document** with methodology, data provenance, criteria thresholds (each cited to EPRI/ICA/IEEE-1547), per-criterion results, sensitivity, limitations, and recommendations. Compliance framing is *analytical parity*, not literal Rule-21/1547 certification (the network is Vietnamese, not a CA IOU).

---

## Gap Analysis

### GAP-01: No minimum-load / operating-envelope scenarios (only peak snapshot)

**Severity:** CRITICAL — A PV hosting-capacity number computed only at peak load is not defensible. Overvoltage and reverse power flow — the criteria that actually bind PV HC — manifest at **minimum load with maximum generation**. EPRI DRIVE explicitly evaluates "peak and minimum loading conditions" ([research brief §Domain](research/2026-06-16_full-grid-report-scope.md)). Without the min-load case, the reported HC can be wildly optimistic.

**Current state:** `solve_snapshot` / `analyze_snapshot` solve exactly one operating point ([solver.py:58-151](src/dss_grid/solver.py)); `sweep` re-solves per penetration but always at the model's default (peak) load ([hosting_capacity.py:108-116](src/dss_grid/hosting_capacity.py)). There is no load-scaling parameter anywhere.

**What's needed:**
- A scenario abstraction: at minimum `{peak_load, min_load}`, with a configurable load-multiplier (e.g. min-load = 30% of peak per EPRI convention, made an input).
- Run every criterion at every scenario; report HC as the worst case across scenarios.
- Scenario provenance recorded in output (which load level produced the binding result).

**Existing assets to reuse:**
- `_command(dss, ...)` ([solver.py:49](src/dss_grid/solver.py)) — issue `Set LoadMult=<x>` before Solve; no new engine plumbing.
- `analyze_snapshot` and `sweep` loops are already parameterized for re-solve; add a scenario dimension around them.
- `SnapshotConfig` / `HostingCapacityConfig` ([config.py](src/dss_grid/config.py)) — add a `scenarios` / `load_mult` field.

**Effort estimate:** 1 multi-phase plan, 3 phases (scenario model → criteria-over-scenarios → output/report wiring). Shares a plan with GAP-03.

---

### GAP-02: No protection / fault-current / short-circuit analysis

**Severity:** CRITICAL — Protection is one of the four ICA criteria and a core IEEE 1547 / FERC-screen concern (DER fault contribution exceeding interrupting ratings, sympathetic/false tripping, reach desensitization). A "full" report cannot omit it. The repo has **zero** fault analysis ([checks.py](src/dss_grid/checks.py) has four functions, none fault-related).

**Current state:** Power-flow only. `solve_snapshot` runs `Solve` in default (snapshot) mode ([solver.py:66-68](src/dss_grid/solver.py)); no fault-study mode, no short-circuit current extraction, no comparison against device interrupting ratings.

**What's needed:**
- A fault-study pass: `Set Mode=Faultstudy` + `Solve`, then read `Isc` per bus (`dss.Bus.Isc()` / `Voc`), establish base (no-DER) vs with-DER fault currents.
- A criterion: DER fault contribution must not push fault current past breaker/fuse interrupting capability; flag reverse-reach / sympathetic-trip risk where data allows.
- Document data limitations (UDICO model may lack relay/breaker interrupting ratings — state assumptions).

**Existing assets to reuse:**
- `_command` for mode switching; `checks.py` pure-function pattern (inject `dss`, return dict) for a new `check_fault_current_violations`.
- `hosting_capacity.sweep` loop to evaluate the protection criterion across penetration just like the others.

**Effort estimate:** 1 multi-phase plan, 3 phases (fault-study solve wrapper → protection criterion + ratings model → integrate into sweep/report). Grouped with GAP-04 (both are new criteria) in Plan 1.

---

### GAP-03: Reverse-power-flow / operational-flexibility criterion is only implicit

**Severity:** HIGH — ICA distinguishes **ICA-SG** (thermal/voltage/protection) from **ICA-OF**, which adds the reverse-power-flow restriction ([research brief §Domain](research/2026-06-16_full-grid-report-scope.md)). The repo notes 477's "reverse-flow onset" narratively in [activeContext.md](activeContext.md) but no criterion *measures* it, so HC never reports it as the binding limit.

**Current state:** `HCSample` ([hosting_capacity.py:16-34](src/dss_grid/hosting_capacity.py)) tracks voltages and overload counts but not directional power at the substation/feeder head.

**What's needed:**
- Read signed real power at the feeder head / substation transformer; flag when net flow reverses (export to grid) under DER.
- Add `reverse_flow` to `HCSample` and to `hosting_capacity()`'s violation test; emit the operational-flexibility HC separately from the static-grid HC (mirror ICA-SG vs ICA-OF).

**Existing assets to reuse:**
- `dss.CktElement` powers already used in `checks.check_transformer_overloads` ([checks.py:67](src/dss_grid/checks.py)) — same API reads head power.
- `HCSample` dataclass + `sweep` loop are the natural insertion point.

**Effort estimate:** Small — folds into GAP-01's plan as one additional phase (scenario + reverse-flow are the same "operating-envelope HC" plan).

---

### GAP-04: No voltage-fluctuation / flicker (power-quality) criterion

**Severity:** HIGH — Voltage fluctuation (the ~3% step limit) is the power-quality leg of the ICA voltage criterion ([research brief §Domain](research/2026-06-16_full-grid-report-scope.md)). Cloud-transient PV step changes and DER connect/disconnect events are a standard screen. Absent today.

**Current state:** Only static steady-state voltage bounds exist ([checks.py:17](src/dss_grid/checks.py)). No delta-V on DER state change.

**What's needed:**
- Compute the voltage step at each bus between DER-on and DER-off solves (a paired snapshot), flag steps > 3% (configurable).
- Report as a per-bus power-quality criterion contributing to locational HC.

**Existing assets to reuse:**
- `bus_pu_voltages` ([solver.py:82](src/dss_grid/solver.py)) already returns per-bus pu voltages — diff two calls.
- `checks.py` pattern for a new `check_voltage_fluctuation`.

**Effort estimate:** Small–medium — second phase of Plan 1 (new criteria), alongside GAP-02.

---

### GAP-05: Hosting capacity is one number per feeder, not locational (per-bus/per-section)

**Severity:** HIGH — EPRI DRIVE reports *distributed* and *centralized (per-location)* HC, and CA ICA publishes a **per-section map** ([research brief §Domain](research/2026-06-16_full-grid-report-scope.md)). A single feeder HC number hides where DER can and cannot connect — the primary deliverable utilities actually use.

**Current state:** `hosting_capacity()` returns one float (max clean penetration) for the whole feeder ([hosting_capacity.py:140-143](src/dss_grid/hosting_capacity.py)); `_synthesize_pv` adds PV at *every* load bus simultaneously ([hosting_capacity.py:59-86](src/dss_grid/hosting_capacity.py)).

**What's needed:**
- Per-bus HC: for each candidate bus, sweep single-point DER until first violation → that bus's centralized HC.
- Emit a per-bus HC table + a map-style figure (color by HC), keyed to bus distance/coordinates (`Buscoords.dss` exists in the model).

**Existing assets to reuse:**
- `_synthesize_pv` already knows how to place one PV at a chosen bus — restrict to a single bus per evaluation.
- `bus_pu_voltages` returns `distances`; `Buscoords.dss` gives x/y for a geographic map.
- `_fig_distance_scatter` ([reporter.py:225](src/dss_grid/reporter.py)) is a starting point for the locational figure.

**Effort estimate:** 1 multi-phase plan, 3 phases (per-bus sweep engine → locational HC table → map figure + binary-search refinement from GAP-07). Anchors Plan 2.

---

### GAP-06: Output is figures + a deterministic paragraph, not a study-grade document

**Severity:** HIGH — A "full report" is a defensible document: executive summary, **methodology**, **data provenance**, **assumptions**, **criteria thresholds each cited** (EPRI/ICA/IEEE-1547), **per-criterion results**, **sensitivity**, **limitations**, and **recommendations**. The current reporter is figure-centric with a templated narrative.

**Current state:** `write_markdown_report` + `_narrative` ([reporter.py:449,553](src/dss_grid/reporter.py)) produce a results-summary paragraph from CSVs; `write_html_report` assembles Plotly figures ([reporter.py:349](src/dss_grid/reporter.py)). No methodology/assumptions/provenance/limitations sections, no per-criterion structure, no threshold citations.

**What's needed:**
- A standards-shaped report template (Jinja2) with the full section skeleton above; criteria thresholds rendered with their source citations from the research brief.
- Per-criterion results tables (one per the six criteria) + binding-criterion call-out per bus/feeder.
- A data-provenance + assumptions + limitations section auto-populated from the run config and model facts.

**Existing assets to reuse:**
- `write_markdown_report`, `_narrative`, the Jinja path, and all `_fig_*` builders ([reporter.py:195-349](src/dss_grid/reporter.py)) — extend, don't replace.
- The prior 10-slide deck + `present/slide-map.md` already encode the narrative arc; reuse its structure for the document TOC.

**Effort estimate:** 1 multi-phase plan, 3–4 phases (template + sections → per-criterion tables → provenance/limitations/sensitivity → optional LLM narrative via existing `agent` provider hook). Anchors Plan 3.

---

## Second-Tier Gaps

| Gap | Severity | Summary | Existing Assets |
|---|---|---|---|
| GAP-07: Discrete sweep, no exact HC | MEDIUM | HC quantized to sweep grid (`0,25,50,…`); add binary search for the exact threshold | `sweep` + `hosting_capacity` ([hosting_capacity.py:89-143](src/dss_grid/hosting_capacity.py)) |
| GAP-08: PV-only HC (no load/EV HC) | MEDIUM | Only generation HC; EPRI/ICA also report load (EV) hosting capacity | `_synthesize_pv` mirrors to loads; undervoltage+thermal checks already exist |
| GAP-09: No time-series / QSTS | MEDIUM | `solve_timeseries` is a stub; partner's `run_opendss_analysys.py` has the reference path | [solver.py:192](src/dss_grid/solver.py) stub; `ref/.../run_opendss_analysys.py` |
| GAP-10: No regulator/LTC/cap-bank interaction | MEDIUM | Voltage-control devices raise HC if modeled; not analyzed | `solver`/`checks` patterns; OpenDSS RegControl/CapControl |
| GAP-11: Thermal uses `NormalAmps` only | LOW | No emergency/seasonal ratings | `check_line_overloads` ([checks.py:87](src/dss_grid/checks.py)) takes a limit already |
| GAP-12: No harmonics screen | LOW | Harmonic distortion criterion (rare for this feeder) absent | `_command` Mode=Harmonics |
| GAP-13: Sensitivity analysis not automated | LOW | Report needs threshold/assumption sensitivity | `sweep` re-run with varied bounds |

---

## Recommended Sprint Sequencing

Three multi-phase plans (matches the "multiple multi-phase" request). Plan 1 is the analytical core and must land first; Plans 2 and 3 build on it.

| Priority | Plan (gaps) | Rationale |
|---|---|---|
| **Plan 1 — Operating-envelope & criteria completeness** | GAP-01 (min-load scenarios), GAP-03 (reverse-flow/ICA-OF), GAP-02 (protection/fault-current), GAP-04 (flicker) | Without the min-load case and the missing criteria, every downstream HC number is unsound. This makes the six criteria complete across the operating envelope — the foundation everything else reports on. |
| **Plan 2 — Locational & exact hosting capacity** | GAP-05 (per-bus HC map), GAP-07 (binary-search exact HC), GAP-08 (load/EV HC) | Once criteria are complete, deepen HC from one feeder number to a per-bus map with exact thresholds — the deliverable utilities consume. Depends on Plan 1's criteria. |
| **Plan 3 — Study-grade report & time-series rigor** | GAP-06 (document skeleton + provenance + sensitivity), GAP-09 (QSTS), GAP-10 (regulator modeling) | Wrap the now-complete analytics in a defensible document; add time-series and voltage-control rigor. Consumes Plan 1+2 outputs; naturally last. |

LOW-tier gaps (GAP-11/12/13) ride along in whichever plan touches the relevant module, or stay in backlog.

---

## Risk Register

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| UDICO model lacks relay/breaker interrupting ratings | GAP-02 protection criterion can't fully bind | H | Report fault currents + flag where ratings are unknown; treat as documented limitation, not a blocker |
| Min-load multiplier is a guess (no Vietnam load data) | GAP-01 scenario realism | M | Make `load_mult` a cited, configurable assumption; run sensitivity (GAP-13) |
| Per-bus HC sweep is O(buses × penetrations) — slow | GAP-05 runtime | M | Reuse `solve_all` process-pool pattern; binary search (GAP-07) cuts solves per bus |
| Reactors-modeled-as-switches on feeder 477 confuse fault/reverse-flow logic | GAP-02/03 correctness | M | Already a known modeling quirk (per plan §6 risks); special-case and document |
| Scope creep toward literal Rule-21/1547 compliance | All plans bloat | M | Hold the line on *analytical parity*, not certification (stated in Target State) |
| pandapower cross-check doesn't cover new criteria (fault, flicker) | Validation gap | L | Cross-check remains a power-flow sanity check; validate new criteria against hand calcs / OpenDSS internals |

---

## Suggested Next Step

Review this report, then invoke `/plan` **three times** — once per plan in the sequencing table (Plan 1 first, as Plans 2–3 depend on its criteria layer). Each plan row already lists its gaps, reusable assets, and phase count, so it can feed `/plan` directly.

---

## Reconciliation with the NREL Framework (2026-06-16)

After this report was drafted, the actual NREL deliverable was located: **"Vietnam Industrial Park Energy Assessments"** (Haley Ross & Sally Williams, NREL for the U.S. Department of State; `Downloads/Vietnam_TEA Framework_UDICO.pdf`, 17 pp., **"Draft — For Review Purposes Only"**). It is a **framework/roadmap** that scopes the analysis — making it the authoritative target, with EPRI/ICA/IEEE as a depth ceiling. Adjustments to the gaps above:

**Criteria correction (NREL §1.1.1 lists five):** voltage, thermal, **power quality**, **protection (fault current)**, **increased power losses**.
- `dss-grid` already computes `pct_losses` ([solver.py:71](src/dss_grid/solver.py)) but never tests it as a violation — **NEW GAP-18 (MEDIUM):** promote power losses to a tracked criterion (a near-free add).
- **GAP-04 reframed:** flicker is a *sub-item of power quality*, not a standalone sixth criterion. Keep, but report under power quality.
- **GAP-03 reframed:** NREL frames back-feed as a **Vietnam/EVN project constraint** ("unless EVN allows power to back-feed, generation must never exceed IP load," §1.5), not a formal ICA-OF criterion. Still implement, but as a constraint check feeding BESS sizing.

**Severity re-rating:**
- **GAP-05 (locational per-bus map): HIGH → MEDIUM.** NREL recommends **fixed-location / iterative** analysis for this project because the install location is pre-selected (§1.1.3). Core deliverable = iterative HC at the candidate interconnection point(s); the full per-bus map is a value-add.

**New gaps from NREL's full scope (the original report covered only Task 1, the rooftop HCA):**

| Gap | Severity | Summary | Existing Assets |
|---|---|---|---|
| **GAP-14: Private Wire / DPPA grid-impact analysis** | HIGH | NREL Task 2 (§1.4–1.5): model a new 22 kV private line connecting the IP feeder to a remote solar+BESS farm; assess feeder impact; size the connection. Entirely missing. | `solver`/`checks` engine; add line + remote source to the OpenDSS model |
| **GAP-15: BESS / storage modeling + sizing** | HIGH | Both NREL tasks hinge on **battery sizing** to absorb excess PV and prevent back-feed (§1.5, §1.6). `dss-grid` HC sweep is PV-only; no `Storage` element handling or dispatch. | `_synthesize_pv` pattern; OpenDSS `Storage`; `ref/.../Storage.dss` exists in SMART-DS sample |
| **GAP-16: Capacity-expansion / techno-economic analysis** | MEDIUM | NREL §1.6: least-cost optimization (NREL's unreleased **CADET**) — when does the private wire pay off vs more onsite solar+storage; cost of unserved load. The "TEA" the framework is named for. | **REopt/PySAM** checkout at `Downloads/reopt-pysam/` is the open path; needs financial inputs + timeseries |
| **GAP-17: Data validation per NREL/IREC best practice** | MEDIUM | NREL §1.2.1 cites Nagarajan & Zakai 2022 (NREL/TP-6A40-82450) §4.2 (model QC) / §4.3 (HCA result validation). `pandapower` cross-check is a start; no formal QC checklist. | [crosscheck.py](src/dss_grid/crosscheck.py); add QC checks |
| **GAP-18: Power-losses criterion** | MEDIUM | NREL's 5th criterion; `pct_losses` computed but not tested. | [solver.py:71](src/dss_grid/solver.py) |

**Alignment wins (no action needed):** `dss-grid` already uses NREL's exact engine (OpenDSS + OpenDSSDirect.py), NREL's recommended **iterative** DER method, and already computes power losses — so the foundation matches NREL's chosen approach.

### Revised sprint sequencing (5 plans)

| Priority | Plan | Gaps |
|---|---|---|
| Plan 1 | Operating-envelope & criteria completeness | GAP-01, 03 (back-feed constraint), 02, 04 (under power quality), **18 (losses)** |
| Plan 2 | Locational & exact HC (iterative-first per NREL) | GAP-05 (re-rated), 07, 08 |
| Plan 3 | Study-grade report & time-series rigor (+ **GAP-17** validation) | GAP-06, 09, 10, **17** |
| **Plan 4 (NEW)** | **Private Wire / DPPA grid-impact + BESS sizing** | **GAP-14, 15** |
| **Plan 5 (NEW)** | **Capacity-expansion / techno-economic (REopt-based)** | **GAP-16** |

Plans 1–3 are updated in place; Plans 4–5 are new files. See `plans/2026-06-16-*-plan.md`.
