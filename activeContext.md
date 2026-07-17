# activeContext — dss-grid

**Last updated:** 2026-07-17

## Current state

**v1.10.0 released.** Plans 1–4 of the NREL/UDICO replication, Task 3 TEA integration, and the
2026-07-15 "next frontier" credibility arc (provenance manifest, measured validation, real
solar/load profiles) are complete through v1.5.0. Now executing
`plans/2026-07-17-protection-stochastic-backlog-execution-plan.md`:

- **PHASE-01 (v1.6.0, done):** Protection is now a real, PV-aware, ratings-aware binding
  criterion (`sweep()` runs an in-place fault study before PV irradiance is zeroed for the
  flicker check, default OFF with no ratings supplied); `dss-grid protection` reports per-bus
  baseline vs PV-scaled fault current; `.gitattributes` normalizes line endings for stable
  cross-platform manifest hashes; root droppings removed.
- **PHASE-02 (v1.7.0, done):** `dss-grid stochastic` reports Monte-Carlo PV-siting HC uncertainty
  (P10/P50/P90) over `stochastic_hosting_capacity`; a content-addressed `SolveCache` memoizes
  repeated (model, level, bus-subset, bounds) solves across trials/runs.
- **PHASE-03 (v1.8.0, done):** `dss-grid runs list`/`runs diff` turn every run's `manifest.json`
  into an actionable index (`runs_registry.py`), including a "same inputs, different results"
  regression signal (`runs diff` exits code 2). The study report now folds in
  `validation.json`/`protection.csv`/`stochastic.json` as conditional sections whenever present.
- **PHASE-04 (v1.9.0, done):** Agent tool-registry parity — 4 → 14 tools, `sweep_hosting_capacity`
  returns SG/OF envelope keys, comparison table gains `HC (SG)`/`HC (OF)` columns. New
  `dss-grid mcp` stdio server (`[mcp]` extra) bridges the full registry to any MCP client.
- **PHASE-05 (v1.10.0, done):** Smart-inverter (IEEE 1547-2018 volt-var/volt-watt) HC comparison
  (`dss-grid smart-inverter`, 15th agent tool) and losses as the fifth binding criterion — both
  default off, so v1.9.0's goldens are unchanged. This completes all five NREL/EPRI-DRIVE
  criteria (voltage, thermal, protection, flicker, losses) plus the reverse-flow screen.
- **PHASE-06 (v1.11.0):** Distribution polish (`study --deck`, release workflow, mkdocs site) —
  planned, not yet executed.

## Task 3 — TEA via REopt fixture replay

- REopt v3 client: deterministic hashing, disk cache, concurrent batches, offline fixture replay.
- Vietnam assumptions: EVN Decision 1279/QD-BCT tariff and pinned SBV-rate study input, with URLs.
- Scenarios: EVN baseline, rooftop PV+BESS, private-wire near, and private-wire far.
- Economics: exact CIT schedule recompute, NPV/LCOE/IRR/payback/bill savings, wire/bay adders.
- Grid: far case uses an assumed 350 MVA, X/R=9 lumped 110/22 kV Thevenin equivalent.
- Real solar/load profiles (v1.5.0): `dss_grid.profiles` ingests measured load CSVs and
  offline-cached PVWatts shapes into both TEA and QSTS.

## Protection criterion (v1.6.0)

- `check_fault_current_violations(..., flag_unknown=False)` defaults OFF instead of flagging
  every energized bus when ratings are unknown.
- `fault_study_in_place(dss)` (in `solver.py`) runs the fault study on the currently-loaded,
  PV-scaled circuit instead of rebuilding the PV-free base circuit.
- `dss_grid.protection.check_protection_impact` binds on outright rating exceedance or
  (optionally) eroded coordination margin; `dss-grid protection` surfaces it per bus.
- The mini-feeder golden HC changed from `0.0`/`0.0` to `100.0`/`50.0` (SG/OF) — this was the
  stub flagging every bus, not a physics regression; see the docstring in
  `tests/test_golden_mini_feeder.py`.

## Provenance & validation (v1.4.0–v1.5.0)

- `manifest.json` (schema version, dss-grid version, git commit, input SHA-256s, resolved
  config) + typed `*.json` result envelopes beside every run's CSVs.
- `dss-grid validate` computes measured replication agreement (voltage RMSE, violation Jaccard,
  loading/loss error) against a partner snapshot dir; a committed, license-safe fingerprint
  regression-guards feeder 475 agreement in CI when `ref/` is present.

## Scope decisions

- CI and normal execution use fixture replay only; no real REopt or PVWatts network calls.
- Economics are DER-versus-EVN-baseline only. Grid-upgrade deferral value is excluded.
- REopt is a single-site approximation constrained by HCA, not CADET network optimization.
- Voltage bases are configurable via `PrivateWireConfig.voltage_bases_kv` (default `[22.0, 0.4]`).
- Protection defaults OFF (no ratings ⇒ no violations); ratings are opt-in via
  `HostingCapacityConfig.interrupting_ratings` / `StudyConfig.interrupting_ratings` or a sidecar
  `interrupting_ratings.yaml` next to a master file.

## Review / results

- Full suite green (17 CLI commands, `dss-grid protection` added in v1.6.0); ruff + mypy clean.
- **Library/studies.py:** `run_tea_study`, `run_private_wire_study`, `run_study` separate
  orchestration from CLI; `run_study` now threads `interrupting_ratings`/`protection_margin_pct`.
- **Config/study:** `StudyConfig` + `load_study_config` enable unified YAML-driven studies.
- **CLI/study:** `dss-grid study examples/study.yaml` runs HCA + private-wire + TEA from one config.
- **Final report:** `reports/2026-05-30-final-dss-grid-replication.html` (historical; the
  one-shot `.report_*.py` generator scripts that produced it were removed as repo hygiene —
  they were already git-ignored and their outputs are committed under `reports/`).
- **Deck:** `present/dss-grid-hosting-capacity.pptx` includes TEA addendum (4 slides).
