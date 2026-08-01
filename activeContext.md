# activeContext — dss-grid

**Last updated:** 2026-07-25

## Current state

**CORRECTION (2026-08-01):** the previous "Full suite green" claim below (Review / results) was
**not verified against CI** and was false. GitHub Actions run `30154125137` on `main` @ `6fe202a`
(v1.17.0) failed 5 of 7 jobs: `test-locked` segfaulted (`Fatal Python error: Segmentation fault`,
exit 139) inside an MCP tool call issued via `asyncio.to_thread` after the OpenDSS engine had
already been touched in-process — `opendssdirect` is a process-global singleton and cannot
tolerate concurrent/cross-thread entry, per `solver.py`'s own docstring. All four `test` matrix
jobs failed `--cov-fail-under=80` at 75.59% because that job installs only `[dev,report]`, so
`pytest.importorskip`-gated files (`test_mcp_server.py`, `test_deck.py`, etc.) silently vanished
from both the pass count and the coverage denominator. `v1.17.1`
(`plans/2026-07-25-engine-safety-fidelity-remediation-plan.md` PHASE-01) fixes both: MCP tool
dispatch now runs in a dedicated `ProcessPoolExecutor(max_workers=1)` child process instead of an
event-loop thread, and the `test` job installs every extra
(`[dev,report,mcp,deck,tea]`). **This branch could not be pushed to trigger a live CI run** (no
push authorization in this session) — the `--cov-fail-under` value below was measured locally with
every extra installed, per the plan's own documented fallback (ASM-004), not read from a passing
CI run. A human must push this branch and confirm all seven CI jobs pass before trusting "green"
again; do not repeat the mistake of asserting green without naming the run that proves it.

**v1.17.0 released.** All six phases of
`plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md` are **complete** — see
"Criteria integrity & provenance consolidation (v1.12.0–v1.17.0)" below. Everything through
v1.11.0 (Plans 1–4 of the NREL/UDICO replication, Task 3 TEA integration, the 2026-07-15 "next
frontier" credibility arc, and all six phases of
`plans/2026-07-17-protection-stochastic-backlog-execution-plan.md`) remains **complete**:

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

**The 2026-07-17 execution plan is fully shipped.** The 2026-07-11 backlog's remaining scope
(agent/MCP parity and physics fidelity were completed by the 2026-07-17 plan) is superseded by the
2026-07-25 plan below for anything it covers; see
`plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md` only for scope neither plan
touched.

## Criteria integrity & provenance consolidation (v1.12.0–v1.17.0)

`plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md`, driven by
`research/2026-07-25-dss-grid-criteria-integrity-brainstorm.md` — this brief found the tool was
reporting numbers and sentences that weren't true (a validation that could PASS having compared
zero buses, a hosting-capacity criterion that never bound the headline number, a report describing
a protection behavior removed two plans earlier, a wrong payback formula) and that provenance was
far from universal despite the README's claim. All six phases shipped, one release each:

- **PHASE-01 (v1.12.0):** `dss-grid validate` could report PASS having compared zero shared buses
  — every empty-intersection metric in `compare_snapshot` degraded to its perfect-agreement value
  by construction. `ValidationMetrics.passes()` now requires `n_buses >= MIN_SHARED_BUSES` (1)
  first; new `failure_reasons()` explains what failed, printed in `VALIDATION.md` and the CLI.
- **PHASE-02 (v1.13.0):** `src/dss_grid/criteria.py` is now the single declarative registry of
  hosting-capacity binding criteria — before it existed, "what counts as a violation" was
  re-implemented independently in four places, and they disagreed: `hosting_capacity_sg()` omitted
  the losses criterion (added v1.10.0), so a losses-violating sample still read as violation-free
  for ICA-SG; `binding_criterion()` could never name `"losses"`; the study report's per-criterion
  table omitted both Protection and Losses. All four now derive from `criteria.CRITERIA`.
  **Behavior change:** ICA-SG now includes every criterion except reverse flow (matching its own
  docstring); no committed example/fixture set `losses_max_increase_pct`, so no default-configured
  run is affected.
- **PHASE-03 (v1.14.0):** Study reports no longer assert the pre-v1.6.0 protection behavior
  ("rating unknown" flagged) — a new `_criterion_status_strings(run_dir)` derives the actual
  configured state from `manifest.json`. `tea.simple_payback` was mirroring the fractional year
  (`simple_payback([-100, 60, 60])` was `1.333`, now `1.667`, the correct
  `(y*-1) + |cumulative| / cashflow` formula). Deleted the dead, docstring-contradicting
  `checks.check_fault_current_violations` (unused since v1.6.0's `protection.py` superseded it).
- **PHASE-04 (v1.15.0):** `src/dss_grid/run_context.py::write_run_provenance` is now the one choke
  point every output-producing command writes provenance through (an audit found only 4 of ~15
  commands wrote a `manifest.json` before this — `runs/`: 5 of 22 directories had one). An
  introspection test enforces it. `collect_input_files` now follows `Redirect`/`Compile`
  statements and includes the `interrupting_ratings.yaml` sidecar; `git_dirty()` records
  working-tree state; `SCHEMA_VERSION` → `"1.1"`.
- **PHASE-05 (v1.16.0):** The no-PV base case (invariant across the ~20 evaluations
  `exact_hosting_capacity` runs per bus) is now evaluated once via `_evaluate_base_case_full`
  instead of on every evaluation (measured: 18 → 13 Solve commands for one representative
  bisection, HC value unchanged). New `"baseline_infeasible"` locational binding value replaces
  misleadingly reporting the base case's own violation name (e.g. `"undervoltage"`) as if PV
  caused it.
- **PHASE-06 (v1.17.0):** CI runs on Windows (regression-guarding what `.gitattributes` was added
  in v1.6.0 to stabilize); coverage gate at 80% (measured baseline, rounded down);
  `.github/dependabot.yml`; a non-blocking `security` (`pip-audit`) CI job; `release.yml` can no
  longer publish an untested commit (`release` now `needs: test`); `dss-grid mcp --root <dir>`
  confines tool file arguments to a directory tree, and every tool call runs via
  `asyncio.to_thread` instead of blocking the server's event loop.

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
- `solve_cache.CACHE_SCHEMA` is a hand-bumped constant (currently `"2"`), not tied to
  `dss_grid.__version__` — bump it whenever the *semantics* of what a cached solve verdict means
  change (e.g. a violation-check formula changes), never on a routine version release. Keying on
  the package version would discard the entire cache on every patch release, defeating its purpose
  for Monte-Carlo workloads.
- Report-rendered criterion status strings (`reporting/study.py::_criterion_status_strings`) use
  fixed wording, not a template the executor should vary: `"none supplied — protection criterion
  inactive (no buses flagged)"` / `"N device rating(s) supplied; protection criterion active[;
  coordination-margin threshold M%]"` for protection, and `"not configured — losses criterion
  inactive"` / `"active — flags a sample whose losses exceed the scenario baseline by more than
  X%"` for losses. Both are derived from a run's `manifest.json` `config` block, so a run
  directory with no manifest (a command run before v1.15.0, or one of the still-exempt commands)
  renders the "inactive" wording even if the criterion was actually active elsewhere.

## Review / results

- Full suite green (20 top-level CLI commands + 1 `runs` command group); ruff + mypy clean.
  As of the 2026-07-25 criteria-integrity plan's PHASE-06 (v1.17.0, final): 338 tests, measured
  coverage 80% (`pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=80`, now
  gated in CI). CI runs on `ubuntu-latest` and `windows-latest` × Python 3.11/3.12.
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
