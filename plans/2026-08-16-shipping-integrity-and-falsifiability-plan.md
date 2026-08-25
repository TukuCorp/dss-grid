---
title: "Shipping Integrity, Feature Falsifiability, and Engine-Port Completion"
date: "2026-08-16"
status: "complete — all five phases (v1.21.1–v1.25.0) are implemented and verified in the codebase; suite 434 passed / 2 xfailed, CI run 32116614703 green, final report reports/2026-08-18-final-shipping-integrity-falsifiability.md; only the intermediate tags v1.23.0/v1.24.0 were never pushed (phases 3–5 shipped as one commit tagged v1.25.0)"
request: "Turn research/2026-08-16-dss-grid-shipping-integrity-brainstorm.md into a multi-phase implementation plan: shipping-integrity hotfix, release pipeline, feature falsifiability, criteria consolidation, engine port completion"
plan_type: "multi-phase"
research_inputs:
  - "research/2026-08-16-dss-grid-shipping-integrity-brainstorm.md"
  - "research/2026-07-25-dss-grid-engine-safety-fidelity-brainstorm.md"
---

# Plan: Shipping Integrity, Feature Falsifiability, and Engine-Port Completion

## Objective

Restore `dss-grid` to a state where its published artifacts match its documentation, its test
suite passes on every supported platform, and every feature it advertises can be proven to work by
a test that could fail. Today the repository's local suite is green at 81% coverage while CI on
`main` has failed for 22 consecutive days, no GitHub Release has ever been produced, four versions
described as "shipped" were never tagged, and `pip install 'dss-grid[mcp]'` installs a broken
server. This plan fixes the shipping pipeline first (Phases 1–2), then closes the two substantive
correctness gaps the pipeline was hiding (Phases 3–5).

## Context Snapshot

- **Current state:**
  - `pyproject.toml` declares `version = "1.21.0"`; the newest git tag (local and on `origin`) is
    `v1.17.0`. Versions 1.17.1, 1.18.0, 1.19.0, 1.20.0, and 1.21.0 have no tag.
  - The `Release` workflow (`.github/workflows/release.yml`, added at v1.11.0) has **never
    executed**: zero workflow runs, zero GitHub Releases, despite six `v*` tags pushed to `origin`.
  - CI on `main` has failed on its last six runs (oldest 2026-07-25, newest run id `31059532857`
    on commit `6d0d637`, 2026-08-06). On `6d0d637`, 5 of 7 jobs fail.
  - The four `test` matrix jobs fail at the **mypy** step: `pip install` resolves `mcp` 2.0.0
    (unbounded `mcp>=1.2`), whose API no longer has `Server.list_tools` / `Server.call_tool` and
    renamed `Tool(inputSchema=...)` to `input_schema`.
  - The `test-locked` job fails at **pytest** with two failures:
    `tests/test_engine_session.py::test_sweep_results_unchanged_after_session_port` (exact float
    equality on native-solver output; differs on Linux by 1 ulp and ~5e-11 relative) and
    `tests/test_criteria_binding_matrix.py::test_smart_inverter_uplift_is_nonzero_on_weak_feeder`
    (`Failed: DID NOT RAISE Exception` — a convergence outcome pinned as a platform invariant).
  - No fixture in `tests/` or `examples/` contains a `RegControl`, `CapControl`, `Capacitor`, or
    regulating transformer, so `dss-grid controls` computes a structurally guaranteed `0.0` delta
    at the cost of two full sweeps, and its report section is exercised only by a hand-written
    literal dict.
  - `solver.solve_timeseries` (QSTS) evaluates 5 of 8 criteria inline, bypassing
    `dss_grid.criteria.CRITERIA`, and records no `criteria_evaluated`.
  - `dss_grid.engine.DssSession` is used by 4 call sites; 19 other call sites enter the engine via
    `solver._load_dss()` directly, so the process-wide lock provides no mutual exclusion.
  - `src/dss_grid/cli.py` is at 40% line coverage with exactly two tests for 22 registered commands.
- **Desired state:**
  - CI green on `main`, with a named run id recorded in `activeContext.md`.
  - `pip install 'dss-grid[mcp]'` yields a working `dss-grid mcp`.
  - Tagging a release produces a GitHub Release with sdist + wheel attached, and CI fails if
    `pyproject.toml`'s version does not match the newest reachable tag.
  - Every feature that reports a delta (`controls`, `smart-inverter`, locational HC) has a fixture
    on which that delta is provably nonzero, plus a matrix test asserting it.
  - Every criteria-evaluating path derives its criteria set from `src/dss_grid/criteria.py` and
    records `criteria_evaluated` in its run provenance.
  - `DssSession` is the only way into the OpenDSS engine.
- **Key repo surfaces:** `.github/workflows/ci.yml`, `.github/workflows/release.yml`,
  `.github/dependabot.yml`, `pyproject.toml`, `src/dss_grid/mcp_server.py`,
  `src/dss_grid/criteria.py`, `src/dss_grid/engine.py`, `src/dss_grid/solver.py`,
  `src/dss_grid/hosting_capacity.py`, `src/dss_grid/cli.py`, `src/dss_grid/runs_registry.py`,
  `src/dss_grid/reporting/study.py`, `src/dss_grid/reporting/csv.py`, `tests/fixtures/`,
  `tests/test_engine_session.py`, `tests/test_criteria_binding_matrix.py`,
  `tests/test_plan3_phase5_controls.py`, `CHANGELOG.md`, `activeContext.md`, `README.md`.
- **Out of scope:**
  - Porting `src/dss_grid/mcp_server.py` to the `mcp` 2.x API. Phase 1 bounds the dependency to
    `<2` so the documented install works; the port is deliberately deferred because it cannot be
    designed against an API this plan's author has not read. A tracking note is written into
    `CHANGELOG.md` instead (see TASK-01-06).
  - QSTS-based hosting capacity (making the time-series path produce the headline HC number).
  - The `Experiment` abstraction and Monte-Carlo TEA.
  - Unbalanced / multi-phase analysis.
  - Static run-site export.
  - The IEEE 13-bus benchmark fixture (see DEC-005).
  - Splitting `src/dss_grid/hosting_capacity.py` into submodules (see DEC-006).
  - Any change to REopt, TEA, private-wire economics, or the deck builder.

## Environment & Conventions

- **Stack:** Python 3.11 and 3.12 (both tested in CI). Package manager is **`uv`** with a
  committed `uv.lock`; the build backend is `hatchling`. The package lives under `src/dss_grid/`.
  Core runtime deps: `opendssdirect.py>=0.9.4`, `pandapower>=2.14`, `numpy>=1.26`, `pandas>=2.2`,
  `scipy>=1.13`, `networkx>=3.2`, `matplotlib>=3.8`, `pydantic>=2.6`, `typer>=0.12`, `rich>=13.7`,
  `pyyaml>=6.0`. Optional extras: `tea`, `agent`, `report`, `mcp`, `deck`, `docs`, `dev`.
- **Setup:**
  ```bash
  uv sync --frozen --extra dev --extra report --extra mcp --extra deck --extra tea
  ```
  (Drop `--frozen` when `pyproject.toml`'s dependency specifiers change; then commit the updated
  `uv.lock`.)
- **Build / Run:**
  ```bash
  uv build                       # writes dist/*.whl and dist/*.tar.gz
  uv run dss-grid --help         # CLI entry point (dss_grid.cli:app)
  ```
- **Test:** full suite —
  ```bash
  uv run python -m pytest -q
  ```
  Single test —
  ```bash
  uv run python -m pytest tests/test_engine_session.py::test_sweep_results_unchanged_after_session_port -q
  ```
  With coverage and the CI gate —
  ```bash
  uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=80
  ```
  Deselect the heavy multi-solve tests — `uv run python -m pytest -q -m "not slow"`.
- **Lint / type-check** (both are CI-blocking):
  ```bash
  uv run ruff check src tests
  uv run mypy
  ```
- **Conventions & traps:**
  - `ruff`: `line-length = 100`, `target-version = "py311"`, rule set `E,F,I,B,UP,RUF,ARG`.
    `tests/*` has `ARG001,ARG002` ignored. `typer.Option` / `typer.Argument` are registered as
    immutable calls for flake8-bugbear.
  - `mypy`: `files = ["src"]` only (tests are not type-checked), `python_version = "3.12"`,
    `ignore_missing_imports = false` with per-module overrides for `opendssdirect.*`,
    `pandapower.*`, `plotly.*`, `pandas*`, `anthropic`, `openai`, `httpx`, `yaml`, `mcp.*`,
    `pptx.*`.
  - `pytest`: `testpaths = ["tests"]`, `addopts = "-ra --strict-markers"`, one registered marker:
    `slow`. `--strict-markers` means an unregistered marker is a hard error.
  - Every test that touches the engine must be guarded by `pytest.importorskip("opendssdirect")`.
  - **Shell trap:** a globally-set `PYTHONPATH` can shadow packaged dependencies (e.g.
    `pydantic_core`) and break collection. If imports fail, prefix commands with `PYTHONPATH= `,
    e.g. `PYTHONPATH= uv run python -m pytest -q`.
  - `.gitattributes` normalizes line endings so `manifest.json` input hashes are stable across
    Windows and Linux. **New fixture files must be plain LF-safe text; do not add binary or
    `-text` entries.**
  - Versioning: semver, one version bump per shipped phase, recorded in `CHANGELOG.md` in
    Keep-a-Changelog format (`## [X.Y.Z] - YYYY-MM-DD`, then `### Added` / `### Changed` /
    `### Fixed`). `pyproject.toml`'s `version` is the single source of truth and must be bumped in
    the same commit as the CHANGELOG entry.
  - `activeContext.md` at the repo root is the session checklist and current-state document; it is
    updated at the end of every phase.
  - Units: hosting capacity is a **percentage of connected load kVA** (`penetration_pct`);
    voltages are **per-unit**; power is **kW**; energy is **kWh**; distances are **km**; fault
    currents are **kA**; money is **USD**. Timestamps in provenance are **UTC ISO-8601**.
  - Analysis outputs are written under a run directory (`--output-dir`), and **every**
    output-producing command must write provenance through
    `dss_grid.run_context.write_run_provenance` — enforced by an introspection test.
- **Repo map:**
  ```
  src/dss_grid/
    cli.py                # Typer app: 20 top-level commands + the `runs` group (22 total)
    engine.py             # DssSession — the intended sole owner of the OpenDSS singleton
    solver.py             # _load_dss/_command, snapshot solve, fault study, QSTS (solve_timeseries)
    hosting_capacity.py   # sweep, exact/locational HC, stochastic, load HC, controls, smart inverter
    criteria.py           # CRITERIA registry (engine-free by design; do not import opendssdirect)
    checks.py             # voltage/thermal/flicker/reverse-flow/controls_present checks
    private_wire.py  tea.py  reopt_client.py  profiles.py  protection.py  crosscheck.py
    studies.py            # run_study / run_tea_study / run_private_wire_study orchestration
    run_context.py        # write_run_provenance — the provenance choke point
    results.py            # manifest.json + dump_result_json envelopes
    runs_registry.py      # runs list / runs diff
    reporting/            # csv.py, figures.py, narrative.py, study.py, meta.py
    mcp_server.py         # MCP stdio server over the agent tool registry
    agent.py              # provider-agnostic agent + 15-tool registry
  tests/fixtures/         # mini, weak, constrained, lossy, golden, validation, profiles, reopt
  .github/workflows/      # ci.yml (test matrix, test-locked, security, docs), release.yml
  plans/  reports/  research/  docs/  examples/
  ```

## Research Inputs

- From `research/2026-08-16-dss-grid-shipping-integrity-brainstorm.md`:
  - The `Release` workflow has never run. `git ls-remote --tags origin` shows `v1.12.0`–`v1.17.0`
    on origin; `gh run list --limit 40 --json workflowName` returns only `CI` and
    `Dependabot Updates`; `gh api repos/tah-allotrope/dss-grid/releases --jq 'length'` returns `0`.
    The most likely cause is GitHub's documented behavior that a single push containing more than
    three tags creates no events — consistent with a bulk `git push origin --tags`.
  - CI has failed on the last six runs of `main`. On `6d0d637` the failing jobs are `test-locked`
    and all four `test` matrix jobs; `security` and `docs` pass.
  - `mcp` 2.0.0 is the current PyPI release; `uv.lock` pins 1.28.1. The unlocked `test` matrix job
    (`pip install -e ".[dev,report,mcp,deck,tea]"`) resolves 2.0.0 and mypy reports three errors in
    `src/dss_grid/mcp_server.py` at lines 135, 138, and 142. This is a live user-facing break, not
    only a type error: `Tool(inputSchema=...)` raises `TypeError` and `@server.list_tools()` /
    `@server.call_tool()` raise `AttributeError`.
  - The golden fixture `tests/fixtures/golden/sweep_mini_pre_session.json` is compared with
    `assert samples == golden` — exact float equality on native-solver output. On Linux,
    `min_pu_voltage` differs by 1 ulp (`0.9832488660500962` vs `...63`) and `losses_kw` by ~5e-11
    relative (`2.1054196389592543` vs `2.105419638851803`). Every discrete field matches.
  - `grep -rli 'regcontrol|capcontrol|new capacitor|new regulator' tests/ examples/` returns no
    matches. Every committed feeder is the same three-bus radial chain
    (`src --Line.l1--> mid --Transformer.t1--> lv --Load`). `controls_comparison` therefore always
    reports `delta_sg == delta_of == 0.0` and `regulator_present == capacitor_present == False`,
    while running two complete sweeps.
  - `tests/test_plan3_phase5_controls.py::test_write_controls_comparison_csv` and
    `::test_study_report_with_controls_csv` feed the writers a hand-written literal dict containing
    `"regulator_present": True` — a value no engine run in this repository has ever produced.
  - The v1.18.0 criteria matrix test is parameterized over `[c.key for c in CRITERIA]`, so it can
    only prove that a *criterion* fires. Features whose output is a *delta between two criteria
    evaluations* (controls comparison, smart-inverter uplift, BESS sizing, locational HC spread)
    are outside its reach.
  - `solver.solve_timeseries` re-implements the criteria evaluation inline for five criteria
    (`check_voltage_violations`, `check_transformer_overloads`, `check_line_overloads`,
    `check_reverse_power_flow`), records no `criteria_evaluated`, and bypasses `DssSession`.
  - `grep -rn '_load_dss()' src/dss_grid/*.py | grep -v engine.py` yields 19 call sites;
    `DssSession(` appears at only 4 (`hosting_capacity.py:309`, `hosting_capacity.py:1032`,
    `private_wire.py:269`, `mcp_server.py:101`). 85 `_command()` calls live outside `engine.py`.
  - Dependabot has opened four PRs in the repository's history, all GitHub Actions, all open since
    2026-07-25. Zero pip PRs, because every dependency is an unbounded `>=` floor and Dependabot's
    `pip` ecosystem does not read `uv.lock`.
  - Measured on 2026-08-16, Windows / CPython 3.12.13, every extra installed: **379 passed in
    197 s, TOTAL coverage 81%** against a `--cov-fail-under=80` gate — 1.0 percentage point of
    headroom. `cli.py` is at 40% (299 of 500 statements missed).
  - `runs_registry.diff_runs` is **safe today**: its three compared fields (`hc_sg_pct`,
    `hc_of_pct`, `stochastic_p50_pct`) are ladder-quantized `penetration_pct` literals, so exact
    `!=` comparison is correct. The exposure is latent — a continuous result added to
    `result_deltas` later would inherit the same exact-equality bug.
- From `research/2026-07-25-dss-grid-engine-safety-fidelity-brainstorm.md`:
  - The repository's recurring defect pattern is *a threshold or outcome calibrated in one
    environment and enforced in another* (the v1.17.0 coverage gate; now the v1.21.0 golden fixture
    and the v1.18.0 smart-inverter guard).
  - Its second recurring pattern is *a status asserted by a document that nothing checks* (a
    validation that could PASS having compared zero buses; a report describing a protection
    behavior removed two plans earlier; "full suite green").
  - The remediation for both, applied twice already and applied again here, is to convert a prose
    assertion into a mechanical check (`criteria.py` as the single registry;
    `write_run_provenance` as a choke point with an introspection test;
    `test_config_field_consumption`; `test_readme_command_count_matches_registered_commands`).

## Assumptions and Constraints

- **ASM-001:** The executor has push access to `origin` (`https://github.com/tah-allotrope/dss-grid.git`)
  and a working, authenticated GitHub CLI (`gh auth status` succeeds). — **BINDING DEFAULT:** if
  `gh` is unavailable, perform the equivalent steps through the GitHub web UI and record the run
  ids manually in `activeContext.md`; do not skip the verification steps.
- **ASM-002:** The precise reason the `Release` workflow never fired cannot be confirmed from the
  repository (push history is not recoverable). — **BINDING DEFAULT:** apply both remedies —
  add `workflow_dispatch` to `release.yml` so a release can be driven without a tag push, **and**
  push future tags **one at a time**, verifying a workflow run appears after each.
- **ASM-003:** The exact parameter values that make a regulator or a high-X/R line produce a
  nonzero hosting-capacity delta cannot be derived analytically here; they require measurement
  against the engine. — **BINDING DEFAULT:** the fixture files in PHASE-03 are starting points, not
  final values. Tune them with the measurement commands given in that phase until the delta is
  nonzero, then hard-code the *measured* values in the test assertions and record the measured
  numbers in `tests/fixtures/README.md`.
- **ASM-004:** If, after tuning, a feature's delta still cannot be made nonzero on any fixture
  within the phase's effort budget. — **BINDING DEFAULT:** do not fabricate a passing assertion and
  do not pin a platform-specific exception. Instead mark that feature's matrix case
  `pytest.mark.xfail(strict=True, reason="<measured explanation>")`, record the measured numbers
  and the physical reason in `tests/fixtures/README.md`, and list it in the phase's CHANGELOG entry
  as a known gap. `strict=True` means the case will fail loudly the day it starts working.
- **ASM-005:** The coverage floor after PHASE-04's CLI smoke tests is not known in advance. —
  **BINDING DEFAULT:** measure it with the coverage command in `## Environment & Conventions`,
  round the measured TOTAL **down to the nearest whole percent, then subtract 2** for cross-platform
  headroom, and set `--cov-fail-under` to that value in `.github/workflows/ci.yml`. Never raise the
  floor above a freshly measured number.
- **ASM-006:** Whether Python 3.13 works with the OpenDSS backend is unverified (the README claims
  3.11–3.12 only; `dss_python_backend` publishes `cp37` stable-ABI wheels, which suggests 3.13 may
  work). — **BINDING DEFAULT:** do not widen the CI matrix in this plan. Instead bound the metadata
  to match what is actually tested: set `requires-python = ">=3.11,<3.13"` in `pyproject.toml`
  (PHASE-02, TASK-02-07).
- **CON-001:** `src/dss_grid/criteria.py` must not import `opendssdirect`, `pandas`, or any module
  that does. `runs_registry.py` imports it precisely because it never touches the engine. Any
  addition to that module must preserve this property.
- **CON-002:** `opendssdirect` is a process-global singleton. Only one circuit can be active at a
  time and the engine must never be entered from more than one thread. Parallelism must be
  process-based (`ProcessPoolExecutor`), never thread-based.
- **CON-003:** No network access is permitted in tests or in normal execution. REopt and PVWatts
  are fixture-replayed only.
- **CON-004:** `.github/workflows/release.yml` has `release: needs: test`. A tag pushed at a commit
  whose tests fail produces a failed release run and no artifact. Never tag a red commit.
- **DEC-001:** Phase → version mapping is fixed: PHASE-01 → `1.21.1`, PHASE-02 → `1.22.0`,
  PHASE-03 → `1.23.0`, PHASE-04 → `1.24.0`, PHASE-05 → `1.25.0`. Each phase bumps
  `pyproject.toml`'s `version` and adds one `CHANGELOG.md` entry.
- **DEC-002:** Versions 1.17.1 through 1.21.0 will **not** be back-tagged. Their commits
  (`45a6ae4` for 1.17.1; `ab95507` for 1.18.0–1.21.0, which landed as a single commit) have failing
  CI, and CON-004 means tagging them would produce failed release runs and no artifacts. The first
  tag this project pushes is `v1.21.1`, at the green commit produced by PHASE-01. `CHANGELOG.md`
  gains a note recording that 1.17.1–1.21.0 shipped in-tree without tags.
- **DEC-003:** `mcp` is bounded to `>=1.2,<2` rather than ported to 2.x in this plan (see
  `## Context Snapshot` → Out of scope).
- **DEC-004:** Golden-fixture comparison is split by field kind: discrete fields compare exactly,
  continuous fields compare with a relative tolerance of `1e-9`. This tolerance is ~4 orders of
  magnitude larger than the observed cross-platform drift (5e-11) and ~7 orders smaller than any
  physically meaningful change.
- **DEC-005:** The IEEE 13-bus benchmark is deferred. PHASE-03 adds a small synthetic **branched**
  fixture instead, because the immediate need (a topology on which per-bus hosting capacity is
  non-uniform) is met by ~8 lines of DSS under this project's full control, whereas IEEE 13-bus
  additionally requires sourcing and validating published reference voltages — a separate piece of
  work with its own verification burden.
- **DEC-006:** Splitting `hosting_capacity.py` is deferred until after PHASE-05. A single door into
  the engine and a golden fixture that survives a platform change are both preconditions for doing
  that split safely, and both are delivered by this plan rather than assumed by it.

## Specification

Three rules in this plan are applied by more than one phase. They are written out once here; each
phase references them rather than restating them.

### S1 — Field-kind split for golden comparisons (PHASE-01, PHASE-04, PHASE-05)

OpenDSS is a native solver whose continuous outputs are not bit-reproducible across platforms or
BLAS builds; its discrete outputs are. Every golden comparison in this repository therefore
partitions the compared record's keys into two sets and applies a different rule to each.

1. Classify every key of the record into exactly one of two sets.
   - **Discrete** — integers, booleans, strings, and any float that can only take values from a
     caller-supplied ladder. For `HCSample`: `penetration_pct`, `scenario`, `n_overvoltages`,
     `n_undervoltages`, `n_xfmr_overloads`, `n_line_overloads`, `reverse_flow`, `converged`,
     `n_protection_violations`, `n_flicker_violations`, `n_losses_violations`. For
     `TimeseriesResult`: `step`, `converged`, `n_overvoltages`, `n_undervoltages`,
     `n_xfmr_overloads`, `n_line_overloads`, `reverse_flow`.
   - **Continuous** — any value the solver computes as a real number. For `HCSample`:
     `min_pu_voltage`, `max_pu_voltage`, `losses_kw`, `pv_kw`. For `TimeseriesResult`: `hour`,
     `min_pu_voltage`, `max_pu_voltage`, `total_power_kw`, `losses_kw`, `pct_losses`.
2. A key present in the record but in **neither** set is an error, not a pass. Raise
   `AssertionError` naming the key. This is what forces a new dataclass field to be classified
   rather than silently escaping the comparison.
3. Compare discrete keys with `actual == expected`.
4. Compare continuous keys with `actual == pytest.approx(expected, rel=REL)`, where
   `REL = 1e-9`.
5. Compare list lengths before comparing any element; a length mismatch is an immediate
   `AssertionError` naming both lengths.

**Why `REL = 1e-9`.** The largest cross-platform drift observed in CI run `31059532857` is
`losses_kw` differing by `2.1054196389592543 - 2.105419638851803 = 1.075e-10` absolute, which is
`5.1e-11` relative. `1e-9` is ~20x that observed drift — comfortably above the noise — and ~7
orders of magnitude below any change a physical difference would produce (the next distinguishable
hosting-capacity outcome is a whole ladder step, e.g. 25 percentage points). `penetration_pct` is
deliberately in the **discrete** set despite being a float: it is echoed back from the caller's
sweep ladder and never computed, so a difference there is a real bug.

### S2 — Coverage-floor formula (PHASE-04, and any later re-measurement)

Let `T` be the TOTAL coverage percentage reported by

```bash
uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing
```

run locally with **every** extra installed (`dev`, `report`, `mcp`, `deck`, `tea`), so the
`importorskip`-gated test files actually execute and land in the denominator.

Then the value written to `--cov-fail-under` in `.github/workflows/ci.yml` is:

```
floor = floor_to_integer(T) - 2
```

- `floor_to_integer(T)` — discard the fractional part (81.4 → 81).
- `- 2` — cross-platform headroom, because the Linux skip set may differ from the Windows one and
  the gate must not fail for a reason unrelated to test breadth.

Worked example, using the `T = 81` measurement recorded in `## Research Inputs`: `floor = 79`.
(The current gate is `80`, set against a measurement that has since drifted; PHASE-04 re-measures
after adding the CLI smoke tests and expects `T` to rise, which is the point.)

**The floor is never raised above a freshly measured `T`.** If a measurement comes in lower than
the current gate, lower the gate and record both numbers in the comment above it — do not delete
the gate.

### S3 — Release sequence for one phase (PHASE-02 through PHASE-05)

Every phase from PHASE-02 onward ships with exactly this sequence. Deviating from it is what
produced the untagged-versions state this plan repairs.

1. Land all code changes for the phase on `main`, with `pyproject.toml`'s `version` bumped to the
   phase's version from DEC-001 and one `CHANGELOG.md` entry added, in the same commit.
2. Push. Wait for CI.
3. `gh run list --workflow=CI --limit 1 --json conclusion,databaseId,headSha,createdAt` →
   `conclusion` must be `success`. If it is not, fix forward; do not proceed.
4. Record that run's `databaseId`, `headSha`, and `createdAt` in `activeContext.md`'s `**CI:**`
   line.
5. `git tag vX.Y.Z && git push origin vX.Y.Z` — **exactly one tag, in its own push.**
6. `gh run list --workflow=Release --limit 1` → a run for that tag must appear. If none appears
   within ~60 seconds, the tag push produced no event: drive the release with
   `gh workflow run Release --ref vX.Y.Z` (this is why PHASE-02 adds `workflow_dispatch`).
7. `gh release view vX.Y.Z --json assets --jq '[.assets[].name]'` → must list one `.whl` and one
   `.tar.gz`.
8. Record the release URL in `activeContext.md`'s `**Latest release:**` line.

## Phase Summary

| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Make CI green and the published install work (v1.21.1) | None | `mcp<2` bound; tolerance-based golden comparison; platform-independent smart-inverter assertion; a named green CI run |
| PHASE-02 | Make shipping observable and self-checking (v1.22.0) | PHASE-01 | First-ever GitHub Release; `workflow_dispatch`; version↔tag CI gate; Dependabot on `uv`; bounded `requires-python` |
| PHASE-03 | Make feature deltas falsifiable (v1.23.0) | PHASE-02 | `tests/fixtures/regulated/`, `tests/fixtures/branched/`, `tests/fixtures/reactive/`; feature-efficacy matrix test; controls short-circuit; real-result report tests |
| PHASE-04 | One registry for every criteria set; CLI smoke coverage (v1.24.0) | PHASE-03 | `QSTS_CRITERIA`/`STOCHASTIC_CRITERIA` in `criteria.py`; QSTS records `criteria_evaluated`; 22 CLI smoke tests; re-measured coverage floor |
| PHASE-05 | `DssSession` becomes the only door into the engine (v1.25.0) | PHASE-04 | 19 call sites ported; `_load_dss` made private-by-convention with an enforcement test; `SolveCache` on the locational path |

## Detailed Phases

### PHASE-01 - Red-CI and Broken-Install Hotfix (v1.21.1)

**Goal**
Get all seven CI jobs passing on `main` and make `pip install 'dss-grid[mcp]'` produce a working
server, changing nothing about analysis behavior. This is a hotfix: no feature work, no refactors.

**Tasks**
- [x] TASK-01-01: Bound the `mcp` extra to `mcp>=1.2,<2` in `pyproject.toml` and regenerate
      `uv.lock`.
- [x] TASK-01-02: Replace the exact-equality golden comparison in
      `tests/test_engine_session.py::test_sweep_results_unchanged_after_session_port` with a
      field-kind-aware comparison (exact on discrete fields, `rel=1e-9` on continuous fields).
- [x] TASK-01-03: Add a shared helper for that comparison so PHASE-05 and any future golden test
      reuse it rather than re-deriving the rule.
- [x] TASK-01-04: Replace
      `tests/test_criteria_binding_matrix.py::test_smart_inverter_uplift_is_nonzero_on_weak_feeder`'s
      `pytest.raises(...)` guard with an assertion that holds on both Linux and Windows.
- [x] TASK-01-05: Bump `pyproject.toml` to `1.21.1` and add the `## [1.21.1]` CHANGELOG entry.
- [x] TASK-01-06: Add a `### Known gaps` note to the `## [1.21.1]` CHANGELOG entry recording that
      `mcp` is pinned below 2.0 and the 2.x port is outstanding.
- [x] TASK-01-07: Run the full local verification set, push, and record the resulting CI run id and
      conclusion in `activeContext.md`.

**File Changes**
- `pyproject.toml` (modify): in `[project.optional-dependencies]`, change the `mcp` extra from
  `"mcp>=1.2"` to `"mcp>=1.2,<2"`. Add an inline comment: `# <2: the 2.x API removed
  Server.list_tools/call_tool and renamed Tool.inputSchema -> input_schema; see CHANGELOG 1.21.1`.
  Also bump `version = "1.21.0"` to `version = "1.21.1"`. Leave every other dependency specifier
  unchanged.
- `uv.lock` (modify): regenerate with `uv lock`. Do not hand-edit.
- `tests/_golden.py` (create): new module holding `assert_hcsamples_match`, importable from any
  test. Keep it dependency-free apart from `pytest`.
- `tests/test_engine_session.py` (modify): in
  `test_sweep_results_unchanged_after_session_port`, replace
  `assert len(samples) == len(golden)` + `assert samples == golden` with a call to
  `assert_hcsamples_match(samples, golden)`. Add `from tests._golden import assert_hcsamples_match`
  at the top of the function body (a local import keeps the module importable when
  `opendssdirect` is absent). Leave the other four tests in the file unchanged.
- `tests/test_criteria_binding_matrix.py` (modify): rewrite
  `test_smart_inverter_uplift_is_nonzero_on_weak_feeder` per the Test Specs below. Replace the
  docstring's "this test pins the documented outcome: the engine refuses to converge" wording with
  wording that describes the new, platform-independent assertion. Leave every other test in the
  file unchanged.
- `CHANGELOG.md` (modify): insert a `## [1.21.1] - <today's date, YYYY-MM-DD>` section directly
  below the `# Changelog` preamble and above `## [1.21.0]`, with `### Fixed` and `### Known gaps`
  subsections.
- `activeContext.md` (modify): replace the "**CI status:** not yet re-verified by a live GitHub
  Actions run…" paragraph with a line of the form
  `**CI:** run <id> — <conclusion> — <YYYY-MM-DD> (<commit sha>)`. Update the "**Suite status:**"
  line with the freshly measured test count.

**Function Signatures**
- `assert_hcsamples_match(actual: list[dict[str, Any]], expected: list[dict[str, Any]], *, rel: float = 1e-9) -> None`
  — raises `AssertionError` with a per-field diff when the two sample lists disagree; returns
  `None` on success. Compares list length first, then, per index: every key in
  `_DISCRETE_HCSAMPLE_FIELDS` with `==`, and every key in `_CONTINUOUS_HCSAMPLE_FIELDS` with
  `pytest.approx(expected_value, rel=rel)`. Raises `AssertionError` if either dict contains a key
  present in neither set (so a new `HCSample` field cannot silently escape the comparison).
- `_DISCRETE_HCSAMPLE_FIELDS: frozenset[str]` — module constant, exactly:
  `{"penetration_pct", "scenario", "n_overvoltages", "n_undervoltages", "n_xfmr_overloads",
  "n_line_overloads", "reverse_flow", "converged", "n_protection_violations",
  "n_flicker_violations", "n_losses_violations"}`.
- `_CONTINUOUS_HCSAMPLE_FIELDS: frozenset[str]` — module constant, exactly:
  `{"min_pu_voltage", "max_pu_voltage", "losses_kw", "pv_kw"}`.

**Test Specs**
- `assert_hcsamples_match([{...,"min_pu_voltage": 0.9832488660500962, ...}], [{...,"min_pu_voltage": 0.9832488660500963, ...}])`
  where all other fields are identical → returns `None` (no exception). This is the exact Linux
  vs Windows drift observed in CI run `31059532857`.
- `assert_hcsamples_match([{...,"losses_kw": 2.1054196389592543,...}], [{...,"losses_kw": 2.105419638851803,...}])`
  with all other fields identical → returns `None`. Relative difference is ~5.1e-11, inside
  `rel=1e-9`.
- `assert_hcsamples_match([{...,"losses_kw": 2.105}], [{...,"losses_kw": 2.106}])` → raises
  `AssertionError` (relative difference ~4.7e-4, far outside tolerance).
- `assert_hcsamples_match([{...,"n_overvoltages": 1,...}], [{...,"n_overvoltages": 0,...}])` →
  raises `AssertionError`. Discrete fields never get a tolerance.
- `assert_hcsamples_match([{...}], [{...}, {...}])` (length mismatch) → raises `AssertionError`
  mentioning both lengths.
- `assert_hcsamples_match([{"penetration_pct": 0.0, "brand_new_field": 1}], [{"penetration_pct": 0.0, "brand_new_field": 1}])`
  → raises `AssertionError` naming `brand_new_field` as unclassified.
- `test_sweep_results_unchanged_after_session_port` (rewritten) → passes on both Windows and Linux
  against the committed `tests/fixtures/golden/sweep_mini_pre_session.json`, unchanged on disk.
- `test_smart_inverter_uplift_is_nonzero_on_weak_feeder` (rewritten, keep the `@pytest.mark.slow`
  marker) → calls
  `smart_inverter_comparison(WEAK, penetrations_pct=[0.0, 100.0, 200.0], mode="volt-var")` inside a
  `try`/`except Exception` and asserts the **disjunction** that holds on every platform:
  either the call raises (the Windows outcome: `Max Control Iterations Exceeded`) **or** it returns
  a dict whose `delta_sg` is a `float`. In both branches, assert that the outcome does not
  fabricate an uplift: when the call returns, assert `result["delta_sg"] >= 0.0` and that the
  returned dict contains the keys `hc_plain_sg`, `hc_smart_sg`, and `delta_sg`. The docstring must
  state plainly that `weak`'s overvoltage rise is R·P-driven (16.5 Ω series resistance) so a
  Q-only volt-var control cannot arrest it, and that PHASE-03's `tests/fixtures/reactive/` is the
  fixture where a nonzero uplift is asserted.

**Dependencies**
- None. This phase can start from `main` @ `6d0d637`.

**Exit Criteria**
- [ ] `uv run ruff check src tests` exits 0.
- [ ] `uv run mypy` exits 0.
- [ ] `uv run python -m pytest -q` reports 0 failures locally.
- [ ] `python -m pip install -e ".[dev,report,mcp,deck,tea]"` in a clean Python 3.12 virtualenv
      installs `mcp` 1.x (verify with `python -c "import importlib.metadata as m;
      print(m.version('mcp'))"` → a version string starting with `1.`).
- [ ] `python -c "from dss_grid.mcp_server import build_server; s = build_server(); print(type(s).__name__)"`
      prints `Server` without raising, in that same clean virtualenv.
- [ ] A CI run on `main` reports `success` for all seven jobs, and its run id is recorded in
      `activeContext.md`.

**Phase Risks**
- **RISK-01-01:** `uv lock` may pull unrelated transitive upgrades alongside the `mcp` bound,
  changing behavior beyond the intended fix. *Mitigation:* run `git diff uv.lock` before
  committing; if packages other than `mcp` and its direct transitive dependencies moved, re-run
  with `uv lock --upgrade-package mcp` to constrain the resolution, and re-run the full suite.
- **RISK-01-02:** The rewritten smart-inverter test could pass vacuously on both platforms (the
  disjunction is satisfiable trivially). *Mitigation:* the test must assert the returned dict's key
  set and non-negative delta in the returning branch, and PHASE-03 replaces this permissive test
  with a strict nonzero-delta assertion on `tests/fixtures/reactive/`. Record that hand-off in the
  test docstring so the temporary permissiveness is visible.
- **RISK-01-03:** Adding `tests/_golden.py` creates an importable module inside `tests/`; without
  `tests/__init__.py` the import may fail depending on rootdir resolution. *Mitigation:*
  `tests/__init__.py` already exists in this repository, so `from tests._golden import ...` resolves.
  Verify with `uv run python -c "import tests._golden"` before relying on it.

---

### PHASE-02 - Make Shipping Observable and Self-Checking (v1.22.0)

**Goal**
Produce the project's first GitHub Release, and add the mechanical checks that make it impossible
for the documentation to claim a release that did not happen. No analysis code changes in this
phase.

**Tasks**
- [x] TASK-02-01: Add `workflow_dispatch` to `.github/workflows/release.yml` so a release can be
      driven without pushing a tag.
- [x] TASK-02-02: Add a `version-tag` job to `.github/workflows/ci.yml` that fails when
      `pyproject.toml`'s `version` does not match the newest tag reachable from `HEAD`, with a
      documented escape hatch for in-development commits.
- [x] TASK-02-03: Add `scripts/check_version_tag.py` implementing that check, so it is runnable
      locally as well as in CI.
- [x] TASK-02-04: Switch `.github/dependabot.yml`'s `pip` ecosystem entry to `uv` so the lock file
      is actually kept current.
- [x] TASK-02-05: Merge the four open Dependabot GitHub Actions PRs (#1 `softprops/action-gh-release`
      2→3, #2 `astral-sh/setup-uv` 5→7, #3 `actions/setup-python` 5→7, #4 `actions/checkout` 4→7),
      one at a time, confirming CI stays green after each.
- [x] TASK-02-06: Add a `### Note on untagged versions` block to `CHANGELOG.md` recording DEC-002.
- [x] TASK-02-07: Bound `requires-python` to `">=3.11,<3.13"` in `pyproject.toml` (ASM-006).
- [x] TASK-02-08: Correct `README.md`'s Releases section so it describes what the pipeline actually
      does, including the one-tag-per-push rule.
- [x] TASK-02-09: Bump `pyproject.toml` to `1.22.0`, add the CHANGELOG entry, push, then push the
      tag `v1.22.0` **alone**, and confirm a `Release` workflow run appears and succeeds.
- [x] TASK-02-10: Push the tag `v1.21.1` (the PHASE-01 commit) **alone**, before `v1.22.0`, so the
      hotfix is the first published artifact and the one-tag-per-push rule is exercised twice.

**File Changes**
- `.github/workflows/release.yml` (modify): add `workflow_dispatch:` as a second key under `on:`
  alongside the existing `push: tags: ["v*"]`. Leave the `test` and `release` jobs and the
  `needs: test` dependency unchanged.
- `.github/workflows/ci.yml` (modify): append a new job `version-tag` after `docs`. It must
  `actions/checkout@v4` with `fetch-depth: 0` (tags are required), set up Python 3.12, and run
  `python scripts/check_version_tag.py`. Do **not** add it to any other job's `needs`. Leave the
  `test`, `test-locked`, `security`, and `docs` jobs unchanged apart from the action-version bumps
  landing via TASK-02-05.
- `scripts/check_version_tag.py` (create): standalone script, standard library only (no third-party
  imports, so it runs before any `pip install`). Reads `version` from `pyproject.toml` with
  `tomllib`, reads the newest tag reachable from `HEAD` with
  `git describe --tags --abbrev=0 --match "v*"`, and compares.
- `.github/dependabot.yml` (modify): change the first entry's `package-ecosystem: "pip"` to
  `package-ecosystem: "uv"`, keeping `directory: "/"` and `schedule: interval: "weekly"`. Leave the
  `github-actions` entry unchanged. Add a comment explaining that `pip` produced zero PRs because
  every specifier is an unbounded floor and it does not read `uv.lock`.
- `pyproject.toml` (modify): change `requires-python = ">=3.11"` to `requires-python = ">=3.11,<3.13"`.
  Bump `version` to `1.22.0`. Leave the classifiers list unchanged (it already names only 3.11 and
  3.12).
- `README.md` (modify): in the `### Releases` section, replace the current text with an accurate
  description: pushing a **single** `v*` tag triggers `release.yml`; pushing more than three tags
  in one push produces no workflow event, so tags must be pushed one at a time; `release` runs only
  after `test` passes; the workflow can also be driven manually via `workflow_dispatch`. Keep the
  existing `uv build` / `uv publish` manual-PyPI paragraph.
- `CHANGELOG.md` (modify): add the `## [1.22.0]` entry, and add a `### Note on untagged versions`
  block recording that 1.17.1 through 1.21.0 shipped in-tree without tags because their commits had
  failing CI, and that `v1.21.1` is the first tag whose release run can pass.
- `activeContext.md` (modify): update the `**CI:**` line with the newest run id, and add a
  `**Latest release:**` line naming the newest tag and its GitHub Release URL.

**Function Signatures**
- `read_pyproject_version(pyproject_path: pathlib.Path) -> str` — returns the `[project].version`
  string (for example `"1.22.0"`); raises `SystemExit(2)` with a message when the file or key is
  missing.
- `newest_reachable_tag() -> str | None` — returns the newest `v*` tag reachable from `HEAD` (for
  example `"v1.22.0"`), or `None` when `git describe` finds no matching tag.
- `main() -> int` — returns `0` when `f"v{read_pyproject_version(...)}" == newest_reachable_tag()`,
  or when the environment variable `DSS_GRID_ALLOW_UNTAGGED` is set to `1` (the in-development
  escape hatch); returns `1` and prints a message naming both values otherwise. The script's
  `if __name__ == "__main__":` block calls `raise SystemExit(main())`.

**Test Specs**
- `python scripts/check_version_tag.py` on a commit where `pyproject.toml` says `1.22.0` and
  `git describe --tags --abbrev=0 --match "v*"` returns `v1.22.0` → exit code `0`, no output.
- Same script where `pyproject.toml` says `1.22.0` and the newest reachable tag is `v1.21.1` →
  exit code `1`, stderr contains both `1.22.0` and `v1.21.1`.
- `DSS_GRID_ALLOW_UNTAGGED=1 python scripts/check_version_tag.py` in the mismatched case above →
  exit code `0`.
- Same script in a checkout with no `v*` tags at all → exit code `1`, stderr contains
  `no v* tag reachable`.
- Add `tests/test_version_tag_script.py` covering `read_pyproject_version` against a
  `tmp_path`-written minimal `pyproject.toml` containing `[project]\nversion = "9.9.9"\n` →
  returns `"9.9.9"`; and against a file with no `[project]` table → raises `SystemExit`.

**Dependencies**
- PHASE-01 (CON-004: `release: needs: test`, so a tag can only be pushed at a green commit).

**Exit Criteria**
- [ ] `gh api repos/tah-allotrope/dss-grid/releases --jq 'length'` returns a number `>= 1`.
- [ ] `gh release view v1.21.1 --json assets --jq '[.assets[].name]'` lists both a `.whl` and a
      `.tar.gz`.
- [ ] `gh run list --workflow=Release --limit 5` shows at least two runs, both `success`.
- [ ] `git ls-remote --tags origin | grep -c 'refs/tags/v1.22.0$'` returns `1`.
- [ ] `python scripts/check_version_tag.py` exits `0` at the `v1.22.0` commit.
- [ ] `gh pr list --state open` returns no Dependabot GitHub Actions PRs.
- [ ] CI on `main` reports `success` for all eight jobs (the original seven plus `version-tag`).

**Phase Risks**
- **RISK-02-01:** The `version-tag` job will fail on every ordinary development commit, because
  `pyproject.toml` is bumped in the same commit as the CHANGELOG but the tag lands afterwards.
  *Mitigation:* the `DSS_GRID_ALLOW_UNTAGGED` escape hatch exists for exactly this. Set it as a
  repository-level Actions variable when working on a release branch, or accept that the job is
  red between the bump commit and the tag push and green afterwards. Document the chosen behavior
  in the job's YAML comment so the next reader is not surprised.
- **RISK-02-02:** Dependabot's `uv` ecosystem may open a large first batch of PRs (every locked
  package at once). *Mitigation:* merge them in small groups, running the full suite after each
  group; do not merge a lock bump that has not had `uv run python -m pytest -q` run against it.
- **RISK-02-03:** `actions/checkout@v7` and `actions/setup-python@v7` are major bumps and may
  change defaults. *Mitigation:* TASK-02-05 merges them one at a time and confirms CI green after
  each; revert the single offending PR rather than the batch if one breaks.
- **RISK-02-04:** `git describe --tags --abbrev=0` fails in a shallow clone. *Mitigation:* the
  `version-tag` job must set `fetch-depth: 0`; the script must print a clear message rather than a
  traceback when `git describe` exits non-zero.

---

### PHASE-03 - Make Feature Deltas Falsifiable (v1.23.0)

**Goal**
Add the fixtures on which each delta-producing feature can actually move, and a matrix test that
fails when any of them cannot. Replace the report tests that currently prove only that a
hand-written dict renders.

**Tasks**
- [x] TASK-03-01: Create `tests/fixtures/regulated/Master.dss` — a feeder with a step regulator and
      a `RegControl`, tuned so `controls_comparison` reports a nonzero `delta_sg` or `delta_of`.
- [x] TASK-03-02: Create `tests/fixtures/branched/Master.dss` — a feeder with two laterals of
      different length off `mid`, so per-bus hosting capacity is non-uniform.
- [x] TASK-03-03: Create `tests/fixtures/reactive/Master.dss` — an X/R-dominated feeder on which a
      volt-var `InvControl` can actually arrest the voltage rise, so `smart_inverter_comparison`
      reports a nonzero `delta_sg`.
- [x] TASK-03-04: Tune all three fixtures against the engine using the measurement commands below,
      and record the measured numbers in `tests/fixtures/README.md`.
- [x] TASK-03-05: Create `tests/test_feature_efficacy_matrix.py` — the parameterized test asserting
      every delta-producing feature moves on its fixture.
- [x] TASK-03-06: Make `controls_comparison` short-circuit the second sweep when no control devices
      are present, and report that fact explicitly.
- [x] TASK-03-07: Propagate the new `controls_detected` field through the CSV writer and the study
      report.
- [x] TASK-03-08: Replace the fabricated-literal controls tests with tests fed by a real
      `controls_comparison()` result on `tests/fixtures/regulated/`.
- [x] TASK-03-09: Tighten the PHASE-01 smart-inverter test to a strict nonzero-delta assertion on
      `tests/fixtures/reactive/`, keeping the `weak`-feeder case as the documented
      R·P-driven counter-example.
- [ ] TASK-03-10: Bump to `1.23.0`, add the CHANGELOG entry, push, verify CI green, push the tag
      `v1.23.0` alone.

**File Changes**
- `tests/fixtures/regulated/Master.dss` (create): starting point, to be tuned per ASM-003 —
  ```
  ! Regulated 22 kV feeder — the only fixture with a voltage-regulating device.
  ! Exists so `dss-grid controls` has something to switch off. See tests/fixtures/README.md.
  Clear
  Set DefaultBaseFrequency=50

  New Circuit.regulated basekv=22 pu=1.0 phases=3 bus1=src MVAsc3=150 MVAsc1=150 x1r1=4 x0r0=4

  ! Step regulator between the source and the long line.
  New Transformer.reg phases=3 windings=2 buses=[src, reg_out] conns=[wye, wye] kvs=[22, 22] kvas=[5000, 5000] xhl=1 %loadloss=0.01
  New RegControl.reg1 transformer=reg winding=2 vreg=125 band=2 ptratio=100 delay=1

  New Line.l1 bus1=reg_out bus2=mid phases=3 R1=0.80 X1=0.60 C1=3.0 length=12 units=km normamps=400
  New Transformer.t1 phases=3 windings=2 buses=[mid, lv] conns=[wye, wye] kvs=[22, 0.4] kvas=[2500, 2500] xhl=6 %loadloss=1

  New Load.load1 phases=3 bus1=lv conn=wye kv=0.4 kw=300 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2
  New Load.load2 phases=3 bus1=mid conn=wye kv=22 kw=500 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2

  Set Voltagebases=[22, 0.4]
  Calcvoltagebases
  ```
  Tuning knobs, in the order to try them: `vreg` (regulator setpoint on a 120 V base — `ptratio=100`
  maps the 22 kV L-L / 12.7 kV L-N winding to ~127 V, so `vreg=125` targets ~0.984 p.u.), `band`,
  `Line.l1` `R1`/`length`, and `load2` `kw`.
- `tests/fixtures/branched/Master.dss` (create): two laterals of unequal length off `mid`, so the
  far lateral's bus has strictly lower hosting capacity than the near one —
  ```
  ! Branched 22 kV feeder — two laterals of unequal length off a common node.
  ! The only fixture on which per-bus hosting capacity is non-uniform.
  Clear
  Set DefaultBaseFrequency=50

  New Circuit.branched basekv=22 pu=1.0 phases=3 bus1=src MVAsc3=150 MVAsc1=150 x1r1=4 x0r0=4

  New Line.trunk  bus1=src bus2=mid   phases=3 R1=0.30 X1=0.40 C1=3.0 length=3  units=km normamps=400
  New Line.lat_a  bus1=mid bus2=end_a phases=3 R1=0.80 X1=0.60 C1=3.0 length=2  units=km normamps=200
  New Line.lat_b  bus1=mid bus2=end_b phases=3 R1=0.80 X1=0.60 C1=3.0 length=12 units=km normamps=200

  New Transformer.t_a phases=3 windings=2 buses=[end_a, lv_a] conns=[wye, wye] kvs=[22, 0.4] kvas=[1000, 1000] xhl=6 %loadloss=1
  New Transformer.t_b phases=3 windings=2 buses=[end_b, lv_b] conns=[wye, wye] kvs=[22, 0.4] kvas=[1000, 1000] xhl=6 %loadloss=1

  New Load.load_a phases=3 bus1=lv_a conn=wye kv=0.4 kw=250 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2
  New Load.load_b phases=3 bus1=lv_b conn=wye kv=0.4 kw=250 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2

  Set Voltagebases=[22, 0.4]
  Calcvoltagebases
  ```
- `tests/fixtures/reactive/Master.dss` (create): the X/R-dominated counterpart to `weak` — same
  shape as `weak`'s `Master.dss` but with `Line.l1` set to `R1=0.15 X1=1.20` (X/R = 8) instead of
  `R1=1.10 X1=0.60`, so reactive-power absorption can move the voltage. Tune `length`, `R1`, `X1`,
  and the PV `Pmpp` until `smart_inverter_comparison(..., mode="volt-var")` returns a nonzero
  `delta_sg` without raising.
- `tests/fixtures/README.md` (modify): add one section per new fixture, each stating what the
  fixture exists to make falsifiable, the tuning that was performed, and the **measured** numbers
  (for `regulated/`: `hc_with_controls_sg`, `hc_without_controls_sg`, `delta_sg`; for `branched/`:
  the per-bus HC values from `locational_hosting_capacity`; for `reactive/`: `hc_plain_sg`,
  `hc_smart_sg`, `delta_sg`). Leave the existing `weak`/`constrained`/`lossy` sections unchanged.
- `tests/test_feature_efficacy_matrix.py` (create): the new matrix test. Mark every case
  `@pytest.mark.slow` and guard the module with `pytest.importorskip("opendssdirect")`.
- `src/dss_grid/hosting_capacity.py` (modify): in `controls_comparison`, detect control devices
  **before** running either sweep and short-circuit when there are none. Concretely: load the
  circuit once (`_load_dss()`, `Clear`, `Redirect`, `Solve`), call `checks.controls_present(dss)`,
  and if neither `regulator` nor `capacitor` is present, run **one** sweep with
  `control_mode="default"`, set the `without_controls` metrics equal to the `with_controls` ones,
  set both deltas to `0.0`, and set the new key `"controls_detected": False`. When at least one
  device is present, keep the existing two-sweep behavior and set `"controls_detected": True`.
  Add `"controls_detected"` to the returned dict in both branches. Do not change the other eight
  keys, their names, or their types. Update the docstring to state the short-circuit.
- `src/dss_grid/reporting/csv.py` (modify): in `write_controls_comparison_csv`, add a
  `"Controls detected"` row rendering `result["controls_detected"]` via `str()`, placed
  immediately before the existing `"Regulator present"` row. Use
  `result.get("controls_detected", ...)` derived from the two presence flags so a pre-existing
  CSV-less caller does not crash: `result.get("controls_detected", bool(result["regulator_present"]) or bool(result["capacitor_present"]))`.
- `src/dss_grid/reporting/study.py` (modify): in the controls section (the block that builds
  `controls_row` from `data.get("controls")`), read the new `Controls detected` row when present
  and, when it is `False`, render the sentence
  `"No voltage-regulating devices were detected on this feeder, so the controls-on and controls-off
  cases are identical by construction."` instead of presenting the zero deltas as a measurement.
  Leave the existing rows and their labels unchanged.
- `tests/test_plan3_phase5_controls.py` (modify): rewrite `test_write_controls_comparison_csv` and
  `test_study_report_with_controls_csv` per the Test Specs below. Keep
  `test_controls_present_detects_mini_has_no_controls` and
  `test_controls_comparison_returns_keys` (adding `"controls_detected"` to the asserted key set).
  Rename `test_controls_comparison_no_controls_delta_zero` to
  `test_controls_comparison_short_circuits_when_no_devices` and extend it per the Test Specs.
- `tests/test_criteria_binding_matrix.py` (modify): change
  `test_smart_inverter_uplift_is_nonzero_on_weak_feeder` to run against
  `tests/fixtures/reactive/Master.dss` with a strict `result["delta_sg"] > 0.0` assertion, and
  rename it `test_smart_inverter_uplift_is_nonzero_on_reactive_feeder`. Keep a second test,
  `test_smart_inverter_uplift_is_not_fabricated_on_resistive_feeder`, holding the PHASE-01
  disjunction against `weak` as the documented counter-example.
- `pyproject.toml` (modify): bump `version` to `1.23.0`.
- `CHANGELOG.md` (modify): add the `## [1.23.0]` entry.
- `activeContext.md` (modify): update the `**CI:**`, `**Suite status:**`, and
  `**Latest release:**` lines; add a bullet describing the three new fixtures and the feature matrix.

**Function Signatures**
- `controls_comparison(master_file: Path, penetrations_pct: list[float] | None = None) -> dict[str, Any]`
  — unchanged signature; the returned dict gains one key, `"controls_detected": bool`, alongside
  the existing `hc_with_controls_sg`, `hc_without_controls_sg`, `hc_with_controls_of`,
  `hc_without_controls_of`, `delta_sg`, `delta_of`, `regulator_present`, `capacitor_present`.
- `FEATURE_EFFICACY_CASES: tuple[FeatureCase, ...]` (in `tests/test_feature_efficacy_matrix.py`) —
  module-level tuple of cases, each a frozen dataclass
  `FeatureCase(name: str, fixture: Path, run: Callable[[Path], float], min_abs_delta: float)`
  where `run` returns the single float the feature must move and `min_abs_delta` is the smallest
  magnitude that counts as movement.
- `test_every_feature_moves_its_own_number(case: FeatureCase) -> None` — parameterized over
  `FEATURE_EFFICACY_CASES` with `ids=[c.name for c in FEATURE_EFFICACY_CASES]`; asserts
  `abs(case.run(case.fixture)) >= case.min_abs_delta`.

**Test Specs**
- `controls_comparison(Path("tests/fixtures/mini/Master.dss"))` →
  `result["controls_detected"] is False`, `result["regulator_present"] is False`,
  `result["capacitor_present"] is False`, `result["delta_sg"] == 0.0`, `result["delta_of"] == 0.0`,
  and `result["hc_with_controls_sg"] == result["hc_without_controls_sg"]`.
- `controls_comparison` on `mini` must issue **strictly fewer** OpenDSS `Solve` commands than the
  pre-change implementation. Assert this by monkeypatching `dss_grid.solver._command` with a
  counting wrapper (the repository already has `tests/conftest.py::FakeTextCommand` recording
  command strings, and `tests/test_engine_session.py` establishes the solve-counting idiom) and
  asserting the count is at most 60% of the two-sweep count. Record both measured counts in the
  test docstring.
- `controls_comparison(Path("tests/fixtures/regulated/Master.dss"))` →
  `result["controls_detected"] is True`, `result["regulator_present"] is True`, and
  `abs(result["delta_sg"]) > 0.0 or abs(result["delta_of"]) > 0.0`. Replace the disjunction with the
  specific measured field and value once TASK-03-04 has tuned the fixture.
- `smart_inverter_comparison(Path("tests/fixtures/reactive/Master.dss"), penetrations_pct=[0.0, 100.0, 200.0], mode="volt-var")`
  → returns a dict with `result["delta_sg"] > 0.0` and does not raise.
- `locational_hosting_capacity(Path("tests/fixtures/branched/Master.dss"))` → returns a list of
  `LocationalHCResult` of length `>= 2`, and the set of their `hc_kw` (or equivalent HC field)
  values has cardinality `>= 2` — i.e. per-bus hosting capacity is **not** uniform. Additionally
  assert the far lateral's bus (`end_b`) has strictly lower HC than the near one (`end_a`).
- `write_controls_comparison_csv(tmp_path, controls_comparison(Path("tests/fixtures/regulated/Master.dss")))`
  → writes `tmp_path/"controls_comparison.csv"`; its text contains
  `"HC with controls (ICA-SG %)"`, `"Controls detected"`, `"Regulator present"`, and the literal
  `True` on the `Regulator present` row. **No hand-written result dict** may appear in this test.
- `write_study_report(run_dir)` where `run_dir` contains a `controls_comparison.csv` produced from
  the `regulated` fixture → the rendered markdown contains `"Voltage-Control Comparison"` and does
  **not** contain the no-devices sentence.
- `write_study_report(run_dir)` where `run_dir` contains a `controls_comparison.csv` produced from
  `mini` → the rendered markdown contains
  `"No voltage-regulating devices were detected on this feeder"`.
- Every existing test in `tests/test_criteria_binding_matrix.py`, `tests/test_golden_mini_feeder.py`,
  and `tests/test_plan2_phase4_map.py` continues to pass unchanged — the new fixtures are additive
  and no existing golden literal may move.

**Dependencies**
- PHASE-02 (so the version↔tag gate and the release path are in place before new work lands).
- `opendssdirect` `RegControl` and `InvControl` support — already present in the pinned
  `opendssdirect.py>=0.9.4`.

**Exit Criteria**
- [ ] `uv run python -m pytest tests/test_feature_efficacy_matrix.py -v` passes, with at least four
      cases (`controls`, `smart_inverter`, `locational_spread`, `sensitivity`) and no case skipped.
- [ ] `grep -rl 'RegControl' tests/fixtures/` returns `tests/fixtures/regulated/Master.dss`.
- [ ] `grep -c 'regulator_present.*True' tests/test_plan3_phase5_controls.py` returns `0` — no
      fabricated `True` literal remains in that file.
- [ ] `uv run python -m pytest -q` reports 0 failures, and the test count has increased relative to
      the PHASE-02 baseline recorded in `activeContext.md`.
- [ ] `tests/fixtures/README.md` contains a measured `delta_sg` (or `delta_of`) value for
      `regulated/` and a measured `delta_sg` for `reactive/`.
- [ ] `uv run ruff check src tests` and `uv run mypy` both exit 0.
- [ ] CI green on `main`; `v1.23.0` tagged and released.

**Phase Risks**
- **RISK-03-01:** Tuning a regulator to produce a nonzero HC delta may take several iterations, and
  the delta may prove sensitive to solver convergence. *Mitigation:* budget the design time
  explicitly (ASM-003), tune with the measurement command in `## Verification Strategy`
  (`MANUAL-002`), and fall back to ASM-004's `xfail(strict=True)` rather than weakening the
  assertion. Prefer a delta driven by a **discrete** ladder step (HC moving from one swept level to
  the next) over a small continuous difference — the ladder makes the assertion robust.
- **RISK-03-02:** `RegControl` interacts with OpenDSS control iterations and can produce
  `Max Control Iterations Exceeded`, the same failure mode `weak` exhibits with volt-var.
  *Mitigation:* keep `band` wide (2 V or more on the 120 V base) and `delay` at 1; if the sweep
  fails to converge, widen the band before changing anything else.
- **RISK-03-03:** Adding `controls_detected` to the returned dict could break an unseen consumer.
  *Mitigation:* `grep -rn 'controls_comparison\|controls_comparison.csv' src/ tests/` before
  changing, and confirm the three consumers are `cli.py::controls`,
  `reporting/csv.py::write_controls_comparison_csv`, and `reporting/study.py`. The change is purely
  additive to the dict; no existing key is removed or retyped.
- **RISK-03-04:** The branched fixture increases `locational_hosting_capacity` runtime, which fans
  out one process per candidate bus. *Mitigation:* keep the fixture to at most six candidate buses
  and mark the locational case `@pytest.mark.slow`.

---

### PHASE-04 - One Registry for Every Criteria Set, and CLI Smoke Coverage (v1.24.0)

**Goal**
Make every criteria-evaluating path derive its criteria set from `src/dss_grid/criteria.py` and
declare that set in its output, and raise `cli.py`'s coverage from 40% by exercising all 22
commands' happy paths.

**Tasks**
- [x] TASK-04-01: Move `STOCHASTIC_CRITERIA` from `src/dss_grid/hosting_capacity.py` into
      `src/dss_grid/criteria.py` and add `QSTS_CRITERIA` beside it, both as tuples of keys into
      `CRITERIA` validated at import time.
- [x] TASK-04-02: Re-export `STOCHASTIC_CRITERIA` from `hosting_capacity.py` so existing importers
      keep working.
- [x] TASK-04-03: Derive `solve_timeseries`'s criteria evaluation from `QSTS_CRITERIA` instead of
      the inline four-check sequence, and include reverse flow in the reported violation count.
- [x] TASK-04-04: Record `criteria_evaluated` for the QSTS path in run provenance and in a
      `timeseries.json` result envelope, mirroring the stochastic path exactly.
- [x] TASK-04-05: Render the QSTS criteria set in the study report and fix the report's violation
      count to include reverse flow.
- [x] TASK-04-06: Add `tests/test_cli_smoke.py` with one happy-path `CliRunner` invocation per
      registered command (22 total).
- [x] TASK-04-07: Re-measure coverage and raise `--cov-fail-under` per ASM-005.
- [ ] TASK-04-08: Bump to `1.24.0`, add the CHANGELOG entry, push, verify CI green, tag `v1.24.0`
      alone.

**File Changes**
- `src/dss_grid/criteria.py` (modify): after the `_BY_KEY` definition, add two module constants and
  one validator. `STOCHASTIC_CRITERIA` and `QSTS_CRITERIA` are both
  `("overvoltage", "undervoltage", "xfmr_overload", "line_overload", "reverse_flow")`. Add a
  module-level loop that raises `KeyError` at import time if any entry is not in `_BY_KEY`, so a
  typo cannot ship. Move the existing explanatory docstring for `STOCHASTIC_CRITERIA` from
  `hosting_capacity.py` verbatim, and write an equivalent one for `QSTS_CRITERIA` stating that the
  QSTS path excludes protection (needs a fault study per step), flicker (needs a DER-off re-solve
  per step), and losses (needs a per-step zero-PV baseline). **Do not add any import that pulls in
  `opendssdirect` or `pandas`** (CON-001).
- `src/dss_grid/hosting_capacity.py` (modify): delete the `STOCHASTIC_CRITERIA` definition (lines
  around 17–29) and replace it with `from dss_grid.criteria import STOCHASTIC_CRITERIA` folded into
  the existing `from dss_grid import criteria` import, plus an
  `__all__`-style re-export comment so `from dss_grid.hosting_capacity import STOCHASTIC_CRITERIA`
  keeps resolving. Change nothing else in this file.
- `src/dss_grid/solver.py` (modify): in `solve_timeseries`, replace the four hardcoded check calls
  with a loop driven by `criteria.QSTS_CRITERIA` that populates the same `TimeseriesResult` fields.
  Keep `TimeseriesResult`'s field names and order exactly as they are — `reporting/csv.py`,
  `reporting/study.py`, and `cli.py` all read them by name. Add a module-level
  `from dss_grid import criteria` import (safe: `criteria.py` imports nothing heavy).
- `src/dss_grid/cli.py` (modify): in the `timeseries` command, add
  `"criteria_evaluated": list(criteria.QSTS_CRITERIA)` to the `config` dict passed to
  `write_run_provenance`, and add a
  `dump_result_json(output_dir, "timeseries", {"steps": [asdict(r) for r in results], "criteria_evaluated": list(criteria.QSTS_CRITERIA)})`
  call immediately after `write_timeseries_csv`. This mirrors the `stochastic` command exactly
  (which writes `criteria_evaluated` into `config` and calls `dump_result_json(..., "stochastic", ...)`).
  Add the `Reverse flow` column to the rich table's `Violations` total. Leave every other command
  unchanged in this task.
- `src/dss_grid/reporting/study.py` (modify): in the QSTS block, add
  `+ (1 if row.get("Reverse flow") else 0)` to the per-step `violations` sum, and append to
  `timeseries_text` the sentence
  `f"Criteria evaluated per step: {', '.join(sorted(qsts_criteria))}."` where `qsts_criteria` is
  read from the run's `manifest.json` `config.criteria_evaluated` when present, falling back to the
  literal `criteria.QSTS_CRITERIA` when absent (a run directory produced before this version).
  Mirror the existing stochastic rendering at lines ~474–486.
- `tests/test_cli_smoke.py` (create): one test per registered command. Guard the module with
  `pytest.importorskip("opendssdirect")`; mark the engine-touching cases `@pytest.mark.slow`.
- `.github/workflows/ci.yml` (modify): update `--cov-fail-under=80` to the re-measured value per
  ASM-005, and update the surrounding comment with the new measurement date and value.
- `pyproject.toml` (modify): bump `version` to `1.24.0`.
- `CHANGELOG.md`, `activeContext.md` (modify): the standard per-phase updates.

**Function Signatures**
- `criteria.STOCHASTIC_CRITERIA: tuple[str, ...]` — the exact criteria keys the Monte-Carlo
  PV-siting path evaluates per trial.
- `criteria.QSTS_CRITERIA: tuple[str, ...]` — the exact criteria keys the quasi-static time-series
  path evaluates per step.
- `criteria.validate_subset(keys: Sequence[str]) -> tuple[str, ...]` — returns `tuple(keys)` when
  every entry is a key in `CRITERIA`; raises `KeyError` naming the first unknown key otherwise.
  Called at import time on both constants.
- `solve_timeseries(master_file: Path, n_steps: int = 24, *, penetration_pct: float = 100.0, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, dss: Any | None = None, load_shape: list[float] | None = None, pv_shape: list[float] | None = None) -> list[TimeseriesResult]`
  — signature unchanged; the per-step evaluation is now derived from `criteria.QSTS_CRITERIA`.

**Test Specs**
- `from dss_grid.criteria import QSTS_CRITERIA, STOCHASTIC_CRITERIA` →
  both equal `("overvoltage", "undervoltage", "xfmr_overload", "line_overload", "reverse_flow")`.
- `criteria.validate_subset(("overvoltage", "nope"))` → raises `KeyError` whose message contains
  `"nope"`.
- `from dss_grid.hosting_capacity import STOCHASTIC_CRITERIA` → still resolves and is the same
  object as `dss_grid.criteria.STOCHASTIC_CRITERIA` (backward-compatibility re-export).
- Import-isolation check: in a subprocess with no prior imports,
  `python -c "import dss_grid.criteria, sys; assert 'opendssdirect' not in sys.modules and 'pandas' not in sys.modules"`
  → exits 0. This pins CON-001.
- `dss-grid timeseries tests/fixtures/mini/Master.dss --n-steps 4 --output-dir <tmp>` →
  `<tmp>/manifest.json` parses as JSON and its `config.criteria_evaluated` equals the five QSTS
  keys; `<tmp>/timeseries.json` exists and its `criteria_evaluated` matches;
  `<tmp>/timeseries.csv` has exactly 4 data rows plus a header.
- `solve_timeseries(Path("tests/fixtures/mini/Master.dss"), n_steps=4)` → returns a list of 4
  `TimeseriesResult`; every field name present before this phase is still present; all values are
  unchanged from a pre-change run of the same call (capture a golden list once and compare with
  `assert_hcsamples_match`-style field-kind-aware comparison — reuse `tests/_golden.py` by adding a
  `assert_timeseries_match` helper with the same discrete/continuous split:
  discrete = `{"step", "converged", "n_overvoltages", "n_undervoltages", "n_xfmr_overloads",
  "n_line_overloads", "reverse_flow"}`, continuous = `{"hour", "min_pu_voltage", "max_pu_voltage",
  "total_power_kw", "losses_kw", "pct_losses"}`).
- `write_study_report(run_dir)` where the run's `manifest.json` has
  `config.criteria_evaluated = [...]` → the markdown contains
  `"Criteria evaluated per step: line_overload, overvoltage, reverse_flow, undervoltage, xfmr_overload."`
  (alphabetically sorted).
- CLI smoke tests — one per command, each asserting `result.exit_code == 0` and that the expected
  primary output file exists. Use these exact invocations against
  `tests/fixtures/mini/Master.dss` (written `MINI` below) and `tmp_path` output dirs:

  | Command | Invocation arguments |
  |---|---|
  | `discover` | `["discover", "tests/fixtures"]` |
  | `batch` | `["batch", "tests/fixtures/mini", "--output-dir", str(tmp)]` |
  | `solve` | `["solve", MINI, "--output-dir", str(tmp)]` |
  | `crosscheck` | `["crosscheck", MINI]` |
  | `hca` | `["hca", MINI, "--sweep", "0,50", "--output-dir", str(tmp)]` |
  | `hca-map` | `["hca-map", "tests/fixtures/mini", "--output-dir", str(tmp), "--workers", "1"]` |
  | `controls` | `["controls", MINI, "--output-dir", str(tmp)]` |
  | `sensitivity` | `["sensitivity", MINI, "--output-dir", str(tmp)]` |
  | `timeseries` | `["timeseries", MINI, "--n-steps", "4", "--output-dir", str(tmp)]` |
  | `protection` | `["protection", MINI, "--sweep", "0,50", "--output-dir", str(tmp)]` |
  | `smart-inverter` | `["smart-inverter", MINI, "--mode", "volt-var", "--output-dir", str(tmp)]` |
  | `stochastic` | `["stochastic", MINI, "--sweep", "0,50", "--n-trials", "2", "--seed", "0", "--output-dir", str(tmp), "--cache-dir", str(tmp / "cache")]` |
  | `private-wire` | `["private-wire", MINI, "--poc", "mid", "--distance-km", "5", "--remote-pv-kw", "500", "--output-dir", str(tmp)]` |
  | `tea` | `["tea", MINI, "--scenario", "all", "--output-dir", str(tmp)]` |
  | `study` | `["study", "examples/study.yaml"]` |
  | `report` | `["report", str(run_dir_from_a_prior_hca_invocation)]` |
  | `charts` | `["charts", str(run_dir_from_a_prior_hca_invocation)]` |
  | `validate` | `["validate", MINI, str(partner_dir_built_from_a_prior_solve), "--output-dir", str(tmp)]` |
  | `agent` | `["agent", "compare feeders", "--root", "tests/fixtures/mini", "--output-dir", str(tmp)]` |
  | `mcp` | **not invoked** — assert `runner.invoke(app, ["mcp", "--help"]).exit_code == 0` instead; starting a stdio server in a test would block. |
  | `runs list` | `["runs", "list", str(tmp_runs_root)]` |
  | `runs diff` | `["runs", "diff", str(run_a), str(run_b)]` |

  For `validate`, build the "partner" directory by first running `solve` into a temp dir and using
  that same directory as the partner snapshot — the comparison then trivially agrees, which is the
  correct smoke-level assertion (exit code 0 and `validation.json` written), not a fidelity claim.
  For `report`/`charts`/`runs diff`, order the tests so the producing command runs first within the
  same test function rather than relying on cross-test state.
- Every smoke test must additionally assert that the command's `--output-dir` contains a
  `manifest.json`, except for `discover`, `crosscheck`, `mcp`, `runs list`, and `runs diff`, which
  do not take an `--output-dir`.

**Dependencies**
- PHASE-03 (the new fixtures must exist before coverage is re-measured, so the floor is set against
  the final test set).
- `typer.testing.CliRunner` — already available via the `typer>=0.12` runtime dependency.

**Exit Criteria**
- [ ] `uv run python -c "import dss_grid.criteria as c; print(c.QSTS_CRITERIA, c.STOCHASTIC_CRITERIA)"`
      prints the two five-element tuples.
- [ ] `uv run python -c "import dss_grid.criteria, sys; assert 'opendssdirect' not in sys.modules; assert 'pandas' not in sys.modules; print('ok')"`
      prints `ok`.
- [ ] `uv run python -m pytest tests/test_cli_smoke.py -q` passes with 22 tests.
- [ ] `uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=80`
      shows `src/dss_grid/cli.py` at **60% or higher**.
- [ ] `.github/workflows/ci.yml`'s `--cov-fail-under` value equals the ASM-005 formula applied to
      the freshly measured TOTAL, and the comment above it records the measurement.
- [ ] A `timeseries` run directory contains `manifest.json` with `config.criteria_evaluated` and a
      `timeseries.json` with the same list.
- [ ] `uv run ruff check src tests` and `uv run mypy` both exit 0.
- [ ] CI green on `main`; `v1.24.0` tagged and released.

**Phase Risks**
- **RISK-04-01:** Adding `from dss_grid import criteria` to `solver.py` could create an import
  cycle (`criteria` must not import anything that imports `solver`). *Mitigation:* `criteria.py`
  imports only `collections.abc`, `dataclasses`, and `typing` today; keep it that way (CON-001) and
  verify with the subprocess import-isolation check in the Test Specs.
- **RISK-04-02:** The CLI smoke tests will add meaningful runtime to the suite (the local baseline
  is 197 s). *Mitigation:* use the smallest viable arguments (`--sweep 0,50`, `--n-steps 4`,
  `--n-trials 2`, `--workers 1`), mark the engine-touching cases `@pytest.mark.slow`, and confirm
  the full-suite wall time stays under 6 minutes; if it does not, move the three slowest cases
  behind `slow` and note the deselect command in `activeContext.md`.
- **RISK-04-03:** `dss-grid study examples/study.yaml` writes into whatever `output_dir` the YAML
  names, which may be a repo-relative path and would pollute the working tree during tests.
  *Mitigation:* copy `examples/study.yaml` into `tmp_path`, rewrite its output path to a `tmp_path`
  subdirectory before invoking, and pass the copy's path. Assert the original file is unmodified.
- **RISK-04-04:** Changing the QSTS violation count to include reverse flow will change the
  `n_violating_steps` number rendered in existing study reports. *Mitigation:* this is a
  correctness fix, not a regression — state it explicitly under `### Changed` in the CHANGELOG, and
  check whether any committed report fixture or test asserts the old count
  (`grep -rn "steps recorded at least one violation" tests/`) before changing it.

---

### PHASE-05 - `DssSession` Becomes the Only Door Into the Engine (v1.25.0)

**Goal**
Port the remaining 19 direct `_load_dss()` call sites to `DssSession` so the process-wide lock
actually provides mutual exclusion, then add a test that prevents new direct entries from being
added. Pure refactor: no analysis value may change.

**Tasks**
- [x] TASK-05-01: Capture a pre-refactor golden for every engine-touching public entry point that
      does not already have one, so the refactor is provably value-preserving.
- [x] TASK-05-02: Port `src/dss_grid/solver.py`'s four call sites (`solve_snapshot`,
      `analyze_snapshot`, `fault_study`, `solve_timeseries`) to `DssSession` first, since every
      other module calls through them.
- [x] TASK-05-03: Port `src/dss_grid/hosting_capacity.py`'s twelve remaining call sites.
- [x] TASK-05-04: Port `src/dss_grid/crosscheck.py`, `src/dss_grid/private_wire.py:345`, and
      `src/dss_grid/studies.py:240`.
- [x] TASK-05-05: Add an enforcement test that fails when any module other than
      `src/dss_grid/engine.py` calls `_load_dss()`.
- [x] TASK-05-06: Extend `SolveCache` to the locational hosting-capacity path now that every solve
      goes through one door, and measure the reduction in `Solve` commands.
- [x] TASK-05-07: Update `src/dss_grid/engine.py`'s and `src/dss_grid/solver.py`'s module
      docstrings to state that the lock is now complete rather than advisory.
- [x] TASK-05-08: Bump to `1.25.0`, add the CHANGELOG entry, push, verify CI green, tag `v1.25.0`
      alone.

**File Changes**
- `tests/fixtures/golden/` (create files): one golden JSON per newly-covered entry point, named
  `<function>_<fixture>_pre_port.json` — at minimum
  `exact_hc_branched_pre_port.json`, `locational_branched_pre_port.json`,
  `controls_regulated_pre_port.json`, `load_sweep_mini_pre_port.json`,
  `crosscheck_mini_pre_port.json`, `timeseries_mini_pre_port.json`. Generate them **before** any
  source change, on the current code, and commit them in the first commit of this phase.
- `src/dss_grid/solver.py` (modify): replace `dss = _load_dss()` at lines ~93, ~164, ~245, and ~302
  with `with DssSession() as session: dss = session.raw()` (or the equivalent session method where
  one already exists — `session.load()` covers the `Clear`/`Redirect` pair). Keep every function's
  public signature, including the optional `dss: Any | None = None` parameter, so callers that pass
  an existing handle continue to work; when `dss` is supplied, do **not** open a new session (the
  caller already owns one) — the re-entrant lock makes a nested session safe, but avoiding the
  nesting keeps the call graph legible. Do not change any returned value.
- `src/dss_grid/hosting_capacity.py` (modify): port the twelve `_load_dss()` call sites at
  approximately lines 393, 692, 747, 773, 792, 820, 873, 1099, 1197, 1253, 1256, and 1327. The
  functions involved are `protection_report`, `_coarse_scan`'s inner solver,
  `exact_hosting_capacity`, `_evaluate_bus_pv` helpers, `candidate_buses`, `_locational_hc_one`,
  `_stochastic_trial_violation_free`'s helper, `load_sweep`, `load_hosting_capacity`, and
  `controls_comparison`. `_locational_hc_one` runs inside a `ProcessPoolExecutor` child — a
  `DssSession` there is correct and cheap (the lock is per-process). Do not change any returned
  value or any function signature.
- `src/dss_grid/crosscheck.py` (modify): port line ~188.
- `src/dss_grid/private_wire.py` (modify): port line ~345. Leave the existing `DssSession` usage at
  line ~269 unchanged.
- `src/dss_grid/studies.py` (modify): port line ~240.
- `tests/test_engine_ownership.py` (create): the enforcement test. It reads every `.py` file under
  `src/dss_grid/` **including `solver.py`** and excluding only `src/dss_grid/engine.py`, parses each
  with `ast`, and fails when it finds a `Call` node whose `func` is a `Name` with
  `id == "_load_dss"`. A `FunctionDef` named `_load_dss` is not a `Call`, so `solver.py`'s
  definition site passes the scan unmodified — the assertion is that the *call* count in every
  scanned file is `0`.
- `src/dss_grid/solve_cache.py` (modify): no schema change is required if the locational path's key
  already covers `(model input hashes, bus, level, bounds)`. If the key must gain a field, bump
  `CACHE_SCHEMA` from `"3"` to `"4"` and add a test mirroring
  `tests/test_engine_session.py::test_cache_schema_bump_invalidates_old_entries`.
- `src/dss_grid/engine.py` (modify): update the module docstring — replace the sentence describing
  the lock as the enforcement point with one stating that, as of v1.25.0, every engine entry in
  `src/dss_grid/` goes through `DssSession` and this is enforced by
  `tests/test_engine_ownership.py`.
- `src/dss_grid/solver.py` (modify, docstring only): update the module docstring's pointer to
  `DssSession` to match.
- `pyproject.toml`, `CHANGELOG.md`, `activeContext.md` (modify): the standard per-phase updates.

**Function Signatures**
- No public interface changes. Every ported function keeps its existing name, parameters, defaults,
  and return type. The only new symbols are in tests:
- `_load_dss_call_sites(source: str) -> list[int]` (in `tests/test_engine_ownership.py`) — returns
  the 1-based line numbers of every `_load_dss(...)` call in the given Python source, using `ast`.
- `assert_timeseries_match(actual: list[dict[str, Any]], expected: list[dict[str, Any]], *, rel: float = 1e-9) -> None`
  (added to `tests/_golden.py` in PHASE-04) — reused here for the QSTS golden.

**Test Specs**
- `_load_dss_call_sites("x = _load_dss()")` → `[1]`.
- `_load_dss_call_sites("def _load_dss():\n    return 1\n")` → `[]` (a definition is not a call).
- `test_no_direct_engine_entry_outside_engine_module` → for every file in
  `src/dss_grid/**/*.py` except `src/dss_grid/engine.py`, `_load_dss_call_sites(...)` returns `[]`.
  The failure message must name the offending file and line numbers.
- `exact_hosting_capacity(Path("tests/fixtures/branched/Master.dss"), bus="end_b")` → matches
  `tests/fixtures/golden/exact_hc_branched_pre_port.json` under the field-kind-aware comparison.
- `locational_hosting_capacity(Path("tests/fixtures/branched/Master.dss"))` → matches
  `tests/fixtures/golden/locational_branched_pre_port.json`.
- `controls_comparison(Path("tests/fixtures/regulated/Master.dss"))` → matches
  `tests/fixtures/golden/controls_regulated_pre_port.json`, including the nonzero delta measured in
  PHASE-03.
- `sweep(MINI, [0.0, 25.0, 50.0, 100.0, 150.0, 200.0, 400.0, 800.0], scenarios=[{"name":"peak","load_mult":1.0},{"name":"min_load","load_mult":0.3}])`
  → still matches `tests/fixtures/golden/sweep_mini_pre_session.json`. **No golden literal in this
  repository may move during this phase.**
- Concurrency: extend `tests/test_engine_session.py::test_session_is_exclusive` with a second case
  that starts a thread calling `crosscheck.solve_pandapower` (or any newly-ported function) while
  another thread holds a `DssSession`, and asserts the second thread's engine work begins only
  after the first session exits. Before the port this test would fail; after it, it passes.
- Cache measurement: run `locational_hosting_capacity` twice against the same cache directory and
  assert the second run issues strictly fewer `Solve` commands than the first. Record both measured
  counts in the test docstring and in the CHANGELOG entry.

**Dependencies**
- PHASE-04 (`solve_timeseries` is restructured there; porting it here on top of the old shape would
  create a needless conflict).
- PHASE-03 (`tests/fixtures/branched/` and `tests/fixtures/regulated/` are the fixtures the new
  goldens are captured on).
- PHASE-01 (`tests/_golden.py`'s tolerance-aware comparison is what makes cross-platform goldens
  viable at all).

**Exit Criteria**
- [ ] `grep -rn '_load_dss()' src/dss_grid/ | grep -v 'src/dss_grid/engine.py' | grep -v 'def _load_dss'`
      returns no lines.
- [ ] `uv run python -m pytest tests/test_engine_ownership.py -q` passes.
- [ ] `uv run python -m pytest -q` reports 0 failures and **no golden fixture file has been
      modified** — verify with `git diff --stat tests/fixtures/golden/` showing only the newly
      created files from TASK-05-01, with zero modifications to `sweep_mini_pre_session.json`.
- [ ] The locational cache measurement is recorded in `CHANGELOG.md` with both `Solve` counts.
- [ ] `uv run ruff check src tests` and `uv run mypy` both exit 0.
- [ ] CI green on `main`; `v1.25.0` tagged and released.

**Phase Risks**
- **RISK-05-01:** A nested `DssSession` inside a function that already runs under one is safe (the
  lock is re-entrant, `threading.RLock`) but obscures ownership and doubles the `Clear`/`Redirect`
  cost if `session.load()` is called twice. *Mitigation:* port leaf functions to accept an optional
  `session: DssSession | None = None` and open one only when it is `None`; the four `solver.py`
  functions already have this shape via their `dss: Any | None = None` parameter.
- **RISK-05-02:** `_locational_hc_one` runs in a `ProcessPoolExecutor` child under the `spawn` start
  method on Windows. Any module-level state added for the session must be picklable or re-derivable
  per child. *Mitigation:* `DssSession` holds only a module handle and two baselines, all created
  inside the child; do not pass a `DssSession` instance across the process boundary — construct one
  inside `_locational_hc_one`.
- **RISK-05-03:** Capturing goldens after an accidental partial change would bake a bug into the
  baseline. *Mitigation:* TASK-05-01 must be its own commit, made before any source edit, and
  `git status` must be clean apart from the new golden files when it is made.
- **RISK-05-04:** The full port touches ~19 sites across six modules and is the largest diff in the
  plan. *Mitigation:* land it as four commits matching TASK-05-02 through TASK-05-05, running
  `uv run python -m pytest -q` after each; never combine the port with a behavior change.

## Gotchas

- **Never tag a red commit.** `.github/workflows/release.yml` has `release: needs: test`; a tag at
  a failing commit produces a failed release run and no artifact, and the failed run is
  indistinguishable at a glance from the "never ran" state this plan exists to fix.
- **Push tags one at a time.** Pushing more than three tags in a single `git push` produces no
  workflow events at all (this is the leading explanation for why six tags produced zero release
  runs). After every tag push, run `gh run list --workflow=Release --limit 1` and confirm a run
  appeared before moving on.
- **`criteria.py` must stay engine-free.** It is imported by `runs_registry.py`, which is expected
  to work without OpenDSS installed. Adding `import pandas` or anything that transitively pulls in
  `opendssdirect` breaks the run registry on machines without the engine. The subprocess check in
  PHASE-04's Test Specs pins this.
- **Never compare native-solver floats with `==`.** OpenDSS results differ across platforms at the
  1e-16 to 1e-10 level. Discrete counts (`n_overvoltages`, `converged`, `reverse_flow`) are exact;
  continuous values (`min_pu_voltage`, `losses_kw`, `pct_losses`, `pv_kw`, `total_power_kw`) need a
  relative tolerance. Hosting-capacity values are the exception — they are ladder-quantized
  `penetration_pct` literals, so `==` is correct for them, which is why `runs_registry.diff_runs`
  is safe today.
- **Never pin a convergence outcome as a platform invariant.** "This raises `Max Control Iterations
  Exceeded`" is a property of one platform's solver, not of the model. Assert what is true
  everywhere, or use `pytest.mark.xfail(strict=True)` with a measured explanation.
- **`--strict-markers` is on.** `slow` is the only registered pytest marker. Adding
  `@pytest.mark.anything_else` without registering it in `pyproject.toml`'s
  `[tool.pytest.ini_options].markers` is a hard collection error, not a warning.
- **`mypy` covers `src` only.** Type errors introduced in `tests/` will not be caught by CI. Do not
  rely on the type-checker to validate new test helpers.
- **A globally-set `PYTHONPATH` shadows packaged dependencies.** If `pytest` fails at collection
  with an import error for `pydantic_core` or similar, prefix the command with `PYTHONPATH= `.
- **`.gitattributes` normalizes line endings for stable manifest hashes.** New `.dss` fixture files
  must be committed as ordinary LF text; do not add per-file `-text` attributes, or the fixture's
  SHA-256 will differ between Windows and Linux and the provenance tests will diverge.
- **OpenDSS `RegControl` `vreg` is on a 120 V-style base scaled by `ptratio`, not per-unit.** With
  a 22 kV L-L winding, the line-to-neutral base is ~12 700 V; `ptratio=100` yields ~127 V, so
  `vreg=125` targets roughly 0.984 p.u. Getting this wrong by a factor of 100 is the most common
  regulator-fixture mistake.
- **`controls_comparison` currently costs two full sweeps.** PHASE-03's short-circuit halves that
  on feeders with no control devices — which is every fixture except the new `regulated/` one — so
  expect the suite to get *faster* in that phase, not slower.
- **Adding a field to `HCSample` silently escapes the golden comparison** unless it is added to
  `_DISCRETE_HCSAMPLE_FIELDS` or `_CONTINUOUS_HCSAMPLE_FIELDS` in `tests/_golden.py`. The helper
  raises on unclassified keys specifically to prevent this.
- **`dump_result_json` requires a JSON-serializable argument.** Pass `dataclasses.asdict(...)` for
  dataclasses; it does not do the conversion for you.
- **`private-wire` has a required `--poc` option** despite appearing optional in the signature (its
  default is `Ellipsis`). Any smoke test or script that invokes it must pass `--poc <bus>`.
- **`stochastic` defaults to `--n-trials 50`.** Always pass a small value in tests.

## Verification Strategy

- **TEST-001:** `uv run ruff check src tests` → exits 0, prints `All checks passed!`.
- **TEST-002:** `uv run mypy` → exits 0, prints `Success: no issues found in 31 source files`
  (the file count grows by one when `scripts/` is added to the mypy `files` list; it is not, so the
  count should stay at 31 unless a module is added under `src/dss_grid/`).
- **TEST-003:** `uv run python -m pytest -q` → exits 0, `0 failed`.
- **TEST-004:** `uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=80`
  → exits 0; after PHASE-04, `src/dss_grid/cli.py` shows **60% or higher**.
- **TEST-005:** `uv run python -c "import dss_grid.criteria, sys; assert 'opendssdirect' not in sys.modules; assert 'pandas' not in sys.modules; print('ok')"`
  → prints `ok` (PHASE-04 onward).
- **TEST-006:** `python scripts/check_version_tag.py` → exits 0 at a tagged release commit
  (PHASE-02 onward).
- **TEST-007:** `grep -rn '_load_dss()' src/dss_grid/ | grep -v 'src/dss_grid/engine.py' | grep -v 'def _load_dss'`
  → produces no output (PHASE-05 onward).
- **TEST-008:** `grep -rl 'RegControl' tests/fixtures/` → prints
  `tests/fixtures/regulated/Master.dss` (PHASE-03 onward).
- **MANUAL-001 (clean-install check, PHASE-01):** in a fresh virtualenv —
  ```bash
  python -m venv /tmp/dssgrid-check && /tmp/dssgrid-check/bin/python -m pip install -q --upgrade pip
  /tmp/dssgrid-check/bin/python -m pip install -q -e ".[dev,report,mcp,deck,tea]"
  /tmp/dssgrid-check/bin/python -c "import importlib.metadata as m; print(m.version('mcp'))"
  /tmp/dssgrid-check/bin/python -c "from dss_grid.mcp_server import build_server; print(type(build_server()).__name__)"
  ```
  → the first command prints a version starting with `1.`; the second prints `Server` without
  raising. (On Windows use `\.venv\Scripts\python.exe` paths instead of `bin/`.)
- **MANUAL-002 (fixture tuning loop, PHASE-03):** iterate on
  `tests/fixtures/regulated/Master.dss` with —
  ```bash
  uv run python -c "
  from pathlib import Path
  from dss_grid.hosting_capacity import controls_comparison
  r = controls_comparison(Path('tests/fixtures/regulated/Master.dss'))
  print({k: r[k] for k in ('hc_with_controls_sg','hc_without_controls_sg','delta_sg','delta_of','regulator_present')})
  "
  ```
  → tune until `delta_sg` or `delta_of` is nonzero, then copy the printed values into
  `tests/fixtures/README.md` and into the test assertion. The equivalent loop for
  `tests/fixtures/reactive/` substitutes
  `from dss_grid.hosting_capacity import smart_inverter_comparison` and
  `smart_inverter_comparison(Path('tests/fixtures/reactive/Master.dss'), penetrations_pct=[0.0, 100.0, 200.0], mode='volt-var')`.
- **MANUAL-003 (release check, PHASE-02):**
  ```bash
  git tag v1.21.1 && git push origin v1.21.1
  sleep 20 && gh run list --workflow=Release --limit 1
  gh release view v1.21.1 --json assets --jq '[.assets[].name]'
  ```
  → the run list shows one run for the tag; the release lists a `.whl` and a `.tar.gz`.
- **OBS-001 (CI status, every phase):**
  ```bash
  gh run list --workflow=CI --limit 1 --json conclusion,databaseId,headSha,createdAt
  ```
  → `conclusion` is `success`. Copy the `databaseId`, `headSha`, and `createdAt` into
  `activeContext.md`'s `**CI:**` line. **Do not describe the suite as green in any document
  without pasting that run id alongside it.**
- **OBS-002 (release status, every phase from PHASE-02):**
  ```bash
  gh release list --limit 3
  git ls-remote --tags origin | grep -v '\^{}' | awk -F/ '{print $NF}' | sort -V | tail -3
  ```
  → the newest tag appears in both lists and matches `pyproject.toml`'s version.
- **OBS-003 (solve-count measurements):** PHASE-03's controls short-circuit and PHASE-05's
  locational cache each require a measured before/after `Solve` count recorded in the CHANGELOG.
  Measure by monkeypatching `dss_grid.solver._command` with a wrapper that increments a counter
  when the command string equals `"Solve"` (case-insensitively), following the idiom already used
  in `tests/test_engine_session.py`.

## Risks and Alternatives

- **RISK-001:** The whole plan assumes CI can be made green in PHASE-01. If a *third*, unobserved
  failure appears once mypy stops masking pytest on the `test` matrix jobs, PHASE-01 grows.
  *Mitigation:* before declaring PHASE-01 complete, run the matrix job's exact command locally
  (`pip install -e ".[dev,report,mcp,deck,tea]"` in a clean venv, then `pytest -q --cov=dss_grid
  --cov-fail-under=80`) so any hidden failure surfaces before the push, not after.
- **RISK-002:** The coverage gate could fail on Linux even when it passes on Windows, because the
  skip set differs (`ref/` regression tests skip everywhere, but platform-conditional behavior may
  not). *Mitigation:* ASM-005 subtracts 2 percentage points from the measured floor precisely for
  this. If CI still trips the gate, lower the floor to the CI-measured value and record both
  numbers in the CI comment — never disable the gate.
- **RISK-003:** PHASE-03's fixtures are the plan's only irreducibly empirical work; they may consume
  more time than the rest of the phase combined. *Mitigation:* ASM-003 and ASM-004 make this
  explicit — tune, measure, record; and if a delta cannot be produced, `xfail(strict=True)` with a
  measured explanation rather than an assertion that cannot fail.
- **RISK-004:** Merging four major-version GitHub Actions bumps (PHASE-02) could break CI in a way
  unrelated to this plan's substance. *Mitigation:* merge one at a time; if one breaks, revert that
  single PR and continue — the Actions bumps are not on the critical path for any later phase.
- **RISK-005:** PHASE-05 is a large refactor whose only safety net is the golden fixtures. If
  TASK-05-01's goldens are captured incorrectly, the refactor could silently change results.
  *Mitigation:* capture goldens in a dedicated commit with a clean working tree, and cross-check
  two of them by hand against a fresh CLI run before proceeding.
- **ALT-001:** *Port `mcp_server.py` to the 2.x API in PHASE-01 instead of pinning.* Rejected: a
  hotfix whose job is turning CI green should not also contain an untested rewrite against an API
  the author has not read. Pinning is one line, reversible, and restores the documented install
  immediately; the port gets its own change with its own tests.
- **ALT-002:** *Back-tag v1.17.1 through v1.21.0 so the tag history matches the CHANGELOG.*
  Rejected (DEC-002): those commits have failing CI and `release: needs: test`, so tagging them
  produces failed release runs and no artifacts — replacing one misleading state with a noisier
  one. Additionally, 1.18.0 through 1.21.0 all landed in a single commit (`ab95507`), so there is no
  distinct commit to tag for three of the four. A CHANGELOG note is the honest record.
- **ALT-003:** *Regenerate the golden fixture per platform (one file for Linux, one for Windows)
  instead of adding a tolerance.* Rejected: it doubles the maintenance surface, still fails on a
  third platform or a BLAS change, and encodes the wrong claim — the tool's reproducibility
  guarantee is about discrete verdicts and ladder-quantized results, not about bit-identical
  floats.
- **ALT-004:** *Add the IEEE 13-bus case now, instead of a synthetic branched fixture.* Rejected
  (DEC-005) for this plan's scope: the immediate need is a non-uniform per-bus HC topology, which
  eight lines of DSS supply; IEEE 13-bus additionally requires sourcing and validating published
  reference voltages, which is worthwhile external-ground-truth work but belongs in its own plan
  alongside the `crosscheck`/`validate` surfaces it would strengthen.
- **ALT-005:** *Drop the coverage gate rather than maintain a 1-point margin.* Rejected: the gate
  is the only automated pressure on test breadth in a repository whose recurring defect is
  unfalsifiable assertions. PHASE-04's CLI smoke tests raise the real number instead of lowering
  the bar.

## Suggested Next Step

Execute PHASE-01. It is self-contained, unblocks every other phase, and its exit criteria are
independently verifiable: a clean-virtualenv install that imports `dss_grid.mcp_server`
successfully, a locally green suite, and a named GitHub Actions run on `main` with all seven jobs
reporting `success`. Do not begin PHASE-02 until that run id is recorded in `activeContext.md`.
