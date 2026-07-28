---
title: "Plan 3 — Study-Grade Report & Time-Series Rigor"
date: "2026-06-16"
status: "complete — run_meta/provenance, cited study-report template, sensitivity_sweep, solve_timeseries QSTS and controls comparison all shipped (commits f529fff..71a0659, reports/2026-06-18-plan3-final-report.md)."
request: "Wrap the completed multi-criteria, locational hosting-capacity analytics in a defensible study-grade report document (methodology, data provenance, criteria thresholds with citations, per-criterion results, sensitivity, limitations, recommendations), and add time-series/QSTS analysis plus regulator/LTC/cap-bank voltage-control modeling for rigor."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-06-16_full-grid-report-scope.md"
  - "reports/2026-06-16-full-grid-report-gap-analysis.md"
---

# Plan: Study-Grade Report & Time-Series Rigor

## Objective
Convert `dss-grid`'s output from figures + a templated paragraph into a **defensible study document** — methodology, data provenance, cited criteria thresholds, per-criterion results, sensitivity, limitations, recommendations — and add the two rigor upgrades that separate a study from a screen: **time-series / QSTS** and **regulator/LTC/cap-bank voltage-control interaction**. Consumes the analytics from Plans 1 and 2; naturally sequenced last.

## NREL Framework Reconciliation (2026-06-16)
Shape the report document to NREL's **actual TOC** ("Vietnam Industrial Park Energy Assessments"): Executive Summary → Grid Impact Analysis (HCA intro · violation criteria · load/generation scenarios · DER addition methods · data preparation · tool selection · HC summary) → Private Wire → Capacity Expansion → Conclusion → References — not a generic ICA layout. Plus:
- **Add data validation (GAP-17):** implement the model-QC and HCA-result-validation checks from Nagarajan & Zakai 2022 (NREL/TP-6A40-82450) §4.2/§4.3, cited by NREL §1.2.1 — fold into PHASE-01 (provenance) or add a dedicated phase.
- **Methodology / tool-selection section** must cite NREL's chosen stack (SHIFT, **EMeRGE**, **DISCO**, OpenDSS via OpenDSSDirect.py) and position `dss-grid` as the open EMeRGE/DISCO-equivalent.
- The report must cross-reference Plan 4 (Private Wire) and Plan 5 (Capacity Expansion) so the document spans NREL's full two-task + TEA scope.

## Context Snapshot
- **Current state:** `write_markdown_report` + `_narrative` ([reporter.py:449,553](src/dss_grid/reporter.py)) emit a results-summary paragraph; `write_html_report` ([reporter.py:349](src/dss_grid/reporter.py)) assembles Plotly figures. No methodology/assumptions/provenance/limitations sections, no per-criterion structure, no threshold citations. `solve_timeseries` is a stub raising `NotImplementedError` ([solver.py:192](src/dss_grid/solver.py)). No regulator/cap-control analysis.
- **Desired state:** A standards-shaped report (Jinja2) with the full section skeleton and cited thresholds; per-criterion results tables (the six criteria from Plan 1, locational results from Plan 2); auto-populated provenance/assumptions/limitations; a sensitivity section; a working QSTS path; regulator/LTC/cap modeling whose effect on HC is reported.
- **Key repo surfaces:** [reporter.py](src/dss_grid/reporter.py), [solver.py](src/dss_grid/solver.py) (`solve_timeseries` stub), [agent.py](src/dss_grid/agent.py) (`narrate_run`, provider hook for optional LLM prose), [cli.py](src/dss_grid/cli.py), `present/slide-map.md` (existing narrative arc), `ref/.../run_opendss_analysys.py` (partner QSTS reference).
- **Out of scope:** The new criteria themselves (Plan 1) and locational HC engine (Plan 2) — this plan *reports* and *adds rigor around* them.

## Research Inputs
- `research/2026-06-16_full-grid-report-scope.md` — defines the full-report document structure (methodology, provenance, thresholds-with-citations, per-criterion results, sensitivity, limitations, recommendations) and the QSTS rigor tier above single snapshots. Supplies the threshold citations (EPRI DRIVE, ICA/Rule 21, IEEE 1547-2018) the report must embed.
- `reports/2026-06-16-full-grid-report-gap-analysis.md` — GAP-06/09/10; notes the prior 10-slide deck + `present/slide-map.md` already encode the narrative arc to reuse for the document TOC.

## Assumptions and Constraints
- **ASM-001:** The report renders from run-directory CSVs (the existing `_read_run_csvs` contract, [reporter.py:162](src/dss_grid/reporter.py)) plus a `run_meta.json` capturing config/provenance.
- **ASM-002:** QSTS uses the partner's load-profile approach as reference but stays snapshot-of-record for v1 unless profile data is present; the path must degrade gracefully when no profiles exist.
- **CON-001:** Optional LLM prose must remain behind the existing provider-agnostic `agent` hook (`provider="none"` default) so the report builds with zero API keys.
- **DEC-001:** One commit + HTML report per phase; ruff + mypy clean; 3.12 venv.
- **CON-002:** Depends on Plans 1 and 2 — the per-criterion and locational tables must exist before the document can render them. Do not start before Plan 2 PHASE-04.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Run provenance + assumptions capture | Plans 1-2 | `run_meta.json`, provenance/assumptions section |
| PHASE-02 | Study-grade report skeleton with cited thresholds + per-criterion tables | PHASE-01 | New Jinja report template; per-criterion result sections |
| PHASE-03 | Sensitivity analysis section | PHASE-02 | `sensitivity_sweep` over thresholds/assumptions + figure |
| PHASE-04 | Time-series / QSTS path | Plans 1-2 | `solve_timeseries` implemented; QSTS criteria over steps |
| PHASE-05 | Regulator / LTC / cap-bank interaction | Plan 1 | Voltage-control modeling; HC-with/without-controls comparison |

## Detailed Phases

### PHASE-01 - Run Provenance & Assumptions Capture
**Goal**
Capture, per run, the inputs needed for a defensible report: model files, config, thresholds, scenarios, tool/engine versions.

**Tasks**
- [x] TASK-01-01: Add `write_run_meta(run_dir, config, model_facts)` to [reporter.py](src/dss_grid/reporter.py) emitting `run_meta.json` (master file path + hash, load_mult scenarios, criteria thresholds, OpenDSS/opendssdirect + dss-grid versions, timestamp).
- [x] TASK-01-02: Have `solve`/`hca`/`hca-map` CLI commands write `run_meta.json` into their `output_dir`.
- [x] TASK-01-03: Tests: `run_meta.json` round-trips and contains all required keys.

**Files / Surfaces**
- `src/dss_grid/reporter.py`, `src/dss_grid/cli.py`.

**Dependencies**
- Plans 1-2 (config fields for scenarios/criteria to record).

**Exit Criteria**
- [ ] Every run dir contains a `run_meta.json` with provenance + thresholds; tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-01-01:** Model hashing across multi-file `Redirect` trees. Mitigation: hash the master + included files list; document scope.

### PHASE-02 - Study-Grade Report Skeleton + Cited Thresholds
**Goal**
Produce a document with the full standards-shaped section skeleton and per-criterion results.

**Tasks**
- [x] TASK-02-01: Add a Jinja2 template `src/dss_grid/templates/report.md.j2` with sections: Executive Summary, Methodology, Data Provenance, Assumptions, Criteria & Thresholds (each cited), Per-Criterion Results (×6), Hosting Capacity (feeder + locational), Validation (pandapower), Limitations, Recommendations.
- [x] TASK-02-02: Add a `CRITERIA_CITATIONS` constant mapping each criterion → source (EPRI DRIVE / ICA Rule 21 / IEEE 1547-2018) drawn from `research/2026-06-16_full-grid-report-scope.md`.
- [x] TASK-02-03: Rewrite `write_markdown_report` ([reporter.py:449](src/dss_grid/reporter.py)) to render the template from `_read_run_csvs` + `run_meta.json`, preserving the optional-LLM narrative via the existing `agent` provider hook (`narrate_run`, [agent.py:387](src/dss_grid/agent.py)).
- [x] TASK-02-04: Mirror the new sections into `write_html_report` ([reporter.py:349](src/dss_grid/reporter.py)); reuse all `_fig_*` builders + Plan 2's `_fig_hc_map`.
- [x] TASK-02-05: Tests: rendered report contains every required section and at least one citation per criterion.

**Files / Surfaces**
- `src/dss_grid/templates/report.md.j2` (new), `src/dss_grid/reporter.py`.

**Dependencies**
- PHASE-01.

**Exit Criteria**
- [ ] `dss-grid report <run_dir>` emits a document with all sections, per-criterion tables, and cited thresholds.
- [ ] Tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-02-01:** Template/CSV coupling brittle if Plan 1/2 column names drift. Mitigation: a single `_read_run_csvs` adapter; assert required columns with clear errors.

### PHASE-03 - Sensitivity Analysis Section
**Goal**
Show how HC moves with the key assumptions/thresholds.

**Tasks**
- [x] TASK-03-01: Add `sensitivity_sweep(master_file, params)` re-running HC across varied `min_load_mult`, voltage bounds, and flicker threshold (reusing Plan 1 `sweep`).
- [x] TASK-03-02: Add `_fig_sensitivity(df)` (tornado/line) to [reporter.py](src/dss_grid/reporter.py); render into the report's Sensitivity section.
- [x] TASK-03-03: Tests: sensitivity table has one row per varied parameter with a resulting HC.

**Files / Surfaces**
- `src/dss_grid/hosting_capacity.py`, `src/dss_grid/reporter.py`.

**Dependencies**
- PHASE-02.

**Exit Criteria**
- [ ] Report's Sensitivity section shows HC vs each key assumption with a figure; tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-03-01:** Sensitivity multiplies runtime. Mitigation: small curated parameter set; reuse process pool.

### PHASE-04 - Time-Series / QSTS Path
**Goal**
Implement the time-series solve the partner code had and the stub promises.

**Tasks**
- [x] TASK-04-01: Implement `solve_timeseries(master_file, n_steps)` ([solver.py:192](src/dss_grid/solver.py)) using OpenDSS `Set Mode=Daily`/`number=1` stepping; collect per-step `SolveResult` + criteria.
- [x] TASK-04-02: Add a graceful no-profile fallback (synthetic 24-step PV/load shapes) when load-profile data is absent; reference `ref/.../run_opendss_analysys.py` for the profile-read pattern but keep it optional.
- [x] TASK-04-03: Add `dss-grid timeseries <master_file>` CLI + a time-series CSV (per-step min/max voltage, losses, violations) and a `_fig_timeseries`.
- [x] TASK-04-04: Tests on the mini fixture: N steps produce N results; criteria evaluated per step.

**Files / Surfaces**
- `src/dss_grid/solver.py`, `src/dss_grid/reporter.py`, `src/dss_grid/cli.py`.

**Dependencies**
- Plans 1-2 (criteria + evaluator reuse).

**Exit Criteria**
- [ ] `dss-grid timeseries` runs a 24-step QSTS on 475 (synthetic shapes ok), writes per-step CSV + figure.
- [ ] `solve_timeseries` no longer raises `NotImplementedError`; tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-04-01:** Partner QSTS used `multiprocessing.Pool` + matplotlib Agg (Windows-fragile, per `2026-05-25` lessons). Mitigation: single-process stepping + Plotly; no Pool.

### PHASE-05 - Regulator / LTC / Cap-Bank Interaction
**Goal**
Model voltage-control devices and report their effect on HC.

**Tasks**
- [x] TASK-05-01: Detect `RegControl`/`CapControl` elements; add `controls_present(dss)` to [checks.py](src/dss_grid/checks.py) or solver.
- [x] TASK-05-02: Add an HC comparison: with controls active vs controls fixed/off, reusing Plan 1's evaluator; report the HC delta (controls typically raise HC — research brief: "voltage regulation functions could increase DER hosting capacity").
- [x] TASK-05-03: Add a report sub-section + table for the controls comparison.
- [x] TASK-05-04: Tests on a fixture with a regulator: HC-with-controls ≥ HC-without.

**Files / Surfaces**
- `src/dss_grid/checks.py` or `solver.py`, `src/dss_grid/hosting_capacity.py`, `src/dss_grid/reporter.py`.

**Dependencies**
- Plan 1 (evaluator).

**Exit Criteria**
- [ ] Controls comparison appears in the report with an HC delta; tests pass; ruff + mypy clean; phase HTML report + commit.

**Phase Risks**
- **RISK-05-01:** UDICO 475/477 may have no regulators (only the source + transformers). Mitigation: exercise on a fixture/IEEE feeder with a regulator; report "no controls present" gracefully for UDICO.

## Verification Strategy
- **TEST-001:** `pytest -q` — provenance, report-section, sensitivity, QSTS, and controls tests plus existing suite green.
- **TEST-002:** `ruff check . && mypy src` clean.
- **MANUAL-001:** `dss-grid report runs/hca` — open the rendered HTML/markdown; confirm all sections, cited thresholds, per-criterion tables, sensitivity, and limitations are present.
- **MANUAL-002:** `dss-grid timeseries ref/.../475/Master.dss` — confirm a 24-step run and figure.
- **OBS-001:** Per-phase HTML report + single commit.

## Risks and Alternatives
- **RISK-001:** The document over-claims regulatory compliance. Mitigation: the Methodology/Limitations sections state *analytical parity*, not Rule-21/1547 certification (network is Vietnamese).
- **ALT-001:** Use the `present` skill / PPTX as the deliverable instead of a markdown/HTML document. Rejected as the primary artifact — the study document must be reproducible from run CSVs; the deck (already built, GAP-02) remains the executive summary layer on top.

## Grill Me
1. **Q-001:** Is the primary deliverable the reproducible HTML/markdown study document, an updated PPTX deck, or both?
   - **Recommended default:** The reproducible HTML/markdown document is the system of record; refresh the existing deck from its figures as a secondary step.
   - **Why this matters:** Determines where PHASE-02 effort concentrates and whether the deck pipeline (`present/build_deck.py`) is in scope.
   - **If answered differently:** "Deck-first" shifts effort to `present/` and the slide-map; "both" adds a deck-refresh phase.
2. **Q-002:** Do we have real load-profile / time-series data for the UDICO feeders, or should QSTS run on synthetic shapes?
   - **Recommended default:** Synthetic 24-step PV/load shapes (clearly labeled illustrative) since the partner's parquet profiles are NREL SMART-DS, not UDICO.
   - **Why this matters:** Sets QSTS realism and whether PHASE-04 builds a profile-ingestion path.
   - **If answered differently:** Real profiles make QSTS a headline result and pull in the partner's parquet-read path (otherwise out of scope per the 2026-05-25 plan §8).

## Suggested Next Step
Complete Plans 1 and 2 first. Then answer the Grill Me questions and execute PHASE-01.
