# activeContext — dss-grid

**Last updated:** 2026-07-18

## Current state

**v1.11.0 released.** Plans 1–4 of the NREL/UDICO replication, Task 3 TEA integration, the
2026-07-15 "next frontier" credibility arc (provenance manifest, measured validation, real
solar/load profiles), and all six phases of
`plans/2026-07-17-protection-stochastic-backlog-execution-plan.md` are **complete**:

- **PHASE-01 (v1.6.0):** Protection is a real, PV-aware, ratings-aware binding criterion
  (`sweep()` runs an in-place fault study before PV irradiance is zeroed for the flicker check,
  default OFF with no ratings supplied); `dss-grid protection` reports per-bus baseline vs
  PV-scaled fault current; `.gitattributes` normalizes line endings for stable cross-platform
  manifest hashes; root droppings removed.
- **PHASE-02 (v1.7.0):** `dss-grid stochastic` reports Monte-Carlo PV-siting HC uncertainty
  (P10/P50/P90) over `stochastic_hosting_capacity`; a content-addressed `SolveCache` memoizes
  repeated (model, level, bus-subset, bounds) solves across trials/runs.
- **PHASE-03 (v1.8.0):** `dss-grid runs list`/`runs diff` turn every run's `manifest.json` into
  an actionable index (`runs_registry.py`), including a "same inputs, different results"
  regression signal (`runs diff` exits code 2). The study report folds in
  `validation.json`/`protection.csv`/`stochastic.json` as conditional sections whenever present.
- **PHASE-04 (v1.9.0):** Agent tool-registry parity — 4 → 14 tools, `sweep_hosting_capacity`
  returns SG/OF envelope keys, comparison table gains `HC (SG)`/`HC (OF)` columns. `dss-grid mcp`
  stdio server (`[mcp]` extra) bridges the full registry to any MCP client.
- **PHASE-05 (v1.10.0):** Smart-inverter (IEEE 1547-2018 volt-var/volt-watt) HC comparison
  (`dss-grid smart-inverter`, 15th agent tool) and losses as the fifth binding criterion — both
  default off. This completes all five NREL/EPRI-DRIVE criteria (voltage, thermal, protection,
  flicker, losses) plus the reverse-flow screen.
- **PHASE-06 (v1.11.0):** `dss-grid study --deck` builds a client-ready `.pptx` (new `[deck]`
  extra); a tag-triggered GitHub Release workflow builds sdist/wheel (no PyPI publish); an
  mkdocs site (`docs/`, CLI reference + full `StudyConfig` schema) builds `--strict` in a new CI
  job; a feeder-477 validation fingerprint extends the measured-replication regression guard
  (feeder 475 + 477, both machine-epsilon agreement). **Pending** (documented, not blocking): a
  committed real-site PVWatts cache for `examples/study.yaml` needs a `PVWATTS_API_KEY` not
  available in this environment — `profiles.pvwatts_pv_profile` already supports it whenever a
  key is supplied.

**The 2026-07-17 execution plan is fully shipped.** Next candidate work is the still-open
2026-07-11 backlog's remaining scope beyond what this plan already absorbed (agent/MCP parity and
physics fidelity were completed here) — see `plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md`
for anything not superseded, or a fresh brainstorm for the next frontier.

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
  `tests/test_golden_mini_feeder.py`. No golden literal has moved since (all later phases'
  new criteria default off).

## Provenance & validation (v1.4.0–v1.11.0)

- `manifest.json` (schema version, dss-grid version, git commit, input SHA-256s, resolved
  config) + typed `*.json` result envelopes beside every run's CSVs.
- `dss-grid validate` computes measured replication agreement (voltage RMSE, violation Jaccard,
  loading/loss error) against a partner snapshot dir; committed, license-safe fingerprints
  regression-guard feeder 475 **and** feeder 477 agreement (both machine-epsilon) when `ref/` is
  present locally.
- `dss-grid runs list`/`runs diff` (v1.8.0) turn the manifest layer into an actionable index,
  including a same-inputs-different-results regression signal.

## Distribution surfaces (v1.9.0–v1.11.0)

- `dss-grid mcp`: MCP stdio server over the 15-tool agent registry (`[mcp]` extra).
- `dss-grid study --deck`: client `.pptx` deck builder (`[deck]` extra, `src/dss_grid/deck.py`).
- `docs/` + `mkdocs.yml`: CLI reference + `StudyConfig`/`TEAConfig`/`PrivateWireConfig` schema
  docs, built `--strict` in CI (`docs` job).
- `.github/workflows/release.yml`: pushing a `v*` tag builds sdist+wheel and attaches them to a
  GitHub Release (manual `uv publish` for PyPI — documented in README "Releases").

## Scope decisions

- CI and normal execution use fixture replay only; no real REopt or PVWatts network calls.
- Economics are DER-versus-EVN-baseline only. Grid-upgrade deferral value is excluded.
- REopt is a single-site approximation constrained by HCA, not CADET network optimization.
- Voltage bases are configurable via `PrivateWireConfig.voltage_bases_kv` (default `[22.0, 0.4]`).
- Protection defaults OFF (no ratings ⇒ no violations); ratings are opt-in via
  `HostingCapacityConfig.interrupting_ratings` / `StudyConfig.interrupting_ratings` or a sidecar
  `interrupting_ratings.yaml` next to a master file.
- Losses and smart-inverter criteria default OFF/unused, matching protection's pattern —
  every optional criterion in this tool is opt-in, never silently on.
- No PyPI publish is automated; the release workflow only attaches build artifacts to GitHub
  Releases (an explicit choice, not an oversight — see CHANGELOG v1.11.0).

## Review / results

- Full suite green (20 top-level CLI commands + 1 `runs` command group); ruff + mypy clean.
  As of the 2026-07-25 criteria-integrity plan's PHASE-03 (v1.14.0): 306 tests, measured coverage
  81% (`pytest -q --cov=dss_grid --cov-report=term-missing`).
- **Library/studies.py:** `run_tea_study`, `run_private_wire_study`, `run_study` separate
  orchestration from CLI; `run_study` threads `interrupting_ratings`/`protection_margin_pct`/
  `losses_max_increase_pct`.
- **Config/study:** `StudyConfig` + `load_study_config` enable unified YAML-driven studies,
  including every criterion's optional thresholds.
- **CLI/study:** `dss-grid study examples/study.yaml [--deck]` runs HCA + private-wire + TEA
  (+ deck) from one config.
- **Agent:** 15-tool registry (`build_default_registry()`), served over both the scripted/LLM
  agent loops and MCP.
- **Final report:** `reports/2026-05-30-final-dss-grid-replication.html` (historical) and
  `reports/2026-07-17-final-phase-01-02-protection-stochastic.html` (phases 1–2 of this plan).
- **Deck:** `present/dss-grid-hosting-capacity.pptx` (legacy, template-based) and the new
  generic `dss-grid study --deck` builder for any run.
