# activeContext — dss-grid

**Last updated:** 2026-07-09

## Current state

Plans 1–4 of the NREL/UDICO replication are complete: operating-envelope criteria,
locational exact hosting capacity, study-grade time series/reporting, and near-case
private-wire/BESS analysis. Task 3 TEA integration is complete across all five phases.

## Task 3 — TEA via REopt fixture replay

- REopt v3 client: deterministic hashing, disk cache, concurrent batches, offline fixture replay.
- Vietnam assumptions: EVN Decision 1279/QD-BCT tariff and pinned SBV-rate study input, with URLs.
- Scenarios: EVN baseline, rooftop PV+BESS, private-wire near, and private-wire far.
- Economics: exact CIT schedule recompute, NPV/LCOE/IRR/payback/bill savings, wire/bay adders.
- Grid: far case uses an assumed 350 MVA, X/R=9 lumped 110/22 kV Thevenin equivalent.
- Outputs: distance breakeven, tornado sensitivity, report/PNG figure builders, agent narration.
- Deck: TEA slides (metrics, breakeven, tornado) appended via `present/append_tea_slides.py`.
- Agent: `narrate_tea()` wired into the deterministic scripted plan's comparison report.

## Scope decisions

- CI and normal execution use fixture replay only; no real REopt calls were made.
- Economics are DER-versus-EVN-baseline only. Grid-upgrade deferral value is excluded.
- REopt is a single-site approximation constrained by HCA, not CADET network optimization.

## Review / results

- **171 tests pass** offline; ruff clean.
- **PHASE-03/04/05 gaps closed:** agent narration integrated, deck TEA slides + PNGs generated.
- **Final report:** `reports/2026-05-30-final-dss-grid-replication.html` (from `.report_final.py`).
- **Deck:** `present/dss-grid-hosting-capacity.pptx` now includes TEA addendum (4 slides).
- **TEA PNGs:** `present/assets/charts/tea_metrics.png`, `tea_breakeven.png`, `tea_tornado.png`.
