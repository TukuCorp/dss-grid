# activeContext — dss-grid

**Last updated:** 2026-09-02

## Architecture deepening plan (2026-09-02)

From the `/codebase` architecture review of `main@99b38da`. Four **Strong** candidates,
in dependency order. Vocabulary: module / interface / depth / seam / adapter / leverage / locality.

- [x] **PHASE-A — `Screen`: collapse the threshold bundle** (review candidate 2)
      Eight criterion thresholds are threaded individually through five call frames
      (`upper_pu` alone appears 44x in `hosting_capacity.py`; `sweep()` takes 20 params).
      Add a frozen `Screen` module owning thresholds *and* their defaulting rules
      (`Screen.defaults()`, `Screen.from_config(cfg)`). Sweep interfaces take `screen=`.
      Keep the old keyword params as a deprecated path so goldens stay green.
- [x] **PHASE-B — one run driver** (review candidate 1) **[behaviour fix]**
      `agent._tool_sweep_hosting_capacity` runs HCA with default thresholds, its own
      hard-coded ladder, and writes **no** provenance (`grep -c write_run_provenance
      src/dss_grid/agent.py` == 0 vs 11 in `cli.py`). Red test first: assert the agent path
      writes `manifest.json` and honours a `Screen`. Then add `runs.py` with one module per
      analysis kind; `cli`/`agent`/`studies` all call it.
- [x] **PHASE-C — delete the `dss=None` twin pattern** (review candidate 4)
      7 public/private twins exist only to decide session ownership. `_ENGINE_LOCK` is
      already an `RLock`, so nesting `DssSession()` is safe and the parameter is dead
      weight (`sweep()` already ignores its copy, `# noqa: ARG001`). Delete the twins.
      Also fix the invariant `engine.py`'s docstring claims but `place_pv` breaks.
- [x] **PHASE-D — `RunArtifacts`: give the Run directory an interface** (review candidate 3)
      22 filenames + their column names are known independently by six modules
      (`_read_run_csvs` hard-codes 18). One module owns the Run directory's shape;
      writers `put`, readers `get` typed results.

**Bar:** 488 tests green after every phase; no golden value changes (these are deepenings,
not physics changes) except where PHASE-B *fixes* the agent path, which is a real behaviour
change and gets its own test + CHANGELOG entry.

## Current state

**The 2026-08-26 hosting-capacity metric-fidelity plan is fully shipped (v2.0.0–v2.4.0).**
`plans/2026-08-26-hosting-capacity-metric-fidelity-plan.md` implemented all five phases in one
session:

- **PHASE-01 (v2.0.0):** the headline hosting capacity is now aggregated conservatively —
  per scenario, a monotone clean-prefix walk with an early stop; overall, the **minimum across
  scenarios** (`criteria.hosting_capacity_by_scenario`/`_overall`, one shared implementation).
  The old `max(clean)` formula reported the most permissive scenario: mini ICA-SG 200→150,
  regulated 100→50, weak OF 50→0 (full table in CHANGELOG). `binding_criterion_sg`/`_of` split
  the binding criterion by envelope; `dss-grid hca` prints the per-scenario breakdown + both
  binding criteria; the study report's executive summary quotes overall numbers and names the
  binding scenario. `regulated` re-tuned `pu=1.0→1.01` (DEC-003): controls delta is a real
  **+25.0 pp** under the corrected metric.
- **PHASE-02 (v2.1.0):** ASM-004 resolved — root cause was OpenDSS's default
  `deltaQ_factor=0.7` limit-cycling the InvControl once it absorbs Q; damped defaults
  (deltaQ_factor=0.1, tolerances 0.005/0.0005, MaxControlIter=500) converge everywhere. Both
  strict xfails deleted. `reactive` re-tuned to X/R ≈ 0.67 (line R1=0.60/X1=0.90, xfmr 5 MVA):
  volt-var uplift is a measured **+50.0 pp** (plain 100 → smart 150), stable and deterministic.
- **PHASE-03 (v2.2.0):** locational parity — `LOCATIONAL_CRITERIA`, bounds/scenarios parameters
  through the exact-HC search (`scenarios=None` = peak+min_load, so hca-map reports the binding
  scenario; branched end_b 1000→891 kVA), provenance records criteria_evaluated+scenarios+bounds;
  `--config <study.yaml>` on seven sweep commands (flag > config > default);
  `StudyConfig.run_locational/run_controls/run_smart_inverter/run_stochastic` compose analyses.
  **Fixed a real LoadMult state leak**: options survive Clear/Redirect and LoadMult was only set
  when ≠1.0, so multi-bus locational results were scheduling-dependent; every entry point now
  sets it unconditionally.
- **PHASE-04 (v2.3.0):** in-place trial solves (`DssSession.trial`, S4 protocol) replace the
  per-trial Clear+Redirect re-parse (measured 190→23 ms/trial on a 944-bus SMART-DS feeder,
  8.1x); bounded non-monotonic fallback search; QSTS probe memoisation (48→24 voltage probes on
  a 24-step run); SolveCache wired into every sweep command (`--cache-dir/--no-cache`,
  `StudyConfig.cache_dir`). Value-neutrality proven by six pre-change goldens
  (`tests/fixtures/golden/*_pre_inplace.json`) + solve-count regressions
  (`tests/test_inplace_trials.py`).
- **PHASE-05 (v2.4.0):** layering + agent parity — `src/dss_grid/evaluation.py`
  (`SweepBaseline` + `evaluate_sample`) owns criteria evaluation; `DssSession` reduced to engine
  primitives (load/place_pv/solve/trial/raw); all seven `type: ignore[attr-defined]` comments in
  hosting_capacity.py deleted; agent registry 15 → 20 tools (run_study, batch_solve,
  write_charts, runs_list, runs_diff) with schemas derived from signatures via
  `_schema_from_signature`.

**Latest release:** `v2.4.0`. Full-suite status after the plan: **475 tests green, 0 xfailed**
(both ASM-004 xfails removed), ruff + mypy clean, coverage 88.53% TOTAL (gate 86).
**CI:** run 32912592656 — 7/8 jobs success (`version-tag` red by design between the bump push
and its tag; `scripts/check_version_tag.py` exits 0 with the `v2.4.0` tag reachable from HEAD);
the Release run 32913024725 — success — published the `v2.4.0` GitHub Release with sdist + wheel.
Report: `reports/2026-08-26-hosting-capacity-metric-fidelity.html`.

The 2026-08-16 shipping-integrity plan (v1.21.1–v1.25.0) remains complete as recorded below.

**Suite history note:** pre-plan suite was 434 tests / 2 xfailed; post-plan 475 tests / 0 xfailed.

## Current state (pre-2026-08-26 plan)

**The 2026-08-16 shipping-integrity plan is in progress — PHASE-01 (v1.21.1), PHASE-02 (v1.22.0),
PHASE-03 (v1.23.0), PHASE-04 (v1.24.0), and PHASE-05 (v1.25.0) shipped.** `plans/2026-08-16-shipping-integrity-and-falsifiability-plan.md`
repairs the shipping pipeline first, then closes the falsifiability and engine-port gaps it was
hiding:

- **PHASE-01 (v1.21.1):** the `mcp` extra is bounded `>=1.2,<2` (2.0.0 removed
  `Server.list_tools`/`call_tool` and renamed `Tool.inputSchema`, breaking the installed server and
  every CI `test`-matrix run since 2026-07-25); the golden sweep comparison applies the S1
  field-kind split — exact on discrete fields, `rel=1e-9` plus an `abs=1e-9` floor on continuous
  fields (the solver's float noise is absolute; on the golden sweep's near-zero `losses_kw`
  — 0.0205 kW at PV ≈ load — a pure relative rule amplifies the observed 3.6e-11 kW drift to
  1.74e-9 relative) — via the shared `tests/_golden.py::assert_hcsamples_match` with pinned
  contract tests; the smart-inverter weak-feeder test now asserts the platform-independent
  disjunction (raises on Windows / returns a non-fabricated delta on Linux).
- **PHASE-02 (v1.22.0):** **the project's first GitHub Releases exist** — `v1.21.1` and `v1.22.0`,
  each with sdist + wheel, each pushed as a single-tag push that fired the Release workflow
  (confirming the bulk `--tags` push as the reason six earlier tags produced zero runs). The
  Release workflow gained `workflow_dispatch`; a `version-tag` CI job +
  `scripts/check_version_tag.py` fail CI when `pyproject.toml`'s version does not match the newest
  reachable `v*` tag (`DSS_GRID_ALLOW_UNTAGGED=1` escape hatch; red between a bump push and its tag
  by design); Dependabot switched `pip` → `uv` and the four GitHub-Actions PRs merged green one at
  a time; `requires-python` bounded `>=3.11,<3.13`; README's Releases section now describes the
  real pipeline.
- **PHASE-03 (v1.23.0):** three new fixtures make the delta-producing features falsifiable —
  `regulated/` (switched cap + regulator; `controls_comparison` measures a **+50 pp** delta,
  100.0 vs 50.0), `branched/` (non-uniform per-bus HC, `end_a` 3032 vs `end_b` 1000 kVA), and
  `reactive/` (X-dominated volt-var counter-example; **ASM-004 measured gap** — the OpenDSS
  `InvControl` fails to converge once it absorbs Q, so the strict uplift is `xfail(strict=True)`).
  `controls_comparison` now short-circuits the second sweep on device-free feeders (36 vs 72
  `Solve`s on `mini`) and reports `controls_detected`; the fabricated-literal controls report tests
  were replaced with real-result tests; `tests/test_feature_efficacy_matrix.py` asserts every
  delta feature moves on its fixture.
- **PHASE-04 (v1.24.0):** `criteria.py` is now the single registry for every criteria set —
  `QSTS_CRITERIA` added, `STOCHASTIC_CRITERIA` moved there (re-exported from `hosting_capacity.py`),
  both validated at import;   `solve_timeseries` derives its per-step evaluation from `QSTS_CRITERIA`
  and records `criteria_evaluated` in `manifest.json` + `timeseries.json`; the study report counts
  reverse flow as a violation and renders the per-step criteria set. **22 CLI smoke tests**
  (`tests/test_cli_smoke.py`) raised `cli.py` coverage 40% → 91% and TOTAL coverage 81% → **88%**;
  the CI `--cov-fail-under` gate was raised 80 → **86** (ASM-005, measured 2026-08-18).
- **PHASE-05 (v1.25.0):** `DssSession` is now the **only door into the engine** — all 18 direct
  `_load_dss()` call sites ported (4 solver, 11 hosting_capacity, crosscheck, private_wire,
  studies), enforced by `tests/test_engine_ownership.py` (an `ast` scan fails on any `_load_dss()`
  call outside `engine.py`). Pure refactor verified by six pre-port goldens
  (`tests/fixtures/golden/*_pre_port.json`). The locational HC path gained a shared `SolveCache`
  — measured **32 → 1** solves on `branched/end_b` second run. **The full plan is now
  implemented** (all five phases of the 2026-08-16 plan shipped).

**Latest release:** `v1.25.0` — https://github.com/tah-allotrope/dss-grid/releases/tag/v1.25.0
(previous: `v1.22.0`; the shipping-integrity plan's Phases 3–5 shipped as v1.23.0/v1.24.0/v1.25.0
in one continuous session, tagged at the final v1.25.0 commit).

**The 2026-07-25 engine-safety plan is fully shipped (v1.17.1–v1.21.0).** All five phases of
`plans/2026-07-25-engine-safety-fidelity-remediation-plan.md` are **complete**:

- **PHASE-01 (v1.17.1):** MCP tool dispatch moved to a dedicated `ProcessPoolExecutor(max_workers=1)`
  child (the v1.17.0 `asyncio.to_thread` segfault fix); the `test` CI jobs install every extra so
  the coverage gate measures what it gates. **Still pending a human push + live CI confirmation of
  the `--cov-fail-under=80` value** (locally measured per the plan's ASM-004 fallback; not yet
  CI-verified).
- **PHASE-02 (v1.18.0):** Three adversarial fixtures (`tests/fixtures/weak`, `constrained`,
  `lossy`) + `tests/test_criteria_binding_matrix.py` make all 8 criteria falsifiable — before, only
  2 of 8 ever fired. Documented PHASE-02 findings: OpenDSS PVSystems contribute no fault current in
  a snapshot fault study (protection matrix entry uses the plan's unit-level fallback), and the
  R·P-driven overvoltage on `weak` cannot be arrested by a Q-only volt-var control (the
  smart-inverter delta is documented as non-convergence, not fabricated).
- **PHASE-03 (v1.19.0):** The private-wire BESS now **dispatches** (`bess_dispatch=charging`
  default; measured 4960.6 → −302.1 kW on mini); the stochastic path shares the single criteria
  registry (`STOCHASTIC_CRITERIA`, reverse flow now counted, `criteria_evaluated` recorded and
  rendered); the cross-check reports `skipped_elements` so its agreement claim is bounded; the
  private-wire remote bus no longer reads ~1e4 p.u. (re-calc voltage bases after building the wire).
- **PHASE-04 (v1.20.0):** `run_tea_study`/`run_private_wire_study` take their config objects
  end-to-end (the "24 fields → 1 forwarded" drop is structurally impossible now, enforced by
  `tests/test_config_field_consumption.py`); git provenance resolves against the package tree with
  a `git_repo` manifest field; `runs_registry` keys input hashes relative to the first input's
  parent (the `475/Lines.dss` vs `477/Lines.dss` collision is fixed); the analytic tornado (S2) and
  closed-form breakeven (S3) land, and offline REopt replay is actually wired (the committed
  fixtures are seeded hash-named and `REoptClient` consults them before raising).
- **PHASE-05 (v1.21.0):** `dss_grid.engine.DssSession` is the one explicit owner of the engine
  singleton (exclusivity enforced by a process-wide re-entrant lock, not a docstring), with
  `sweep`/`_build_and_check`/the stochastic trial/the MCP child ported to it; `SolveCache`
  generalizes to `sweep()` (schema 2 → 3). Pure refactor: the committed golden fixture
  (`tests/fixtures/golden/sweep_mini_pre_session.json`) proves the mini sweep is byte-identical
  after the port. Measured: a 2-scenario × 6-level sweep issues **36** Solve commands cold and **0**
  against a warmed cache.

**Suite status:** 434 tests, `ruff check src tests` and `mypy` clean, coverage 89% TOTAL (gate 86,
raised in PHASE-04). 2 `xfail(strict=True)` — both the ASM-004 reactive-fixture volt-var
smart-inverter uplift cases.
**CI:** run 32116614703 — success — 2026-08-18 (`9f3d1e8`), the PHASE-05 completion commit; the
`v1.25.0` Release run 32116619165 — success — with sdist + wheel. (The first `v1.25.0` release
attempt failed a timeseries golden on Linux: `total_power_kw` drifts ~1.2e-9 relative across
platforms; the comparison tolerance was relaxed to `rel=1e-8`.)
**CI:** run 32074219540 — success — 2026-08-18 (`86b540d`), **all eight jobs** (7 original +
`version-tag`) — the bump-push run 32072956166 was 7/8 with `version-tag` red **by design** (version
bumped before its tag exists; `v1.22.0` was pushed immediately after the other jobs went green).
Release runs 32073595047 (`v1.21.1`) and 32073871066 (`v1.22.0`) — both success, each with
sdist + wheel.

**Pending backlog (RISK-02-02):** the Dependabot `uv` switch opened its first batch of five
lock-bump PRs (#5 pandas, #6 pandapower, #7 anthropic, #8 mypy, #9 matplotlib). Merge in small
groups with the full suite run against each — pandas 3.0 / pandapower 3.5 are majors and need real
scrutiny, not a batch merge.

Everything before v1.17.1 (Plans 1–4 of the NREL/UDICO replication, Task 3 TEA integration, the
2026-07-15 "next frontier" arc, the 2026-07-11 post-v1 integrity plan, and the 2026-07-25 criteria
integrity/provenance plan through v1.17.0) remains **complete**:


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
- The private-wire BESS dispatches **charging by default** (`bess_dispatch=charging`; `idling`
  reproduces the legacy no-`State=` behavior). An export-limiting battery charges at rated power
  during the PV peak — the worst case for the no-back-feed constraint being screened.
- The stochastic (Monte-Carlo) path evaluates exactly
  `STOCHASTIC_CRITERIA = (overvoltage, undervoltage, xfmr_overload, line_overload, reverse_flow)`
  and records it as `criteria_evaluated`; protection/flicker/losses are excluded (extra solve or
  per-scenario baseline per trial).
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
  **379 tests** as of the engine-safety plan's PHASE-05 (v1.21.0, final). The plan's PHASE-01
  `--cov-fail-under=80` is locally measured, not yet CI-verified; a human push must confirm the
  seven GitHub Actions jobs before "green" is claimed with a run id.
- **Library/studies.py:** `run_tea_study` / `run_private_wire_study` / `run_study` separate
  orchestration from CLI; each now takes its config object end-to-end (`TEAConfig` /
  `PrivateWireConfig`), with `run_study` passing `cfg.tea`/`cfg.private_wire` straight through.
  `dss-grid tea --tornado` writes the analytic tornado; `--sweep-distance` uses the closed-form
  breakeven.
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

### Review / results (2026-09-02)

All four **Strong** candidates shipped as v3.1.0 on `refactor/deepen-architecture`.
515 tests pass (from 488); ruff and mypy clean; no golden values changed.

- **PHASE-A** `criteria.Screen`. `sweep` 20p->12p, `_exact_hosting_capacity` 18p->14p,
  `evaluate_sample` 12p->5p; `upper_pu` mentions in `hosting_capacity.py` 44->10;
  `_pick()` uses in `cli.py` 17->4. Cache keys byte-identical, so existing cache
  directories stay valid.
- **PHASE-B** `runs.HcaRun`. Fixed a live divergence, not a smell: the agent/MCP
  path ran with default thresholds and wrote no provenance at all.
- **PHASE-C** the `dss=None` twins deleted (7 functions). Also moved the PV-placement
  primitives to `pv_placement.py` so `engine.py` stops importing the criteria layer --
  the layering its own docstring already asserted but `place_pv` broke.
- **PHASE-D** `run_artifacts.RunArtifacts`. Modules spelling run-artifact filenames
  6 -> 1, enforced by a test.

**Not done (deliberately, scoped out):** the deeper half of review candidate 3 --
carrying typed results end-to-end so `write_study_report` (394 lines) stops
re-parsing CSVs it wrote minutes earlier. `RunArtifacts` owns *where* artifacts
live and how they are read/written; the serialise-then-reparse round trip
remains. That is a rewrite of the reporting stack and wants its own plan.

**Also not done:** review candidates 5 (retire the `reporter.py` facade -- 102 lines,
0 definitions, 20 private re-exports) and 6 (a `Criterion` that evaluates itself),
which were rated *Worth exploring* and *Speculative*.
