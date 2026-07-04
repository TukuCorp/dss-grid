# activeContext — dss-grid

**Last updated:** 2026-07-05

## Current state

Plans 1–4 of the NREL/UDICO replication are complete: operating-envelope criteria,
locational exact hosting capacity, study-grade time series/reporting, and near-case
private-wire/BESS analysis. Task 3 TEA integration is implemented across five phases.

## Task 3 — TEA via REopt fixture replay

- REopt v3 client: deterministic hashing, disk cache, concurrent batches, offline fixture replay.
- Vietnam assumptions: EVN Decision 1279/QD-BCT tariff and pinned SBV-rate study input, with URLs.
- Scenarios: EVN baseline, rooftop PV+BESS, private-wire near, and private-wire far.
- Economics: exact CIT schedule recompute, NPV/LCOE/IRR/payback/bill savings, wire/bay adders.
- Grid: far case uses an assumed 350 MVA, X/R=9 lumped 110/22 kV Thevenin equivalent.
- Outputs: distance breakeven, tornado sensitivity, report/PNG figure builders, agent narration.

## Scope decisions

- CI and normal execution use fixture replay only; no real REopt calls were made.
- Economics are DER-versus-EVN-baseline only. Grid-upgrade deferral value is excluded.
- REopt is a single-site approximation constrained by HCA, not CADET network optimization.

## Review / results

Implementation is present in the working tree. Per-phase commits and final push are blocked because
the managed environment mounts `.git` read-only. Full pytest/mypy execution is also blocked by the
repository venv referencing a missing uv-managed Python runtime; `ruff check src tests` remains the
available validation gate.
