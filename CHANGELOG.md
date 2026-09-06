# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
## [Unreleased]

### Fixed
- Report headlines (study + narrative) now read the typed
  `hosting_capacity.json` envelope via `RunArtifacts.get_hca` instead of
  recomputing from `hosting_capacity.csv` strings: a tampered or stale CSV
  can no longer move the reported numbers, and deleting the JSON removes the
  headlines while deleting the CSV only removes the detail table/curve. The
  study/narrative CSV recompute (including its hard-coded `Converged=True`
  overall path) and the now-orphaned `_binding_from_rows` / `_count_*`
  helpers are deleted. Pre-bundle run directories (CSV, no JSON) report the
  no-HCA defaults. Pinned by `test_reported_hc_equals_hcarun_hc_without_csv`,
  `test_reported_hc_ignores_divergent_csv`, and
  `test_deleting_json_kills_headlines`.

### Changed
- `HcaRun.execute`, `run_study`, and the hourly CLI path persist HCA through
  the single writer `RunArtifacts.put_hca` (typed JSON + CSV adapter, written
  atomically from one sample list); `RunResult` headlines derive from
  `HcaBundle.from_samples`, the same derivation the report applies.
- `write_hca_csv` is now adapter-only (partners + plots); headlines must not
  be derived from its output, enforced by `tests/test_hca_seam.py`.

## [3.5.0] - 2026-09-06

Hourly hosting capacity, validated on the first feeder this repo did not
author itself — the IEEE 13 Node Test Feeder.

### Added
- `dss-grid hca --hourly` (with `--n-steps`, default 24, plus
  `--load-profile` / `--pv-profile`): sweeps the `profiles.hourly_scenarios`
  set, prints the overall ICA-SG/ICA-OF plus the binding hour, and writes
  `hourly_hca.csv` (`Hour,Load multiplier,PV multiplier,ICA-SG (%),ICA-OF (%)`)
  beside the usual `hosting_capacity.csv`. Run provenance records `n_steps`,
  the profile sources, and the resolved scenarios.
- `hosting_capacity.hosting_capacity_hourly` + `HourlyHCResult` (samples,
  per-hour ICA-SG/ICA-OF, overall values, binding hour — lowest HC, ties by
  lowest hour index); `pv_mult` on the sweep scenario dict (default 1.0,
  scales the placed rating, never the ladder label).
- `docs/methodology.md`: all 8 criteria with definitions and default
  thresholds, the ICA-SG/ICA-OF split, the S1 clean-prefix rule, why the
  overall value is the minimum across scenarios, and the hourly method.
- `tests/fixtures/ieee13/`: the IEEE 13 Node Test Feeder vendored
  byte-identical from `dss-extensions/electricdss-tst` (BSD-3-Clause; notice,
  licence text, and source URLs in `LICENSE-NOTICE.md`) with this repo's own
  `Master.dss` redirect and study bounds (`upper_pu: 1.06`, `lower_pu: 0.90`,
  `transformer_max_pu: 1.25`, `line_max_pu: 1.55`).
- Tests: `test_hourly_hc.py`, `test_ieee13_fixture.py`; `## Hourly hosting
  capacity` study section; hourly HC-vs-hour figure (binding hour marked) in
  the HTML report and PNG charts.

### Fixed
- `cli.hca` now resolves the binding scenario via
  `hosting_capacity.binding_scenario` (S5 sorted-name ties) instead of an
  insertion-order `min()` over per-scenario values.

### Measured
- `mini` hourly (ladder `0/25/50/100/150/200`, 24 steps, 144 samples):
  overall ICA-SG 200 (binding hour `h00`; every hour clean through 200 —
  night hours place no PV, midday load absorbs full PV), ICA-OF 50.
- `ieee13` under its study bounds: base case clean at pen-0 in both
  scenarios; ICA-SG 25.0 / ICA-OF 25.0 binding on `flicker`;
  `candidate_buses` 10; locational 10 results spanning 0 kVA to positive;
  hourly 144 samples at ICA-SG/OF 25.0, binding hour `h10`.

## [3.4.0] - 2026-09-04

Pure-move split of `hosting_capacity.py` into the `hosting_capacity/`
package — no behaviour change, no signature change.

### Changed
- `src/dss_grid/hosting_capacity.py` (1,971 lines) becomes six modules:
  `placement.py`, `aggregate.py`, `sweep.py`, `locational.py`,
  `comparisons.py`, plus `__init__.py` with explicit re-exports and
  `__all__`; `protection_report` moves to its natural home in
  `protection.py` (re-exported so existing imports keep working).
- Proven value-neutral by the six `*_pre_inplace.json` goldens, the three
  `*_pre_multitrial.json` goldens, and the committed
  `hosting_capacity_exports.json` export-set golden (every pre-split name,
  including the private placement helpers `engine.place_pv` imports, still
  resolves; no test file's imports changed).

## [3.3.0] - 2026-09-03

Solve-protocol parity across every multi-solve path: one circuit parse per
scenario, in-place element resizing between levels.

### Changed
- `Redirect` counts collapse: stochastic 41→1 per 10-trial run, locational
  3→1 per job, sweep 12→2 per scenario set — via `DssSession.trials` /
  `MultiTrialHandle` and the memoized QSTS step evaluator.
- `CACHE_SCHEMA` 3→4: the in-place protocol converges to
  tolerance-slop-different continuous values than pre-change entries stored
  under identical keys, so stale entries are never served. Sweep goldens
  re-baselined on continuous fields only (discrete verdict fields identical).

## [3.2.0] - 2026-09-02

Every run output reaches a reader, and the published wheel runs end to end.

### Added
- `## Smart-inverter hosting-capacity uplift` study section plus the grouped
  plain-vs-smart bar in the HTML report and PNG charts (`smart_inverter.csv`
  is no longer write-only).
- `run_study`'s opt-in analyses (`run_locational`, `run_controls`,
  `run_smart_inverter`, `run_stochastic`) now receive the study's `cache`
  and resolved scenarios instead of library defaults.
- Hosting capacity reported in MW/kW alongside percent
  (`format_capacity_kw`: `8.40 MW (150% of connected load)`).
- REopt replay fixtures packaged at `src/dss_grid/data/reopt/` (shipped in
  the wheel) with `tests/fixtures/reopt/` kept as a source-checkout fallback,
  so `dss-grid tea --scenario all` works from a `pip install`.

## [3.1.0] - 2026-09-02

Four architecture deepenings from a `/codebase` review of `main@99b38da`.
One is a real bug fix; the rest narrow interfaces without changing results.

### Fixed
- **The agent and MCP hosting-capacity path ran unprovenanced and ignored the study config.** `agent._tool_sweep_hosting_capacity` called `sweep(master, pens)` with library-default thresholds, hard-coded its own penetration ladder, and never called `write_run_provenance` (0 calls in `agent.py` against 11 in `cli.py`), so agent- and MCP-driven runs produced no `manifest.json`/`run_meta.json` and silently screened against the wrong criteria. `test_agent_registry_parity.py` could not catch it: it checks tool count and schema shape, not that two paths produce the same run.

### Added
- `dss_grid.criteria.Screen` — one frozen module carrying all eight criterion thresholds plus the rules for defaulting them (`defaults()`, `from_config()`, `merged()`, `as_cache_params()`).
- `dss_grid.runs.HcaRun` / `RunResult` — the run driver. `cli.hca`, `studies.run_study` and the agent tool all go through it; the CLI parses flags, the agent tool marshals JSON, neither orchestrates.
- `dss_grid.pv_placement` — the OpenDSS PV/DER placement primitives, moved out of the criteria layer so `engine.py` stops importing it.
- `dss_grid.run_artifacts.RunArtifacts` / `ARTIFACTS` — one declaration of the run directory's ~30 artifact names, replacing the copies in six modules.
- Tests: `test_screen.py`, `test_run_driver_parity.py`, `test_session_ownership_shape.py`, `test_run_artifacts.py` (515 total, up from 488).

### Changed — breaking
- Sweep interfaces take `screen=Screen(...)` instead of eight threshold keywords: `sweep`, `exact_hosting_capacity`, `load_sweep`, `locational_hosting_capacity`, `stochastic_hosting_capacity`, `controls_comparison`, `smart_inverter_comparison`, `protection_report`, `hosting_capacity_hourly`, `solver.solve_timeseries`, `evaluation.evaluate_sample`. `sensitivity_sweep`'s `base_params=` dict is now `base_screen=`.
- The `dss=None` twin pattern is gone from `solve_snapshot`, `analyze_snapshot`, `fault_study`, `solve_timeseries`, `exact_hosting_capacity`, `load_sweep` and `load_hosting_capacity` — every entry point opens a `DssSession` (the engine lock is re-entrant, so nesting is free). `sweep()`'s long-ignored `dss=` pass-through is deleted.

### Interface narrowing (measured)
| | before | after |
|---|---|---|
| `sweep` parameters | 20 | 12 |
| `_exact_hosting_capacity` parameters | 18 | 14 |
| `evaluate_sample` parameters | 12 | 5 |
| `upper_pu` mentions in `hosting_capacity.py` | 44 | 10 |
| `_pick()` uses in `cli.py` | 17 | 4 |
| modules spelling run-artifact filenames | 6 | 1 |

### Notes
- Solve-cache keys are unchanged (`Screen.as_cache_params()` reproduces the previous block byte-for-byte), so existing cache directories stay valid. No golden values changed.
- `RunArtifacts` owns *where* run artifacts live and how they are read/written. Analyses still serialise to CSV and the report still parses the frames back; carrying typed results end-to-end is a separate, larger change to the reporting stack.

## [3.0.0] - 2026-09-01

### Changed — breaking
- **One operating envelope, one headline number.** `hosting_capacity.sweep()` now defaults to `peak(1.0) + min_load(0.3)` (was peak-only), single-sourced in `dss_grid.criteria.DEFAULT_SCENARIOS`/`DEFAULT_PENETRATIONS_PCT`. CLI (`hca`, `hca-map`), `config.ScenarioConfig`, and the agent/MCP `sweep_hosting_capacity` tool now share those defaults; surface-parity test guarantees equality. Measured on `mini` with ladder 0/25/50/100/150/200: agent/MCP 200→150 ICA-SG, 50→25 ICA-OF (the fix).
- **Stochastic now binds on the minimum scenario.** `stochastic_hosting_capacity` accepts `scenarios` (defaults to peak+min_load), evaluates every (scenario, level) pair, aggregates via `criteria.hosting_capacity_overall` (clean-prefix walk, never `max()`), and records `scenarios` in `StochasticHCResult`. Cache keys include scenario. `max(violation_free_levels)` eliminated.

### Added
- `criteria.default_scenarios()` / `default_penetrations_pct()` fresh-copy accessors, structural guard `tests/test_default_envelope.py`, surface-parity test `tests/test_surface_parity.py`.
- Declared path confinement: `agent.PathArg`, `Tool.path_args`, `mcp_server` confinement via declared `path_args` (was suffix heuristic), completeness test `tests/test_path_confinement.py`; README now says 20 tools and test-enforced confinement.
- `hosting_capacity_kw` / `binding_scenario`, `profiles.hourly_scenarios`, `HourlyHCResult` / `hosting_capacity_hourly` with `pv_mult` support, `tests/fixtures/ieee13/` placeholder (BSD-3 provenance).

## [2.4.0] - 2026-08-26
### Added
- **Agent/CLI tool parity: 15 → 20 tools.** New `run_study`, `batch_solve`,
  `write_charts`, `runs_list`, and `runs_diff` tools close the gap between the
  CLI surface and the agent/MCP registry.
- **Schemas are now derived from the implementations.** Every tool input schema
  is generated from its function's type annotations via
  `agent._schema_from_signature` (str→string, int→integer, float→number,
  bool→boolean, list[float]→array/number; no-default parameters are required),
  so a schema can never drift from what the implementation accepts.
  `_schema_from_signature` raises a `TypeError` naming the offending
  function/parameter on an unresolvable annotation.

### Changed
- **Layering:** criteria evaluation moved out of the engine session into the new
  `src/dss_grid/evaluation.py` (`SweepBaseline` + `evaluate_sample`). `DssSession`
  is reduced to engine primitives (`load`, `place_pv`, `solve`, `trial`, `raw`);
  `DssSession.sample`/`sample_to_dict`, the private baseline attributes, and the
  lazy engine-layer imports are gone — as are all seven
  `# type: ignore[attr-defined]` comments in `hosting_capacity.py`.

## [2.3.0] - 2026-08-26

### Added
- **In-place trial solves** (`DssSession.trial`, S4 protocol): the locational
  search's per-trial `Clear` + `Redirect` re-parse of the master file is
  replaced by one trial PVSystem that is created once and then re-enabled,
  re-sized, and disabled in place. Measured on a 944-bus SMART-DS feeder:
  **190 → 23 ms per trial (8.1x)**; every bundled-fixture value is unchanged
  (six pre-change goldens, `tests/fixtures/golden/*_pre_inplace.json`). A
  `kva <= 0` trial disables the element instead of sizing it to zero (OpenDSS
  rejects `kVA=0`) — such a trial *is* the base case.
- **Bounded non-monotonic fallback**: the `transitions > 1` branch of the exact
  HC search bisects between the highest all-clean coarse-grid prefix boundary
  and the next grid point, capped at `ceil(log2(hi / tol_kva))` evaluations
  (was an unconditional 200-step linear scan).
- **QSTS probe memoisation**: `_evaluate_qsts_step` runs each violation check at
  most once per step — measured on `mini`: `check_voltage_violations` called
  **48 → 24** times for a 24-step run.
- **`SolveCache` reachable from every sweep command**: `--cache-dir` /
  `--no-cache` on `hca`, `hca-map`, `controls`, `smart-inverter`, and
  `sensitivity`; `StudyConfig.cache_dir` + `run_study(cache=...)` forward into
  the study sweep.
- `tests/test_inplace_trials.py` — golden value-neutrality assertions plus
  solve/Redirect-count regressions for everything above.

## [2.2.0] - 2026-08-26

### Added
- **Locational analysis parity with the sweep** (v2.2.0):
  - `criteria.LOCATIONAL_CRITERIA` = `(overvoltage, undervoltage, xfmr_overload,
    line_overload, reverse_flow, flicker)` — the per-bus path's evaluated set,
    recorded as `criteria_evaluated` in `dss-grid hca-map`'s provenance.
  - `exact_hosting_capacity` / `locational_hosting_capacity` accept
    `upper_pu`, `lower_pu`, `transformer_max_pu`, `line_max_pu`,
    `voltage_step_pct` (previously hardcoded ANSI Range A literals at three
    internal call sites) and a `scenarios` set; `scenarios=None` resolves to
    peak(1.0) + min_load(0.3), matching `dss-grid hca`. Per-bus numbers now
    reflect the **binding scenario**: measured on `branched`, `end_b` 1000 →
    **891 kVA**, `lv_a` 499 → **428 kVA**, `lv_b` 490 → **421 kVA**
    (`hi=10000, tol_kva=1`); peak-only values are preserved by passing a single
    peak scenario.
- `--config <study.yaml>` on `hca`, `hca-map`, `controls`, `smart-inverter`,
  `sensitivity`, `stochastic`, and `timeseries` — taking voltage/loading bounds,
  scenarios, ladder, and criterion thresholds from the study YAML. Precedence:
  explicit flag > config file > built-in default.
- `StudyConfig.run_locational` / `run_controls` / `run_smart_inverter` /
  `run_stochastic` (+ `stochastic_trials`, `stochastic_seed`) compose the
  remaining analyses into a study run's output directory.
- The locational worker's positional tuple became the frozen, spawn-picklable
  `LocationalJob` dataclass carrying bounds/scenarios/cache-dir.
- `tests/test_locational_parity.py` pins all of the above.

### Fixed
- **`LoadMult` state leak across scenarios/jobs.** OpenDSS options survive
  `Clear`/`Redirect`, and `Set LoadMult=` was only ever issued when the value
  was ≠ 1.0 — so a min-load solve left 0.3 active for every later solve on the
  same engine, making multi-bus locational results depend on process scheduling
  (two runs of the same command could disagree). Every snapshot/QSTS entry point
  now sets `LoadMult` unconditionally. This is also why the v1.23-era "measured"
  per-bus branched values drifted between runs.

## [2.1.0] - 2026-08-26

### Fixed — ASM-004 resolved
- **The IEEE 1547-2018 volt-var `InvControl` converges.** Root cause of the
  v1.18-era `xfail(strict=True)` findings: OpenDSS's default
  `deltaQ_factor=0.7` applies 70% of the computed Q correction per control
  iteration and limit-cycles once the inverter absorbs Q. The earlier tuning
  campaign varied the circuit but never the controller. The damped defaults
  (`deltaQ_factor=0.1`, `VarChangeTolerance=0.005`,
  `VoltageChangeTolerance=0.0005`, `MaxControlIter=500`, plus
  `RefReactivePower=VARMAX`) converge every previously-raising case, including
  on `weak`. All four are keyword parameters on `_issue_inverter_control_commands`,
  `sweep`, `smart_inverter_comparison`, and `DssSession.place_pv` for per-feeder
  overrides. Both strict xfails are deleted; the uplift tests pass with real
  deltas.
- **`tests/fixtures/reactive/Master.dss` re-tuned** (DEC-004): the shipped X/R=8
  fixture produced no export overvoltage at any penetration (max p.u. voltage
  *fell* 1.0067 → 0.9953 from 300% to 800%), so no volt-var control could ever
  show a delta there. Volt-var needs both an R·P-driven rise and line-X leverage;
  measured effective band X/R ≈ 0.7–2.2. New tuning (`Line.l1 R1=0.60 X1=0.90
  normamps=800`, transformer kvas=[5000, 5000]) yields, under the corrected
  aggregation with the default ladder `[0,50,100,150,200,300,400]`:
  plain ICA-SG HC = 100.0, volt-var ICA-SG HC = **150.0**, `delta_sg = +50.0`,
  stable across repeated runs, flicker still binding inside the ladder.
- `smart_inverter_comparison`'s default ladder widened to
  `[0, 50, 100, 150, 200, 300, 400]` (the shipped 3-point ladders could not
  resolve the uplift).

## [2.0.0] - 2026-08-26

### Changed — breaking
- **The headline hosting-capacity aggregation is corrected** (`hosting_capacity`,
  `hosting_capacity_sg`, `hosting_capacity_of`, `runs_registry._hc_from_result_samples`,
  and the study report all shared a `max(clean levels)` formula that aggregated across
  *every* scenario, reporting the capacity of the **most permissive** scenario instead of
  the binding one). The single shared implementation now lives in
  `criteria.hosting_capacity_by_scenario` / `criteria.hosting_capacity_overall`: per
  scenario, the largest evaluated penetration such that that level **and every lower
  evaluated level** is converged and violation-free (an ascending walk with an early stop —
  never extrapolated below the ladder, non-monotonic recovery never promoted); overall,
  the **minimum across scenarios** — the conservative definition every cited standard uses
  (CA Rule 21 ICA, EPRI DRIVE).
- Shipped-vs-corrected hosting capacity on every bundled fixture
  (ladder `0/25/50/100/150/200`, scenarios peak(1.0) + min_load(0.3)):

  | Fixture | ICA-SG shipped → corrected | ICA-OF shipped → corrected |
  |---|---|---|
  | `mini` | 200.0 → **150.0** | 50.0 → **25.0** |
  | `weak` | 50.0 → 50.0 | 50.0 → **0.0** |
  | `constrained` | 200.0 → 200.0 | 100.0 → **25.0** |
  | `lossy` | 25.0 → 25.0 | 25.0 → **0.0** |
  | `regulated` (re-tuned, see below) | 100.0 → **50.0** | 25.0 → **0.0** |
  | `branched` | 200.0 → 200.0 | 50.0 → **25.0** |
  | `reactive` | 200.0 → 200.0 | 50.0 → **0.0** |

- The ICA-SG binding criterion and the ICA-OF binding criterion are now reported
  separately: new `binding_criterion_sg` / `binding_criterion_of`
  (`binding_criterion` remains an alias for `_of`). Previously a single "Binding criterion"
  could name `reverse_flow`, which is not in the ICA-SG envelope the same output's HC
  measured. New `hosting_capacity_*_by_scenario` expose the per-scenario breakdown that
  explains the overall number; `dss-grid hca` prints it plus both binding criteria.
- The study report's executive summary quotes the overall numbers, names both binding
  criteria, and states which scenario binds; the feeder-level table gains an Overall row.
- **`tests/fixtures/regulated/Master.dss` re-tuned** (source `pu=1.0` → `1.01`): under the
  corrected aggregation both control modes read identically on the old fixture (the
  certified `+50.0` pp controls delta was an artifact of the aggregation bug). Measured
  after re-tune: controls-on 50.0 vs controls-off 25.0, `delta_sg = +25.0`, stable across
  repeated runs. `controls_regulated_pre_port.json` regenerated accordingly.
- Golden literals legitimately moved by the corrected metric were updated with per-scenario
  justifications: `test_golden_mini_feeder.py` ICA-OF 50→0 (`min_load` reverse-flows at
  50%), `test_losses_criterion.py` likewise, and `tests/test_phase3_hca.py`'s ref-gated
  477 assertion 100→0 (the feeder already overloads its transformer at 0% PV, so the
  lowest evaluated level is not clean).

## [1.25.0] - 2026-08-18

### Changed
- **`DssSession` is now the only door into the OpenDSS engine.** Every direct `_load_dss()`
  call site was ported to a `DssSession` (4 in `solver.py`, 11 in `hosting_capacity.py`,
  plus `crosscheck.py`, `private_wire.py`, and `studies.py` — 18 call sites total), so the
  process-wide lock provides full mutual exclusion rather than advisory protection.
  `tests/test_engine_ownership.py` enforces this: an `ast` scan fails on any `_load_dss(...)`
  call outside `engine.py`. Pure refactor — six pre-port goldens
  (`tests/fixtures/golden/*_pre_port.json`) prove no analysis value changed.
- The locational hosting-capacity path now accepts a shared `SolveCache` and content-addresses
  each per-`(bus, kva)` violation verdict. Measured on `branched/end_b`: **32 → 1** OpenDSS
  `Solve` commands on a second run (only the uncached no-PV base case re-solves).

## [1.24.0] - 2026-08-18

### Added
- **`criteria.QSTS_CRITERIA`** — the quasi-static time-series path now derives its per-step
  criteria from the single registry (`criteria.py`) via a new `_evaluate_qsts_step` loop instead
  of an inline four-check sequence, and the QSTS path records `criteria_evaluated` in
  `manifest.json`'s `config` and in a `timeseries.json` result envelope (mirroring the stochastic
  path exactly). `criteria.validate_subset` validates both `QSTS_CRITERIA` and `STOCHASTIC_CRITERIA`
  (now both defined in `criteria.py`, with `STOCHASTIC_CRITERIA` re-exported from
  `hosting_capacity.py` for backward compatibility) at import time.
- **22 CLI smoke tests** (`tests/test_cli_smoke.py`) — one happy-path `CliRunner` invocation per
  registered command, guarding `cli.py` (now 91% line coverage, up from 40%).

### Changed
- `--cov-fail-under` raised **80 → 86** (ASM-005): freshly measured **88% TOTAL** coverage on
  2026-08-18 with every extra installed and the CLI smoke tests, rounded down to 88 minus 2
  cross-platform headroom.
- The study report's QSTS section now counts reverse flow as a violation and renders
  "Criteria evaluated per step: …" from the recorded `criteria_evaluated` (falling back to
  `QSTS_CRITERIA` for pre-v1.24.0 run directories). **Note:** including reverse flow raises the
  per-step violation count reported in existing study reports — a correctness fix, not a
  regression (QSTS already evaluated reverse flow; it was simply omitted from the rendered count).

## [1.23.0] - 2026-08-18

### Added
- **Three new synthetic fixtures** so every delta-producing feature is *falsifiable* — before
  this, every committed feeder was the same three-bus radial chain, so `dss-grid controls` and
  the smart-inverter comparison were structurally constant zeros running two full sweeps:
  - `tests/fixtures/regulated/` — the only fixture with voltage-control devices (a switched
    capacitor bank + a step regulator). `controls_comparison` measures `hc_with_controls_sg`
    100.0 vs `hc_without_controls_sg` 50.0, a **+50.0 pp delta** that was 0.0 on every other
    fixture.
  - `tests/fixtures/branched/` — two laterals of unequal length off `mid`, so per-bus hosting
    capacity is non-uniform (`end_a` ≈ 3032 kVA vs `end_b` ≈ 1000 kVA).
  - `tests/fixtures/reactive/` — an X/R-dominated counterpart to `weak` for the smart-inverter
    volt-var uplift. **Measured ASM-004 gap:** the OpenDSS `InvControl` fails to converge
    ("Max Control Iterations Exceeded") once it absorbs reactive power on this line, and no
    tuning produced a stable nonzero uplift; the strict assertion is marked `xfail(strict=True)`.
- **`tests/test_feature_efficacy_matrix.py`** — a parameterized matrix asserting every
  delta-producing feature (controls, smart-inverter, locational spread, sensitivity) moves on its
  designated fixture; a case fails loudly the day the feature stops moving.
- `controls_comparison` now reports a `controls_detected` flag, and the second (controls-off)
  sweep is **short-circuited** on device-free feeders (every fixture except `regulated/`),
  halving the solve count there — measured 36 vs 72 OpenDSS `Solve` commands on `mini`.

### Changed
- `controls_comparison`'s returned dict gains `"controls_detected": bool`; the CSV writer and
  study report render it (`Controls detected` row; the report says "No voltage-regulating
  devices were detected on this feeder…" instead of presenting zero deltas as a measurement).
- The fabricated-literal controls report tests were replaced with tests fed by a **real**
  `controls_comparison()` result — no hand-written `"regulator_present": True` remains.
- The PHASE-01 smart-inverter weak-feeder test was split into a strict nonzero-delta test on the
  reactive fixture (xfail per ASM-004) and a kept counter-example disjunction on `weak`.

## [1.22.0] - 2026-08-18

### Added
- **The first GitHub Releases.** Tags `v1.21.1` (at the v1.21.1 hotfix commit) and `v1.22.0` are
  the project's first published artifacts — sdist + wheel attached by `release.yml`. Before this,
  six `v*` tags had been pushed with zero workflow runs and zero releases: a single push containing
  more than three tags creates no workflow events, so releases were triggered by a bulk
  `git push origin --tags` that GitHub silently ignored. Tags are now pushed **one at a time**,
  verifying a `Release` run appears after each.
- `workflow_dispatch` trigger on the Release workflow — a release can be driven from the Actions
  tab or `gh workflow run Release --ref vX.Y.Z` when a tag push produces no event.
- **`version-tag` CI job + `scripts/check_version_tag.py`** — CI fails when `pyproject.toml`'s
  `version` does not match the newest `v*` tag reachable from `HEAD` (stdlib-only script, runnable
  locally; `DSS_GRID_ALLOW_UNTAGGED=1` is the in-development escape hatch). Between a version-bump
  push and its tag push the job is red by design — see the job's comment in `ci.yml`. A version
  bumped in-tree but never tagged is now a visible failure instead of a silent documentation gap.
- Dependabot's Python ecosystem entry switched from `pip` to `uv`: every dependency specifier is
  an unbounded `>=` floor, so the pip ecosystem (which reads only `pyproject.toml`) opened zero
  PRs ever; `uv` watches the lock file. The four open GitHub-Actions Dependabot PRs
  (`action-gh-release` 2→3, `setup-uv` 5→7, `setup-python` 5→7, `checkout` 4→7) were merged one at
  a time with CI confirmed green after each.

### Changed
- `requires-python` bounded to `>=3.11,<3.13` — the package metadata now claims exactly what CI
  tests (3.11 and 3.12). `uv.lock` correspondingly drops its 3.13+ wheel entries (no dependency
  versions changed).
- `src/dss_grid.__version__` literal bumped (it had drifted to lag `pyproject.toml`, which is the
  single source of truth; manifests record the literal, so the drift was user-visible).
- README's Releases section now describes the pipeline as it actually behaves: one tag per push,
  release only after tests pass, `workflow_dispatch` fallback, and the version↔tag CI gate.

### Note on untagged versions
- Versions **1.17.1 through 1.21.0 shipped in-tree without git tags**. Their commits had failing
  CI (`release` runs only after `test` passes), so back-tagging them would produce failed release
  runs and no artifacts. `v1.21.1` — at the first green commit since 2026-07-25 (CI run
  `32069680417`, all seven jobs) — is the first tag whose release run can pass.

## [1.21.1] - 2026-08-18

### Fixed
- **`pip install 'dss-grid[mcp]'` installs a working server again.** The `mcp` extra is bounded to
  `mcp>=1.2,<2`. The unbounded floor resolved `mcp` 2.0.0, whose API removed
  `Server.list_tools`/`Server.call_tool` and renamed `Tool(inputSchema=...)` to `input_schema` — the
  installed server raised `TypeError`/`AttributeError`, and every CI `test`-matrix run since
  2026-07-25 failed at the mypy step on those three errors.
- **The golden sweep test no longer fails on Linux.**
  `test_sweep_results_unchanged_after_session_port` compared native-solver output with exact float
  equality; on Linux `min_pu_voltage` differs by 1 ulp and `losses_kw` by ~5e-11 relative (CI run
  `31059532857`). The comparison now applies the plan's S1 field-kind split — exact on discrete
  fields, `rel=1e-9` on continuous fields with a `1e-9` absolute floor (the solver's float noise is
  *absolute*; on the golden sweep's near-zero `losses_kw` — 0.0205 kW at PV ≈ load — a pure relative
  rule amplifies the observed 3.6e-11 kW drift to 1.74e-9 relative, past any fixed `rel`) —
  implemented once in the new shared helper `tests/_golden.py::assert_hcsamples_match`, whose
  contract tests pin each behavior including both observed CI drifts (an unclassified `HCSample`
  field is an error, not a pass).
- **The smart-inverter weak-feeder test no longer pins a platform-specific outcome.** On Windows the
  volt-var comparison raises `Max Control Iterations Exceeded`; on Linux it returns. The test now
  asserts the platform-independent disjunction and, in the returning branch, that no uplift is
  fabricated (`delta_sg >= 0.0` plus the `hc_plain_sg`/`hc_smart_sg`/`delta_sg` keys).

### Known gaps
- `mcp` is pinned below 2.0; porting `src/dss_grid/mcp_server.py` to the 2.x API is outstanding and
  deliberately deferred (a port cannot be designed responsibly against an API not yet read — the
  bound, not the port, is what makes the documented install work). A strict nonzero-delta
  smart-inverter assertion is likewise deferred to the `tests/fixtures/reactive/` fixture
  (2026-08-16 plan, PHASE-03); the weak feeder remains the documented R·P-driven counter-example.

## [1.21.0] - 2026-08-06

### Changed
- **The OpenDSS singleton has one explicit owner.** New `dss_grid.engine.DssSession` — a context
  manager holding a process-wide re-entrant lock around engine access — replaces the docstring that
  used to be the only thing enforcing "one active circuit, one thread" (the invariant whose breach
  segfaulted `test-locked` in v1.17.0). `hosting_capacity.sweep`, the private-wire
  `_build_and_check`, the stochastic trial evaluator, and the MCP child-side dispatch now run inside
  a session; `solver.py`'s module docstring points at `DssSession` as the enforcement point. **Pure
  refactor:** a committed golden fixture (`tests/fixtures/golden/sweep_mini_pre_session.json`)
  pins the full mini-feeder sweep before the port, and `test_sweep_results_unchanged_after_session_port`
  asserts every `HCSample` field is byte-identical afterwards (zero golden literals moved across the
  whole suite).
- **`SolveCache` is generalized to `sweep()`.** The cache key now also covers `control_mode`,
  `inverter_control`, and the scenario's `load_mult` (the stochastic path already keyed on model
  hashes, penetration, bus subset, and bounds), and `sweep()` accepts a `cache` and memoizes each
  level's full `HCSample` plus the faults baseline. `CACHE_SCHEMA` bumps **2 → 3** (the key's inputs
  are a semantic change; `test_cache_schema_bump_invalidates_old_entries` enforces the invalidation).
  **Measured (OBS-003):** a representative mini-feeder sweep (2 scenarios × 6 levels) issues **36**
  OpenDSS `Solve` commands on a cold no-cache run and **0** on a repeat run against the same model
  and cache directory — all 12 levels served from cache.
- `tests/test_engine_session.py` pins the exclusivity contract (a second thread blocks until the
  first exits), the exception-release contract, the golden sweep equality, and the cache-hit and
  schema-invalidation behavior.

### Notes
- The `hca` CLI does not yet expose a `--cache-dir`; the cache generalization is available at the
  `sweep()` API level (the stochastic CLI already uses it). Wiring `hca`/`study` to a shared cache
  directory is a small follow-on, not part of this plan's file changes.

## [1.20.0] - 2026-08-06

### Changed
- **Config objects are threaded end-to-end — no field is silently dropped.** `run_tea_study` now
  takes a `TEAConfig` (the caller resolves it: `cli.tea` via `load_tea_config`, `run_study` via
  `StudyConfig.tea`) instead of a scenario string it re-defaulted internally — before, `run_study`
  forwarded exactly **1 of 24** `TEAConfig` fields, and `run_tea_study` re-loaded packaged defaults,
  discarding the other 23 that `docs/study-config.md` documents as settable.
  `run_private_wire_study` likewise takes a `PrivateWireConfig`; `run_study` passes `cfg.tea` /
  `cfg.private_wire` straight through and honors `PrivateWireConfig.master_file`/`output_dir`
  (now `Optional`, falling back to the enclosing `StudyConfig`) when set. A new introspection
  guard (`tests/test_config_field_consumption.py`) fails if any field of the four config models
  is neither read by its orchestrator nor documented in `_DELIBERATELY_UNUSED` — the class of bug
  is now structurally impossible. `docs/study-config.md` is reconciled: `pv_degradation` is the one
  field documented-but-not-honored, and the docs now say so.
- **`results.git_commit`/`git_dirty` resolve against the installed package tree, not the process
  CWD** — an installed user's manifest previously recorded whatever unrelated repository the
  command ran in. Manifests gain a `git_repo` field naming the tree the commit came from.
- **`runs_registry` keys input hashes on a path relative to the first input's parent**, so the
  partner tree's exact collision shape (`475/Lines.dss` vs `477/Lines.dss`) no longer collapses
  into one basename key; `runs diff` now distinguishes same-named inputs across trees.

### Added
- **Analytic TEA tornado (S2).** `tea.tornado_sensitivity(cfg, base)` replaces the orphaned
  REopt-based version (which had zero callers and 0% coverage and could not run offline — its 10
  varied payloads all missed the fixture cache). It computes each of 10 rows
  (5 parameters × low/high) from `recompute_cashflow` with the capital cost and year-1 savings
  held at the base case, making **no network call**. `dss-grid tea --tornado` writes
  `tea_tornado.csv` with the exact schema `reporting/figures.py::_fig_tea_tornado` reads.
- **Closed-form private-wire breakeven (S3).** `tea.breakeven_distance_sweep` now issues **one**
  REopt solve and one division instead of the former 9-solve loop:
  `d_breakeven = (V0 − termination − bay) / wire_usd_per_km`, reported only when it falls inside
  `sweep_distances_km`. Works offline; `tea_sweep.csv` schema unchanged.
- **Offline REopt fixture replay is actually wired.** The committed `tests/fixtures/reopt/*.json`
  responses were never reachable by `REoptClient` (which looks up hash-named files), so no
  `dss-grid tea` invocation could run offline. The fixtures are now seeded as hash-named entries
  and `REoptClient` consults a read-only seed dir on a cache miss before raising
  `FixtureMissingError` — `dss-grid tea ... --tornado` and `dss-grid study` now replay the canonical
  scenario payloads with no network access.

## [1.19.0] - 2026-08-06

### Changed
- **The private-wire BESS now dispatches.** `build_private_wire` / `size_bess_for_constraints` /
  `studies.run_private_wire_study` / `dss-grid private-wire` gain a `bess_dispatch`
  (`charging|idling|discharging`) parameter defaulting to **`charging`** — what an export-limiting
  battery does during a PV peak, and the worst case for the no-back-feed constraint being screened.
  Previously the emitted `Storage` carried no `State=` token, so the battery idled and `--size-bess`
  bisected against a battery that was never absorbing export: measured on the mini feeder with
  2 MW remote PV, net export fell only 4960.63 → 4907.76 kW (a perfectly linear ~2.6% idling loss)
  for a 2 MW BESS, versus 4960.63 → **−302.10 kW** now that it charges. `hosting_capacity.place_bess_at_bus`
  (the locational/BESS-placement path) gets the same `dispatch` posture — a separate parameter from
  `state`, which remains `%stored` (state of charge), per the plan's silent-semantic-collision
  guard. The resolved value is recorded in the run manifest's `config` block and reachable from a
  study YAML via `PrivateWireConfig.bess_dispatch`.
- **The stochastic (Monte-Carlo) path shares the single criteria registry.** `_stochastic_trial_violation_free`
  previously re-implemented "what counts as a violation" for the fifth time — checking only voltage +
  transformer + line, and silently omitting *losses* and **reverse flow** (the criterion that binds
  ICA-OF on both bundled feeders). It now derives its verdict from
  `criteria.total_sg_violations` over an `HCSample` plus the reverse-flow check. The evaluated
  subset is exactly `STOCHASTIC_CRITERIA = (overvoltage, undervoltage, xfmr_overload,
  line_overload, reverse_flow)`; protection/flicker/losses are excluded (each needs an extra solve
  or a per-scenario baseline that multiplies per-trial cost) and that exclusion is now **documented**,
  recorded in `stochastic.json` as `criteria_evaluated`, and rendered in the study report.
  **Numeric change on the bundled mini feeder** (correct direction, per the plan's RISK-03-01):
  reverse flow binds at 100% there, so stochastic P10/P50/P90 move down — before, trials at 100%/200%
  were counted violation-free. Measured with `n_trials=10, seed=0` on `ladder=[0,25,50,100,200]`:
  every trial's HC is now capped at 50 (P10=P50=P90=50%) because reverse flow binds at 100%.
- **The pandapower cross-check reports what it actually compared.** `CrossCheckResult.skipped_elements`
  counts element classes present in OpenDSS but absent from the pandapower model (capacitors,
  regulators, storage, multi-winding transformers), and the `crosscheck.csv` writes them as
  `SKIPPED <class> (<count>)` rows — so the "<0.5% agreement" claim is bounded by what was compared.

### Fixed
- **The private-wire remote bus no longer reads ~1e4 p.u.** `Calcvoltagebases` runs again after the
  wire is built (the remote bus is created mid-build, so without this it inherited `kVBase=0` and
  every p.u. voltage on it flagged a false overvoltage — which made `size_bess_for_constraints`
  return `criteria_ok=False, binding='overvoltage'` on every feeder). This is what lets the new
  backfeed-clearing test observe the real bisection boundary.

### Added
- `tests/test_plan4_phase3_bess_sizing.py` now proves the physics instead of the dataclass shape:
  `test_bess_actually_absorbs_export` (a 2 MW charging BESS moves net power by > 1000 kW),
  `test_bess_dispatch_idling_preserves_legacy_behavior`, `test_bess_dispatch_rejects_unknown_value`,
  `test_size_bess_for_constraints_mini_fixture` (a bounded, true `binding` name when criteria fail),
  and `test_size_bess_for_constraints_clears_backfeed` (rebuild at the sized BESS ⇒ back-feed
  cleared; 2×tol below ⇒ back-feed returns). `tests/test_stochastic_hc.py` adds the
  `criteria_evaluated` and reverse-flow-counting assertions; `tests/test_phase6_crosscheck.py`
  adds the skipped-elements assertions.

## [1.18.0] - 2026-08-06

### Added
- **An adversarial fixture set that makes every binding criterion falsifiable.** Three new
  synthetic feeders (`tests/fixtures/weak`, `tests/fixtures/constrained`, `tests/fixtures/lossy`)
  are chosen so each of the 8 criteria in `dss_grid.criteria.CRITERIA` is demonstrably reachable —
  before this, only 2 of 8 (`xfmr_overload`, `reverse_flow`) ever fired on the bundled feeders,
  because both sat behind a near-zero source impedance and could not move voltage. A parameterized
  matrix test (`tests/test_criteria_binding_matrix.py`, 8 cases) fails if any criterion becomes
  unreachable and names the fixture that should catch it. `tests/fixtures/README.md` documents the
  inventory, tuning levers (line length → source MVAsc3 → normamps → load kw), and the two measured
  PHASE-02 findings below.
- **`tests/fixtures/weak/interrupting_ratings.yaml`** — the first end-to-end test of the protection
  sidecar path (`results.collect_input_files` already hashes it). Ratings are derived from a zero-PV
  fault study per the plan (`round(baseline_Isc * 1.01, 3)`).
- **First test of the `binding_criterion` tie-break** (declaration order in `CRITERIA`), plus a
  smart-inverter uplift guard, a protection-sidecar CLI test, and a per-fixture determinism check.

### Notes
- **Measured finding (documented, not a defect):** a snapshot OpenDSS fault study does **not** move
  per-bus fault current with PV — `PVSystem`'s constant-power model (`Model=1`) contributes no fault
  current, and fault currents slightly *drop* as penetration rises. The protection matrix entry
  therefore uses the plan's documented unit-level fallback (RISK-001): direct `HCSample`
  construction instead of a fixture that transitions the count. The sidecar's `lv: 20.0` rating
  keeps the end-to-end CLI path exercised (baseline ~22.7 kA ⇒ flagged).
- **Measured finding (documented, not a defect):** the weak feeder's overvoltage rise is driven by
  real power (`R·P` on a 16.5 Ω series resistance), which an OpenDSS `VOLTVAR` `InvControl` (reactive
  absorption only) cannot arrest — the control loop raises `Max Control Iterations Exceeded` at the
  penetration where overvoltage binds. `delta_sg` is therefore unmeasurable on this feeder; the
  smart-inverter test pins the documented non-convergence rather than a fabricated uplift (per the
  plan's own escape clause). Overvoltage and flicker are still covered by the plain-sweep matrix
  entries.

## [1.17.1] - 2026-08-01

### Fixed
- **MCP server no longer crashes the OpenDSS engine.** `main` @ `6fe202a` (v1.17.0), GitHub Actions
  run `30154125137`: `test-locked` died with `Fatal Python error: Segmentation fault` (exit 139)
  inside an MCP tool call dispatched via `asyncio.to_thread` after the engine had already been
  touched on the main thread in the same process — `opendssdirect` is a process-global singleton
  (per `solver.py`'s own docstring) and cannot tolerate concurrent/cross-thread entry.
  `mcp_server.handle_call_tool` now dispatches every tool call to a single, persistent
  `concurrent.futures.ProcessPoolExecutor(max_workers=1)` child process (created once in
  `build_server`, shut down in `serve_stdio`) instead of a thread-pool thread. The child-side
  worker `_call_tool_in_child` is a module-level function (required for the `spawn` start method
  on Windows/Python 3.12 macOS), lazily builds and caches the tool registry once per child, and
  catches every exception so a non-picklable `DSSException` can never crash the parent. New
  regression tests in `tests/test_mcp_server.py`: a tool call issued after main-thread engine use
  (the exact segfaulting order), four concurrent tool calls agreeing with serially-computed
  results, an unknown-tool error not poisoning the pool for the next call, and a nonexistent
  master file surfacing as a JSON error instead of a crash.
- **Coverage gate now measures what it gates.** All four `test` matrix jobs failed
  `--cov-fail-under=80` at 75.59% because that job installed only `[dev,report]`, so
  `pytest.importorskip`-gated test files (`test_mcp_server.py`, `test_deck.py`, tea-extra tests)
  silently vanished from both the pass count and the coverage denominator — the 80% floor set in
  v1.17.0 was calibrated in an environment (`test-locked`, every extra installed) different from
  the one enforcing it (`test`, two extras). `.github/workflows/ci.yml` and
  `.github/workflows/release.yml`'s `test` jobs now install every extra:
  `pip install -e ".[dev,report,mcp,deck,tea]"`. `--cov-fail-under` stays at **80** — measured
  **locally** (not in a live CI run: this branch could not be pushed to trigger CI in this
  session, so the plan's own documented fallback was used — full suite, every extra installed,
  `pytest -q --cov=dss_grid --cov-report=term-missing`) at exactly 80% (3,805 statements, 760
  missed), which per ASM-004 keeps the floor at 80 rather than lowering it. **Pending:** a human
  must push this branch and confirm all seven CI jobs pass on the actual run before the gate value
  is CI-verified rather than locally-measured.
- `activeContext.md`'s "Full suite green" claim is corrected to name the failing run
  (`30154125137`) instead of asserting green without evidence — the exact failure OBS-001 warns
  against repeating.

### Notes
- **Environment observation (not a code fix):** local full-suite runs on this Windows host were
  intermittently very slow (up to ~4-5 min instead of the usual ~3 min) and once showed
  `tests/test_phase8_charts.py`'s chart-PNG tests failing with `RuntimeError: Couldn't close or
  kill browser subprocess` (`choreographer`/kaleido's headless-Chrome teardown). This reproduced
  as a resource-contention artifact from a large pile of orphaned `python`/`chrome` processes
  accumulated across a long multi-hour session, not a code regression — after killing every stray
  process, the full suite (342 tests, 4 new from this phase) passed cleanly at both the plain and
  `--cov` invocations. Not a PHASE-01 scope item; noted here only so a future reader who hits the
  same message on this host does not mistake it for a regression in this change.

## [1.17.0] - 2026-07-25

### Added
- **CI now runs on Windows** (`windows-latest` added to the `test` job's OS matrix, alongside
  `ubuntu-latest`, both crossed with Python 3.11/3.12; `fail-fast: false`) — this directly
  regression-guards the thing `.gitattributes` was added in v1.6.0 to stabilize (manifest hashes
  and test behavior across platforms), which no CI job had actually exercised until now.
- **Coverage gate**: the `test` job now runs `pytest -q --cov=dss_grid --cov-report=term-missing
  --cov-fail-under=80` — 80% is the measured baseline (80.22%) rounded down to the nearest
  multiple of 5, so the floor can only be raised by a future measurement showing headroom, never
  lowered silently.
- **`.github/dependabot.yml`**: weekly update checks for the `pip` and `github-actions` ecosystems.
- **`security` CI job**: `uvx pip-audit --strict` scans the locked dependency set for known
  vulnerabilities. `continue-on-error: true` — a newly-published advisory in a transitive
  dependency should not block unrelated pull requests; this job exists for visibility.
- **`test-locked` now syncs `--extra tea`** — the `[tea]`-gated code paths (`tea.py`'s REopt
  scenario builders) are now installed in at least one CI job; previously only exercised locally.
- **`.github/workflows/release.yml` gained a `test` job** (checkout, install, ruff, mypy, pytest)
  that the `release` job now `needs:` — pushing a `v*` tag can no longer publish sdist/wheel
  artifacts from a commit that fails lint, type-check, or the test suite.
- **`dss-grid mcp --root <dir>`**: confines every tool's `*_file`/`*_dir` arguments to that
  directory tree, rejecting any that resolve outside it with an error result. Both the CLI help
  text and the README's MCP section now state the trust boundary plainly: solving a caller-supplied
  model executes the OpenDSS script it contains, so models from untrusted sources should be treated
  as untrusted input regardless of `--root` (which bounds file *access*, not solve safety).
  `--root` is optional and defaults to unconfined (`root=None`), matching v1.16.0 behavior exactly
  when omitted.
- The MCP server's `handle_call_tool` now runs each tool call via `asyncio.to_thread` instead of
  synchronously inline — every tool body blocks (OpenDSS solves, subprocess REopt calls, a
  `ProcessPoolExecutor` for locational sweeps), which previously stalled the event loop for the
  whole server, including unrelated concurrent calls, for the tool's entire duration.
- Ruff now runs with the `ARG` rule set enabled (unused-argument detection), with
  `tests/*` exempted from `ARG001`/`ARG002` (pytest fixtures requested for side effects, and
  fake/mock stand-ins matching a real interface's signature, commonly leave arguments unused by
  design). No findings in `src/` — the one legitimate-suppression candidate the 2026-07-20 brief
  flagged (`_coarse_scan`'s unused `dss` parameter) was already removed in PHASE-05 (v1.16.0).

### Changed
- README's MCP section corrected from "14 tools" to the actual count, 15.
- `plans/2026-07-20-next-level-credibility-distribution-plan.md` renumbered from v1.12.0–v1.17.0
  to v1.18.0–v1.23.0 (this plan's six phases now occupy that range) and its PHASE-03 marked
  superseded — its CI coverage-gate and Dependabot scope is fully absorbed by this release.

## [1.16.0] - 2026-07-25

### Added
- New `"baseline_infeasible"` locational binding-criterion value: when a candidate bus's feeder
  already violates a criterion with **no PV present**, `dss-grid hca-map` now reports
  `baseline_infeasible` instead of the base case's own violation name (e.g. `"undervoltage"`).
  The old behavior misleadingly read as "PV causes undervoltage here" on a feeder that was already
  undervoltage before any PV was considered. `STUDY_REPORT.md`'s locational-HC section prints a
  note when any row carries this value.

### Performance
- `_evaluate_bus_pv_detail` (and therefore `exact_hosting_capacity`/`locational_hosting_capacity`)
  no longer re-evaluates the no-PV base case — which depends on neither the candidate bus nor its
  swept kVA — on every one of the ~20 internal coarse-scan/bisection evaluations
  `exact_hosting_capacity` performs per bus. It is now evaluated once (via the new
  `_evaluate_base_case_full`) and shared across the whole per-bus search;
  `locational_hosting_capacity` shares it once per bus (across its `ProcessPoolExecutor` workers).
  The flicker check's voltage baseline is preserved exactly — the cached base-case voltage
  snapshot is threaded through rather than silently falling back to nominal (1.0 p.u.) — so no HC
  value changes (verified via a golden-value equivalence guard test).
  **Measured**, mini feeder, a load bus, `hi=100.0, tol_kva=50.0`: solve count dropped from 18 to
  13 (a 27.8% reduction), HC value unchanged (100.0 both). End-to-end wall-clock on a real
  (proprietary, not committed) small UDICO feeder tree (~6 candidate buses) via `dss-grid hca-map`
  did not show a reliable net improvement in this measurement (10.7-13.8 s new vs 12.9 s old,
  single runs) — for a feeder this small, `ProcessPoolExecutor` process-spawn overhead on Windows
  dominates the wall-clock and masks the per-evaluation solve-count savings; the mechanism scales
  with search depth (more penetration/kVA resolution, i.e. smaller `tol_kva`, means more
  evaluations sharing one hoisted base case) and with candidate-bus count (more workers amortizing
  spawn cost), neither of which this small local fixture exercises.
- `_coarse_scan`'s unused `dss` parameter (accepted, never read — it always called `_load_dss()`
  internally) is removed. `exact_hosting_capacity`'s docstring now states plainly that
  `opendssdirect` is a process-global singleton and that isolation across buses in
  `locational_hosting_capacity` comes solely from its `ProcessPoolExecutor`, not from any per-call
  engine instance.

## [1.15.0] - 2026-07-25

### Added
- **`src/dss_grid/run_context.py`**: `write_run_provenance(run_dir, *, command, master_file, ...)`
  is now the single choke point every output-producing CLI command and `studies.py`/
  `validation.py` function writes provenance through — it writes both `manifest.json` and
  `run_meta.json` in one call. Before this, only `study`, `validate`, `protection`, and
  `stochastic` called `write_manifest`; an audit of `runs/` found 5 of 22 run directories with a
  `manifest.json`. All ~15 output-producing commands (`solve`, `batch`, `hca`, `hca-map`,
  `crosscheck`, `controls`, `timeseries`, `sensitivity`, `protection`, `smart-inverter`,
  `stochastic`, `tea`, `private-wire`, `study`, `validate`) now write one; enforced by a new
  introspection test (`tests/test_run_provenance.py`) that fails if a future command with
  `--output-dir` omits the call.
- `collect_input_files` now follows `Redirect`/`Compile` statements (line-based, case-insensitive,
  quote/inline-comment-stripping, cycle-guarded, depth-limited to 10) instead of only hashing
  sibling `*.dss` files, and folds in the `interrupting_ratings.yaml` sidecar and an optional
  `extra_inputs` list (the `study` command now includes its own YAML config path). `git_dirty()`
  reports working-tree cleanliness; `write_manifest` records it as `manifest.json`'s `git_dirty`
  field. **`SCHEMA_VERSION` bumped `"1.0"` → `"1.1"`** — a manifest written before this release is
  not directly input-hash-comparable to one written after (runs are git-ignored, so no committed
  artifact is affected; regenerate local runs to diff them across this boundary).
- `solve_cache.CACHE_SCHEMA` (`"2"`): `SolveCache.key()` now prefixes its hashed payload with this
  constant, so a future change to violation-check semantics can invalidate every previously-cached
  entry by bumping it. **This release's bump already invalidates any existing
  `runs/.solve-cache`** (by design — that cache predates the PHASE-02 criteria-registry fix and
  could otherwise serve pre-fix verdicts).
- `RunDiff.code_changed` (new property): `True` when the dss-grid version *or* the git commit
  differs between two runs. `same_inputs_different_results` now requires an identical commit (not
  just an identical version) before flagging a regression — during normal development a commit
  changes the code without necessarily bumping the version, and that should not itself trigger the
  alarm. `dss-grid runs diff` prints a distinct note (exit code unchanged, `0`) when results differ
  but the code changed, instead of staying silent about *why* the regression check didn't fire.

### Fixed
- `write_run_meta`/`collect_input_files` no longer crash when `master_file` is a directory (the
  discovery root passed by `batch`/`hca-map`, which have no single model file) — `open()` on a
  directory raises `PermissionError` on Windows / `IsADirectoryError` on POSIX; both are now
  guarded, and directory inputs are simply skipped for hashing purposes. `hca-map` previously hit
  this every time it ran (untested — no CLI-level test exercised it).
- README's *"Every run directory produced since v1.4.0 carries a `manifest.json`"* was false as
  of this release's predecessors; corrected to describe the actual (now universal, as of this
  release) behavior.

## [1.14.0] - 2026-07-25

### Fixed
- **Every `STUDY_REPORT.md` asserted the pre-v1.6.0 protection behavior.** The report template
  hardcoded `interrupting_ratings_status="not available — 'rating unknown' flagged"` and the
  Limitations section stated *"Protection criterion flags 'rating unknown' when interrupting
  ratings are absent"* — the exact behavior v1.6.0 removed
  (`check_fault_current_violations(..., flag_unknown=False)` defaults OFF). A new
  `reporting/study.py::_criterion_status_strings(run_dir)` reads the run's `manifest.json` config
  block and renders the criterion's actual configured state (e.g. `"none supplied — protection
  criterion inactive (no buses flagged)"` or `"3 device rating(s) supplied; protection criterion
  active"`). The Losses criterion — previously described in the template as `"Reported
  (informational)"` even after becoming a binding criterion in v1.10.0 — now renders the same way.
- **`tea.simple_payback` mirrored the fractional year.** It returned
  `year - |cumulative_before| / cashflow_that_year` instead of
  `(year - 1) + |cumulative_before| / cashflow_that_year`. Worked example:
  `simple_payback([-100, 60, 60])` — was `1.3333`, now `1.6667`;
  `simple_payback([-100, 10, 100])` — was `1.1`, now `1.9`. This value is the
  `simple_payback_years` column of the TEA table in `STUDY_REPORT.md`. No committed fixture or
  test literal depended on the old value.
- Deleted `checks.check_fault_current_violations` (dead code whose docstring contradicted its own
  behavior for partial ratings dicts — its only caller was the now-removed
  `tests/test_phase2_protection.py`; the live protection path has been
  `protection.check_protection_impact` since v1.6.0) and updated `protection.py`'s module
  docstring, which referenced the deleted function by name.

## [1.13.0] - 2026-07-25

### Added
- **`src/dss_grid/criteria.py`**: a single declarative registry (`Criterion`, `CRITERIA`) that is
  now the only definition of "what counts as a violation," consumed by
  `HCSample.total_violations`, `hosting_capacity_sg`/`hosting_capacity_of`, `binding_criterion`,
  `runs_registry._hc_from_result_samples`, `reporting/study.py`'s per-criterion results table, and
  `CRITERIA_CITATIONS`. Importable without `opendssdirect` (no OpenDSS/pandas import), matching the
  guarantee `dss_grid.solve_cache` already makes.

### Fixed
- **The losses criterion (v1.10.0) did not bind the headline ICA-SG hosting-capacity number.**
  `hosting_capacity_sg()` re-enumerated the criteria by hand and omitted
  `n_losses_violations`, so a sample with a losses violation still counted as violation-free for
  ICA-SG. Reproduced: `hosting_capacity_sg([s0, s1])` where `s1` carries
  `n_losses_violations=1` returned `100.0`; it now returns `0.0`. **This is a behavior change** —
  ICA-SG now includes every criterion except reverse flow (matching its own docstring, "HC
  ignoring reverse-flow violations"). No committed artifact is affected: `losses_max_increase_pct`
  defaults to `None` (criterion off) and no file under `examples/` or `tests/fixtures/` sets it
  (verified via `grep -rn "losses_max_increase_pct" examples/ tests/fixtures/`).
- **`binding_criterion()` could never return `"losses"`** — the key was absent from its
  hand-maintained criteria map. Reproduced: a sweep bound solely by losses returned `"none"`; it
  now returns `"losses"`. The function's dead `criteria` dict (built and never read) is removed.
- **The study report's per-criterion table (`reporting/study.py`) omitted both Protection and
  Losses** — it now renders one section per registry entry, in the registry's declaration order
  (`overvoltage, undervoltage, xfmr_overload, line_overload, reverse_flow, protection, flicker,
  losses`), so both newest criteria are now visible.
- **`_binding_from_rows` (the study report's binding-criterion inference) now shares the same
  registry and tie-break order as `hosting_capacity.binding_criterion`.** Previously the two used
  different criteria maps and different tie-break orders; a tie at the same penetration level
  could report a different binding criterion in `dss-grid hca`'s console output than in
  `STUDY_REPORT.md` for the same run. Both now order ties as:
  `overvoltage, undervoltage, xfmr_overload, line_overload, reverse_flow, protection, flicker,
  losses`.
- `sweep()` now iterates `sorted(penetrations_pct)` regardless of caller-supplied order, so the
  protection and losses baselines (captured at the lowest level) can no longer be silently skipped
  by a descending or shuffled penetration ladder.

## [1.12.0] - 2026-07-25

### Fixed
- **`dss-grid validate` could report PASS having compared zero buses.** `compare_snapshot`
  computes every metric over the *intersection* of computed and partner keys, and every
  empty-intersection branch degraded to the perfect value rather than to a failure
  (`voltage_rmse_pu = 0.0`, `violation_jaccard = 1.0`, loading errors `0.0`), and
  `ValidationMetrics.passes()` never checked `n_buses > 0`. Reproduced: a partner directory whose
  CSVs are identical to the computed ones except every `Bus`/`Name` value renamed reported
  `passed=True, n_buses=0`. `passes()` now requires `n_buses >= MIN_SHARED_BUSES` (default `1`) as
  its first condition; a validation that shares no keys with its partner directory now fails
  explicitly instead of passing vacuously.
- New `dss_grid.validation.failure_reasons(metrics, tolerances=None) -> list[str]` reports one
  human-readable sentence per failed check (shared-bus coverage first, then each tolerance in
  declaration order); both `VALIDATION.md` and `dss-grid validate`'s console output now print these
  reasons on a FAIL.
- `ValidationMetrics` gained `n_shared_loading_elements: int = 0` (the count of transformer/line
  names shared between computed and partner directories), reported alongside `n_buses` in
  `VALIDATION.md` and excluded from tolerance comparisons and fingerprint rounding via the new
  `COUNT_FIELDS` tuple. Committed fingerprints under `tests/fixtures/validation/` remain valid
  unmodified — `check_fingerprint` iterates the fingerprint's own stored keys.

## [1.11.0] - 2026-07-18

### Added
- **`dss-grid study --deck`**: builds a client-ready 16:9 `.pptx` deck from a completed study
  run (`src/dss_grid/deck.py`, `build_study_deck`) — a title slide (project name + date) plus one
  slide per chart PNG, full-width, titled from the filename. Renders PNGs via the existing
  `write_chart_pngs` when the `[report]` extra is available; zero PNGs yields a title-only deck
  and a warning, never an error. New optional `[deck]` extra (`python-pptx`).
- **Tag-triggered GitHub Release** (`.github/workflows/release.yml`): pushing a `v*` tag builds
  the sdist + wheel and attaches them to a GitHub Release (no PyPI publish step — documented as a
  manual `uv build` + `uv publish` in the README "Releases" section).
- **Docs site** (`mkdocs.yml`, `docs/index.md`, `docs/cli.md`, `docs/study-config.md`): a CLI
  reference (every command, one-line description) and a full `StudyConfig`/`TEAConfig`/
  `PrivateWireConfig` field reference, built in CI via a new `docs` job
  (`mkdocs build --strict`).
- **Feeder-477 validation fingerprint**: `tests/fixtures/validation/udico_fingerprint_477.json`
  (license-safe — hashes + scalar metrics only) extends the measured-replication regression guard
  from feeder 475 to both partner feeders (`tests/test_validation.py`); agreement is
  machine-epsilon on both.
- **CI**: `test-locked` now syncs `--extra deck` too.

### Notes
- **Pending**: a committed real-site PVWatts 8760 cache (Nhơn Trạch, 10.72°N/106.95°E) for
  `examples/study.yaml` was scoped for this release but requires a `PVWATTS_API_KEY`, which was
  not available in this environment; `profiles.pvwatts_pv_profile` already supports fetching and
  caching one whenever the key is available, so this is a follow-up, not a blocker.

## [1.10.0] - 2026-07-18

### Added
- **Smart-inverter hosting-capacity comparison**: `sweep()` gained
  `inverter_control: str = "none"` — `"volt-var"`/`"volt-watt"` issue IEEE 1547-2018
  `InvControl`/`XYCurve` commands on every PVSystem immediately after PV placement (any other
  value raises `ValueError`). New `smart_inverter_comparison()` runs plain-vs-smart sweeps and
  reports the ICA-SG/ICA-OF delta; exposed as `dss-grid smart-inverter <master_file> --mode
  volt-var|volt-watt`, writing `smart_inverter.csv`, and as the agent's 15th tool
  (`smart_inverter_hc`).
- **Losses as a fifth binding criterion**: `sweep()` gained `losses_max_increase_pct: float |
  None = None` — a sample is flagged (`HCSample.n_losses_violations`, folded into
  `total_violations`) when its losses exceed its scenario's minimum-penetration baseline by more
  than this percentage. Default `None` disables the criterion entirely (existing behavior,
  goldens, and CSVs are byte-for-byte unchanged). `hosting_capacity.csv` gains a trailing
  `"Losses violations"` column. Threaded through `HostingCapacityConfig.losses_max_increase_pct`
  / `StudyConfig.losses_max_increase_pct` into `run_study`.

### Notes
- This completes all five NREL/EPRI-DRIVE hosting-capacity binding criteria this tool
  implements (voltage, thermal, protection, flicker, losses) plus the operating-envelope
  (reverse-flow) screen.

## [1.9.0] - 2026-07-18

### Added
- **Agent tool-registry parity**: `build_default_registry()` grows from 4 to **14** tools —
  `locational_hc_map`, `controls_comparison`, `sensitivity_sweep`, `run_timeseries`,
  `crosscheck_powerflow`, `private_wire_study`, `tea_study`, `validate_replication`,
  `protection_report`, and `stochastic_hc` join the original four. `sweep_hosting_capacity`
  now returns `hosting_capacity_sg_pct`/`hosting_capacity_of_pct` alongside the legacy
  `hosting_capacity_pct` key (which still points at SG, unchanged for back-compat). The
  scripted agent's comparison table gains `HC (SG)` / `HC (OF)` columns (replacing the single
  `Hosting capacity` column) and ranks feeders by ICA-SG.
- **`dss-grid mcp`**: a Model Context Protocol stdio server (`src/dss_grid/mcp_server.py`)
  bridging the full 14-tool registry to any MCP client (Claude Code, Claude Desktop, or any
  other MCP host), behind the new optional `[mcp]` extra (`mcp>=1.2`). Tool-call errors are
  returned as `{"error": ...}` JSON text content rather than crashing the server.

### Changed
- **CI**: the `test-locked` job now syncs `--extra mcp` so the MCP server tests run there (the
  pip-matrix `test` job is unaffected; MCP tests skip cleanly via `importorskip` without the
  extra).

## [1.8.0] - 2026-07-18

### Added
- **Run registry** (`src/dss_grid/runs_registry.py`): `scan_runs(runs_root)` tabulates every run
  directory from its `manifest.json` into a `RunRecord` (command, timestamp, dss-grid version,
  git commit, input file hashes, HC-SG/HC-OF, validation pass/fail, stochastic P50) — directories
  without a manifest degrade to a name-only record instead of erroring. `diff_runs(a, b)`
  compares two run directories' manifests and reports input-file changes, config-key changes,
  version/commit changes, and result deltas, exposing a `same_inputs_different_results` property
  — the regression signal for "nothing that should have changed the answer changed, yet it did".
- **`dss-grid runs list [ROOT]`** and **`dss-grid runs diff DIR_A DIR_B`**: the CLI surface over
  the registry; `runs diff` exits with code `2` (distinct from the generic error code `1`) when
  `same_inputs_different_results` is true.
- **Study report integration**: `dss-grid report` / `dss-grid study` now append three additional
  sections to `STUDY_REPORT.md`, each only when its source artifact exists in the run directory —
  "Replication validation" from `validation.json`, "Protection impact" (top-5 buses by fault-
  current delta) from `protection.csv`, and "Hosting-capacity uncertainty" (P10/P50/P90, plus a
  `stochastic_hc.png` percentile-band figure when the `[report]` extra is installed) from
  `stochastic.json`. No existing report section's text or order changed.

## [1.7.0] - 2026-07-17

### Added
- **Stochastic hosting capacity** (`dss_grid.hosting_capacity.stochastic_hosting_capacity`,
  `StochasticHCResult`): Monte-Carlo PV-siting HC distribution — for each of `n_trials` trials, a
  uniform-random subset of load buses is drawn and synthesized PV totaling each swept
  penetration level is split evenly across it; a trial's HC is the largest violation-free level
  on the ladder. Reports P10/P50/P90 (`statistics.quantiles(n=10, method="inclusive")`, indices
  0/4/8) instead of a single deterministic-siting number. Seeded with `random.Random(seed)`
  (never the global RNG) for byte-identical repeated runs.
- **`dss-grid stochastic <master_file>`**: runs the above and writes `stochastic_hca.csv` (one
  row per trial), `stochastic.json`, and `manifest.json`.
- **Content-addressed solve cache** (`src/dss_grid/solve_cache.py`, `SolveCache`): a persistent
  JSON-per-key disk cache keyed on model input hashes + solve parameters (sorted/order-independent
  in both), used by `stochastic_hosting_capacity` to skip re-solving identical (model,
  penetration, bus-subset, bounds) combinations across trials and runs.
- **`_fig_stochastic_hc`** (`reporting/figures.py`): a percentile-band histogram figure builder
  for the stochastic trial distribution.

## [1.6.0] - 2026-07-17

### Fixed
- **Protection is now a real, PV-aware binding criterion** (`dss_grid.checks`,
  `dss_grid.protection`, `dss_grid.solver`, `dss_grid.hosting_capacity`):
  `check_fault_current_violations` gained `flag_unknown: bool = False`, so unknown ratings no
  longer flag every energized bus by default (the old stub's behavior, preserved only when
  `flag_unknown=True`); `sweep()` now runs `fault_study_in_place` — an in-place fault study on
  the currently-loaded, PV-scaled circuit — instead of `fault_study(master_file, dss=dss)`, which
  discarded PV scaling by re-`Clear`+`Redirect`ing the base circuit and made protection inert to
  DER contribution. `check_protection_impact` binds per bus on outright interrupting-rating
  exceedance or, optionally, eroded coordination margin (`protection_margin_pct`).
- **Manifest input hashes are now platform-stable**: added `.gitattributes` normalizing `.dss`,
  `.py`, `.csv`, `.json`, `.yaml`/`.yml`, `.md`, and `.toml` files to LF on checkout, so
  `dss_grid.results.sha256_file` reports the same digest for the same committed model
  regardless of the checking-out machine's `core.autocrlf` setting.

### Added
- **`dss-grid protection <master_file>`**: reports per-bus fault current at the lowest and
  highest swept PV penetration levels (baseline vs PV-scaled), the delta, any configured
  interrupting rating, and whether the bus is flagged; writes `protection.csv` +
  `manifest.json`. Ratings are read from an optional sidecar
  `<master_dir>/interrupting_ratings.yaml` (bus/device name → kA).
- **`sweep()` gained `interrupting_ratings` and `protection_margin_pct` keyword parameters**
  (both optional, default `None` ⇒ criterion off); threaded through `HostingCapacityConfig` and
  the new `StudyConfig.interrupting_ratings` / `StudyConfig.protection_margin_pct` fields into
  `run_study`.
- **`hosting_capacity.protection_report`**: builds the per-bus protection-impact rows consumed
  by the CLI command and (indirectly) future report integration.
- **`tests/test_cli_surface.py`**: a drift guard asserting the README's documented CLI command
  count matches `len(app.registered_commands)`, so future command additions can't silently go
  undocumented.

### Changed
- **Mini-feeder golden HC literals updated**: `hosting_capacity_sg`/`hosting_capacity_of` on
  `tests/fixtures/mini/Master.dss` move from `0.0`/`0.0` to `100.0`/`50.0`. This was **entirely**
  caused by the protection stub flagging every bus regardless of physics; with protection
  correctly defaulting off (no ratings supplied), the mini feeder is violation-free across its
  whole swept ladder and per-level min-voltage literals are unchanged, confirming this is not a
  physics regression. See the updated docstring in `tests/test_golden_mini_feeder.py`.

### Removed
- **Repo hygiene**: deleted nine already-git-ignored, one-shot report-generator scripts from the
  repo root (`.make_report.py`, `.probe.py`, `.xc.py`, `.report_phase2.py` … `.report_phase7.py`,
  `.report_final.py`) — their HTML outputs remain committed under `reports/`.
- **README**: removed the `ditto` bullet from the open-source stack list (never a dependency nor
  imported anywhere in `src/`).

## [1.5.0] - 2026-07-16

### Added
- **Real solar/load profile ingestion** (`dss_grid.profiles`): `dss-grid tea` now accepts
  `--load-profile PATH` (a CSV with a `kw` column) and `--pv-profile PATH` (a JSON list of
  per-unit AC values, matching the PVWatts cache format), either a 24-value day shape or a
  longer series (e.g. 8760 hourly values) that is resampled to a representative day
  (`resample_8760_to_24`) — so the techno-economic analysis can run on a real measured load
  and/or a real solar resource shape instead of the synthetic flat-load / PV-bell defaults
- **Offline-cached PVWatts v8 solar profile** (`pvwatts_pv_profile`): reads a cached 8760
  per-unit AC profile, or fetches and caches one when an API key is supplied; raises
  `ProfileCacheMissing` otherwise (no network calls in tests or default runs)
- **Documented industrial load archetype** (`industrial_load_shape_24`) and an
  energy-conserving daily shaping helper (`shape_daily_load`) for building a realistic
  24-h load day from a single mean-load figure
- **`solve_timeseries` now accepts custom `load_shape`/`pv_shape`** (validated against
  `n_steps`), and `solver.synthetic_load_shape`/`synthetic_pv_shape` are now public, so QSTS
  can also be driven by the same real profiles used in TEA
- Committed hermetic fixtures `tests/fixtures/profiles/{pv_8760_sample.json,load_8760_sample.csv}`
  for offline profile tests

### Notes
- Default behavior (no `--load-profile`/`--pv-profile` supplied) is byte-for-byte unchanged;
  the mini-feeder golden regression passes unmodified

## [1.4.0] - 2026-07-16

### Added
- **Typed result + provenance layer** (`dss_grid.results`): every `dss-grid study` run now
  writes `manifest.json` (schema version, `dss-grid` version, git commit, SHA-256 hashes of every
  input `.dss` file, resolved config) and typed `*.json` result envelopes
  (`hosting_capacity.json`, `snapshot.json`) beside the existing CSVs — machine-truth alongside
  the human-readable outputs, with zero changes to any existing CSV or JSON
- **`dss-grid validate`** (`dss_grid.validation`): measures replication agreement against a
  partner snapshot directory — per-bus voltage RMSE/max-abs-error, violation-set Jaccard
  agreement, transformer/line loading error, and summary-loss relative error — writing
  `validation.json` + `VALIDATION.md` and exiting non-zero on tolerance failure
- **Committed UDICO validation fingerprint** (`tests/fixtures/validation/udico_fingerprint.json`):
  a license-safe snapshot (agreement metrics + partner-file SHA-256 hashes, never partner data)
  that CI regression-guards whenever the proprietary `ref/` tree is present locally; measured
  agreement against feeder 475 is machine-epsilon (voltage RMSE/max-abs-error and loading errors
  all round to `0.0` at 6 decimal places, violation-set Jaccard `1.0`)
- **README "Validation" section** documenting `dss-grid validate` and the fingerprint mechanism

## [1.1.0] - 2026-07-11

### Added
- **PV (kW) column** in `hosting_capacity.csv`: `HCSample` now carries the actual installed PV
  size (summed `PVSystem.Pmpp`) alongside the existing PV-penetration-percent column
- **Second example feeder** (`examples/feeder-4160/`, 4.16/0.48 kV, 60 Hz) and
  `examples/study-4160.yaml`, proving the unified study driver generalizes beyond the UDICO
  22 kV / 50 Hz feeder, including a non-default `voltage_bases_kv`
- **REopt live-poll timeout**: `REoptClient` accepts `max_wait_seconds` (default 600s) and
  raises `TimeoutError` instead of polling forever against a stuck run
- **`slow` pytest marker** and a fast test tier (`pytest -m "not slow"`, ~14s) for the three
  OpenDSS-heavy modules (`test_phase6_crosscheck.py`, `test_phase8_charts.py`,
  `test_phase2_discover.py`)
- **`test-locked` CI job**: runs ruff/mypy/pytest against the committed `uv.lock` via
  `uv sync --frozen`, so the reproducibility story is actually exercised in CI (existing pip
  matrix job is unchanged)

### Fixed
- **`dss-grid study study.yaml` now honors its own config**: `StudyConfig.voltage`,
  `.loading`, and `.scenarios` were previously validated but silently ignored by `run_study`;
  they are now threaded into `analyze_snapshot` and `sweep`
- **HCA results now flow into TEA**: the unified study previously ran the TEA sub-study without
  `from_run`, so it always used hard-coded 1,000 kW defaults instead of the HCA/private-wire
  results computed earlier in the same run
- **Percent-as-kW bug**: `read_run_inputs` fed the *PV penetration percentage* into REopt's
  `PV.max_kw` (a kilowatt field); it now prefers the new `PV (kW)` column, with a fallback for
  run directories produced by older versions
- **`HCSample.pct_losses` renamed to `losses_kw`**: the field always held kilowatts, never a
  percentage
- **`run_private_wire_study` voltage bases**: now threads `voltage_bases_kv` (from
  `PrivateWireConfig`) instead of hard-coding `[22.0, 0.4]`
- **`run_study` hosting-capacity metric**: now records the ICA-SG/ICA-OF operating-envelope
  pair (`hc_sg_pct`, `hc_of_pct`) in `run_meta.json` instead of computing and discarding the
  legacy single-number `hosting_capacity()`
- **mypy `python_version`** bumped to `3.12` so mypy can parse dependency stubs (numpy) that
  use newer syntax; runtime 3.11 compatibility remains enforced by the CI pytest matrix
- **Repo hygiene**: removed orchestrated-run droppings (`.oc_cmd.sh`, `phase3-5_cmd.txt`,
  `present/dss-grid-hosting-capacity.pptx.bak`) and ignored their patterns going forward

## [1.0.0] - 2026-07-09

### Added
- **Unified study driver** (`dss-grid study study.yaml`): single-command full study composing HCA, private-wire, and TEA from one validated config
- **StudyConfig** Pydantic model for unified configuration
- **Library-level study functions** (`run_tea_study`, `run_private_wire_study`, `run_study`) separating orchestration from CLI
- **Configurable voltage bases**: `voltage_bases_kv` field in `PrivateWireConfig` (default `[22.0, 0.4]`)
- **TEA integration**: agent narration wired into deterministic scripted plan
- **TEA deck slides**: 4-slide addendum (metrics, breakeven, tornado) via `present/append_tea_slides.py`
- **TEA chart PNGs**: `tea_metrics.png`, `tea_breakeven.png`, `tea_tornado.png`

### Changed
- **Thin CLI**: `tea` and `private_wire` commands now call library functions instead of embedding orchestration
- **Reporting subpackage**: `reporter.py` decomposed into `reporting/` subpackage (csv.py, figures.py, narrative.py, study.py, meta.py) with stable re-export façade
- **Model IDs refreshed**: `DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"`, `DEFAULT_OPENAI_MODEL = "gpt-4o-mini"`
- **README updated**: Quick Start lists all 14 CLI commands with examples

### Fixed
- **Far-case private wire**: replaced `NotImplementedError` stub with lumped 110/22 kV Thevenin equivalent (350 MVA, X/R=9)
- **Stale test updated**: `test_build_private_wire_far_dispatches_far_builder` now asserts correct behavior
- **Golden regression**: end-to-end test on mini feeder pins numeric outputs

## [0.1.0] - 2026-05-30

### Added
- Initial feature-complete v1: all seven plan phases
- Snapshot violation analysis + multi-feeder discovery + parallel solve
- PV hosting-capacity sweep (locational exact)
- Study-grade time-series (QSTS) + operating-envelope criteria
- Interactive Plotly dashboard + markdown narrative + study report
- Provider-agnostic agent (deterministic / Claude / OpenAI-compatible)
- Independent pandapower power-flow cross-check
- PowerPoint deck builder with template-based slides
- REopt TEA integration (fixture replay, 4 scenarios, breakeven sweep, tornado)
- Private-wire DPPA/BESS analysis (near + far cases)
- CI on Python 3.11/3.12, ruff + mypy clean, 171 tests passing

[1.11.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.1.0...v1.4.0
[1.1.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/tah-allotrope/dss-grid/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/tah-allotrope/dss-grid/releases/tag/v0.1.0
