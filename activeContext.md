# activeContext — dss-grid

**Last updated:** 2026-07-09

## Current state

**v1.0.0 released.** Plans 1–4 of the NREL/UDICO replication are complete. Task 3 TEA integration is complete. Foundation-first hardening (phases 3–5 of next-level plan) is complete.

## Task 3 — TEA via REopt fixture replay

- REopt v3 client: deterministic hashing, disk cache, concurrent batches, offline fixture replay.
- Vietnam assumptions: EVN Decision 1279/QD-BCT tariff and pinned SBV-rate study input, with URLs.
- Scenarios: EVN baseline, rooftop PV+BESS, private-wire near, and private-wire far.
- Economics: exact CIT schedule recompute, NPV/LCOE/IRR/payback/bill savings, wire/bay adders.
- Grid: far case uses an assumed 350 MVA, X/R=9 lumped 110/22 kV Thevenin equivalent.
- Outputs: distance breakeven, tornado sensitivity, report/PNG figure builders, agent narration.
- Deck: TEA slides (metrics, breakeven, tornado) appended via `present/append_tea_slides.py`.
- Agent: `narrate_tea()` wired into the deterministic scripted plan's comparison report.

## Foundation-first hardening (next-level plan)

- **PHASE-01:** Green suite + golden regression + model ID refresh + README update (completed prior)
- **PHASE-02:** Reporting subpackage refactor (completed prior)
- **PHASE-03:** Thin CLI + library study functions (`studies.py` with `run_tea_study`, `run_private_wire_study`)
- **PHASE-04:** Unified study driver (`dss-grid study study.yaml` + `StudyConfig` + `run_study`)
- **PHASE-05:** Configurable voltage bases, CHANGELOG.md, version bump to 1.0.0

## Scope decisions

- CI and normal execution use fixture replay only; no real REopt calls were made.
- Economics are DER-versus-EVN-baseline only. Grid-upgrade deferral value is excluded.
- REopt is a single-site approximation constrained by HCA, not CADET network optimization.
- Voltage bases are configurable via `PrivateWireConfig.voltage_bases_kv` (default `[22.0, 0.4]`).

## Review / results

- **176 tests pass** offline (171 original + 5 new from phases 3–4); ruff clean.
- **Library/studies.py:** `run_tea_study`, `run_private_wire_study`, `run_study` separate orchestration from CLI.
- **Config/study:** `StudyConfig` + `load_study_config` enable unified YAML-driven studies.
- **CLI/study:** `dss-grid study examples/study.yaml` runs HCA + private-wire + TEA from one config.
- **Version:** 1.0.0 (Production/Stable); CHANGELOG.md documents all changes.
- **Final report:** `reports/2026-05-30-final-dss-grid-replication.html` (from `.report_final.py`).
- **Deck:** `present/dss-grid-hosting-capacity.pptx` includes TEA addendum (4 slides).
- **TEA PNGs:** `present/assets/charts/tea_metrics.png`, `tea_breakeven.png`, `tea_tornado.png`.
