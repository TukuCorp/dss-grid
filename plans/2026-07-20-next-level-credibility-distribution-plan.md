---
title: "dss-grid v1.18→v1.23 — QSTS Validation, Monte-Carlo TEA, CI Hygiene, hosting_capacity.py Split, Static Run-Site Export, IEEE 13-Bus Benchmark"
date: "2026-07-20"
status: "draft"
superseded-sequencing: "this plan's phases follow plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md; its PHASE-03 (CI coverage gate + dependency scanning) is fully absorbed by that plan's PHASE-06 and should be dropped."
request: "Turn research/2026-07-20-dss-grid-next-level-brainstorm.md into a multi-phase implementation plan; save to plans/ at the project root."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-20-dss-grid-next-level-brainstorm.md"
---

# Plan: dss-grid v1.18→v1.23 — QSTS Validation, Monte-Carlo TEA, CI Hygiene, hosting_capacity.py Split, Static Run-Site Export, IEEE 13-Bus Benchmark

## Objective
Carry `dss-grid` from v1.17.0 (after `plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md`
lands) through six independently-shippable releases that close out the credibility arc the last
five brainstorms built toward: extend measured replication validation from a single snapshot to
the full 24-hour QSTS cycle (v1.18.0), replace TEA's one-at-a-time tornado sensitivity with a
Monte-Carlo NPV/IRR distribution for investment-grade decision support (v1.19.0), make test
coverage and dependency risk measurable instead of assumed (v1.20.0) — **note:** this phase's
coverage-gate and Dependabot scope is already fully absorbed by
`plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md`'s PHASE-06 (v1.17.0); an
executor picking up this plan after that one ships should drop this phase rather than duplicate
it — split the now-1,238-line `hosting_capacity.py` into a maintainable subpackage before the next
feature wave lands on top of it (v1.21.0), give a non-CLI reader a single static webpage to open a
study from instead of navigating a filesystem (v1.22.0), and add an IEEE 13-bus benchmark feeder
so an outside reviewer can verify the physics engine's correctness without ever touching the
proprietary UDICO data (v1.23.0).

## Context Snapshot
- **Current state:** `main` @ `89e7020`, tag `v1.11.0`, working tree clean. `src/dss_grid/`
  contains 24 top-level modules + a `reporting/` subpackage (~8,349 LOC). `hosting_capacity.py`
  alone is 1,238 lines covering 9 distinct concerns (PV/BESS placement, the core `sweep()`
  criteria engine, protection reporting, exact/coarse-scan HC, locational per-bus HC, stochastic
  Monte-Carlo HC, load-side HC, controls/smart-inverter/sensitivity comparisons). The CLI has 20
  top-level commands plus the `runs` command group (`dss-grid runs list`/`dss-grid runs diff`).
  273 tests across 55 files. `pytest-cov>=5.0` is declared as a dev dependency but neither CI job
  (`test`, `test-locked`) passes `--cov`, so there is no measured coverage number anywhere. No
  `.github/dependabot.yml` exists and no CI step scans for known-vulnerable dependencies.
  `dss_grid.validation` (`compare_snapshot`/`validate`) only compares single-operating-point
  snapshot CSVs (`peak_voltages.csv` etc.) against a partner directory; `dss_grid.tea`'s
  `tornado_sensitivity` varies five economic inputs one-at-a-time and reports point NPVs, with no
  distributional (Monte-Carlo) NPV/IRR output. `dss_grid.runs_registry` (`scan_runs`/`diff_runs`)
  and typed `manifest.json`/`*.json` result envelopes exist and are complete, but the only way to
  browse them is the `dss-grid runs list` terminal table or opening individual
  `STUDY_REPORT.md`/Plotly HTML files by path — there is no single entry-point page. The only
  feeders exercised end-to-end are the proprietary, git-ignored UDICO model
  (`ref/UDICO Hosting Capacity Analysis/...`, feeders 475/477) and one synthetic 4.16 kV example
  (`examples/feeder-4160/`) — no standard IEEE benchmark feeder exists in the repo for an outside
  reader to independently verify correctness against a published reference solution.
- **Desired state:** six tagged releases v1.12.0 … v1.17.0, each independently shippable:
  `dss-grid validate --timeseries` reports 24-step QSTS agreement (pooled voltage RMSE/max-abs-err
  + violation-Jaccard) against a partner timeseries directory, folded into `STUDY_REPORT.md` when
  present; `dss-grid tea --monte-carlo` reports P10/P50/P90 NPV and IRR distributions over sampled
  FX/tariff-escalation/capex/discount-rate inputs, also folded into the study report; CI reports
  and gates on a measured coverage floor and a Dependabot config plus a non-blocking `pip-audit`
  step exist; `hosting_capacity.py` is a `hosting_capacity/` subpackage of single-responsibility
  modules behind an unchanged public import surface; `dss-grid runs export-site` renders a
  self-contained static HTML site over every run under a `runs/` tree; `examples/ieee13/` holds an
  originally-authored IEEE 13-bus test feeder plus its published reference solution, cross-checked
  by a committed regression test.
- **Key repo surfaces:** `src/dss_grid/{validation.py,tea.py,studies.py,cli.py,config.py,
  reporting/study.py,reporting/csv.py,solver.py,hosting_capacity.py,protection.py,
  runs_registry.py,results.py}`, `tests/`, `tests/fixtures/{mini/Master.dss,validation/}`,
  `examples/`, `.github/workflows/ci.yml`, `pyproject.toml`, `CHANGELOG.md`, `README.md`,
  `activeContext.md`, `src/dss_grid/templates/`.
- **Out of scope:** committing a real-site PVWatts 8760 cache (blocked on a `PVWATTS_API_KEY`
  credential the plan author does not have — see ASM-005, unchanged from the v1.11.0 CHANGELOG's
  own "Pending" note); a live (non-static, server-backed) run viewer; MCP over a network transport
  (stdio-only stays as-is); phase-imbalance / unbalanced per-phase checks; protection
  time-current-coordination studies (fault-current-magnitude only, as today); multi-year
  load-growth / capacity-expansion planning; grid-upgrade-deferral value in TEA economics; PyPI
  auto-publish; a `Dockerfile`; changing any existing default numeric threshold, tolerance, or
  golden-test literal.

## Environment & Conventions
- **Stack:** Python 3.11–3.12 only (OpenDSS backend wheels do not cover 3.13/3.14). uv-managed
  virtualenv with a committed `uv.lock`. Core deps: `opendssdirect.py`, `pandapower`, `numpy`,
  `pandas`, `scipy`, `networkx`, `matplotlib`, `pydantic>=2`, `typer`, `rich`, `pyyaml`. Optional
  extras: `report` (plotly, kaleido, jinja2 — Phase 5 adds `markdown` here), `tea` (httpx), `agent`
  (anthropic, openai, instructor), `mcp`, `deck` (python-pptx), `docs` (mkdocs-material), `dev`
  (pytest, pytest-cov, ruff, mypy). Build backend: hatchling. Console script: `dss-grid` →
  `dss_grid.cli:app` (Typer renders underscores as dashes in command names).
- **Setup:** `uv sync --extra dev --extra report --extra tea --extra deck --extra mcp --extra docs`
  (matches what CI's `test-locked` job installs, plus `tea`/`docs` for full local parity).
  Fallback: `pip install -e ".[dev,report,tea,deck,mcp,docs]"` in a 3.11/3.12 venv.
- **Build / Run:** `PYTHONPATH= uv run dss-grid <subcommand> ...`
- **Test:** full suite `PYTHONPATH= uv run python -m pytest -q` (~3 min; real OpenDSS solves).
  Fast tier (default for iterating): `PYTHONPATH= uv run python -m pytest -q -m "not slow"`
  (<30 s). Single test example:
  `PYTHONPATH= uv run python -m pytest -q tests/test_validation.py::test_compare_snapshot_perfect_agreement`.
  Lint: `PYTHONPATH= uv run ruff check src tests`. Types: `PYTHONPATH= uv run mypy`.
  - **CRITICAL ENV TRAP:** a global `PYTHONPATH` set in the shell shadows packaged dependencies
    (e.g. `pydantic_core`) and breaks pytest collection on the authoring Windows host. Prefix
    every command with `PYTHONPATH= ` (bash) or `$env:PYTHONPATH=''; ` (PowerShell). Linux CI is
    unaffected.
- **Conventions & traps:** ruff line length 100, rules `E,F,I,B,UP,RUF`;
  `from __future__ import annotations` heads every module; mypy targets `src` only with
  `ignore_missing_imports=false` — every new stub-less third-party import (e.g. `markdown` in
  Phase 5) needs a `[[tool.mypy.overrides]]` entry in `pyproject.toml`. pytest
  `addopts = "-ra --strict-markers"`; only the `slow` marker is registered. Version lives in BOTH
  `pyproject.toml` (`[project] version`) and `src/dss_grid/__init__.py` (`__version__`) — keep in
  lockstep; the manifest writer reads `__version__`. Every `cli.py` command and `studies.py`
  function imports its dependencies lazily *inside* the function body — follow that pattern.
  Currency USD with VND tariffs (default FX 25,000 VND/USD). Voltage bounds default 1.05/0.95 p.u.
  Fault currents in kA. All persisted JSON: UTF-8, `json.dumps(..., indent=2, default=str)`.
  `tests/test_cli_surface.py` asserts the README's "N top-level subcommands plus N command group"
  line matches `len(app.registered_commands)` / `len(app.registered_groups)` — **only top-level
  `@app.command()`s and `add_typer` groups count**; adding a new subcommand under the existing
  `runs_app` group (Phase 5) does **not** change either number, so that README line does not need
  updating in this plan (verify this claim yourself by reading `tests/test_cli_surface.py` before
  relying on it).
- **Repo map (files this plan touches):**
  - `src/dss_grid/validation.py` (240 ln) — `ValidationMetrics`, `compare_snapshot`, `validate`,
    fingerprint read/write. Phase 1 adds timeseries equivalents here.
  - `src/dss_grid/solver.py` (472 ln) — `SnapshotAnalysis`, `analyze_snapshot`, `TimeseriesResult`,
    `solve_timeseries` (aggregate-only QSTS). Phase 1 adds `analyze_timeseries_snapshots`
    (full-detail QSTS) here.
  - `src/dss_grid/reporting/csv.py` (387 ln) — `write_snapshot_csvs`, `write_timeseries_csv`.
    Phase 1 adds `write_timeseries_snapshot_csvs` here.
  - `src/dss_grid/tea.py` (454 ln) — `TEAResult`, `extract_metrics`, `tornado_sensitivity`,
    `breakeven_distance_sweep`. Phase 2 adds `MonteCarloTEAResult`/`monte_carlo_tea` here.
  - `src/dss_grid/studies.py` (337 ln) — `run_tea_study` (CLI-facing orchestration). Phase 2 wires
    Monte-Carlo TEA through it.
  - `src/dss_grid/hosting_capacity.py` (1,238 ln, 30 functions/classes) — Phase 4 splits this into
    `src/dss_grid/hosting_capacity/{__init__.py,placement.py,sweep.py,locational.py,stochastic.py,
    load.py,comparisons.py}`; `protection_report` moves out entirely into
    `src/dss_grid/protection.py` (74 ln today).
  - `src/dss_grid/runs_registry.py` (212 ln) — `scan_runs`, `diff_runs`, `RunRecord`. Phase 5's
    site export reads through `scan_runs` only (no changes to this file).
  - `src/dss_grid/reporting/study.py` (559 ln) — `write_study_report` and its
    `_render_*_section` helpers (`_render_validation_section`, `_render_protection_section`,
    `_render_stochastic_section` are the precedent pattern). Phases 1 and 2 each add one more
    `_render_*_section`.
  - `src/dss_grid/cli.py` (857 ln, 20 `@app.command()`s + `runs_app` group) — Phases 1, 2, 5 add
    flags/subcommands here.
  - `.github/workflows/ci.yml` — `test` (pip matrix, 3.11/3.12), `test-locked` (uv --frozen),
    `docs` (mkdocs build --strict) jobs. Phase 3 modifies `test` and adds a `security` job.
  - `tests/test_validation.py` — the ref-gated fingerprint pattern
    (`@pytest.mark.skipif(not REF_ROOT.exists(), ...)`) Phase 1 mirrors for timeseries fingerprints.

## Research Inputs
- From `research/2026-07-20-dss-grid-next-level-brainstorm.md`:
  - "Three items explicitly flagged 'pending' in earlier reports are still open and are the
    cheapest, highest-credibility next moves: the real-site PVWatts cache, QSTS-level validation,
    and Monte-Carlo TEA." The PVWatts cache is excluded from this plan's phases (blocked on a
    credential, see ASM-005); QSTS validation and Monte-Carlo TEA become Phase 1 and Phase 2.
  - "`hosting_capacity.py` has grown into a 1,238-line, 9-responsibility module... the single
    biggest code-health risk in the repo now that the feature backlog is drained" → Phase 4, and
    the brief's own recommendation that the split happen "as its own plan immediately after"
    feature work, not mixed into a feature release, is honored by sequencing it as Phase 4 (after
    Phases 1–3, before the two feature-adding Phases 5–6 that would otherwise conflict with it).
  - "CI installs `pytest-cov` but never uses it... no dependency-vulnerability scanning" → Phase 3.
    The brief recommends Dependabot (trivial) plus an optional `pip-audit` step; both included.
  - "The biggest missing capability is a way for a non-CLI person to see results... a static-export
    approach is worth strongly preferring over a live server: it has zero new attack surface, zero
    new deployment story" → Phase 5, explicitly scoped as a static site (no FastAPI/live server).
  - "The only feeders exercised end-to-end are the proprietary UDICO model... or one synthetic
    example... The IEEE 13-bus... is the de facto benchmark every OpenDSS-adjacent tool gets
    validated against" → Phase 6. The brief also flags a licensing caveat ("worth confirming
    license terms before committing") which this plan resolves via ASM-006 (author original `.dss`
    syntax encoding the published parameter data; do not copy any existing vendor's `.dss` files).
  - The brief's recommended sequencing ("§1.2 and §1.3 as a single next execution plan... ship as
    v1.12.0. Fold in §2.2 and §2.3... Treat §2.1 as its own plan immediately after... Then §3.1 as
    the next major feature arc") is adapted here into six separately-tagged phases rather than
    bundling 1+2 or 2+3 into one release, because this repo's own convention (every prior plan,
    v1.6.0 through v1.11.0) is one tagged release per phase, and each of these six phases has an
    independently meaningful exit criterion.

## Assumptions and Constraints
- **ASM-001:** The partner's timeseries/peak-day output directory layout and filenames (produced
  by `run_opendss_analysys.py`, referenced in `ref/`) are not known to this plan's author because
  `ref/` is git-ignored and was not available when this plan was written. — **BINDING DEFAULT:**
  Phase 1 defines its own directory convention (`hour_00/` … `hour_NN/` subdirectories, each
  containing the same `peak_voltages.csv`/`peak_under_voltages.csv`/etc. files `write_snapshot_csvs`
  already produces) for BOTH the computed and partner sides, exactly mirroring the existing
  snapshot-validation CSV schema per hour. All unit tests use synthetic fixtures written by the
  test file itself (same pattern as `tests/test_validation.py`'s `_write_voltage_csv` helper) and
  do not depend on `ref/` contents. The ref-gated regression test (only runs when `ref/` is present
  locally) is written defensively: if a developer with `ref/` access finds the actual partner
  timeseries directory uses a different layout, adapt `validate_timeseries`'s partner-side reader
  to match it, but keep the public function signature, output artifact names
  (`timeseries_validation.json`, `TIMESERIES_VALIDATION.md`), and the `hour_NN/` convention for the
  **computed** side unchanged.
- **ASM-002:** `n_steps` for QSTS timeseries validation defaults to 24 (one hourly step per day),
  matching every other QSTS default in this repo (`solve_timeseries(n_steps=24)`,
  `dss-grid timeseries --n-steps 24`). Hour directories are zero-padded to 2 digits
  (`hour_00`..`hour_23`), which supports `n_steps` up to 99 without a naming collision; this is
  sufficient for any daily QSTS use in this repo and does not need to support longer series.
- **ASM-003:** The Monte-Carlo TEA sampling distribution is **uniform**, not normal/lognormal, on
  `[base * (1 - sensitivity_fraction), base * (1 + sensitivity_fraction)]` for each of the same
  five fields `tornado_sensitivity` already varies (`tariff_escalation`, `pv_capex_usd_per_kw`,
  `bess_capex_usd_per_kwh`, `discount_rate`, `fx_vnd_per_usd`). This is a deliberate simplification
  (documented in the new function's docstring) consistent with the existing tornado sensitivity's
  own bound convention (`cfg.sensitivity_fraction`, default 0.20) — it is not a claim about the
  true probability distribution of these inputs, only a credibility improvement over a single
  point estimate. A future phase could swap in per-field distributions if requested; out of scope
  here.
- **ASM-004:** Monte-Carlo TEA always builds its scenario via `build_private_wire_scenario` (or
  `build_far_scenario` when `far=True`), never `build_baseline_scenario`/`build_rooftop_scenario`
  — this matches `tornado_sensitivity`'s existing behavior exactly (it also always calls
  `build_private_wire_scenario` regardless of the CLI's `--scenario` value), so Monte-Carlo TEA is
  only meaningful for `--scenario private-wire` or `--scenario far`; the CLI validates this (see
  Phase 2 Test Specs) rather than silently running Monte-Carlo TEA against a baseline/rooftop
  scenario where it would not be requested.
- **ASM-005:** A committed real-site PVWatts 8760 cache for `examples/study.yaml` (flagged pending
  in the v1.11.0 CHANGELOG) requires a `PVWATTS_API_KEY` credential that is not available to
  whoever executes this plan, exactly as it was not available when v1.11.0 shipped. —
  **BINDING DEFAULT:** this item is excluded from this plan's phases entirely (see "Out of
  scope"). Do not attempt to fabricate synthetic data and commit it as if it were a real PVWatts
  response — that would silently corrupt the "measured replication" credibility claim this whole
  plan exists to strengthen. Leave the CHANGELOG's existing "Pending" note as-is until a key is
  available in some future session.
- **ASM-006:** The IEEE 13-bus Node Test Feeder's line-configuration, transformer, load, and
  capacitor parameters are published as a `.dss`-independent reference dataset by the IEEE PES
  Distribution Test Feeder Working Group and are not shipped as files inside the
  `opendssdirect.py` PyPI package (verified: `.venv/Lib/site-packages/opendssdirect/` contains only
  the Python API wrapper, no example circuits). — **BINDING DEFAULT:** the executor of Phase 6
  must source the published numeric parameters from the IEEE PES documentation and **author
  original `.dss` files** encoding them (own line/wire syntax, own file structure) rather than
  copying any existing vendor's or another open-source project's `.dss` file text verbatim — this
  sidesteps any file-level licensing ambiguity while still building a numerically faithful
  benchmark, since the underlying impedance/load *data* is published reference material widely
  re-implemented exactly this way across the power-systems community. If the executor's
  environment cannot access that published dataset, apply the same escape hatch as ASM-005:
  document Phase 6 as blocked/pending in `CHANGELOG.md` rather than fabricating placeholder
  impedance values (a fabricated "benchmark" would be actively misleading, not merely incomplete).
- **ASM-007:** The CI coverage floor added in Phase 3 is set from a freshly measured baseline
  (see Phase 3 Specification), not a guessed number — the executor must actually run the coverage
  command once before choosing `--cov-fail-under`.
- **CON-001:** No existing golden-test numeric literal, default tolerance, or default threshold may
  change in any phase of this plan — every phase here is additive (new opt-in commands/flags/
  artifacts) or a pure refactor (Phase 4), never a change to default HCA/TEA/validation behavior.
- **CON-002:** No phase may introduce a live/network call in CI or in any command's default
  behavior — Phase 1's timeseries validation, like today's snapshot validation, only runs OpenDSS
  locally and reads local partner CSVs; Phase 2's Monte-Carlo TEA uses the existing
  `REoptClient`'s disk-cached fixture-replay transport exactly like every other TEA scenario.
- **DEC-001:** Each phase ships as its own tagged release (v1.12.0 → v1.17.0), following this
  repo's own established convention (every prior plan, v1.6.0 through v1.11.0, did the same) —
  this is not a new decision invented by this plan, it is inherited from repo history.
- **DEC-002:** Phase 4 (the `hosting_capacity.py` split) is sequenced after Phases 1–3 and before
  Phases 5–6, per the brainstorm's explicit recommendation that the refactor "happen before the
  next physics feature adds another few hundred lines to the same file" and be done "in isolation"
  rather than mixed into a feature release.

## Specification

**1. Timeseries validation aggregation (Phase 1).** Let `D` be the concatenation, across every
hour index `h` present in **both** the computed and partner `hour_NN/` trees (hours present on
only one side are silently skipped — not counted, not an error), of the per-bus voltage
differences `computed[b] - partner[b]` (p.u.) for every bus `b` present in both sides'
`peak_voltages.csv` at hour `h`:

- `voltage_rmse_pu = sqrt( (1/|D|) * sum(d**2 for d in D) )`, or `0.0` if `D` is empty.
- `voltage_max_abs_err_pu = max(abs(d) for d in D)`, or `0.0` if `D` is empty.
- For each compared hour `h`, `jaccard_h = |S_computed_h ∩ S_partner_h| / |S_computed_h ∪ S_partner_h|`
  (defined as `1.0` when the union is empty), where `S_*_h` is the violation-bus name set for hour
  `h` (union of under-voltage, over-voltage, transformer-overload, and line-overload bus/device
  names — the exact same definition `_violation_bus_set` already uses for the single-snapshot
  case).
- `mean_violation_jaccard = arithmetic mean of jaccard_h over all compared hours` (or `1.0` if no
  hours were compared).
- `min_violation_jaccard = min(jaccard_h over all compared hours)` (or `1.0` if no hours were
  compared) — the conservative, worst-single-hour bound.
- `n_hours_compared = count of hour indices present on both sides`.

This requires factoring a new private helper out of `validation.py`'s existing `compare_snapshot`
that returns the raw per-bus diff list (not just its aggregated RMSE/max) so both the snapshot and
timeseries comparators share one source of truth for "how do we diff two voltage maps" — see
Phase 1 File Changes.

**2. Monte-Carlo TEA sampling (Phase 2).** For trial `t = 0 .. n_trials-1`, using one
`random.Random(seed)` instance created once per call (never the global RNG — matching
`stochastic_hosting_capacity`'s existing convention exactly) and drawing in this fixed field order
— `bess_capex_usd_per_kwh`, `discount_rate`, `fx_vnd_per_usd`, `pv_capex_usd_per_kw`,
`tariff_escalation` (alphabetical, so repeated calls with the same seed are byte-identical
regardless of dict-iteration order) — each field's sampled value is:

```
sampled(field, t) = base(field) * (1 - s + 2 * s * u)
```

where `u = rng.random()` (drawn fresh for each field, each trial, in the fixed order above),
`s = cfg.sensitivity_fraction` (default `0.20`), and `base(field) = getattr(cfg, field)`. This
draws uniformly on `[base * (1 - s), base * (1 + s))`, the same low/high bound convention
`tornado_sensitivity` already uses, just continuous instead of two discrete points. A trial's
varied config is `cfg.model_copy(update={field: sampled(field, t) for field in the five fields})`,
its scenario payload is `build_far_scenario(varied, profiles, run_inputs)` when `far=True` else
`build_private_wire_scenario(varied, profiles, run_inputs)`, and all `n_trials` payloads are
submitted in one `client.solve_many(payloads)` batch call (not one call per trial) — matching
`tornado_sensitivity`'s existing batching pattern.

Percentiles use the exact same `statistics.quantiles(values, n=10, method="inclusive")`,
indices `[0]`/`[4]`/`[8]` → P10/P50/P90 convention as
`hosting_capacity._percentiles_10_50_90` (duplicated as a small private function in `tea.py`
rather than imported, to keep `tea.py` decoupled from the OpenDSS-touching `hosting_capacity`
module — see Phase 2 Function Signatures). NPV percentiles are computed over all `n_trials` trial
NPVs. IRR percentiles are computed only over trials whose `calculate_irr(cashflows)` (or the
REopt-reported IRR, exactly as `extract_metrics` already prefers) is not `None`; if every trial's
IRR is `None` (no sign change in any trial's cashflows), all three IRR percentiles are `None`.

**3. CI coverage floor decision procedure (Phase 3).** Numbered steps, no formula:
1. Run `PYTHONPATH= uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing` (full
   suite, not the fast tier, so the gated number reflects everything CI actually runs) and record
   the reported `TOTAL` coverage percentage.
2. Round that percentage **down** to the nearest multiple of 5 (e.g. a measured `83%` becomes the
   floor `80`; a measured `80%` stays `80`).
3. Set `--cov-fail-under=<that rounded value>` on the `test` job's pytest invocation in
   `.github/workflows/ci.yml`.
4. Do not set the floor above the freshly measured baseline — its purpose in this phase is to
   catch *future* regressions, not to mandate new test-writing work now.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | QSTS-level (24-step) validation against a partner timeseries directory | None | `validate_timeseries`, `dss-grid validate --timeseries`, v1.18.0 |
| PHASE-02 | Monte-Carlo TEA: P10/P50/P90 NPV and IRR distributions | None | `monte_carlo_tea`, `dss-grid tea --monte-carlo`, v1.19.0 |
| PHASE-03 | **Superseded** — CI coverage gate + dependency-vulnerability scanning | None | Already shipped by `plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md` PHASE-06 (v1.17.0); drop this phase, v1.20.0 |
| PHASE-04 | Split `hosting_capacity.py` into a `hosting_capacity/` subpackage (pure refactor) | PHASE-01, PHASE-02, PHASE-03 | `hosting_capacity/` subpackage, unchanged public API, v1.21.0 |
| PHASE-05 | Static run-site export (`dss-grid runs export-site`) | PHASE-04 | `site_export.py`, static HTML site over `runs/`, v1.22.0 |
| PHASE-06 | IEEE 13-bus benchmark feeder + published-reference cross-check | None | `examples/ieee13/`, `tests/test_ieee13_benchmark.py`, v1.23.0 |

## Detailed Phases

### PHASE-01 - QSTS-level (timeseries) validation
**Goal**
Extend `dss_grid.validation` from single-snapshot agreement to a full 24-step QSTS agreement
metric, so the "measured replication" claim covers the daily operating cycle, not one operating
point — mirroring the existing `compare_snapshot`/`validate`/fingerprint pattern exactly.

**Tasks**
- [ ] TASK-01-01: In `src/dss_grid/validation.py`, factor a new private helper
  `_paired_voltage_diffs(computed_dir: Path, partner_dir: Path) -> list[float]` out of the
  voltage-comparison logic currently inlined in `compare_snapshot` (the `vc[b] - vp[b] for b in
  shared_buses` list-comprehension). `compare_snapshot` must call this helper and produce
  byte-identical output to before (verify via the existing
  `test_compare_snapshot_perfect_agreement`/`test_compare_snapshot_detects_voltage_error` tests
  passing unmodified).
- [ ] TASK-01-02: In `src/dss_grid/solver.py`, add `analyze_timeseries_snapshots` (see Function
  Signatures) that runs the same `Mode=Daily` stepping loop `solve_timeseries` already runs, but
  builds a full `SnapshotAnalysis` per step (reusing the same `checks.*` calls and
  `bus_pu_voltages` helper `analyze_snapshot` uses) instead of `solve_timeseries`'s
  aggregate-counts-only `TimeseriesResult`. Do not modify `solve_timeseries` itself.
- [ ] TASK-01-03: In `src/dss_grid/reporting/csv.py`, add `write_timeseries_snapshot_csvs` (see
  Function Signatures) that writes one `hour_NN/` subdirectory per list entry via the existing
  `write_snapshot_csvs`, zero-padded to 2 digits.
- [ ] TASK-01-04: In `src/dss_grid/validation.py`, add `TimeseriesValidationMetrics`,
  `DEFAULT_TIMESERIES_TOLERANCES`, `compare_timeseries`, and `validate_timeseries` (see Function
  Signatures and Specification §1).
- [ ] TASK-01-05: In `src/dss_grid/cli.py`, add a `--timeseries` flag to the existing `validate`
  command (see File Changes) that, when set, also calls `validate_timeseries` and prints a second
  Rich table + PASS/FAIL line; the command exits non-zero if **either** the snapshot or the
  timeseries check fails.
- [ ] TASK-01-06: In `src/dss_grid/reporting/study.py`, add `_render_timeseries_validation_section`
  (mirroring `_render_validation_section`'s structure exactly) and fold it into `write_study_report`
  when `run_dir / "timeseries_validation.json"` exists.
- [ ] TASK-01-07: Write `tests/test_timeseries_validation.py` (see Test Specs) using synthetic
  `hour_NN/` fixtures — do not depend on `ref/`.
- [ ] TASK-01-08: If `ref/` is present locally in the executor's environment, run
  `dss-grid validate <feeder-475-master> <partner-475-analysis-dir> --timeseries` and
  `dss-grid validate <feeder-477-master> <partner-477-analysis-dir> --timeseries` (adapting the
  partner-side directory to whatever the actual partner timeseries layout turns out to be, per
  ASM-001), then commit `tests/fixtures/validation/udico_timeseries_fingerprint_475.json` and
  `_477.json` (same license-safe shape as the existing snapshot fingerprints — metrics + partner
  file hashes, never partner data) plus a ref-gated regression test in `tests/test_validation.py`
  mirroring `test_udico_fingerprint_regression`. If `ref/` is not present, skip this task and add a
  "Pending" note to the v1.12.0 CHANGELOG entry (see TASK-01-09) exactly like the v1.11.0 PVWatts
  cache note.
- [ ] TASK-01-09: Bump `pyproject.toml` `[project] version` and `src/dss_grid/__init__.py
  __version__` to `1.12.0`; add a `## [1.12.0]` section to `CHANGELOG.md`; update
  `activeContext.md`'s "Current state" section; tag `v1.12.0` after merge.

**File Changes**
- `src/dss_grid/validation.py` (modify): add `_paired_voltage_diffs`, `TimeseriesValidationMetrics`
  (dataclass with `to_dict`/`passes`), `DEFAULT_TIMESERIES_TOLERANCES`, `compare_timeseries`,
  `validate_timeseries`, `_write_timeseries_validation_md`. Leave `compare_snapshot`, `validate`,
  `write_fingerprint`, `check_fingerprint` behaviorally unchanged.
- `src/dss_grid/solver.py` (modify): add `analyze_timeseries_snapshots`. Leave `solve_timeseries`,
  `SnapshotAnalysis`, `TimeseriesResult` unchanged.
- `src/dss_grid/reporting/csv.py` (modify): add `write_timeseries_snapshot_csvs`. Leave
  `write_snapshot_csvs`, `write_timeseries_csv` unchanged.
- `src/dss_grid/cli.py` (modify): add `--timeseries` option to the `validate` command (around
  line 723); no other command changes.
- `src/dss_grid/reporting/study.py` (modify): add `_render_timeseries_validation_section`; add one
  conditional block in `write_study_report` alongside the existing `validation_path`/
  `protection_path`/`stochastic_path` blocks (around line 360-370).
- `tests/test_timeseries_validation.py` (create): unit tests for `compare_timeseries` and
  `validate_timeseries` using synthetic `hour_NN/` fixtures.
- `tests/test_validation.py` (modify, only if TASK-01-08 executes): add the ref-gated
  `test_udico_timeseries_fingerprint_475_regression` / `_477_regression` tests.
- `tests/fixtures/validation/udico_timeseries_fingerprint_475.json`,
  `udico_timeseries_fingerprint_477.json` (create, only if TASK-01-08 executes).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify):
  version bump + changelog + session-state update, per TASK-01-09.

**Function Signatures**
- `_paired_voltage_diffs(computed_dir: Path, partner_dir: Path) -> list[float]` — returns
  `computed[b] - partner[b]` for every bus `b` present in both sides' `peak_voltages.csv`
  (empty list if no shared buses).
- `analyze_timeseries_snapshots(master_file: Path, n_steps: int = 24, *, penetration_pct: float =
  100.0, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0,
  line_max_pu: float = 1.0, dss: Any | None = None, load_shape: list[float] | None = None,
  pv_shape: list[float] | None = None) -> list[SnapshotAnalysis]` — one full `SnapshotAnalysis`
  per QSTS step (same shape parameter validation as `solve_timeseries`: `ValueError` if a supplied
  shape's length != `n_steps`).
- `write_timeseries_snapshot_csvs(output_dir: Path, analyses: list[SnapshotAnalysis]) -> list[Path]`
  — writes `output_dir/hour_00/`..`hour_NN/` (2-digit zero-padded) via `write_snapshot_csvs` each;
  returns the list of per-hour directory paths written.
- `compare_timeseries(computed_root: Path, partner_root: Path, n_hours: int = 24) ->
  TimeseriesValidationMetrics` — see Specification §1.
- `validate_timeseries(master_file: Path, partner_root: Path, output_dir: Path, *, n_steps: int =
  24, tolerances: dict[str, float] | None = None) -> dict[str, Any]` — solves `n_steps` QSTS
  steps, writes `output_dir/computed/hour_NN/`, compares against `partner_root/hour_NN/`, writes
  `output_dir/timeseries_validation.json`, `output_dir/TIMESERIES_VALIDATION.md`, and
  `output_dir/manifest.json` (command `"validate-timeseries"`). Returns
  `{"metrics": {...}, "passed": bool, "tolerances": {...}}`.

**Test Specs**
- `_paired_voltage_diffs` with `computed = {"busA": 0.99, "busB": 1.01}`-equivalent CSV,
  `partner = {"busA": 0.98, "busB": 1.01}` → `[0.01, 0.0]` in bus-name-sorted order (or any
  deterministic order — the test should sort before asserting).
- `test_compare_snapshot_perfect_agreement` / `test_compare_snapshot_detects_voltage_error` (both
  already exist in `tests/test_validation.py`) → pass unmodified after TASK-01-01's refactor.
- `test_compare_timeseries_perfect_agreement`: build `computed_root/hour_00/`, `hour_01/` and
  `partner_root/hour_00/`, `hour_01/` with identical `peak_voltages.csv` content (2 buses each,
  plus empty loading/violation CSVs via a helper mirroring `_write_empty_loading_csvs`) →
  `compare_timeseries(computed_root, partner_root, n_hours=2)` returns
  `voltage_rmse_pu == 0.0`, `voltage_max_abs_err_pu == 0.0`, `mean_violation_jaccard == 1.0`,
  `min_violation_jaccard == 1.0`, `n_hours_compared == 2`.
- `test_compare_timeseries_detects_single_hour_drift`: `hour_00` identical on both sides, `hour_01`
  has a `0.02` p.u. offset at exactly one bus on the computed side → `voltage_max_abs_err_pu ==
  pytest.approx(0.02)` and `0.0 < voltage_rmse_pu < 0.02` (pooling one clean hour with one dirty
  hour must reduce, not preserve, the raw per-hour error).
- `test_compare_timeseries_missing_hour_is_skipped`: `partner_root` has only `hour_00/`,
  `computed_root` has `hour_00/` and `hour_01/`, called with `n_hours=2` → no exception,
  `n_hours_compared == 1`.
- `test_validate_timeseries_self_comparison_passes` (needs `pytest.importorskip("opendssdirect")`):
  build a `partner_root` from `analyze_timeseries_snapshots(MINI, n_steps=2)` +
  `write_timeseries_snapshot_csvs`, then call
  `validate_timeseries(MINI, partner_root, tmp_path / "out", n_steps=2)` → `(tmp_path / "out" /
  "timeseries_validation.json").exists()` is `True` and `result["passed"] is True` (self-compared
  against itself, byte-identical).
- CLI: `dss-grid validate <MINI> <partner_dir_missing_timeseries> --timeseries` where
  `partner_dir` has snapshot CSVs but no `hour_NN/` subdirectories → `compare_timeseries` returns
  `n_hours_compared == 0` and default-tolerance metrics that still `passes()` (Jaccard/RMSE both
  default to values that pass when nothing was compared, per Specification §1's "or 1.0/0.0 if
  empty" rules) — command must not crash; this is a documented degenerate case, not an error.

**Dependencies**
- None (uses only already-installed dependencies: `pandas`, `opendssdirect.py`).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_validation.py
  tests/test_timeseries_validation.py` passes.
- [ ] `PYTHONPATH= uv run python -m pytest -q` (full suite) passes with zero other test files
  modified in behavior (only `tests/test_validation.py` gains new tests if TASK-01-08 ran).
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` are clean.
- [ ] `dss-grid validate ./tests/fixtures/mini/Master.dss <any-dir> --timeseries --help` shows the
  new flag in `--help` output.
- [ ] `CHANGELOG.md` has a `## [1.12.0]` entry; `pyproject.toml` and `__init__.py` both say
  `1.12.0`.

**Phase Risks**
- **RISK-01-01:** The assumed `hour_NN/` partner directory convention (ASM-001) may not match the
  real partner timeseries output layout once someone with `ref/` access checks. Mitigation: the
  public API (`validate_timeseries` signature, output artifact names) is designed to stay stable
  even if the internal partner-side reader needs adapting later — only TASK-01-08's ref-gated test
  and fingerprint files would need revision, not the feature itself.
- **RISK-01-02:** Running 24 full OpenDSS snapshots (one per QSTS step, each with a full violation
  scan) is meaningfully slower than the existing single-snapshot `validate`. Mitigation: mark any
  test that runs a real multi-step `analyze_timeseries_snapshots` call with `@pytest.mark.slow`,
  matching this repo's existing convention for multi-solve OpenDSS tests; keep `n_steps=2` in fast
  unit tests (as in the Test Specs above) and reserve `n_steps=24` for the `slow`-marked or
  ref-gated tests.

### PHASE-02 - Monte-Carlo TEA (NPV/IRR distributions)
**Goal**
Give TEA an investment-grade uncertainty statement (P10/P50/P90 NPV and IRR) instead of only a
one-at-a-time tornado sensitivity, using the same disk-cached fixture-replay `REoptClient` every
other TEA scenario already uses — no new network dependency.

**Tasks**
- [ ] TASK-02-01: In `src/dss_grid/tea.py`, add `MonteCarloTEAResult`, a private
  `_percentiles_10_50_90` helper (duplicated from `hosting_capacity`'s, not imported — see
  Environment & Conventions on keeping modules decoupled), and `monte_carlo_tea` (see Function
  Signatures and Specification §2).
- [ ] TASK-02-02: In `src/dss_grid/tea.py`, add `write_monte_carlo_tea_csv` (co-located with the
  existing `write_tea_outputs`, same module).
- [ ] TASK-02-03: In `src/dss_grid/studies.py`, add `monte_carlo: bool = False, mc_n_trials: int =
  200, mc_seed: int = 0` parameters to `run_tea_study`; when `monte_carlo` is `True` and
  `scenario` is `"private-wire"`, `"far"`, or `"all"`, call `monte_carlo_tea(cfg, profiles, inputs,
  client, n_trials=mc_n_trials, seed=mc_seed, far=(scenario == "far"))` after the existing
  scenario loop, write `tea_monte_carlo.csv` via `write_monte_carlo_tea_csv`, and
  `dump_result_json(output_dir, "tea_monte_carlo", result.to_dict())`. When `scenario` is
  `"baseline"` or `"rooftop"` and `monte_carlo=True`, raise `ValueError` (see Test Specs) — mirrors
  ASM-004.
- [ ] TASK-02-04: In `src/dss_grid/cli.py`, add `--monte-carlo`, `--mc-n-trials`, `--mc-seed`
  options to the existing `tea` command (see File Changes), threaded into `run_tea_study`; on
  success, print a Rich table with P10/P50/P90 NPV and IRR rows (mirroring the `stochastic`
  command's percentile table).
- [ ] TASK-02-05: In `src/dss_grid/reporting/study.py`, add `_render_tea_monte_carlo_section`
  (mirroring `_render_stochastic_section`'s structure) and fold it into `write_study_report` when
  `run_dir / "tea" / "tea_monte_carlo.json"` exists (the unified `study` driver's TEA sub-run
  directory).
- [ ] TASK-02-06: Write `tests/test_tea_monte_carlo.py` (see Test Specs) using the existing
  `REoptClient(tmp_path, transport=fake)` fixture pattern from `tests/test_tea_foundation.py` —
  no real network calls, no new test dependency.
- [ ] TASK-02-07: Bump version to `1.13.0` (pyproject.toml, `__init__.py`), add `## [1.13.0]` to
  `CHANGELOG.md`, update `activeContext.md`, tag `v1.13.0` after merge.

**File Changes**
- `src/dss_grid/tea.py` (modify): add `MonteCarloTEAResult`, `_percentiles_10_50_90`,
  `monte_carlo_tea`, `write_monte_carlo_tea_csv`. Leave `tornado_sensitivity`,
  `breakeven_distance_sweep`, `extract_metrics`, `calculate_irr` unchanged (called, not modified).
- `src/dss_grid/studies.py` (modify): extend `run_tea_study`'s signature and body as in
  TASK-02-03. Leave `run_private_wire_study`, `run_study` unchanged.
- `src/dss_grid/cli.py` (modify): extend the `tea` command (around line 17-46) with three new
  `typer.Option`s and the post-run Monte-Carlo branch.
- `src/dss_grid/reporting/study.py` (modify): add `_render_tea_monte_carlo_section`; add one
  conditional block in `write_study_report`.
- `tests/test_tea_monte_carlo.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify):
  version bump per TASK-02-07.

**Function Signatures**
- `MonteCarloTEAResult` (frozen dataclass): `scenario: str`, `n_trials: int`, `seed: int`,
  `npv_p10_usd: float`, `npv_p50_usd: float`, `npv_p90_usd: float`, `irr_p10: float | None`,
  `irr_p50: float | None`, `irr_p90: float | None`, `trial_npv_usd: list[float]`,
  `trial_irr: list[float | None]`; `to_dict(self) -> dict[str, Any]` — `dataclasses.asdict(self)`.
- `_percentiles_10_50_90(values: list[float]) -> tuple[float, float, float]` — identical
  methodology to `hosting_capacity._percentiles_10_50_90` (see Specification §2); with fewer than
  2 values, all three equal the single value (or `0.0` if empty).
- `monte_carlo_tea(cfg: TEAConfig, profiles: tuple[Sequence[float], Sequence[float]], run_inputs:
  dict[str, float], client: Any, *, n_trials: int = 200, seed: int = 0, far: bool = False) ->
  MonteCarloTEAResult` — see Specification §2. Returns a result with `trial_npv_usd` of length
  `n_trials` always; `trial_irr` of length `n_trials` (entries may individually be `None`).
- `write_monte_carlo_tea_csv(output_dir: Path, result: MonteCarloTEAResult) -> Path` — writes one
  row per trial (`Trial`, `NPV (USD)`, `IRR`) to `output_dir/tea_monte_carlo.csv`; `IRR` cells are
  blank/`NaN` for `None` trials.

**Test Specs**
- `test_monte_carlo_tea_determinism`: build a `REoptClient(tmp_path, transport=fake)` where `fake`
  returns `{"outputs": {"Financial": {"npv": -1000.0 * payload["Financial"]
  ["offtaker_discount_rate_fraction"]}, "cashflows": []}}` (deterministic function of the varied
  `discount_rate` field, so NPV is a known, checkable function of the sampled input); call
  `monte_carlo_tea(cfg, profiles, {}, client, n_trials=10, seed=0)` twice with the same `seed` →
  both calls' `trial_npv_usd` lists are identical (`==`), and `npv_p10_usd <= npv_p50_usd <=
  npv_p90_usd`.
- `test_monte_carlo_tea_different_seed_differs`: same setup with `seed=0` vs `seed=1` → the two
  `trial_npv_usd` lists differ (not identical) — proves the sampling is actually seed-dependent,
  not accidentally constant.
- `test_monte_carlo_tea_irr_none_when_no_sign_change`: `fake` returns `cashflows: []` and no
  `Financial.irr` key for every trial → `result.irr_p10 is None and result.irr_p50 is None and
  result.irr_p90 is None`, while `result.npv_p50_usd` is still a real number (NPV percentiles are
  unaffected by all-`None` IRR).
- `test_monte_carlo_tea_batches_single_solve_many_call`: wrap `client.solve_many` with a counting
  spy → called exactly once for `n_trials=25` (proves batching, not one call per trial).
- `test_run_tea_study_monte_carlo_baseline_raises`: call `run_tea_study(MINI, scenario="baseline",
  output_dir=tmp_path, monte_carlo=True)` → raises `ValueError` (mirrors ASM-004: Monte-Carlo TEA
  is undefined for baseline/rooftop scenarios).
- CLI: `dss-grid tea <MINI> --scenario private-wire --monte-carlo --mc-n-trials 5 --mc-seed 0
  --output-dir <tmp>` → exits 0, `<tmp>/tea_monte_carlo.csv` and `<tmp>/tea_monte_carlo.json` both
  exist, and the printed table contains the strings `"P10"`, `"P50"`, `"P90"`.

**Dependencies**
- None (uses the existing `REoptClient` fixture-replay/disk-cache machinery; no new package
  dependency).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_tea_monte_carlo.py
  tests/test_tea_core.py tests/test_tea_foundation.py tests/test_studies.py` passes.
- [ ] `PYTHONPATH= uv run python -m pytest -q` (full suite) passes.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` are clean.
- [ ] `CHANGELOG.md` has a `## [1.13.0]` entry; `pyproject.toml` and `__init__.py` both say
  `1.13.0`.

**Phase Risks**
- **RISK-02-01:** `n_trials=200` (the default) means 200 REopt scenario payloads per
  `--monte-carlo` invocation; on a cold cache (no fixtures yet recorded) this would need a live
  API key and 200 real REopt solves. Mitigation: this is identical in kind to the existing
  `tea --sweep-distance` (9 distances) and `tornado_sensitivity` (10 cases) commands — the
  fixture-replay/disk-cache pattern is unchanged, so CI and default local runs never hit the
  network; document the trial count's cost in the CLI `--help` text for `--mc-n-trials`.
- **RISK-02-02:** Silently running Monte-Carlo TEA against a baseline/rooftop scenario (where no
  private-wire distance/BESS sizing is meaningful) would produce a distribution over an
  undefined economic question. Mitigated by the explicit `ValueError` in TASK-02-03 (see
  `test_run_tea_study_monte_carlo_baseline_raises`) rather than silently returning a meaningless
  result.

### PHASE-03 - CI coverage gate + dependency-vulnerability scanning
**Goal**
Turn "well-tested" and "dependency-safe" from assumed properties into measured, CI-enforced ones,
without adding any new runtime dependency to the shipped package.

**Tasks**
- [ ] TASK-03-01: Run `PYTHONPATH= uv run python -m pytest -q --cov=dss_grid
  --cov-report=term-missing` locally (or in a scratch CI run) and record the reported `TOTAL`
  coverage percentage, per Specification §3 step 1.
- [ ] TASK-03-02: Round that percentage down to the nearest multiple of 5 (Specification §3 step
  2) — this is the value used in TASK-03-03.
- [ ] TASK-03-03: In `.github/workflows/ci.yml`, modify the `test` job's `pytest` step to
  `pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=<value from TASK-03-02>`.
  Leave the `test-locked` job's pytest step unmodified (coverage is measured once, on the pip
  matrix job, not duplicated across both jobs).
- [ ] TASK-03-04: Create `.github/dependabot.yml` with two update configs: `pip` ecosystem
  targeting `/` (covers `pyproject.toml`/`uv.lock`) on a weekly schedule, and `github-actions`
  ecosystem targeting `/` on a weekly schedule (covers `.github/workflows/*.yml` action version
  pins).
- [ ] TASK-03-05: Add a new `security` job to `.github/workflows/ci.yml` that runs `uvx pip-audit`
  against the locked environment, with `continue-on-error: true` for this initial release (per
  ASM-007-adjacent reasoning: an existing, previously-unnoticed transitive CVE should not
  immediately block merges on this PR — a human triages the first report and can flip this to
  blocking in a follow-up commit once the baseline is known).
- [ ] TASK-03-06: Bump version to `1.14.0`, add `## [1.14.0]` to `CHANGELOG.md` (recording the
  measured baseline coverage percentage from TASK-03-01 in the entry text), update
  `activeContext.md`, tag `v1.14.0` after merge.

**File Changes**
- `.github/workflows/ci.yml` (modify): `test` job's pytest step gains `--cov`/`--cov-fail-under`
  flags; new `security` job added (parallel to `test`/`test-locked`/`docs`).
- `.github/dependabot.yml` (create): `pip` + `github-actions` ecosystems, weekly schedule.
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify):
  version bump per TASK-03-06.

**Function Signatures**
None — no code interfaces change in this phase (CI configuration and repo metadata only).

**Test Specs**
None — no testable Python behavior changes in this phase. Verification is CI-log-based: see
Verification Strategy (`TEST-003`).

**Dependencies**
- None. `pytest-cov` is already a declared `dev` extra dependency (`pyproject.toml`); `pip-audit`
  is invoked via `uvx` (ephemeral, not added to `pyproject.toml`).

**Exit Criteria**
- [ ] `.github/workflows/ci.yml`'s `test` job pytest step includes `--cov-fail-under=<N>` where
  `<N>` was derived from an actually-measured run (not guessed).
- [ ] `.github/dependabot.yml` exists and validates against GitHub's schema (no CI enforcement
  needed for this — Dependabot itself validates the file server-side on push).
- [ ] A `security` job appears in `.github/workflows/ci.yml` and runs `pip-audit` with
  `continue-on-error: true`.
- [ ] `CHANGELOG.md` has a `## [1.14.0]` entry stating the measured baseline coverage percentage;
  `pyproject.toml` and `__init__.py` both say `1.14.0`.

**Phase Risks**
- **RISK-03-01:** `--cov-fail-under` set too aggressively could make CI flaky if coverage varies
  slightly run-to-run (e.g. due to `slow`-marked tests behaving differently under different
  matrix jobs). Mitigation: TASK-03-02's "round down to nearest 5" deliberately builds in margin;
  if flakiness is still observed after landing, widen the margin (round down to nearest 10)
  rather than removing the gate.
- **RISK-03-02:** `pip-audit` may report a CVE in a transitive scientific-stack dependency
  (numpy/scipy/pandas) with no immediately available fix. Mitigated by `continue-on-error: true`
  in this phase — the job's purpose here is visibility, not an immediate hard gate.

### PHASE-04 - Split `hosting_capacity.py` into a subpackage (pure refactor)
**Goal**
Turn the 1,238-line, 9-responsibility `hosting_capacity.py` into single-responsibility modules
under a `hosting_capacity/` package, with **zero** behavior change and **zero** call-site changes
anywhere else in the repo — a mechanical move, verified by the full test suite passing unmodified.

**Tasks**
- [ ] TASK-04-01: Before moving anything, run
  `grep -rn "from dss_grid.hosting_capacity import\|from dss_grid import hosting_capacity\|hosting_capacity\." src/ tests/`
  and record every name imported from `dss_grid.hosting_capacity` anywhere in the repo — this
  must include the underscore-prefixed names already imported cross-module today (confirmed:
  `src/dss_grid/solver.py`'s `solve_timeseries` imports `_existing_pv_names`, `_scale_existing_pv`,
  `_synthesize_pv` directly from `dss_grid.hosting_capacity`). The `__init__.py` facade written in
  TASK-04-03 must re-export every name on this list.
- [ ] TASK-04-02: Create `src/dss_grid/hosting_capacity/` as a package and move code out of the
  current `src/dss_grid/hosting_capacity.py` into these new files, deleting the old single-file
  module once the move is verified (do not leave both a `hosting_capacity.py` and a
  `hosting_capacity/` package coexisting):
  - `placement.py`: `_existing_pv_names`, `_scale_existing_pv`, `_load_buses`, `place_pv_at_bus`,
    `_synthesize_pv`, `_existing_storage_names`, `place_bess_at_bus`,
    `_issue_inverter_control_commands`, `_synthesize_load`.
  - `sweep.py`: `HCSample`, `sweep`, `hosting_capacity`, `hosting_capacity_sg`,
    `hosting_capacity_of`, `binding_criterion` (imports placement helpers from `.placement`).
  - `locational.py`: `_evaluate_bus_pv_detail`, `_evaluate_bus_pv`, `_coarse_scan`,
    `exact_hosting_capacity`, `candidate_buses`, `LocationalHCResult`, `_locational_hc_one`,
    `locational_hosting_capacity` (imports placement helpers from `.placement`).
  - `stochastic.py`: `StochasticHCResult`, `_percentiles_10_50_90`,
    `_stochastic_trial_violation_free`, `stochastic_hosting_capacity` (imports `place_pv_at_bus`
    from `.placement`).
  - `load.py`: `load_sweep`, `load_hosting_capacity` (imports `_synthesize_load` from
    `.placement`).
  - `comparisons.py`: `controls_comparison`, `smart_inverter_comparison`, `sensitivity_sweep`
    (imports `sweep`/`hosting_capacity_sg`/`hosting_capacity_of` from `.sweep`).
- [ ] TASK-04-03: Move `protection_report` (currently in `hosting_capacity.py`, lines 354-419) out
  of the new subpackage entirely and **into** `src/dss_grid/protection.py` (which already holds
  `parse_interrupting_ratings`, `fault_current_contribution`, `check_protection_impact`) —
  consolidating all protection-domain code into its one existing home. Do not change
  `protection_report`'s body/logic (it currently duplicates `check_protection_impact`'s flagging
  rule inline rather than calling it — leave that duplication exactly as-is in this phase; fixing
  it would be a behavior-risking change, out of scope for a pure refactor).
- [ ] TASK-04-04: Write `src/dss_grid/hosting_capacity/__init__.py` as a re-export facade: import
  every name from TASK-04-01's inventory (from its new submodule) and re-export it, so
  `from dss_grid.hosting_capacity import sweep` (or any other name on the inventory) continues to
  work unchanged from every existing call site. Update the one call site that imported
  `protection_report` from `dss_grid.hosting_capacity` (if any — check TASK-04-01's grep output)
  to import it from `dss_grid.protection` instead, since it no longer lives in the facade.
- [ ] TASK-04-05: Update every import statement across `src/` and `tests/` that referenced
  `dss_grid.hosting_capacity.protection_report` to `dss_grid.protection.protection_report`
  (there should be at most a handful — `cli.py`, `agent.py`, and whichever test file(s)
  TASK-04-01's grep surfaced).
- [ ] TASK-04-06: Write `tests/test_hosting_capacity_facade.py` (see Test Specs) asserting the
  facade re-exports resolve correctly.
- [ ] TASK-04-07: Run the full test suite (`PYTHONPATH= uv run python -m pytest -q`) with **zero**
  other test files modified — if any test outside `test_hosting_capacity_facade.py` needs a
  change, stop and treat it as a signal that TASK-04-01's inventory was incomplete, not as an
  expected part of this refactor.
- [ ] TASK-04-08: Bump version to `1.15.0`, add `## [1.15.0]` to `CHANGELOG.md` (documenting this
  as a pure internal refactor with no behavior change), update `activeContext.md`'s "Repo map" to
  reflect the new subpackage layout, tag `v1.15.0` after merge.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (delete, after its contents are fully moved).
- `src/dss_grid/hosting_capacity/__init__.py` (create): re-export facade per TASK-04-04.
- `src/dss_grid/hosting_capacity/placement.py` (create): per TASK-04-02.
- `src/dss_grid/hosting_capacity/sweep.py` (create): per TASK-04-02.
- `src/dss_grid/hosting_capacity/locational.py` (create): per TASK-04-02.
- `src/dss_grid/hosting_capacity/stochastic.py` (create): per TASK-04-02.
- `src/dss_grid/hosting_capacity/load.py` (create): per TASK-04-02.
- `src/dss_grid/hosting_capacity/comparisons.py` (create): per TASK-04-02.
- `src/dss_grid/protection.py` (modify): append `protection_report`, per TASK-04-03.
- `src/dss_grid/cli.py`, `src/dss_grid/agent.py` (modify, only if TASK-04-01's grep found them
  importing `protection_report` from the old location): update the import path per TASK-04-05.
- `tests/test_hosting_capacity_facade.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify):
  version bump per TASK-04-08.

**Function Signatures**
None — no code interfaces change in this phase; every function's parameters, types, and return
values are byte-for-byte unchanged, only their `src/` file location moves. The `__init__.py`
facade re-exports every name (including underscore-prefixed cross-module dependencies) so no
caller's import statement needs to change except the `protection_report` relocation in
TASK-04-05.

**Test Specs**
- `test_hosting_capacity_facade_reexports_public_api`: `import dss_grid.hosting_capacity as hc`
  then assert each of `hc.sweep`, `hc.HCSample`, `hc.hosting_capacity_sg`, `hc.hosting_capacity_of`,
  `hc.exact_hosting_capacity`, `hc.locational_hosting_capacity`, `hc.LocationalHCResult`,
  `hc.stochastic_hosting_capacity`, `hc.StochasticHCResult`, `hc.load_hosting_capacity`,
  `hc.controls_comparison`, `hc.smart_inverter_comparison`, `hc.sensitivity_sweep`,
  `hc.place_pv_at_bus`, `hc.place_bess_at_bus` is not `None` (i.e. resolves without
  `AttributeError`).
- `test_hosting_capacity_facade_reexports_underscore_dependencies`: `import dss_grid.hosting_capacity
  as hc` then assert `hc._existing_pv_names`, `hc._scale_existing_pv`, `hc._synthesize_pv` all
  resolve (these are the three confirmed cross-module dependencies from `solver.py`).
- `test_protection_report_moved_to_protection_module`: `from dss_grid.protection import
  protection_report` succeeds; `from dss_grid.hosting_capacity import protection_report` raises
  `ImportError` (proves the move is complete, not a partial duplication).
- Every pre-existing test in `tests/` (all 273+) passes unmodified — this is the primary
  verification for a pure refactor, not a new test file.

**Dependencies**
- PHASE-01, PHASE-02, PHASE-03 (sequenced after, per DEC-002, so this refactor's diff stays clean
  and doesn't need to be rebased across the feature work landing in parallel).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` (full suite) passes with only
  `tests/test_hosting_capacity_facade.py` added and (if applicable) import-path lines changed in
  whichever files TASK-04-01 surfaced — no other test file's assertions change.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` are clean.
- [ ] `find src/dss_grid -maxdepth 1 -name "hosting_capacity.py"` (or the PowerShell equivalent)
  finds nothing — the old single file is gone, not left alongside the new package.
- [ ] `CHANGELOG.md` has a `## [1.15.0]` entry; `pyproject.toml` and `__init__.py` both say
  `1.15.0`.

**Phase Risks**
- **RISK-04-01:** Missing a cross-module underscore-prefixed import in TASK-04-01's inventory
  would silently break `solver.py` (or any other importer) at runtime, not at type-check time
  (mypy would only catch this if the import itself is type-checked, which it is for `src/`, but
  double-check `solver.py`'s specific import line survives mypy clean). Mitigation:
  `test_hosting_capacity_facade_reexports_underscore_dependencies` exists specifically to catch
  this, and the full suite's real solves would fail loudly if `solve_timeseries` broke.
- **RISK-04-02:** Circular imports between the new submodules (e.g. `load.py` importing from
  `placement.py`, `comparisons.py` importing from `sweep.py`) — mitigate by keeping the
  dependency direction strictly one-way as specified in TASK-04-02 (placement has no internal
  dependencies; sweep/locational/stochastic/load depend only on placement; comparisons depends
  only on sweep) and never introduce a back-reference.

### PHASE-05 - Static run-site export
**Goal**
Give a non-CLI reader (a client, an internal reviewer) a single entry-point static HTML page that
lists every run under a `runs/` tree and links into each run's existing report artifacts — without
standing up a live server or adding any new network-facing attack surface.

**Tasks**
- [ ] TASK-05-01: Add `markdown>=3.6` to the `report` optional-dependency extra in
  `pyproject.toml` (co-located with the other reporting deps: `plotly`, `kaleido`, `jinja2`); add
  a `[[tool.mypy.overrides]]` entry for the `markdown` module (no type stubs), following the
  existing pattern for `plotly.*`/`pandas`/etc.
- [ ] TASK-05-02: Create `src/dss_grid/templates/site/index.html.jinja` and
  `src/dss_grid/templates/site/run.html.jinja` (see File Changes for required template variables).
  Follow this repo's existing minimal, dependency-light HTML style (no external CDN assets — the
  templates must render correctly with no network access, consistent with every other artifact
  this repo produces).
- [ ] TASK-05-03: Create `src/dss_grid/site_export.py` with `export_site` (see Function
  Signatures), which: (a) calls `runs_registry.scan_runs(runs_root)`; (b) renders
  `index.html.jinja` with the resulting `RunRecord` list into `output_dir/index.html`; (c) for
  each run directory that has a `STUDY_REPORT.md`, renders it to HTML via `markdown.markdown(...)`
  and writes `output_dir/<run-name>/report.html` via `run.html.jinja`; (d) for each run directory
  that lacks `STUDY_REPORT.md` (e.g. pre-report or partial runs), still creates a minimal
  `output_dir/<run-name>/report.html` stating no report was found, rather than skipping the run
  entirely from the index (matches `scan_runs`'s existing "degrade gracefully, never drop" pattern
  for directories missing `manifest.json`).
- [ ] TASK-05-04: In `src/dss_grid/cli.py`, add `runs_app.command("export-site")` (see File
  Changes) calling `export_site`.
- [ ] TASK-05-05: Write `tests/test_site_export.py` (see Test Specs).
- [ ] TASK-05-06: Add a short "Static run site" subsection to the README (near the existing "Run
  registry" section) documenting `dss-grid runs export-site`.
- [ ] TASK-05-07: Bump version to `1.16.0`, add `## [1.16.0]` to `CHANGELOG.md`, update
  `activeContext.md`, tag `v1.16.0` after merge.

**File Changes**
- `pyproject.toml` (modify): add `markdown>=3.6` to the `report` extra; add mypy override.
- `src/dss_grid/templates/site/index.html.jinja` (create): must accept a `runs: list[RunRecord]`
  (or an equivalent list of dicts) template variable and render one table row per run with
  columns: run directory name, command, created (UTC), dss-grid version, HC (SG)/HC (OF) when
  present, validation pass/fail when present, stochastic P50 when present, and a link to
  `<run-name>/report.html`.
- `src/dss_grid/templates/site/run.html.jinja` (create): must accept `run_name: str`,
  `report_html: str` (pre-rendered markdown-to-HTML content, or a "no report found" message) and
  render it inside a minimal page shell.
- `src/dss_grid/site_export.py` (create): `export_site` per Function Signatures.
- `src/dss_grid/cli.py` (modify): add `runs_export_site` under the existing `runs_app` Typer
  sub-app (does not change `len(app.registered_commands)`/`len(app.registered_groups)` — no README
  command-count line update needed, per the Environment & Conventions note above).
- `tests/test_site_export.py` (create).
- `README.md` (modify): new subsection per TASK-05-06.
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify):
  version bump per TASK-05-07.

**Function Signatures**
- `export_site(runs_root: Path, output_dir: Path) -> Path` — renders `output_dir/index.html` plus
  one `output_dir/<run-dir-name>/report.html` per run directory found under `runs_root`; returns
  the path to `output_dir/index.html`. Creates `output_dir` if it does not exist. Raises no
  exception when `runs_root` is empty or missing (mirrors `scan_runs([]).` returning `[]` for a
  missing root) — instead renders an index page stating no runs were found.

**Test Specs**
- `test_export_site_lists_runs_with_manifests`: build `tmp_path/runs/run-a/manifest.json` (valid,
  minimal manifest JSON: `command`, `created_utc`, `dss_grid_version`, `git_commit`,
  `input_files: []`) and `tmp_path/runs/run-b/manifest.json` (same shape, different `command`) →
  `export_site(tmp_path / "runs", tmp_path / "site")` returns `tmp_path / "site" /
  "index.html"`; that file exists and its text contains both `"run-a"` and `"run-b"`.
  `(tmp_path / "site" / "run-a" / "report.html").exists()` and
  `(tmp_path / "site" / "run-b" / "report.html").exists()` are both `True`.
- `test_export_site_degrades_run_without_manifest`: `tmp_path/runs/legacy-run/` exists as an empty
  directory (no `manifest.json`, matching `scan_runs`'s existing degrade behavior) →
  `export_site(...)` does not raise; `index.html`'s text contains `"legacy-run"`; a `report.html`
  is still created for it (stating no manifest/report was found), matching TASK-05-03's
  never-drop rule.
- `test_export_site_renders_study_report_markdown`: `tmp_path/runs/run-a/manifest.json` (as
  above) plus `tmp_path/runs/run-a/STUDY_REPORT.md` containing `"# Study Report\n\nHosting
  capacity: **100%**"` → `(tmp_path / "site" / "run-a" / "report.html")`'s text contains
  `"<h1>Study Report</h1>"` and `"<strong>100%</strong>"` (proves markdown-to-HTML rendering, not
  just a raw copy of the `.md` text).
- `test_export_site_empty_runs_root`: `export_site(tmp_path / "does-not-exist", tmp_path /
  "site")` does not raise; `index.html` exists and its text contains a "no runs found"-style
  message (exact wording is the executor's choice, but the test must assert *some* non-crashing,
  human-readable empty state).
- CLI: `dss-grid runs export-site <tmp_path>/runs --output-dir <tmp_path>/site` → exits 0, prints
  the path to `index.html`.

**Dependencies**
- PHASE-04 (sequenced after the `hosting_capacity.py` split so this feature's diff doesn't overlap
  with a large in-flight file move; `site_export.py` does not itself depend on any
  `hosting_capacity` code, so this is a sequencing choice, not a technical requirement).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_site_export.py` passes.
- [ ] `PYTHONPATH= uv run python -m pytest -q` (full suite) passes.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` are clean (with the
  new `markdown` mypy override in place).
- [ ] `dss-grid runs export-site runs --output-dir /tmp/site-check` (run against this repo's own
  `runs/` directory, which already has 15+ real run directories) completes without error and
  produces a browsable `index.html` — open it in a browser and manually confirm every listed run
  links to a working `report.html`.
- [ ] `CHANGELOG.md` has a `## [1.16.0]` entry; `pyproject.toml` and `__init__.py` both say
  `1.16.0`.

**Phase Risks**
- **RISK-05-01:** `STUDY_REPORT.md` files may contain content (tables, embedded image references
  to `.png` files) that the `markdown` package's default extension set doesn't render as expected
  (e.g. GitHub-flavored tables need the `tables` extension explicitly enabled). Mitigation: pass
  `extensions=["tables"]` to `markdown.markdown(...)` explicitly in `export_site`, and manually
  inspect one real run's rendered `report.html` (per the manual Exit Criterion above) rather than
  trusting the unit tests' minimal synthetic markdown alone.
- **RISK-05-02:** A very large `runs/` tree (this repo already has 15+) could make `index.html` a
  single very long page. Out of scope for this phase to add pagination/search — note it as a
  candidate follow-up if the exported index becomes unwieldy in practice, but do not add
  speculative pagination now (per this repo's own "no speculative changes beyond what was asked"
  convention).

### PHASE-06 - IEEE 13-bus benchmark feeder
**Goal**
Give an outside reviewer (someone without access to the proprietary, git-ignored UDICO data) an
independently-verifiable correctness check: a standard IEEE 13-bus test feeder plus its published
reference solution, cross-checked by a committed regression test.

**Tasks**
- [ ] TASK-06-01: Source the IEEE 13-bus Node Test Feeder's published parameters (line
  configurations/spacings, conductor data, transformer ratings/impedance, spot loads, shunt
  capacitor, voltage regulator settings) from the IEEE PES Distribution Test Feeder Working
  Group's publicly published documentation. Per ASM-006: **author original `.dss` syntax**
  encoding this published data — do not copy any existing vendor's or another open-source
  project's `.dss` file text verbatim. If this published dataset is not accessible in the
  executor's environment, stop this phase, add a "Pending — IEEE 13-bus benchmark blocked on
  sourcing published feeder data" note to the v1.17.0 CHANGELOG entry (mirroring the v1.11.0
  PVWatts-cache pending-note pattern), and do not fabricate placeholder impedance/load values.
- [ ] TASK-06-02: Author `examples/ieee13/Master.dss`, `LineCodes.dss`, `Lines.dss`,
  `Transformers.dss`, `Loads.dss`, `Capacitors.dss` (file split mirrors the existing
  `examples/feeder-4160/` and UDICO reference layout's convention of separating element types into
  their own `Redirect`-ed files from `Master.dss`) encoding the sourced parameters from
  TASK-06-01, at the feeder's native voltage bases (4.16 kV / 0.48 kV, per the standard IEEE
  13-bus spec) rather than this repo's UDICO-specific 22 kV/0.4 kV defaults — confirm
  `voltage_bases_kv` is set appropriately wherever this feeder is loaded (e.g. via
  `dss-grid crosscheck`/`dss-grid solve`, which both already support arbitrary feeders per the
  existing `examples/feeder-4160/` precedent).
- [ ] TASK-06-03: Author `examples/ieee13/ieee13_reference_solution.json`: a flat
  `{"<bus>.<phase-or-blank>": <voltage p.u.>, ...}` mapping transcribed from the same published
  IEEE PES documentation's official reference solution (the working group publishes expected
  converged bus voltages for validating any implementation against). Cite the exact document/table
  this was transcribed from in a comment at the top of a companion
  `examples/ieee13/SOURCES.md` file (not inside the JSON itself, to keep the JSON parse-clean).
- [ ] TASK-06-04: Add `src/dss_grid/benchmarks.py` with `compare_to_reference_solution` (see
  Function Signatures) — a small, standalone helper (does not depend on `validation.py`'s
  partner-CSV-directory shape, since this benchmark's reference is a single JSON file, not a
  directory of partner CSVs).
- [ ] TASK-06-05: Write `tests/test_ieee13_benchmark.py` (see Test Specs).
- [ ] TASK-06-06: Add a "Benchmark" section to `README.md` (near "Validation") pointing at
  `examples/ieee13/` as an independently-verifiable correctness check runnable without any
  proprietary data.
- [ ] TASK-06-07: Bump version to `1.17.0`, add `## [1.17.0]` to `CHANGELOG.md`, update
  `activeContext.md`, tag `v1.17.0` after merge — unless TASK-06-01 could not proceed, in which
  case still bump the version and changelog but record the phase as pending per TASK-06-01's
  fallback.

**File Changes**
- `examples/ieee13/Master.dss`, `LineCodes.dss`, `Lines.dss`, `Transformers.dss`, `Loads.dss`,
  `Capacitors.dss` (create): per TASK-06-02.
- `examples/ieee13/ieee13_reference_solution.json` (create): per TASK-06-03.
- `examples/ieee13/SOURCES.md` (create): citation for the published dataset and reference
  solution, per TASK-06-03.
- `src/dss_grid/benchmarks.py` (create): `compare_to_reference_solution`.
- `tests/test_ieee13_benchmark.py` (create).
- `README.md` (modify): new "Benchmark" section per TASK-06-06.
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify):
  version bump per TASK-06-07.

**Function Signatures**
- `compare_to_reference_solution(computed: dict[str, float], reference_path: Path) -> dict[str,
  float]` — reads the reference JSON at `reference_path`, computes and returns
  `{"rmse_pu": ..., "max_abs_err_pu": ..., "n_buses_compared": ...}` over buses present in both
  `computed` and the reference file (same "shared keys only" convention as
  `validation._paired_voltage_diffs` from Phase 1, but against a plain dict/JSON reference instead
  of a partner CSV directory — deliberately not sharing code with `validation.py`, since the input
  shapes differ enough that sharing would add more indirection than it saves).

**Test Specs**
- `test_ieee13_master_file_solves` (needs `pytest.importorskip("opendssdirect")`):
  `dss_grid.solver.analyze_snapshot(Path("examples/ieee13/Master.dss"))` returns a
  `SnapshotAnalysis` whose `result.converged is True` (the model is well-formed and OpenDSS
  converges on it — the minimum bar before any numeric comparison is meaningful).
- `test_compare_to_reference_solution_perfect_agreement`: `compare_to_reference_solution({"busA":
  1.00, "busB": 0.98}, <a tmp reference.json with the same two values>)` → `rmse_pu == 0.0`,
  `max_abs_err_pu == 0.0`, `n_buses_compared == 2`.
- `test_compare_to_reference_solution_detects_drift`: `compare_to_reference_solution({"busA":
  1.02}, <reference.json with busA: 1.00>)` → `max_abs_err_pu == pytest.approx(0.02)`.
- `test_ieee13_agrees_with_published_reference` (needs `pytest.importorskip("opendssdirect")`):
  solve `examples/ieee13/Master.dss`, build a `{bus: avg_pu_voltage}` dict from the resulting
  `SnapshotAnalysis.bus_voltages`, call `compare_to_reference_solution(...,
  Path("examples/ieee13/ieee13_reference_solution.json"))` → `rmse_pu <= 0.01` (1% p.u. tolerance
  — deliberately looser than the UDICO fingerprint's `1e-3`, since this is cross-implementation
  validation against a third-party reference solver with potentially different regulator-tap or
  rounding conventions, not a self-comparison; document this tolerance choice in the test's
  docstring). If TASK-06-01 could not source real published data, this test does not exist (the
  phase is pending, per TASK-06-01's fallback) — do not write this test against fabricated
  reference values.

**Dependencies**
- None (independent of every other phase in this plan; may be executed in parallel with any of
  Phases 1-5 if the executor prefers, though it is sequenced last here to match the brainstorm's
  "credibility for outside readers" framing as the final capstone item).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_ieee13_benchmark.py` passes (or, if
  TASK-06-01's fallback triggered, this file does not exist and the CHANGELOG documents why).
- [ ] `PYTHONPATH= uv run python -m pytest -q` (full suite) passes.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` are clean.
- [ ] `dss-grid solve examples/ieee13/Master.dss --output-dir /tmp/ieee13-check` succeeds and
  produces the standard snapshot CSVs, proving the feeder is usable through the ordinary CLI
  surface, not just the benchmark test.
- [ ] `CHANGELOG.md` has a `## [1.17.0]` entry; `pyproject.toml` and `__init__.py` both say
  `1.17.0`.

**Phase Risks**
- **RISK-06-01:** Authoring a full IEEE 13-bus `.dss` model from published tables by hand is
  error-prone (transposed impedance matrix entries, wrong phase ordering, mis-transcribed load
  kW/kvar). Mitigation: the 1% RMSE tolerance in `test_ieee13_agrees_with_published_reference` is
  the actual defense here — if the transcription has a material error, that test fails and signals
  exactly that, which is the point of building this benchmark in the first place. Do not loosen
  the tolerance to make a failing test pass; fix the transcription instead.
- **RISK-06-02:** ASM-006's "author original syntax" requirement could be executed poorly (e.g.
  a structure so close to a well-known reference implementation's file layout that it isn't
  meaningfully original). Mitigation: use this repo's own existing `.dss` file conventions
  (`examples/feeder-4160/`'s file-per-element-type split, this repo's own naming/comment style) as
  the structural template, not any external IEEE-13-bus `.dss` implementation's structure.

## Gotchas
- `tests/test_cli_surface.py` only counts **top-level** `@app.command()`s and `add_typer` groups —
  adding `runs export-site` as a subcommand of the existing `runs_app` group (Phase 5) does not
  require a README command-count update; adding new `typer.Option`s to existing commands (Phases 1
  and 2) never affects this count either. Verify this against the actual test file before relying
  on it, since it is easy to assume incorrectly that every new flag needs a README number bump.
- `hosting_capacity.py`'s `_percentiles_10_50_90` and Phase 2's new `tea.py`-local
  `_percentiles_10_50_90` are deliberately duplicated, not shared — see the Environment &
  Conventions note on `tea.py` staying decoupled from the OpenDSS-touching `hosting_capacity`
  module. Do not "clean this up" by importing one from the other; that would create an unwanted
  import-time dependency on OpenDSS for a module (`tea.py`) that currently has none.
  `hosting_capacity.py`'s copy moves to `hosting_capacity/stochastic.py` in Phase 4 — that move
  does not change this duplication decision.
  Both percentile helpers are pinned to `statistics.quantiles(n=10, method="inclusive")` for
  cross-platform determinism — never swap in numpy's `percentile` (different interpolation
  convention, would silently change every P10/P50/P90 number this repo reports).
- `random.Random(seed)` (never the global RNG, never numpy's default generator) is this repo's
  established convention for every seeded/reproducible operation (`stochastic_hosting_capacity`,
  and now Phase 2's `monte_carlo_tea`) — breaking this convention anywhere would make a "same
  seed, same result" claim silently false.
- The `PYTHONPATH= ` prefix (bash) / `$env:PYTHONPATH=''; ` prefix (PowerShell) is required for
  every command on the authoring Windows host, or `pydantic_core` import fails at pytest
  collection time with a confusing error that looks unrelated to `PYTHONPATH`.
- Every `cli.py` command and `studies.py`/`tea.py`/`validation.py` function in this repo imports
  its third-party dependencies (`pandas`, `opendssdirect`, `markdown`, etc.) lazily *inside* the
  function body, not at module top level — this keeps modules importable (e.g. for unit tests, or
  for `dss-grid --help`) without every optional extra installed. Follow this pattern for every new
  function added across all six phases; a module-level `import pandas as pd` at the top of, say,
  `site_export.py` would break `dss-grid --help` for anyone without the `[report]` extra installed.
- Version must be bumped in **two** places every phase (`pyproject.toml` `[project] version` AND
  `src/dss_grid/__init__.py` `__version__`) — the manifest writer reads `__init__.py`'s
  `__version__` at runtime, while packaging tools read `pyproject.toml`; letting them drift means
  `manifest.json`'s recorded version silently lies about the installed package version.
- `.gitattributes` already normalizes `.dss`/`.py`/`.csv`/`.json`/`.yaml`/`.yml`/`.md`/`.toml` to
  LF on checkout (since v1.6.0) — the new files created in Phases 1, 5, and 6
  (`.dss`/`.json`/`.md` files) are already covered by the existing patterns; no `.gitattributes`
  change is needed in this plan.

## Verification Strategy
- **TEST-001:** `PYTHONPATH= uv run python -m pytest -q` (full suite, run after each phase lands)
  → all tests pass, exit code `0`.
- **TEST-002:** `PYTHONPATH= uv run ruff check src tests && PYTHONPATH= uv run mypy` (run after
  each phase lands) → both exit code `0`, no lint or type errors.
- **TEST-003:** After Phase 3 lands, inspect the GitHub Actions run for the `test` job's log output
  and confirm a line of the form `TOTAL ... <N>%` appears where `<N>` is at or above the
  `--cov-fail-under` value configured in `.github/workflows/ci.yml`.
- **TEST-004:** After Phase 3 lands, `cat .github/dependabot.yml` → file exists and contains both
  a `package-ecosystem: "pip"` and a `package-ecosystem: "github-actions"` entry.
- **MANUAL-001:** After Phase 5 lands, run
  `PYTHONPATH= uv run dss-grid runs export-site runs --output-dir /tmp/dss-grid-site-check` against
  this repo's own populated `runs/` directory, then open `/tmp/dss-grid-site-check/index.html` in
  a browser and manually click through to at least 3 different runs' `report.html` pages,
  confirming each renders readable content (not raw unrendered markdown, not a 404).
- **MANUAL-002:** After Phase 6 lands, run
  `PYTHONPATH= uv run dss-grid solve examples/ieee13/Master.dss --output-dir /tmp/ieee13-manual` and
  manually inspect `/tmp/ieee13-manual/peak_voltages.csv` for plausibility (13 buses' worth of
  entries, voltages in a sane 0.9-1.1 p.u. band) before trusting the automated
  `test_ieee13_agrees_with_published_reference` result alone.
- **OBS-001:** After every phase's version bump, run
  `PYTHONPATH= uv run python -c "import dss_grid; print(dss_grid.__version__)"` and confirm it
  matches both the `CHANGELOG.md` heading just added and `pyproject.toml`'s `[project] version`
  field for that phase.

## Risks and Alternatives
- **RISK-001:** Six separately-tagged releases in one plan is more release overhead than bundling
  everything into one or two larger releases. Accepted deliberately (DEC-001) because it matches
  this repo's own established, successful convention (six prior plans, twelve prior tagged
  releases, all one-phase-one-release) — deviating now would be the inconsistent choice, not the
  conservative one.
- **RISK-002:** Phases 1, 2, and 6 each have a real external-data dependency (partner `ref/`
  timeseries layout, IEEE 13-bus published parameters) that this plan's author could not verify
  firsthand. Mitigated throughout via ASM-001/ASM-006's explicit "escape hatch" pattern (document
  as pending in CHANGELOG rather than fabricate data) — this mirrors how the repo already handled
  an identical situation (the v1.11.0 PVWatts-cache pending note) successfully.
- **ALT-001 (considered, not chosen):** Bundle Phase 1 (QSTS validation) and Phase 2 (Monte-Carlo
  TEA) into a single v1.12.0 release, as the source brainstorm's own "Recommended immediate next
  step" suggested. Not chosen because the two are functionally unrelated (one touches
  `validation.py`/`solver.py`, the other touches `tea.py`/`studies.py`) and splitting them keeps
  each release's CHANGELOG entry and git history readable as one coherent capability at a time,
  consistent with every other phase boundary in this plan and in this repo's history.
- **ALT-002 (considered, not chosen):** Build the run-site viewer (Phase 5) as a live FastAPI
  server instead of a static export. Not chosen because the source brainstorm explicitly argues
  for the static-export approach's zero-new-attack-surface, zero-new-deployment-story properties,
  and nothing about this repo's existing architecture (which is entirely files-and-CLI, no
  running service anywhere) suggests introducing a first long-running server process is warranted
  yet.
- **ALT-003 (considered, not chosen):** Skip Phase 6 (IEEE 13-bus benchmark) entirely on the
  grounds that it doesn't touch the UDICO replication this repo is fundamentally about. Not chosen
  because the source brainstorm identifies this specific gap (no way for an outside, non-UDICO
  reader to verify correctness) as the credibility move that turns "replication of a specific
  partner deliverable" into "general-purpose open-source HCA tool with a public paper trail" — a
  distinct and valuable audience from the UDICO/NREL/Allotrope stakeholders the tool already
  serves well.

## Suggested Next Step
Execute PHASE-01 first (QSTS-level validation) — it has no dependency on any other phase, extends
an existing, well-tested pattern (`compare_snapshot`/`validate`), and its exit criteria are fully
verifiable via the fast test tier before touching anything else. PHASE-02 can execute in parallel
with PHASE-01 if two executors are available (they touch disjoint files), but PHASE-04 must not
start until both PHASE-01 and PHASE-02 are merged, per DEC-002.
