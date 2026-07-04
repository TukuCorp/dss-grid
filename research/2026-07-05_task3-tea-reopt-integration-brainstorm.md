---
title: "Task 3 TEA via REopt API + Far-Case Private Wire"
date: "2026-07-05"
type: "brainstorm"
depth: "deep"
source_request: "take this repo to the next level"
slug: "task3-tea-reopt-integration"
---

# Brainstorm: Task 3 TEA via REopt API + Far-Case Private Wire

## Problem & Why Now
<!-- seeds /plan ## Objective -->
dss-grid has fully delivered NREL Tasks 1 (rooftop solar+storage HCA) and 2 (private-wire/DPPA grid impact with BESS sizing), but Task 3 — the capacity-expansion / techno-economic analysis — exists only as a draft plan (`plans/2026-06-16-capacity-expansion-tea-plan.md`). Until the TEA exists, the repo cannot answer the questions the NREL/UDICO framework was scoped to answer: is rooftop PV+BESS economic for the industrial park, and at what distance does a private wire stop paying? The primary consumer is **NREL/UDICO replication parity** — Allotrope needs comparable numbers to cross-check and advise on NREL's draft report. Secondary gap: the far-case private wire (110/22 kV path) is a `NotImplementedError` stub at `private_wire.py:129`, which also blocks a far-case TEA scenario.

Success = a study-grade TEA: a `dss-grid tea` CLI command producing NPV/LCOE/IRR/payback/bill-savings tables and figures that slot into the existing STUDY_REPORT.md and deck, cross-checkable against NREL's numbers when their draft lands, tested offline via recorded fixtures.

## Current vs Desired State
<!-- seeds /plan ## Context Snapshot -->
- **Current state:** Single package `src/dss_grid/` (~4,600 LOC, 13 Typer CLI commands, ~153 tests, ruff+mypy-clean CI on Py 3.11/3.12). HCA produces feeder-level and per-bus MW caps; private-wire (near case) produces a bisection-sized BESS under a no-export/backfeed constraint; QSTS uses 24-step synthetic shapes; reporter.py renders CSV + Plotly HTML + Jinja2 markdown + PNG deck assets; crosscheck.py validates against pandapower (<0.5%). No economics module of any kind. `activeContext.md` is stale (pre-dates Plans 1–4 completion). Real feeders (UDICO TuyHaStation3T 475/477) live gitignored in `ref/`; CI runs on a bundled synthetic mini feeder.
- **Desired state:** Task 3 TEA built on the hosted NREL REopt API — four-plus scenario matrix (EVN grid-only baseline, park-level rooftop PV+BESS behind-the-meter, private-wire near case, private-wire far case, breakeven-distance sweep), Vietnam-specific financial inputs with cited provenance, tornado sensitivity, an internal cashflow recompute guarding REopt outputs at ±2%, results flowing into STUDY_REPORT/deck/agent narration. Far-case private wire implemented via a lumped 110 kV source equivalent. `activeContext.md` refreshed.
- **Key repo surfaces:** `config.py` (add `TEAConfig`), new `tea.py` + `reopt_client.py`, `private_wire.py` (far-case stub at line 129), `reporter.py` (TEA section + figures), `agent.py` (TEA narration), `cli.py` (new `tea` command), `runs/<name>/` (input handoff + outputs), `tests/` (fixture-replay pattern), `present/` (deck), `activeContext.md`.

## Resolved Decisions
<!-- the grilled Q&A; each one keeps /plan's Grill Me empty -->
- **DEC-001:** North star is completing the NREL three-task scope with Task 3 TEA — the drafted-but-unbuilt piece the repo exists to deliver.
- **DEC-002:** Primary audience is NREL/UDICO replication parity — same criteria and comparable numbers so Allotrope can cross-check NREL's draft report.
- **DEC-003:** Success bar is a study-grade TEA report section (CLI + tables + figures integrated into STUDY_REPORT), not hard numeric parity (blocked on NREL's draft) and not a full REopt-equivalent optimizer.
- **DEC-004:** TEA engine is the **hosted NREL REopt API** exclusively — no local REopt.jl, no PySAM backend, no homegrown optimizer. Vietnam inputs override the US-centric defaults.
- **DEC-005:** Offline/CI strategy is the **recorded-fixture pattern**: thin API client, real responses stored as JSON fixtures, tests replay fixtures, live calls only when a key is present — mirrors the existing ref-gated regression pattern.
- **DEC-006:** Scenario matrix (all in scope): (a) park-level rooftop PV+BESS behind-the-meter, (b) private-wire farm near case, (c) grid-only/EVN baseline counterfactual, (d) breakeven-distance sweep. Far case joins later per DEC-025.
- **DEC-007:** Sizing authority: **REopt optimizes sizes with grid limits as constraints** — HCA-derived MW caps as REopt max bounds, bisection BESS size as a floor for the private-wire case.
- **DEC-008:** 8760 profiles are **synthesized from the existing 24-step shapes** — tiled/seasonalized with weekday/weekend structure and monthly PV scaling from a Vietnam solar resource (PVWatts/NSRDB at the site lat/lon). No new measured-data dependency.
- **DEC-009:** Vietnam financial inputs come from a **one-time research pass into a cited, versioned `tea_defaults.yaml`** (EVN industrial TOU tariff, DPPA decree pricing, regional PV/BESS capex, ~10% discount rate), every value overridable in ProjectConfig.
- **DEC-010:** Tariff is modeled as **full EVN 3-period TOU (22 kV industrial class) via a REopt custom rate** — flat rates would misstate BESS arbitrage value. Demand-charge component included only if the research pass confirms EVN's schedule has one.
- **DEC-011:** Currency: **USD internally at a pinned, config-recorded exchange rate; dual USD/VND display** for tariff-derived figures in reports.
- **DEC-012:** Private-wire line cost is an **own parameterized $/km model outside REopt** (22 kV overhead, cited VN/SEA reference costs, config-overridable), applied as an adder to REopt's capital-cost fields; sweepable over distance.
- **DEC-013:** No-export constraint enforced **natively in REopt (export limit = 0 / can_export off)** so dispatch and sizing internalize the EVN backfeed policy, matching `check_backfeed`.
- **DEC-014:** Reported metrics: **NPV, LCOE, simple payback, IRR, year-1 bill savings & savings fraction** (vs the grid-only baseline). Breakeven line length is derived from the distance sweep — the NPV-vs-km curve with the zero-crossing annotated — rather than a standalone metric.
- **DEC-015:** Ownership structure: **direct ownership, single entity** (tenant for rooftop, park developer for private wire) — REopt's simplest financing, fewest speculative assumptions.
- **DEC-016:** Analysis horizon **configurable in TEAConfig, default 25 years**, with one BESS replacement (REopt-native replacement cost).
- **DEC-017:** Sensitivity is a **one-at-a-time tornado** over tariff escalation, PV capex, BESS capex, discount rate, and exchange rate, rendered as a tornado chart; reuses the existing `sensitivity` CLI pattern; each variation is one cached REopt call.
- **DEC-018:** Code layout: **two flat modules — `reopt_client.py`** (submit, poll, cache, fixture replay) **and `tea.py`** (scenario assembly, wire-capex adder, metrics extraction, sweep) — mirroring the solver/hosting_capacity split; no subpackage.
- **DEC-019:** Data handoff: TEA **reads grid results from `runs/<name>/` CSVs + run_meta.json** via a `--from-run` flag — decoupled and re-runnable, same pattern as report consumption.
- **DEC-020:** CLI: **one `tea` command with flags** (`--scenario rooftop|private-wire|baseline|all`, `--from-run <dir>`, `--sweep-distance`), consistent with `hca`/`private-wire` style, writing to `runs/<name>/`.
- **DEC-021:** API key via **`NREL_API_KEY` env var; every scenario request hashed → response cached on disk** under the run dir. Re-runs are free/offline; cache files double as test fixtures.
- **DEC-022:** Validation guard: an **independent internal cashflow recompute** (NPV/LCOE from REopt's returned dispatch + our tariff) asserted against REopt's own metrics — the TEA analog of crosscheck.py.
- **DEC-023:** Long runs use **concurrent submit + poll with a rich progress display**; results cache as they land, so a full sweep completes in roughly one optimization's wall time.
- **DEC-024:** Config enters as a **`TEAConfig` Pydantic model in config.py** (mirroring PrivateWireConfig), defaulting from `tea_defaults.yaml`, YAML-loadable and validated.
- **DEC-025:** Test suite covers: fixture-replay E2E per scenario type, scenario-builder request-assembly tests (caps, no-export, TOU, wire adder — no API), and cashflow-recompute unit tests against hand-computed toy cases. **No key-gated live smoke test** was selected; schema drift is caught manually when refreshing fixtures.
- **DEC-026:** Taxes: **model Vietnam CIT + renewables incentives** (user override of the pre-tax recommendation — investor-relevant fidelity matters here).
- **DEC-027:** CIT method: **NPV-equivalent effective levelized tax rate fed to REopt** (constant-rate limitation), while the internal cashflow recompute models the exact year-by-year holiday/reduction schedule and serves as the authoritative reported numbers.
- **DEC-028:** Ride-alongs all in scope: activeContext.md refresh, agent.py TEA narration, far-case private wire, deck regeneration with TEA slides.
- **DEC-029:** Far case modeled as a **lumped 110 kV Thevenin source equivalent** (short-circuit MVA + X/R from typical VN substation data, config-overridable) with a new 22 kV bay — no explicit transmission modeling, no data request to NREL.
- **DEC-030:** Far case gets a **full TEA scenario** including participation in the breakeven-distance sweep (with a substation-interconnection cost adder).
- **DEC-031:** Sequencing: **TEA core (client + rooftop/baseline) → private-wire economics + distance sweep → far-case grid + TEA → polish** (tornado, reporter/deck/agent, activeContext refresh).
- **DEC-032:** Rooftop scenario runs at **park-level aggregate** (one REopt run on aggregated feeder load with the feeder-level HCA cap) — matches available data and NREL's feeder-level framing.
- **DEC-033:** Recompute tolerance: **warn at ±2%, fail at ±5% on NPV/LCOE** — absorbs REopt's internal finance conventions while catching unit/currency/tariff-mapping errors.
- **DEC-034:** (Self-resolved) Target the **REopt API v3 stable endpoint** on developer.nrel.gov; add `httpx` (or `requests`) as a dependency under a new `tea` extra alongside the existing `agent`/`report` extras.

## Assumptions & Constraints
<!-- seeds /plan ## Assumptions and Constraints -->
- **ASM-001:** The hosted REopt API accepts non-US locations (lat/lon in Vietnam) with custom tariffs and custom solar resource; if its PV production model can't resolve the site, PVWatts-derived 8760 PV profiles will be supplied explicitly.
- **ASM-002:** NSRDB/Himawari solar resource data covers the KCN Nhon Trach site for monthly PV scaling.
- **ASM-003:** O&M costs, PV degradation (~0.5%/yr), BESS round-trip efficiency and replacement year are set from cited regional references during the `tea_defaults.yaml` research pass rather than interrogated per-value.
- **ASM-004:** EVN 22 kV industrial TOU periods/prices and the DPPA decree framework are publicly documentable; exact tenant contract terms are not required for the park-level aggregate.
- **ASM-005:** The pinned VND/USD exchange rate is recorded in config/run_meta for reproducibility; rate risk appears only via the tornado.
- **CON-001:** CI must stay offline — no REopt calls in GitHub Actions; all CI-path tests replay recorded fixtures.
- **CON-002:** Real feeder data stays gitignored in `ref/`; TEA fixtures must be derived from the synthetic mini feeder or scrubbed of partner data.
- **CON-003:** Python 3.11–3.12, hatchling, ruff+mypy-clean; flat-module package convention (no subpackages).
- **CON-004:** REopt API rate limits and 1–5 min solve times constrain sweep design; caching + concurrency are mandatory, and sweep resolution should default modest (~8–12 distance points).
- **CON-005:** REopt accepts only a constant tax rate; time-varying VN CIT incentives must be levelized for REopt and modeled exactly only in the internal recompute (DEC-027).

## Approaches Considered
<!-- seeds /plan ## Risks and Alternatives -->
- **Chosen:** Hosted NREL REopt API with recorded-fixture testing, grid limits passed as sizing constraints, Vietnam inputs via cited config defaults — maximizes NREL replication parity while preserving the repo's offline-CI and config-driven architecture.
- **ALT-001:** Local REopt.jl / reopt-pysam checkout — no API dependency, but heavy Julia/setup burden and drift from what NREL themselves run; rejected.
- **ALT-002:** PySAM cashflow models — solid finance, no dispatch optimization, weaker parity; rejected.
- **ALT-003:** Homegrown lightweight TEA module as the engine — fully testable but owns all finance math and duplicates REopt; rejected as engine, though a slim version survives as the validation recompute (DEC-022).
- **ALT-004:** Fixed sizes from the grid study (no economic sizing) — simpler, but never explores smaller-but-more-profitable systems; rejected in favor of REopt-sizes-within-caps.
- **ALT-005:** Waiting on NREL's assumption set / real interval data before building — perfect parity but unbounded delay; rejected in favor of cited defaults with overrides.

## Out of Scope
- Real measured timeseries ingestion (SMART-DS or UDICO interval data) — synthetic 8760s only.
- Third-party PPA/ESCO financing structures and DPPA contract-price modeling (direct ownership only).
- Monte Carlo uncertainty analysis; tornado only.
- Web UI / dashboard; DER-siting optimization; unbalanced 3-phase cross-check.
- Per-tenant TEA runs (park-level aggregate only).
- Hard numeric parity with NREL's draft report (becomes a follow-up cross-check task once their numbers exist).
- Key-gated live API smoke tests in CI.

## Open Questions
<!-- the few that survived; seed /plan ## Grill Me. -->
1. **Q-001:** Which exact EVN tariff decision (retail tariff schedule version/year) and which VND/USD rate should be pinned as the citable baseline?
   - **Recommended default:** Latest published EVN retail tariff decision at build time and the State Bank of Vietnam central rate on the run date, both recorded in `tea_defaults.yaml` with source URLs.
   - **Why this matters:** Every economic output scales with these two numbers; NREL cross-checks will fail if the vintages differ.
2. **Q-002:** For the far-case substation, what short-circuit MVA / X/R should the lumped 110 kV equivalent default to if no UDICO data materializes?
   - **Recommended default:** Typical 110/22 kV VN distribution substation values (e.g. ~250–500 MVA fault level, X/R ≈ 8–10), flagged as assumed in the report.
   - **Why this matters:** Sets voltage stiffness at the far POC, which drives whether the far case binds on voltage or thermal criteria.
3. **Q-003:** Does NREL's Task 3 framing include grid-upgrade-deferral value or capacity-expansion comparison beyond the DER-vs-tariff economics (their draft may reveal this)?
   - **Recommended default:** Ship DER-vs-baseline economics now; add deferral valuation only if NREL's draft includes it.
   - **Why this matters:** Could add a whole scenario class; better to discover before the report is finalized.

## Suggested Next Step
Run `/plan task3-tea-reopt-integration` to turn this into a multi-phase implementation plan.
