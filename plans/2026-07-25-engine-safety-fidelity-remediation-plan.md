---
title: "dss-grid v1.17.1–v1.21.0 — Engine Safety, Falsifiable Fixtures, Physics Repairs, Config Integrity"
date: "2026-07-25"
status: "in-progress - PHASE-01 (v1.17.1) shipped in commit 45a6ae4 (MCP process isolation, CI extras, coverage fallback; TASK-01-07 blocked on push auth, pending live-CI confirm). PHASE-02 fixture feeders (weak/constrained/lossy) drafted in tree; PHASE-03-05 not started."
request: "Create a multi-phase execution plan from research/2026-07-25-dss-grid-engine-safety-fidelity-brainstorm.md — the v1.17.1 red-CI hotfix, then the adversarial fixture set, physics repairs, config integrity, and the engine session refactor."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-25-dss-grid-engine-safety-fidelity-brainstorm.md"
  - "research/2026-07-25-dss-grid-criteria-integrity-brainstorm.md"
---

# Plan: dss-grid v1.17.1–v1.21.0 — Engine Safety, Falsifiable Fixtures, Physics Repairs, Config Integrity

## Objective

CI on `main` has been failing since the v1.17.0 push (2026-07-25) for two independent reasons: the
MCP server crashes the OpenDSS engine, and a new coverage gate was calibrated in an environment CI
does not reproduce. Underneath that, three shipped features do not physically do what they claim,
and none of them can be caught by the current test suite because both bundled test feeders are
electrically incapable of producing 6 of the tool's 8 binding criteria. This plan restores a green
`main`, builds a fixture set that can falsify the physics, then repairs the physics and the
config-threading defects that the new fixtures make provable.

## Context Snapshot

- **Current state:** `main` @ `6fe202a`, version `1.17.0`, working tree clean. 338 tests pass
  locally with every optional extra installed (80% coverage, ~158 s). **GitHub Actions run
  `30154125137` on `main` fails 5 of 7 jobs**: `test-locked` dies with `Fatal Python error:
  Segmentation fault` (exit 139) inside an MCP tool call, and all four `test` matrix jobs fail
  `--cov-fail-under=80` at 75.59%. `activeContext.md` and
  `reports/2026-07-25-final-criteria-integrity-provenance-consolidation.html` both state the suite
  is green. Last green CI on `main`: 2026-07-17.
- **Desired state:** `main` green on every CI job; a fixture set in which every one of the 8
  binding criteria demonstrably binds on at least one feeder, enforced by a parameterized test;
  the private-wire BESS actually dispatches; the stochastic path shares the criteria registry;
  study YAML config reaching the code that consumes it; and OpenDSS engine access owned by one
  explicit abstraction rather than by a docstring.
- **Key repo surfaces:** `src/dss_grid/mcp_server.py`, `src/dss_grid/solver.py`,
  `src/dss_grid/hosting_capacity.py` (1,408 lines), `src/dss_grid/private_wire.py`,
  `src/dss_grid/studies.py`, `src/dss_grid/config.py`, `src/dss_grid/tea.py`,
  `src/dss_grid/crosscheck.py`, `src/dss_grid/results.py`, `src/dss_grid/runs_registry.py`,
  `src/dss_grid/criteria.py`, `tests/fixtures/mini/Master.dss`,
  `examples/feeder-4160/Master.dss`, `.github/workflows/ci.yml`,
  `.github/workflows/release.yml`, `docs/study-config.md`.
- **Out of scope:** unbalanced / multi-phase (per-phase) analysis; QSTS-based hosting capacity
  replacing the snapshot basis; Monte-Carlo TEA; static run-site export; the
  `hosting_capacity.py` module split. These are named in the research brief and are deferred to a
  follow-on plan — see `## Risks and Alternatives` (ALT-004).

## Environment & Conventions

- **Stack:** Python 3.11–3.12 (the OpenDSS backend has no 3.13/3.14 wheels; `mypy` is configured
  with `python_version = "3.12"` while the CI pytest matrix enforces real 3.11 compatibility).
  Package manager: **`uv` with a committed `uv.lock`** — `pip` also works for a dev install.
  Build backend: `hatchling`. CLI: `typer`. Config models: `pydantic` v2. Engine:
  `opendssdirect.py>=0.9.4`. Cross-check engine: `pandapower>=2.14`.
- **Setup:** `uv sync --extra dev --extra report --extra mcp --extra deck --extra tea`
  (equivalently `pip install -e ".[dev,report,mcp,deck,tea]"`). **Install every extra** — several
  test files call `pytest.importorskip` and silently skip otherwise, which is the root of the
  coverage failure this plan fixes.
- **Build / Run:** `uv build` produces `dist/*.whl` and `dist/*.tar.gz`. Run the CLI as
  `uv run dss-grid <subcommand>` or `dss-grid <subcommand>` inside an activated venv.
- **Test:** full suite — `uv run python -m pytest -q`. With the coverage gate —
  `uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=80`.
  Single test — `uv run python -m pytest -q tests/test_mcp_server.py::test_server_lists_registry_tools`.
  Single file — `uv run python -m pytest -q tests/test_smart_inverter.py`.
  Lint — `uv run ruff check src tests`. Type-check — `uv run mypy`.
  Docs — `uv run mkdocs build --strict` (needs `--extra docs`).
- **Conventions & traps:**
  - If a global `PYTHONPATH` is set it can shadow packaged dependencies (notably `pydantic_core`).
    Prefix commands with `PYTHONPATH= ` if imports fail at collection.
  - Ruff: `line-length = 100`, rules `["E", "F", "I", "B", "UP", "RUF", "ARG"]`,
    `target-version = "py311"`. `tests/*` is exempt from `ARG001`/`ARG002`.
  - mypy runs over `src` only (`files = ["src"]`).
  - Every module that must stay importable without the OpenDSS engine imports `opendssdirect`
    **lazily, inside functions** (see `solver._load_dss`). `criteria.py`, `solve_cache.py`, and
    `runs_registry.py` must never import `opendssdirect`, `pandas`, or anything that does.
  - **Units:** power in **kW** (not W, not MW) throughout; energy in **kWh**; voltages in **per
    unit (p.u.)** for criteria and **kV** for element ratings; fault current in **kA**; line
    lengths in **km**; currency in **USD** with a `fx_vnd_per_usd` conversion for display only;
    penetration in **percent of load kVA** (`_synthesize_pv` sizes each new PVSystem at
    `factor * load_kVA` per load bus).
  - **Sign convention:** `dss.Circuit.TotalPower()[0]` is **negative** when the source delivers
    power into a load-dominated circuit and **positive** on net export. `solve_snapshot` negates
    it (`total_power_kw = TotalPower()[0] * -1`); `checks.check_reverse_power_flow` reads the
    **raw, un-negated** value and flags export when it is `> 0`. Do not "fix" either.
  - Versioning: SemVer, one release per phase, with a `CHANGELOG.md` entry in Keep-a-Changelog
    format (`## [X.Y.Z] - YYYY-MM-DD` then `### Added` / `### Changed` / `### Fixed`). Version
    lives in `pyproject.toml` `[project] version` and is read at runtime via
    `dss_grid.__version__`. Pushing a `v*` tag triggers `.github/workflows/release.yml`.
  - `.gitattributes` normalizes line endings so manifest SHA-256 hashes are stable across
    Windows and Linux. Do not add `.dss` fixtures with CRLF-only content that bypasses it.
  - `solve_cache.CACHE_SCHEMA` is a hand-bumped string constant (currently `"2"`). Bump it when
    the *semantics* of a cached solve verdict change (e.g. a violation formula changes), never on
    a routine version release.
- **Repo map:**
  ```
  src/dss_grid/
    criteria.py          # single declarative registry of the 8 binding criteria (no OpenDSS import)
    solver.py            # OpenDSS solve wrappers; owns the _command / _load_dss primitives
    checks.py            # pure violation checks (voltage, thermal, flicker, reverse flow, backfeed)
    hosting_capacity.py  # sweep(), exact/locational HC, stochastic HC, controls & smart-inverter comparisons
    private_wire.py      # DPPA scenario builder + BESS bisection sizing
    studies.py           # run_tea_study / run_private_wire_study / run_study orchestration
    config.py            # pydantic models: StudyConfig, TEAConfig, PrivateWireConfig, HostingCapacityConfig
    tea.py               # REopt payload builders + independent economics (NPV/IRR/payback/tornado)
    reopt_client.py      # REopt v3 client with content-addressed disk cache / offline fixture replay
    crosscheck.py        # pandapower positive-sequence cross-check
    results.py           # manifest.json + typed result envelopes; collect_input_files
    run_context.py       # write_run_provenance — the single provenance choke point
    runs_registry.py     # runs list / runs diff (no OpenDSS import)
    mcp_server.py        # MCP stdio server over the 15-tool agent registry
    agent.py             # tool registry + scripted/LLM agent loops
    cli.py               # typer app: 20 commands + the `runs` group
    reporting/           # csv.py, figures.py, study.py, narrative.py, meta.py
  tests/fixtures/mini/Master.dss        # the 3-bus synthetic feeder CI relies on
  examples/feeder-4160/Master.dss       # second synthetic feeder (60 Hz, 4.16 kV)
  ```

## Research Inputs

- From `research/2026-07-25-dss-grid-engine-safety-fidelity-brainstorm.md`:
  - **CI on `main` is red** (run `30154125137`). `test-locked` segfaults with the stack
    `opendssdirect/Text.py:26 Command → solver.py:72 _command → solver.py:89 solve_snapshot →
    solver.py:160 analyze_snapshot → agent.py:94 _tool_solve_snapshot → agent.py:75 call →
    concurrent/futures/thread.py:58 run`, with the main thread parked in
    `tests/test_mcp_server.py:99`. All four `test` matrix jobs fail the coverage gate at 75.59%.
  - **v1.17.0 introduced `asyncio.to_thread` for MCP tool calls** while `solver.py`'s own module
    docstring states the engine is a process-global singleton and "multi-feeder parallelism must
    therefore use *processes*, not threads." Two concurrent registry calls on a thread pool were
    reproduced failing 3/3 times, twice as a native access violation.
  - **The private-wire BESS is `IDLING` in every solve.** Measured on the mini feeder with 2 MW
    remote PV: net export falls from 4960.63 kW (no BESS) to 4947.42 / 4934.20 / 4907.76 /
    4828.35 kW for BESS ratings of 500 / 1000 / 2000 / 5000 kW — a perfectly linear 2.6% of
    rating, i.e. idling loss. Adding `State=Charging` to the same 2 MW element moved net power
    from +1602.59 kW to −302.10 kW, a 1,905 kW swing.
  - **Only 2 of 8 criteria ever fire on either bundled feeder.** Full sweep 0→800% penetration:
    `xfmr_overload` and `reverse_flow` fire on both; `flicker` fires once on `feeder-4160` at
    800%; `overvoltage`, `undervoltage`, `line_overload`, `protection`, and `losses` never fire.
    Max bus voltage reaches only 1.0097 p.u. (mini) / 1.0196 p.u. (4160) at 800% because both
    circuits sit behind a 0.1 mΩ source. `binding_criterion()` returns `reverse_flow` in every
    reachable configuration, so its tie-breaking logic has never faced a tie.
  - **Smart-inverter volt-var moves max voltage by 5.4e-5 p.u. and HC by exactly zero** on both
    feeders — the volt-var deadband is 0.98–1.02 p.u. and neither feeder leaves it. The four
    existing tests assert the `InvControl` object exists and the command strings were issued,
    never that the circuit responded.
  - **`run_study` forwards 1 of `TEAConfig`'s 24 fields** (`scenario`); `run_tea_study` has no
    `TEAConfig` parameter and re-loads packaged defaults, discarding the other 23 — all of which
    `docs/study-config.md` documents as settable. `examples/study.yaml` sets three of them to
    values that coincide with the defaults, so no fixture reveals the drop.
  - **`tornado_sensitivity()` has zero callers** and 0% coverage, while
    `reporting/csv.py` reads `tea_tornado.csv` and `reporting/figures.py` renders it — a reader
    with no writer. Wiring it up unchanged would break offline mode, because its 10 varied
    payloads all miss `REoptClient`'s content-addressed fixture cache and raise
    `FixtureMissingError`.
  - **`_stochastic_trial_violation_free` is a fifth independent criteria implementation**,
    checking only voltage + transformer + line. Its docstring discloses omitting protection and
    flicker but not **losses** or **reverse flow** — and reverse flow is the criterion that binds
    ICA-OF on both feeders.
  - **`git_commit()` / `git_dirty()` run in the process CWD**, so an installed user's manifest
    records their own unrelated repository's HEAD under `git_commit`.
  - **`runs_registry._scan_one` keys input hashes on basename**, so `475/Lines.dss` and
    `477/Lines.dss` collide — the exact shape of the partner tree.
- From `research/2026-07-25-dss-grid-criteria-integrity-brainstorm.md` (prior brief, already
  executed as v1.12.0–v1.17.0 — context for why these patterns recur):
  - The root cause of that plan's defects was **one concept implemented in N places that then
    diverged**; `criteria.py` was created to collapse four copies into one. Two copies were
    missed (the stochastic path and the locational vocabulary), which is finding 1.6 above.
  - `write_run_provenance` was established as the single provenance choke point with an
    introspection test enforcing it. **That enforcement pattern is the model this plan reuses**
    for config-field consumption in PHASE-04.

## Assumptions and Constraints

- **ASM-001:** The `test-locked` segfault and the concurrency corruption are the same root cause
  (OpenDSS engine state entered from a thread the engine does not own). A single dedicated worker
  thread was verified to survive on Windows (8 calls, sequential and contended, consistent
  results) but the CI segfault occurred on Linux with a *single* call, so thread affinity behaves
  differently per platform and cannot be relied on. — **BINDING DEFAULT:** implement the fix as
  **process isolation** (`ProcessPoolExecutor(max_workers=1)`), which was verified end-to-end
  locally and is what `solver.py`'s own documented invariant prescribes. Do **not** ship the
  single-dedicated-thread variant.
- **ASM-002:** The correct dispatch posture for a private-wire BESS in a back-feed screen is
  **charging at rated power during the PV peak** — that is what an export-limiting battery is
  for, and it is the worst case for the constraint being screened. — **BINDING DEFAULT:** add a
  `bess_dispatch: Literal["charging", "idling", "discharging"] = "charging"` parameter,
  default `"charging"` on the sizing and private-wire paths, record the resolved value in
  `manifest.json`, and document it in the README's private-wire section.
- **ASM-003:** The exact electrical parameters that make each criterion bind cannot be derived
  analytically with confidence (they depend on OpenDSS's control-loop behavior and the
  `_synthesize_pv` sizing rule). — **BINDING DEFAULT:** PHASE-02 ships the fixture files with the
  starting values given in this plan, then TASK-02-05 **measures** actual behavior and tunes the
  named lever until the acceptance criterion in that task passes. Treat the given numbers as a
  starting point, not as a specification.
- **ASM-004:** The coverage floor after PHASE-01 is unknown until measured in a CI job with all
  extras installed. — **BINDING DEFAULT:** set `--cov-fail-under` to the value **measured in CI
  (not locally)** rounded **down** to the nearest multiple of 5, matching the convention
  `CHANGELOG.md` v1.17.0 states. If the measured CI value is ≥ 80%, keep 80.
- **ASM-005:** The IEEE 13-bus benchmark's canonical `.dss` model is not vendored in this repo and
  its licensing/provenance must be checked before committing it. — **BINDING DEFAULT:** PHASE-02
  does **not** vendor IEEE 13-bus. It ships purpose-built synthetic fixtures only. External
  benchmark validation is deferred to the follow-on plan (ALT-004).
- **ASM-006:** `binding_criterion()`'s current tie-break (declaration order in `CRITERIA`) is
  intended behavior, not an accident. — **BINDING DEFAULT:** preserve it; PHASE-02 adds the first
  test that actually exercises a tie, asserting the documented order, and does not change it.
- **CON-001:** CI must stay offline. No test may make a network call. REopt and PVWatts run in
  fixture-replay mode only; `REoptClient` with no `api_key` and no `transport` raises
  `FixtureMissingError` rather than reaching the network, and that behavior must be preserved.
- **CON-002:** The partner reference tree `ref/` is proprietary and git-ignored. Tests that depend
  on it must skip cleanly when it is absent, as `tests/test_validation.py` already does.
- **CON-003:** Every new fixture must be a synthetic `.dss` file authored in this repo. No partner
  data, no third-party model, may be committed.
- **CON-004:** `criteria.py`, `solve_cache.py`, and `runs_registry.py` must remain importable
  without `opendssdirect` installed. Any change to them must not add an engine import.
- **DEC-001:** One release per phase, tagged: PHASE-01 → `v1.17.1`, PHASE-02 → `v1.18.0`,
  PHASE-03 → `v1.19.0`, PHASE-04 → `v1.20.0`, PHASE-05 → `v1.21.0`.
- **DEC-002:** PHASE-01 is a **hotfix only**. It contains no improvements, no refactors, and no
  new features — only the two changes that make CI green, plus their regression tests.
- **DEC-003:** PHASE-02 changes **no production behavior**. It adds fixtures and tests only. If a
  new fixture reveals a production bug, that bug is recorded and fixed in PHASE-03, not PHASE-02.
- **DEC-004:** The tornado sensitivity is computed **analytically** from `recompute_cashflow`,
  not by re-soliciting REopt. Its five parameters (`tariff_escalation`, `pv_capex_usd_per_kw`,
  `bess_capex_usd_per_kwh`, `discount_rate`, `fx_vnd_per_usd`) do not enter REopt's dispatch
  optimization, and an analytic form works offline (CON-001).

## Specification

### S1 — Simple payback (already correct; stated so PHASE-04 does not regress it)

Let `c[y]` be the net cashflow in year `y` (`y = 0` is the capital outlay, negative) and
`C[y] = Σ(k=0..y) c[k]` the cumulative cashflow through year `y`. Let `y*` be the smallest
`y ≥ 1` with `C[y] ≥ 0`. Then:

```
payback = (y* − 1) + |C[y* − 1]| / c[y*]
```

- `y* − 1` — whole years fully elapsed before recovery.
- `|C[y* − 1]|` — outlay still outstanding at the start of year `y*`, in USD.
- `c[y*]` — that year's net cashflow, in USD; the fraction of the year needed to close the gap.

Returns `0.0` when `c[0] ≥ 0` (nothing to pay back) and `None` when the series never recovers.
Worked example: `simple_payback([-100, 60, 60])` → `C = [-100, -40, 20]`, `y* = 2`,
result `= 1 + 40/60 = 1.667`.

### S2 — Analytic TEA tornado (PHASE-04, replaces the orphaned REopt-based version)

For each parameter `p` in `("tariff_escalation", "pv_capex_usd_per_kw", "bess_capex_usd_per_kwh",
"discount_rate", "fx_vnd_per_usd")` and each case `∈ {low, high}`:

```
value(p, low)  = base(p) × (1 − f)
value(p, high) = base(p) × (1 + f)
```

where `f = cfg.sensitivity_fraction` (default `0.20`) and `base(p) = getattr(cfg, p)`.

Build `cfg_varied = cfg.model_copy(update={p: value(p, case)})`, then:

```
NPV(p, case) = Σ(y=0..N) net[y] / (1 + r_varied)^y
```

- `net[y]` — `net_cashflow_usd` from `recompute_cashflow(cfg_varied, ...)` for year `y`, in USD.
- `r_varied` — `cfg_varied.discount_rate` (varies only in the `discount_rate` rows).
- `N` — `cfg_varied.analysis_years`.

`recompute_cashflow` already emits `discounted_cashflow_usd` per row, so `NPV` is the sum of that
column. The capital cost and year-1 bill savings are held at the **base case's** values
(taken from the `TEAResult` for the `private-wire` scenario) so each row isolates one parameter.

Emitted row schema (must match `reporting/figures.py::_fig_tea_tornado`, which reads exactly
these column names):

| column | type | meaning |
|---|---|---|
| `parameter` | str | one of the five field names above |
| `case` | str | `"low"` or `"high"` |
| `value` | float | the varied parameter's absolute value |
| `npv_usd` | float | NPV under that variation, USD |

### S3 — Closed-form private-wire breakeven distance (PHASE-04)

`wire_capex_usd(d, cfg, far)` is affine in distance:

```
K(d) = wire_termination_usd + wire_usd_per_km × d + (substation_bay_usd if far else 0)
```

A fixed wire/bay cost does not change REopt's dispatch, so the scenario NPV `V₀` is invariant in
`d` and the distance-adjusted NPV is:

```
NPV(d) = V₀ − K(d)
```

which is affine and crosses zero at exactly one point:

```
d_breakeven = (V₀ − wire_termination_usd − (substation_bay_usd if far else 0)) / wire_usd_per_km
```

- `V₀` — NPV in USD from the single `private-wire` (or `far`) REopt response, distance-independent.
- `d_breakeven` — km. Report `None` when `wire_usd_per_km ≤ 0`, or when `d_breakeven` falls
  outside `[min(sweep_distances_km), max(sweep_distances_km)]` (extrapolation beyond the studied
  range is not reported as a result).

This replaces 9 REopt solicitations with 1 solve plus one division. The emitted
`tea_sweep.csv` schema is unchanged (`distance_km`, `wire_capex_usd`, `npv_usd`,
`lcoe_usd_per_kwh`, `breakeven_km`) so `reporting/figures.py::_fig_breakeven_distance` and
`agent._collect_tea_narration` keep working.

## Phase Summary

| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Restore green CI: process-isolate MCP engine calls; fix the coverage-gate environment | None | `v1.17.1`; green `main`; MCP concurrency regression tests |
| PHASE-02 | Build a fixture set in which every criterion binds; enforce it with a matrix test | PHASE-01 | `v1.18.0`; 3 new fixture feeders; `test_criteria_binding_matrix.py` |
| PHASE-03 | Repair the physics the new fixtures can now prove wrong | PHASE-02 | `v1.19.0`; dispatching BESS; registry-backed stochastic HC; crosscheck coverage report |
| PHASE-04 | Config integrity: stop silently dropping user config; fix provenance keys; land the tornado | PHASE-02 | `v1.20.0`; config objects threaded end-to-end; field-consumption test; analytic tornado |
| PHASE-05 | Give the OpenDSS singleton an explicit owner; generalize the solve cache | PHASE-03, PHASE-04 | `v1.21.0`; `DssSession`; `SolveCache` on `sweep()` |

## Detailed Phases

### PHASE-01 - Red-CI hotfix (v1.17.1)

**Goal**
Make every CI job on `main` pass again by fixing the two independent causes: MCP tool calls
crashing the OpenDSS engine, and a coverage gate measured in an environment CI does not
reproduce. Ship nothing else.

**Tasks**
- [x] TASK-01-01: Confirm the failure before changing anything. Run
      `gh run view 30154125137 --json jobs -q '.jobs[] | "\(.conclusion)  \(.name)"'` and record
      the two distinct failure modes in the commit message.
- [x] TASK-01-02: Replace `asyncio.to_thread` in `src/dss_grid/mcp_server.py` with a persistent
      `concurrent.futures.ProcessPoolExecutor(max_workers=1)` created in `build_server` and
      reused for the server's lifetime. Keep the `--root` path-confinement checks in the parent
      process (they are pure string/path logic and must run before dispatch).
- [x] TASK-01-03: Add module-level `_call_tool_in_child(name, arguments)` to `mcp_server.py`. It
      must be a top-level function (importable under the `spawn` start method used on Windows and
      on Python 3.12 macOS), must lazily build and cache the registry in a module global in the
      child, and must catch **every** exception and return a JSON string — a native
      `DSSException` may not pickle across the process boundary.
- [x] TASK-01-04: Add regression tests to `tests/test_mcp_server.py` covering both observed
      failure modes: (a) an MCP tool call issued *after* the engine has been used on the main
      thread in the same session, and (b) four concurrent tool calls agreeing with serial results.
- [x] TASK-01-05: Change the `test` job in `.github/workflows/ci.yml` to install every extra:
      `python -m pip install -e ".[dev,report,mcp,deck,tea]"`. Leave `test-locked`, `security`,
      and `docs` alone except as required by TASK-01-06.
- [x] TASK-01-06: Change the `test` job in `.github/workflows/release.yml` to install the same
      extras, so a `v*` tag can never publish artifacts from a commit whose MCP server is broken.
- [~] TASK-01-07: Push the branch, read the **actual CI coverage number** from the passing run
      (`gh run view <id> --log | grep "Required test coverage"` or the `TOTAL` line), and set
      `--cov-fail-under` per ASM-004. Do not use a locally measured number. **BLOCKED — no push
      authorization in this session.** Used the orchestrating task's own documented fallback
      instead: measured locally with every extra installed (80%, 3805 stmts/760 missed), rounded
      down to nearest 5 = 80 (unchanged from v1.17.0's value), documented as a local measurement
      in CHANGELOG v1.17.1, not asserted as CI-verified. A human must push and confirm.
- [x] TASK-01-08: Bump `pyproject.toml` version to `1.17.1`; add a `## [1.17.1] - <date>`
      CHANGELOG entry under `### Fixed`; correct the "Full suite green" claim in
      `activeContext.md` to state what CI actually reported, with the run id.

**File Changes**
- `src/dss_grid/mcp_server.py` (modify): in `build_server`, create
  `executor = ProcessPoolExecutor(max_workers=1)` before defining the handlers and close over it.
  In `handle_call_tool`, replace
  `result = await asyncio.to_thread(reg.call, name, **args)` +
  `text = json.dumps(result, default=str)` with
  `text = await asyncio.get_running_loop().run_in_executor(executor, _call_tool_in_child, name, args)`.
  Keep the existing `--root` confinement block, the `_path_arg_keys` / `_escapes_root` helpers,
  and the returned `[types.TextContent(type="text", text=text)]` shape **unchanged** — the four
  existing confinement tests assert on them. Update the module docstring to state that tool calls
  execute in a dedicated child process because the engine is a process-global singleton.
  Add `registry`-rebuild caching so the child pays `build_default_registry()` once.
- `src/dss_grid/mcp_server.py` (modify): add `serve_stdio` cleanup — shut the executor down on
  exit so the child process does not outlive the server.
- `tests/test_mcp_server.py` (modify): add the two tests in **Test Specs** below. Leave the five
  existing tests unchanged.
- `.github/workflows/ci.yml` (modify): `test` job install step →
  `python -m pip install -e ".[dev,report,mcp,deck,tea]"`; update the `--cov-fail-under` value per
  TASK-01-07; update the explanatory comment above the pytest step to say the floor was measured
  in CI with all extras installed.
- `.github/workflows/release.yml` (modify): `test` job install step → same extras list.
- `pyproject.toml` (modify): `version = "1.17.1"`.
- `CHANGELOG.md` (modify): new `## [1.17.1]` section at the top, below the header block.
- `activeContext.md` (modify): correct the "Review / results" bullet that claims a green suite.

**Function Signatures**
- `_call_tool_in_child(name: str, arguments: dict[str, Any]) -> str` — module-level worker
  executed in the child process; returns a JSON string that is either the tool's result or
  `{"error": "<ExceptionType>: <message>"}`. Never raises.
- `build_server(registry: ToolRegistry | None = None, root: Path | None = None) -> Server` —
  signature **unchanged**; now additionally owns a single-worker process pool for tool dispatch.
- `serve_stdio(registry: ToolRegistry | None = None, root: Path | None = None) -> None` —
  signature **unchanged**; now shuts the pool down before returning.

**Test Specs**
- `test_tool_call_after_main_thread_engine_use(tmp_path)`: call
  `analyze_snapshot(Path("tests/fixtures/mini/Master.dss"))` directly on the main thread first,
  then dispatch a `solve_snapshot` MCP `CallToolRequest` for the same file through
  `build_server()`'s handler. → the process does not crash; `json.loads(...)` yields a payload
  with `"converged": true`. This is the exact ordering that segfaulted `test-locked`.
- `test_concurrent_tool_calls_match_serial_results(tmp_path)`: compute
  `sweep_hosting_capacity` serially for `tests/fixtures/mini/Master.dss` and
  `examples/feeder-4160/Master.dss` with `penetrations=[0.0, 100.0, 200.0]`; then dispatch four
  `CallToolRequest`s concurrently via `asyncio.gather` over the same server. → every concurrent
  payload's `hosting_capacity_sg_pct` and `hosting_capacity_of_pct` equal the serial values, and
  no payload contains an `"error"` key. Expected serial values on the bundled fixtures:
  `mini` → `hosting_capacity_sg_pct == 200.0`, `hosting_capacity_of_pct == 0.0`;
  `feeder-4160` → same. (Assert against the serially computed values, not these literals, so the
  test survives PHASE-02's fixture work.)
- Edge case — unknown tool name through the child: `CallToolRequest(name="nope", arguments={})` →
  payload contains `"error"`, and the **next** call on the same server still succeeds (the pool
  is not poisoned by an error).
- Edge case — nonexistent master file: `solve_snapshot` with
  `master_file="no/such.dss"` → payload `{"error": "DSSException: (#243) Redirect file not
  found: ..."}` and the server remains usable.
- Regression guard: the five existing tests in `tests/test_mcp_server.py` must still pass
  unmodified, including `test_root_confinement_rejects_path_outside_root`, which asserts the
  parent-side check short-circuits before any dispatch.

**Dependencies**
- None. This phase must land before every other phase.

**Exit Criteria**
- [x] `uv run python -m pytest -q tests/test_mcp_server.py` passes with all extras installed.
- [x] `uv run python -m pytest -q` passes the full suite locally with no segfault and no
      `Fatal Python error` in stderr.
- [~] A CI run on the branch shows **all seven jobs green** (`test` × 4, `test-locked`,
      `security`, `docs`). Record the run id in the CHANGELOG entry. **BLOCKED:** no push
      authorization in this session; CHANGELOG v1.17.1 documents the local-measurement fallback
      used instead, per the task's own instructions. A human must push and verify this.
- [x] `--cov-fail-under` equals the CI-measured coverage rounded down to the nearest 5.
      (Measured locally at 80% per the documented fallback; see CHANGELOG v1.17.1.)
- [x] `activeContext.md` no longer claims a green suite without naming the CI run that proves it.

**Phase Risks**
- **RISK-01-01:** `ProcessPoolExecutor` adds per-server child-process startup cost (~1–2 s on
  Windows under `spawn`). *Mitigation:* the pool is created once per server and reused for every
  call, so the cost is paid at server start, not per tool call. Verified locally: four
  consecutive calls to a persistent pool returned in normal sweep time.
- **RISK-01-02:** Tool arguments and results must cross a process boundary. *Mitigation:* every
  registry tool already accepts JSON-shaped scalars/lists and returns a dict that the server
  immediately `json.dumps`. `_call_tool_in_child` serializes **inside** the child, so only `str`
  crosses back and no result object needs to be picklable.
- **RISK-01-03:** Raising the extras in CI could surface *new* failures that were previously
  skipped (`test_deck.py`, `test_mcp_server.py` never ran in the `test` job). *Mitigation:* run
  the full suite with all extras locally first — it passes today at 338 tests — and treat any new
  failure as in-scope for this hotfix, since it was always broken and merely hidden.

### PHASE-02 - The adversarial fixture set (v1.18.0)

**Goal**
Make the physics falsifiable. Add synthetic feeders chosen so that each of the 8 registry criteria
binds on at least one of them, and add a parameterized test that fails if any criterion becomes
unreachable. Change no production code.

**Tasks**
- [x] TASK-02-01: Create `tests/fixtures/weak/Master.dss` — a 22 kV feeder with a realistic source
      impedance and a long line, designed so rising PV drives **overvoltage** and **flicker**, and
      a high `load_mult` scenario drives **undervoltage**.
- [x] TASK-02-02: Create `tests/fixtures/constrained/Master.dss` — same topology as `weak` but with
      `normamps` sized to the feeder's own export current so **line_overload** binds before the
      transformer does.
- [x] TASK-02-03: Create `tests/fixtures/lossy/Master.dss` — a high-resistance feeder where export
      drives network losses well above the zero-PV baseline, so the **losses** criterion binds at
      `losses_max_increase_pct=10.0`.
- [ ] TASK-02-04: Create `tests/fixtures/weak/interrupting_ratings.yaml` — the sidecar that
      activates the **protection** criterion. This is the first end-to-end test of the sidecar
      path (`results.collect_input_files` already includes it in the manifest hash set).
- [ ] TASK-02-05: **Measure and tune.** Write a throwaway script that runs
      `sweep(fixture, [0, 25, 50, 100, 200, 400, 800], losses_max_increase_pct=10.0,
      interrupting_ratings=<sidecar>)` over each new fixture and prints the per-criterion counts
      per level (the pattern is `criteria.count_from(sample, c) for c in criteria.CRITERIA`).
      Tune until the acceptance criterion below holds, then delete the script.
      **Acceptance criterion:** for each criterion, there exists a fixture and a ladder level
      where its count is `0` at a lower level and `> 0` at a higher level — i.e. the criterion
      *transitions*, so it is genuinely bound by penetration rather than violated at every level.
      **Tuning levers, in order of preference:** line `length` (km) → source `MVAsc3` →
      `normamps` → load `kw`. Do not change `_synthesize_pv`'s sizing rule.
- [ ] TASK-02-06: Set the protection rating in the sidecar from the measurement, not from a guess:
      run `solver.fault_study(fixture)` at zero PV, take the target bus's baseline `Isc` in kA, and
      set the rating to `round(baseline_ka * 1.01, 3)` so PV-driven fault-current rise is what
      crosses it.
- [ ] TASK-02-07: Create `tests/test_criteria_binding_matrix.py` with the parameterized test and
      the tie-break test described in **Test Specs**.
- [ ] TASK-02-08: Add a test that the smart-inverter comparison produces a **non-zero** uplift on
      the `weak` fixture — the assertion that was impossible before this phase.
- [ ] TASK-02-09: Document the fixture set in `tests/fixtures/README.md` (create): one paragraph
      per fixture stating which criteria it exists to bind and which lever tunes it.
- [ ] TASK-02-10: Bump to `1.18.0`, add the CHANGELOG entry, update `activeContext.md`.

**File Changes**
- `tests/fixtures/weak/Master.dss` (create). Starting values — **tune per TASK-02-05**:
  ```dss
  ! Weak 22 kV feeder: realistic source impedance + long line, so PV actually
  ! moves voltage. Exists to bind overvoltage / undervoltage / flicker.
  Clear
  Set DefaultBaseFrequency=50
  New Circuit.weak basekv=22 pu=1.0 phases=3 bus1=src MVAsc3=150 MVAsc1=150 x1r1=4 x0r0=4
  New Line.l1 bus1=src bus2=mid phases=3 R1=0.40 X1=0.42 C1=3.0 length=10 units=km normamps=400
  New Transformer.t1 phases=3 windings=2 buses=[mid, lv] conns=[wye, wye] kvs=[22, 0.4] kvas=[2500, 2500] xhl=6 %loadloss=1
  New Load.load1 phases=3 bus1=lv conn=wye kv=0.4 kw=2000 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2
  Set Voltagebases=[22, 0.4]
  Calcvoltagebases
  ```
- `tests/fixtures/constrained/Master.dss` (create): copy `weak/Master.dss`, change
  `Circuit.weak` → `Circuit.constrained`, and set `Line.l1 normamps=200`. Rationale: 8 MW export
  at 22 kV is `8000 / (sqrt(3) × 22) ≈ 210 A`, so a 200 A conductor overloads before the 2.5 MVA
  transformer's 65 A high-side limit is the binding element. Verify with TASK-02-05.
- `tests/fixtures/lossy/Master.dss` (create): copy `weak/Master.dss`, change the circuit name to
  `lossy`, and raise `Line.l1 R1` to `1.2` with `length=10`. Rationale: losses scale with `I²R`,
  so a 3× resistance under heavy export lifts total losses far above the zero-PV baseline.
- `tests/fixtures/weak/interrupting_ratings.yaml` (create): a mapping of bus name → kA, e.g.
  `mid: 3.98`. The exact value comes from TASK-02-06's measurement.
- `tests/test_criteria_binding_matrix.py` (create): the matrix test, the tie-break test, and the
  smart-inverter uplift test.
- `tests/fixtures/README.md` (create): fixture inventory and tuning notes.
- `pyproject.toml` (modify): `version = "1.18.0"`.
- `CHANGELOG.md` (modify), `activeContext.md` (modify).
- **Leave alone:** `tests/fixtures/mini/Master.dss` and `examples/feeder-4160/Master.dss`. The
  golden regression test `tests/test_golden_mini_feeder.py` pins literal HC values against `mini`;
  changing it would break an intentional regression guard.

**Function Signatures**
- `None — no code interfaces change in this phase.` (Test helpers only; if a shared helper is
  extracted, it belongs in `tests/test_criteria_binding_matrix.py`, not in `src/`.)

**Test Specs**
- `test_every_criterion_binds_on_some_fixture(criterion_key)` — parameterized over
  `[c.key for c in dss_grid.criteria.CRITERIA]` (8 params). For each criterion, sweep the fixture
  designated for it and assert the count **transitions from 0 to > 0** across the ladder.
  Expected mapping after tuning:
  | criterion | fixture | scenario |
  |---|---|---|
  | `overvoltage` | `weak` | `peak` (`load_mult=1.0`) |
  | `undervoltage` | `weak` | `high_load` (`load_mult=2.5`), zero PV |
  | `xfmr_overload` | `mini` | `peak` — already binds today at 400% |
  | `line_overload` | `constrained` | `peak` |
  | `reverse_flow` | `mini` | `peak` — already binds today at 100% |
  | `protection` | `weak` + sidecar | `peak` |
  | `flicker` | `weak` | `peak` |
  | `losses` | `lossy` with `losses_max_increase_pct=10.0` | `peak` |
  Failure message must name the criterion and the fixture, so a future contributor who breaks a
  criterion learns which fixture was supposed to catch it.
- `test_binding_criterion_breaks_ties_by_declaration_order()` — construct a list of `HCSample`
  objects **directly** (no OpenDSS solve) where `overvoltage` and `line_overload` both first
  violate at `penetration_pct=100.0`. → `binding_criterion(samples) == "overvoltage"`, because
  `overvoltage` is declared before `line_overload` in `CRITERIA`. This is the first test of the
  tie-break path (ASM-006).
- `test_smart_inverter_uplift_is_nonzero_on_weak_feeder()` —
  `smart_inverter_comparison(Path("tests/fixtures/weak/Master.dss"), penetrations_pct=[0.0, 100.0, 200.0, 400.0, 800.0], mode="volt-var")`
  → `result["delta_sg"] > 0.0`. On the current fixtures this returns exactly `0.0`; on `weak` it
  must be positive because volt-var absorption lowers the voltage rise that binds overvoltage.
  If tuning cannot produce a positive delta, record the measured value and treat it as a PHASE-03
  finding rather than weakening the assertion.
- `test_protection_sidecar_is_read_from_disk()` — run `sweep` on `weak` **without** passing
  `interrupting_ratings`, and confirm `n_protection_violations == 0` at every level (criterion
  off by default); then run `dss-grid protection tests/fixtures/weak/Master.dss` via
  `typer.testing.CliRunner` and confirm the sidecar-derived ratings produce at least one flagged
  bus in `protection.csv`.
- Edge case — determinism: sweeping each new fixture twice in the same process yields identical
  `HCSample` values (guards against control-loop state leaking between solves).

**Dependencies**
- PHASE-01 (a green suite is a precondition for trusting any new red test).

**Exit Criteria**
- [ ] `uv run python -m pytest -q tests/test_criteria_binding_matrix.py` passes with 8 of 8
      parameterized cases green.
- [ ] `uv run python -m pytest -q tests/test_golden_mini_feeder.py` still passes with **no literal
      changed** — this phase must not move any existing golden value.
- [ ] `uv run python -m pytest -q` full suite green; CI green on all seven jobs.
- [ ] `tests/fixtures/README.md` documents each fixture's purpose and tuning lever.
- [ ] The throwaway tuning script from TASK-02-05 is **not** committed.

**Phase Risks**
- **RISK-02-01:** A criterion may resist binding without absurd parameters (e.g. `undervoltage`
  and `overvoltage` on the same feeder pull in opposite directions). *Mitigation:* use distinct
  **scenarios** (`load_mult`) on one feeder rather than distinct feeders — `sweep()` already
  accepts a `scenarios` list, and the `weak` fixture is designed for exactly this.
- **RISK-02-02:** Adding fixtures adds real OpenDSS solves and lengthens the suite (currently
  ~158 s locally, and the matrix test sweeps 3 feeders × 7 levels). *Mitigation:* mark the matrix
  test with the existing `@pytest.mark.slow` marker declared in `pyproject.toml`, keep the ladder
  to at most 7 levels, and confirm the total suite stays under 5 minutes in CI.
- **RISK-02-03:** New fixtures immediately expose the physics bugs PHASE-03 is meant to fix,
  turning this phase red. *Mitigation:* DEC-003 — record the finding and `xfail` the specific
  assertion with a comment naming the PHASE-03 task that will remove the `xfail`. Do not fix
  production code in this phase.

### PHASE-03 - Physics repairs, now provable (v1.19.0)

**Goal**
Fix the three physical-fidelity defects the research brief measured, each now verifiable against
a fixture that can actually detect the difference.

**Tasks**
- [ ] TASK-03-01: Add an explicit dispatch posture to the BESS builders so the battery charges
      instead of idling (ASM-002).
- [ ] TASK-03-02: Thread `bess_dispatch` through `build_private_wire` → `_build_near_private_wire`
      / `_build_far_private_wire` → `size_bess_for_constraints` → `studies.run_private_wire_study`
      → `cli.private_wire`, and record the resolved value in the manifest `config` block.
- [ ] TASK-03-03: Apply the same fix to `hosting_capacity.place_bess_at_bus`, which has the
      identical omission and is used by the locational/BESS-placement paths.
- [ ] TASK-03-04: Replace the vacuous assertions in
      `tests/test_plan4_phase3_bess_sizing.py::test_size_bess_for_constraints_mini_fixture` with a
      test that the sized BESS **actually clears** the back-feed constraint it was sized for.
- [ ] TASK-03-05: Route `_stochastic_trial_violation_free` through `criteria.total_sg_violations`
      so the stochastic path shares the registry, with an explicit, parameterized opt-out for the
      criteria Monte-Carlo genuinely cannot afford per trial.
- [ ] TASK-03-06: Record the active criteria subset in `stochastic.json` and render it in the
      study report's stochastic section, so a reader can see which criteria the P50 is measured
      against.
- [ ] TASK-03-07: Report unconverted element classes from `crosscheck.solve_pandapower` so the
      "<0.5% agreement" claim is bounded by what was actually compared.
- [ ] TASK-03-08: Remove any `xfail` markers PHASE-02 added under RISK-02-03 and confirm the
      underlying assertions now pass.
- [ ] TASK-03-09: Update `README.md`'s private-wire and stochastic sections and the
      "Scope decisions" list in `activeContext.md` to state the new dispatch default and the
      stochastic criteria subset. Bump to `1.19.0`, add the CHANGELOG entry.

**File Changes**
- `src/dss_grid/private_wire.py` (modify): add `bess_dispatch: str = "charging"` to
  `_build_near_private_wire`, `_build_far_private_wire`, `build_private_wire`, and
  `size_bess_for_constraints` (and to `_build_and_check`, which forwards it). In
  `_build_near_private_wire`, append the dispatch state to the `New Storage.` command:
  `State=Charging` for `"charging"`, `State=Discharging` for `"discharging"`, and **nothing** for
  `"idling"` (preserving today's behavior when explicitly requested). Raise `ValueError` for any
  other value, matching how `_issue_inverter_control_commands` rejects unknown modes. Add
  `bess_dispatch` to `PrivateWireResult`.
- `src/dss_grid/hosting_capacity.py` (modify): add the same `state`-aware dispatch to
  `place_bess_at_bus`. Note its existing `state: float = 0.5` parameter is **`%stored` (state of
  charge), not dispatch state** — do not overload it; add a separate `dispatch: str = "charging"`
  parameter and leave `state` alone. Leave every other function in this file untouched.
- `src/dss_grid/hosting_capacity.py` (modify): rewrite `_stochastic_trial_violation_free` to build
  an `HCSample` from the checks it runs and return
  `criteria.total_sg_violations(sample) == 0 and not sample.reverse_flow`, with the criteria it
  does not evaluate left at `0`. Add a module-level
  `STOCHASTIC_CRITERIA: tuple[str, ...] = ("overvoltage", "undervoltage", "xfmr_overload",
  "line_overload", "reverse_flow")` documenting exactly which criteria the Monte-Carlo path
  evaluates, and why protection/flicker/losses are excluded (each requires an extra solve or a
  per-scenario baseline, multiplying trial cost). Update the docstring to name **all** exclusions,
  not just protection and flicker.
- `src/dss_grid/hosting_capacity.py` (modify): add `criteria_evaluated: list[str]` to
  `StochasticHCResult`.
- `src/dss_grid/cli.py` (modify): `stochastic` command writes `criteria_evaluated` into
  `stochastic.json`; `private_wire` command gains a
  `--bess-dispatch` option (`charging|idling|discharging`, default `charging`).
- `src/dss_grid/studies.py` (modify): `run_private_wire_study` gains `bess_dispatch: str =
  "charging"`, forwards it to both `size_bess_for_constraints` and `build_private_wire`, and adds
  it to the `config` and `extra` dicts passed to `write_run_provenance`.
- `src/dss_grid/reporting/study.py` (modify): in `_render_stochastic_section`, print the
  `criteria_evaluated` list when present; fall back to today's wording when absent (older runs).
- `src/dss_grid/crosscheck.py` (modify): add `skipped_elements: dict[str, int]` to
  `CrossCheckResult` (element class name → count). Populate it in `_build_net` by counting
  `dss.Capacitors.Count()`, `dss.RegControls.Count()`, `dss.Storages.Count()`, and any
  `Transformer` with more than 2 windings. Do **not** add conversion logic for them — the goal is
  an honest boundary, not a fuller importer.
- `src/dss_grid/reporting/csv.py` (modify): include `skipped_elements` in the crosscheck CSV rows.
- `tests/test_plan4_phase3_bess_sizing.py` (modify): replace
  `test_size_bess_for_constraints_mini_fixture`'s two vacuous assertions.
- `tests/test_stochastic_hc.py` (modify): add the criteria-subset assertions.
- `tests/test_phase6_crosscheck.py` (modify): add the skipped-elements assertion.
- `README.md`, `activeContext.md`, `CHANGELOG.md`, `pyproject.toml` (modify).

**Function Signatures**
- `_build_near_private_wire(dss: Any, *, point_of_connection: str, line_length_km: float, remote_pv_kw: float, remote_bess_kw: float, remote_bess_kwh: float, bess_dispatch: str = "charging", r1_per_km: float = DEFAULT_LINE_R1_PER_KM, x1_per_km: float = DEFAULT_LINE_X1_PER_KM, c1_per_km: float = DEFAULT_LINE_C1_PER_KM, normamps: float = DEFAULT_LINE_NORMAMPS) -> PrivateWireResult`
  — builds the near-case private wire; the returned `PrivateWireResult` now carries
  `bess_dispatch`.
- `build_private_wire(dss: Any, *, point_of_connection: str, line_length_km: float, remote_pv_kw: float, remote_bess_kw: float = 0.0, remote_bess_kwh: float = 0.0, scenario: str = "near", bess_dispatch: str = "charging", substation_sc_mva: float = 350.0, substation_xr_ratio: float = 9.0) -> PrivateWireResult`
  — raises `ValueError` for a `bess_dispatch` outside `{"charging", "idling", "discharging"}`.
- `size_bess_for_constraints(master_file: Path, *, point_of_connection: str, line_length_km: float, remote_pv_kw: float, lo_kw: float = 0.0, hi_kw: float = 5000.0, tol_kw: float = 10.0, duration_hours: float = 2.0, allow_export: bool = False, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, scenario: str = "near", bess_dispatch: str = "charging", substation_sc_mva: float = 350.0, substation_xr_ratio: float = 9.0) -> BESSizingResult`
  — unchanged semantics; the bisection now acts on a battery that dispatches.
- `place_bess_at_bus(dss: Any, bus: str, kw: float, kwh: float, *, state: float = 0.5, dispatch: str = "charging", suffix: str = "", charge_eff: float = 90.0, discharge_eff: float = 90.0) -> None`
  — `state` remains `%stored` (state of charge, 0–100); `dispatch` is the new dispatch posture.
- `_stochastic_trial_violation_free(dss: Any, master_file: Path, subset: list[tuple[str, str, str, int, float]], penetration_pct: float, total_kva: float, upper_pu: float, lower_pu: float, transformer_max_pu: float, line_max_pu: float) -> bool`
  — signature unchanged; body now derives its verdict from `criteria.total_sg_violations` over an
  `HCSample` plus the reverse-flow check.
- `CrossCheckResult.skipped_elements: dict[str, int]` — element class name → count of instances
  present in the OpenDSS circuit but absent from the pandapower model.

**Test Specs**
- `test_bess_actually_absorbs_export()`: on `tests/fixtures/mini/Master.dss`, build a near private
  wire at bus `src` with `line_length_km=10.0`, `remote_pv_kw=2000.0`, `remote_bess_kw=2000.0`,
  `remote_bess_kwh=4000.0`, then `Solve`. → `dss.Circuit.TotalPower()[0]` is **at least 1000 kW
  lower** than the same build with `remote_bess_kw=0.0`. Measured today the difference is 18.5 kW;
  with `State=Charging` it is 1,905 kW. Assert `> 1000.0` to leave headroom for solver variation.
- `test_bess_dispatch_idling_preserves_legacy_behavior()`: same build with
  `bess_dispatch="idling"` → the emitted `New Storage.` command contains **no** `State=` token,
  and net power differs from the no-BESS case by less than 200 kW.
- `test_bess_dispatch_rejects_unknown_value()`: `build_private_wire(..., bess_dispatch="bogus")`
  → raises `ValueError` whose message contains `charging`.
- `test_size_bess_for_constraints_clears_backfeed()` (replaces the vacuous test): call
  `size_bess_for_constraints(Path("tests/fixtures/mini/Master.dss"), point_of_connection="src",
  line_length_km=10.0, remote_pv_kw=2000.0, lo_kw=0.0, hi_kw=5000.0, tol_kw=100.0)`. → when
  `result.criteria_ok and result.backfeed_ok` is `True`, rebuilding the circuit at
  `result.bess_kw` and solving yields `checks.check_backfeed(dss, allow_export=False) == {}`;
  and rebuilding at `result.bess_kw - 2 * tol_kw` yields a **non-empty** backfeed dict (the
  bisection actually found a boundary). When `criteria_ok` is `False`, assert
  `result.binding` is one of the `CRITERIA` keys or `"backfeed"`/`"no_convergence"` — never a
  silently unbounded value.
- `test_stochastic_records_criteria_evaluated()`: run `stochastic_hosting_capacity` with
  `n_trials=3, seed=0` on `tests/fixtures/mini/Master.dss` → `result.criteria_evaluated ==
  ["overvoltage", "undervoltage", "xfmr_overload", "line_overload", "reverse_flow"]`.
- `test_stochastic_now_counts_reverse_flow()`: on `tests/fixtures/mini/Master.dss` with ladder
  `[0.0, 100.0, 200.0]` and `n_trials=5, seed=0` → every trial's HC is `<= 50.0`, because reverse
  flow binds at 100% on this feeder and is now part of the criteria set. Before this change the
  same call returned trials at 100.0 and 200.0.
- `test_stochastic_seed_determinism_preserved()`: two calls with `seed=0, n_trials=5` produce
  identical `p10/p50/p90` — the existing determinism guarantee must survive the refactor.
- `test_crosscheck_reports_skipped_storage()`: build a circuit with a `Storage` element, run
  `solve_pandapower` → `result.skipped_elements["Storage"] == 1`. On
  `tests/fixtures/mini/Master.dss` (no capacitors, regulators, or storage) →
  `result.skipped_elements == {}`.

**Dependencies**
- PHASE-02 (the fixtures that make the smart-inverter and criteria assertions meaningful).

**Exit Criteria**
- [ ] `test_bess_actually_absorbs_export` passes, demonstrating a > 1000 kW swing.
- [ ] No `xfail` markers from PHASE-02 remain in the test suite.
- [ ] `uv run python -m pytest -q tests/test_golden_mini_feeder.py` passes. If a golden literal
      moved, the change must be justified in the CHANGELOG the way v1.6.0's move was
      (physics reason stated, not a silent re-baseline).
- [ ] `uv run python -m pytest -q` green; CI green on all seven jobs.
- [ ] `README.md` states the BESS dispatch default and the stochastic criteria subset.

**Phase Risks**
- **RISK-03-01:** Adding `reverse_flow` to the stochastic criteria set will **lower** reported
  P10/P50/P90 on most feeders — a visible numeric change in a client-facing figure.
  *Mitigation:* this is a correction, not a regression. Document it in the CHANGELOG under
  `### Changed` with the before/after on the bundled fixture, exactly as v1.13.0 documented the
  ICA-SG behavior change.
- **RISK-03-02:** A charging BESS may prevent `size_bess_for_constraints` from converging on
  feeders where charging causes an **under**voltage before it clears the back-feed. *Mitigation:*
  `_build_and_check` already evaluates undervoltage and returns it as `binding`; the bisection
  will correctly report `criteria_ok=False, binding="undervoltage"`, which is a true and useful
  answer. Assert this path in a test on the `weak` fixture.
- **RISK-03-03:** `%stored=50` with `State=Charging` means the battery charges from a 50% start;
  OpenDSS may terminate charging within a snapshot if it computes the battery as full.
  *Mitigation:* snapshot mode has no time advance, so state of charge does not evolve; verified
  locally that a `State=Charging` element draws its rated power in a snapshot solve.

### PHASE-04 - Config integrity and the analytic tornado (v1.20.0)

**Goal**
Stop silently discarding user configuration, make the class of bug structurally impossible, fix
the two provenance-keying defects, and land the orphaned tornado analysis in a form that works
offline.

**Tasks**
- [ ] TASK-04-01: Change `run_tea_study` to accept a `TEAConfig` object instead of a scenario
      string, and `run_private_wire_study` to accept a `PrivateWireConfig`.
- [ ] TASK-04-02: Change `run_study` to pass `cfg.tea` and `cfg.private_wire` straight through.
- [ ] TASK-04-03: Add `tests/test_config_field_consumption.py` — the introspection guard that
      makes silent field-dropping fail the suite.
- [ ] TASK-04-04: Fix `results.git_commit` / `results.git_dirty` to resolve against the installed
      package's own tree rather than the process CWD.
- [ ] TASK-04-05: Fix `runs_registry._scan_one` to key input hashes on a path relative to the
      master file's directory rather than on basename.
- [ ] TASK-04-06: Replace `tea.tornado_sensitivity`'s REopt-based implementation with the analytic
      form in **S2**, and `tea.breakeven_distance_sweep`'s 9-solve loop with the closed form in
      **S3**.
- [ ] TASK-04-07: Wire the tornado into `run_tea_study` behind a `--tornado` CLI flag, writing
      `tea_tornado.csv` with the exact column schema `reporting/figures.py::_fig_tea_tornado`
      already reads (`parameter`, `case`, `value`, `npv_usd`).
- [ ] TASK-04-08: Reconcile `docs/study-config.md` with reality — every field it documents as
      settable must now actually be honored, and the `PrivateWireConfig.master_file` /
      `output_dir` fields must either be honored or removed from the model and the docs.
- [ ] TASK-04-09: Bump to `1.20.0`, CHANGELOG, `activeContext.md`.

**File Changes**
- `src/dss_grid/studies.py` (modify): change `run_tea_study`'s signature to take
  `cfg: TEAConfig` and delete the internal `load_tea_config({"scenario": scenario})` call — the
  caller now owns config resolution. `cli.tea` builds the config via
  `load_tea_config({"scenario": scenario})` and passes it. Change `run_private_wire_study` to take
  `cfg: PrivateWireConfig`. In `run_study`, pass `cfg.tea` and `cfg.private_wire` directly. Honor
  `private_wire.master_file` when set (falling back to `cfg.master_file`) and
  `private_wire.output_dir` when set (falling back to `cfg.output_dir / "private-wire"`).
- `src/dss_grid/config.py` (modify): add `PrivateWireConfig.bess_dispatch: str = "charging"` so
  PHASE-03's parameter is reachable from a study YAML. Make `PrivateWireConfig.master_file` and
  `output_dir` `Optional` with `None` defaults, since `run_study` supplies them — this removes
  the trap where a required-looking field is ignored.
- `src/dss_grid/cli.py` (modify): `tea` command builds a `TEAConfig` and passes it; add
  `--tornado` flag. `private_wire` command builds a `PrivateWireConfig` and passes it.
- `src/dss_grid/tea.py` (modify): rewrite `tornado_sensitivity` per **S2** — signature drops the
  `client` parameter and gains the base-case `TEAResult`. Rewrite `breakeven_distance_sweep` per
  **S3** — it now calls `client.solve_many` **once** (a single payload) instead of once per
  distance. Keep `interpolate_breakeven` (it is exercised by the closed-form fallback path and by
  existing tests).
- `src/dss_grid/results.py` (modify): `git_commit` and `git_dirty` default their `cwd` to
  `Path(__file__).resolve().parent` (the installed package tree) rather than `None`. Both already
  return `"unknown"` / `False` on failure, which is the correct answer for an installed wheel
  outside a git checkout. Add a `git_repo: str | None` field to the manifest recording which tree
  the commit came from, so the value is interpretable.
- `src/dss_grid/runs_registry.py` (modify): in `_scan_one`, key `input_hashes` on the path
  relative to the manifest's first input file's parent, falling back to the full path string when
  a relative path cannot be computed. Do **not** key on the absolute path — it is machine-specific
  and would make every cross-machine diff report spurious changes.
- `tests/test_config_field_consumption.py` (create): the introspection guard.
- `tests/test_tea_tornado.py` (modify): replace the single one-line config-default assertion with
  real coverage of the analytic tornado.
- `docs/study-config.md` (modify): reconcile the documented `TEAConfig` and `PrivateWireConfig`
  tables with what the code now honors.
- `pyproject.toml`, `CHANGELOG.md`, `activeContext.md` (modify).

**Function Signatures**
- `run_tea_study(master_file: Path, cfg: TEAConfig, *, from_run: Path | None = None, output_dir: Path = Path("runs/tea"), sweep_distance: bool = False, tornado: bool = False, load_profile_csv: Path | None = None, pv_profile_csv: Path | None = None) -> list[dict[str, Any]]`
  — runs the configured REopt scenarios using **the caller's** `TEAConfig`; returns one metric row
  per scenario.
- `run_private_wire_study(master_file: Path, cfg: PrivateWireConfig, *, size_bess: bool = False, output_dir: Path = Path("runs/private-wire")) -> dict[str, Any]`
  — returns `{"baseline_kw": float, "augmented_kw": float, "csv_path": str}`.
- `tornado_sensitivity(cfg: TEAConfig, base: TEAResult) -> list[dict[str, float | str]]`
  — returns 10 rows (5 parameters × {low, high}) with keys `parameter`, `case`, `value`,
  `npv_usd`, computed analytically per **S2**. Makes **no** network or REopt call.
- `breakeven_distance_sweep(cfg: TEAConfig, profiles: tuple[Sequence[float], Sequence[float]], run_inputs: dict[str, float], client: Any, *, far: bool = False) -> list[dict[str, float | None]]`
  — signature unchanged for call-site compatibility; internally issues **one** REopt solve and
  derives every row's `npv_usd` and the single `breakeven_km` per **S3**.
- `git_commit(cwd: Path | None = None) -> str` — signature unchanged; `None` now resolves to the
  installed package's directory, not the process CWD.
- `git_dirty(cwd: Path | None = None) -> bool` — same change.

**Test Specs**
- `test_study_honors_user_tea_config()`: build a `StudyConfig` from `examples/study.yaml` with
  `tea.discount_rate = 0.18` and `tea.fx_vnd_per_usd = 31000.0`, run `run_study`, then read the
  resulting `runs/.../tea/manifest.json`. → the recorded config's `discount_rate` is `0.18` and
  `fx_vnd_per_usd` is `31000.0`, **and** the emitted `tea_cashflow.csv`'s
  `discounted_cashflow_usd` column differs from the same run at `discount_rate = 0.10`. Today the
  manifest records 0.18 while the computation silently uses 0.10 — the second assertion is what
  catches that.
- `test_every_config_field_is_consumed()`: for each of `TEAConfig`, `PrivateWireConfig`,
  `HostingCapacityConfig`, and `StudyConfig`, assert every field name in `model_fields` appears
  either in the corresponding orchestrator function's signature/body source
  (`inspect.getsource`) or in an explicit module-level `_DELIBERATELY_UNUSED: dict[str, str]`
  mapping field name → reason. → passes with an empty or documented `_DELIBERATELY_UNUSED`.
  A newly added config field that nothing reads fails this test with a message naming the field.
- `test_tornado_is_offline_and_shaped_for_the_figure()`: call
  `tornado_sensitivity(load_tea_config(), base_result)` where `base_result` is built from
  `tests/fixtures/reopt/private-wire.json`. → returns exactly 10 rows; the set of `parameter`
  values equals the five field names; each parameter has one `"low"` and one `"high"` row; every
  `npv_usd` is a `float`; and `pandas.DataFrame(rows)` has the columns
  `_fig_tea_tornado` indexes (`parameter`, `case`, `npv_usd`). No network call is made (assert by
  passing a `REoptClient` with `transport=None` and no `api_key` — it must never be touched).
- `test_tornado_discount_rate_moves_npv_the_right_way()`: in the returned rows, the
  `discount_rate` `"high"` row's `npv_usd` is **strictly less than** the `"low"` row's — a higher
  discount rate reduces the present value of a positive future cashflow stream. This is the
  assertion that would catch a sign error in **S2**.
- `test_breakeven_matches_closed_form()`: for `wire_usd_per_km=100000.0`,
  `wire_termination_usd=75000.0`, `far=False`, and a base NPV `V₀ = 1_075_000.0` → the reported
  `breakeven_km` is `10.0` (`(1_075_000 − 75_000) / 100_000`). Edge case: `V₀ = 50_000.0` gives a
  negative breakeven, which falls outside `sweep_distances_km` → reported as `None`.
- `test_git_commit_resolves_package_tree_not_cwd(tmp_path, monkeypatch)`: `chdir` to a `tmp_path`
  that is not a git repository, then call `write_manifest`. → the manifest's `git_commit` is the
  dss-grid checkout's HEAD when running from a source checkout (not `"unknown"`), proving it no
  longer reads the CWD.
- `test_runs_diff_distinguishes_same_named_inputs(tmp_path)`: write two manifests whose
  `input_files` contain `a/Lines.dss` and `b/Lines.dss` with **different** hashes. →
  `diff_runs` reports both as distinct entries and does **not** collapse them; changing only
  `b/Lines.dss` between two runs produces exactly one `input_changes` entry and
  `same_inputs_different_results is False`.

**Dependencies**
- PHASE-02. (Independent of PHASE-03 — PHASE-03 and PHASE-04 may be executed in either order or
  in parallel, but both must precede PHASE-05.)

**Exit Criteria**
- [ ] `uv run python -m pytest -q tests/test_config_field_consumption.py` passes with
      `_DELIBERATELY_UNUSED` either empty or fully justified.
- [ ] `uv run dss-grid tea tests/fixtures/mini/Master.dss --scenario private-wire --tornado --output-dir runs/tornado-check`
      exits 0 **with no network access** and writes `runs/tornado-check/tea_tornado.csv` with 10
      data rows.
- [ ] `uv run dss-grid report runs/tornado-check` renders the tornado figure without error.
- [ ] `uv run mkdocs build --strict` passes and `docs/study-config.md` documents only fields the
      code honors.
- [ ] `uv run python -m pytest -q` green; CI green on all seven jobs.

**Phase Risks**
- **RISK-04-01:** Changing `run_tea_study`'s signature is a breaking API change for any external
  caller. *Mitigation:* the package is not published to PyPI (only GitHub Release artifacts), the
  only in-repo callers are `cli.tea` and `run_study`, and `agent._tool_tea_study` — update all
  three in the same commit and grep for others with
  `grep -rn "run_tea_study\|run_private_wire_study" src/ tests/`.
- **RISK-04-02:** The analytic tornado's NPV will not exactly equal a REopt-computed NPV.
  *Mitigation:* the repo already accepts this — `validate_recompute` tolerates a 5% gap between
  the recomputed and REopt NPV and raises above it. Reuse that function to assert the analytic
  base case stays within tolerance, and state in the CSV's report section that the tornado is
  computed on the recomputed cashflow.
- **RISK-04-03:** Making `PrivateWireConfig.master_file` optional changes an existing model's
  required-ness and could break YAML validation for someone relying on the error.
  *Mitigation:* `examples/study.yaml` supplies both fields; making them optional is strictly more
  permissive and cannot invalidate an existing config.

### PHASE-05 - The engine session (v1.21.0)

**Goal**
Give the process-global OpenDSS singleton one explicit owner, so exclusivity is enforced by the
type system rather than by a docstring, and generalize the solve cache to the paths that actually
cost time. Pure refactor: no behavioral change, no moved golden values.

**Tasks**
- [ ] TASK-05-01: Create `src/dss_grid/engine.py` with a `DssSession` context manager that owns
      engine acquisition, exclusivity, and the `Clear` / `Redirect` / place-PV / `Solve` sequence.
- [ ] TASK-05-02: Port `hosting_capacity.sweep` to `DssSession` with no change to its returned
      `HCSample` values.
- [ ] TASK-05-03: Port `private_wire._build_and_check` and
      `hosting_capacity._stochastic_trial_violation_free` to the same session.
- [ ] TASK-05-04: Re-point `mcp_server` at `DssSession` and confirm PHASE-01's process isolation
      is still the outer boundary (the session enforces in-process exclusivity; process isolation
      remains the cross-request boundary).
- [ ] TASK-05-05: Generalize `SolveCache` so `sweep()` benefits, keyed on the same content-address
      inputs the stochastic path already uses (model input hashes, penetration level, bus subset,
      voltage/thermal bounds) plus `control_mode`, `inverter_control`, and the scenario's
      `load_mult`.
- [ ] TASK-05-06: Bump `solve_cache.CACHE_SCHEMA` from `"2"` to `"3"`, because the cache key's
      *inputs* change. Document why in the CHANGELOG (the repo's stated rule is to bump on
      semantic change, and a widened key is a semantic change).
- [ ] TASK-05-07: Bump to `1.21.0`, CHANGELOG, `activeContext.md`, and update `solver.py`'s module
      docstring to point at `DssSession` as the enforcement mechanism.

**File Changes**
- `src/dss_grid/engine.py` (create): `DssSession` and its helpers. Must import `opendssdirect`
  lazily (via `solver._load_dss`) so the module stays importable without the engine.
- `src/dss_grid/hosting_capacity.py` (modify): `sweep`, `_stochastic_trial_violation_free`, and
  `_evaluate_base_case_full` use `DssSession`. **Leave `HCSample`, `hosting_capacity_sg`,
  `hosting_capacity_of`, and `binding_criterion` untouched** — they are pure functions over
  samples and are covered by the golden test.
- `src/dss_grid/private_wire.py` (modify): `_build_and_check` uses `DssSession`.
- `src/dss_grid/solver.py` (modify): docstring only — state that `DssSession` is now the
  enforcement point. Keep `_command`, `_load_dss`, `solve_snapshot`, and `analyze_snapshot`
  working as-is; many tests and the agent registry call them directly.
- `src/dss_grid/solve_cache.py` (modify): widen the key; bump `CACHE_SCHEMA` to `"3"`.
- `src/dss_grid/mcp_server.py` (modify): child-side dispatch acquires a `DssSession`.
- `tests/test_engine_session.py` (create): exclusivity and lifecycle tests.
- `pyproject.toml`, `CHANGELOG.md`, `activeContext.md` (modify).

**Function Signatures**
- `class DssSession` — context manager holding exclusive access to the process-global engine.
  - `__enter__(self) -> DssSession` — acquires the re-entrant lock and returns self.
  - `__exit__(self, exc_type, exc, tb) -> None` — releases the lock; never swallows exceptions.
  - `load(self, master_file: Path, *, voltage_bases_kv: list[float] | None = None, control_mode: str = "default") -> None` — issues `Clear`, `Redirect`, optional `Set Voltagebases` + `Calcvoltagebases`, and optional `Set ControlMode=OFF`.
  - `place_pv(self, factor: float, *, synthesize_if_missing: bool = True, inverter_control: str = "none") -> None` — scales existing PVSystems or synthesizes new ones at `factor * load_kVA` per load bus, then issues any `InvControl` commands.
  - `solve(self, *, load_mult: float = 1.0) -> SolveResult` — sets `LoadMult` when not 1.0 and solves; returns the existing `SolveResult` dataclass unchanged.
  - `sample(self, *, upper_pu: float, lower_pu: float, transformer_max_pu: float, line_max_pu: float, voltage_step_pct: float, penetration_pct: float, scenario: str, interrupting_ratings: dict[str, float] | None, protection_margin_pct: float | None, losses_base_kw: float | None, losses_max_increase_pct: float | None, faults_base: dict[str, float] | None) -> HCSample` — evaluates **every** criterion once, in one place, and returns the sample.
  - `raw(self) -> Any` — escape hatch returning the underlying `opendssdirect` module for code not yet ported.

**Test Specs**
- `test_sweep_results_unchanged_after_session_port()`: golden comparison — sweep
  `tests/fixtures/mini/Master.dss` over `[0.0, 25.0, 50.0, 100.0, 150.0, 200.0, 400.0, 800.0]`
  and assert every `HCSample` field equals the value recorded before the refactor. Capture the
  pre-refactor values by running the sweep on the PHASE-04 commit and committing them as a JSON
  fixture at `tests/fixtures/golden/sweep_mini_pre_session.json`.
- `test_session_is_exclusive()`: two threads each entering `DssSession` and asserting the second
  blocks until the first exits (use a `threading.Event` and a timeout; assert the observed order).
- `test_session_releases_on_exception()`: raise inside a `with DssSession()` block → the
  exception propagates unchanged **and** a subsequent `with DssSession()` acquires without
  blocking.
- `test_solve_cache_hit_on_repeated_sweep()`: sweep the same feeder twice with the same
  `SolveCache` instance → the second sweep's `cache.hits` is greater than 0 and the returned
  samples are identical to the first sweep's.
- `test_cache_schema_bump_invalidates_old_entries()`: an entry written under `CACHE_SCHEMA = "2"`
  is not read by a session running `"3"`.
- Regression guard: `tests/test_golden_mini_feeder.py`,
  `tests/test_criteria_binding_matrix.py`, and `tests/test_stochastic_hc.py` must all pass with
  **no literal changed**.

**Dependencies**
- PHASE-03 and PHASE-04. This is the highest-risk change in the plan and must land last, on top
  of a fixture set that can detect a behavioral regression.

**Exit Criteria**
- [ ] `uv run python -m pytest -q` green with **zero** golden literals modified across the whole
      suite.
- [ ] `tests/fixtures/golden/sweep_mini_pre_session.json` matches the post-refactor sweep exactly.
- [ ] `uv run python -m pytest -q tests/test_engine_session.py` passes, including the exclusivity
      and exception-release tests.
- [ ] Measured: a repeated `dss-grid hca` run against the same model and cache directory issues
      strictly fewer OpenDSS `Solve` commands than the first run. Record both counts in the
      CHANGELOG.
- [ ] CI green on all seven jobs.

**Phase Risks**
- **RISK-05-01:** A pure refactor of a 1,408-line module silently changing a number.
  *Mitigation:* the committed pre-refactor golden JSON (TASK-05-02) plus the PHASE-02 criteria
  matrix are specifically designed to catch this. Do not start this phase before both exist.
- **RISK-05-02:** Widening the `SolveCache` key without bumping `CACHE_SCHEMA` would serve stale
  verdicts computed under the old key. *Mitigation:* TASK-05-06 bumps it; the
  `test_cache_schema_bump_invalidates_old_entries` test enforces it.
- **RISK-05-03:** Scope creep into the `hosting_capacity.py` module split. *Mitigation:* the split
  is explicitly **out of scope** for this plan (see Context Snapshot). `DssSession` is the
  precondition for it; the split itself belongs to the follow-on plan.

## Gotchas

- **`dss.Circuit.TotalPower()[0]` sign.** Negative means the source is delivering power into a
  load-dominated circuit; positive means net export. `solve_snapshot` negates it before storing
  `total_power_kw`, but `checks.check_reverse_power_flow` reads the **raw** value and flags export
  when `> 0`. When writing a test that asserts on export, be explicit about which of the two you
  are reading. The PHASE-03 BESS test reads the raw `TotalPower()[0]`.
- **`place_bess_at_bus(state=...)` is `%stored` (state of charge), not dispatch state.** They are
  different OpenDSS properties. PHASE-03 adds a separate `dispatch` parameter precisely because
  overloading `state` would be a silent semantic collision.
- **`opendssdirect` raises `DSSException` on malformed commands and missing `Redirect` targets**,
  and **flags** (does not raise) a non-convergent solve via `dss.Solution.Converged()`. Do not add
  defensive error-string parsing to `solver._command` — errors already propagate. A non-convergent
  solve must be handled by checking the flag.
- **Penetration percent is relative to load kVA, not to feeder capacity.** `_synthesize_pv` sizes
  each new PVSystem at `factor * load_kVA` for every load bus. "800% penetration" on a 300 kW
  feeder is 2.4 MW of PV, not 800% of anything else. Fixture design in PHASE-02 depends on this.
- **`_scale_existing_pv` never lets rated kVA reach zero** (`new_kva = base_kva * factor if
  factor > 0 else base_kva`) because OpenDSS rejects `kVA=0`. A sweep including `0.0` therefore
  leaves existing PVSystems at their authored kVA with `Pmpp=0`, not removed.
- **`sweep()` sorts `penetrations_pct` ascending regardless of caller order**, because the
  protection and losses baselines are captured at the lowest level. Do not "preserve caller order"
  in any refactor.
- **The fault study must run before the flicker check.** `sweep()` calls `fault_study_in_place`
  while PV scaling is intact, then zeroes PV irradiance for the flicker comparison. Reordering
  these makes protection blind to DER fault contribution. PHASE-05's `DssSession.sample` must
  preserve this ordering.
- **`REoptClient` in fixture-replay mode raises `FixtureMissingError` for any payload not already
  cached**, because the cache key is a SHA-256 of the sorted-JSON payload. Any new REopt payload
  shape — including one produced by varying a config field — will miss. This is why the PHASE-04
  tornado is analytic (DEC-004).
- **`pytest.importorskip` at module scope silently removes a whole test file** from a run when the
  extra is missing, while leaving its module in the coverage denominator. This is the exact
  mechanism behind the CI failure PHASE-01 fixes; do not add a new `importorskip` file without
  also confirming the CI job installs that extra.
- **Manifests are written before the analysis completes** in `run_private_wire_study` (the
  `write_run_provenance` call precedes the first solve). A crashed run therefore leaves a manifest
  that `runs list` presents as complete. This plan does not fix it; do not be misled by it while
  debugging.
- **`ProcessPoolExecutor` on Windows and on Python 3.12 macOS uses the `spawn` start method**, so
  the worker function must be importable at module top level and its arguments must be picklable.
  `_call_tool_in_child` is defined at module scope for exactly this reason; do not convert it to a
  closure or a lambda.
- **`--cov-fail-under` must be set from a CI measurement, never a local one.** The whole defect
  PHASE-01 fixes is a floor calibrated in one environment and enforced in another.

## Verification Strategy

- **TEST-001** (PHASE-01): `uv run python -m pytest -q tests/test_mcp_server.py` → all tests pass,
  no `Fatal Python error` in stderr, process exit code 0.
- **TEST-002** (PHASE-01): `uv run python -m pytest -q` → full suite passes; exit code 0.
- **TEST-003** (PHASE-01): `gh run list --branch main --limit 1 --json conclusion` →
  `[{"conclusion":"success"}]`.
- **TEST-004** (PHASE-01): `gh run view <run-id> --json jobs -q '.jobs[] | "\(.conclusion) \(.name)"'`
  → seven lines, every one beginning `success`.
- **TEST-005** (PHASE-02): `uv run python -m pytest -q tests/test_criteria_binding_matrix.py -v` →
  8 parameterized cases, all passed, none skipped or xfailed.
- **TEST-006** (PHASE-02): `uv run python -m pytest -q tests/test_golden_mini_feeder.py` → passes
  with no source change to that file (`git diff --stat tests/test_golden_mini_feeder.py` is empty).
- **TEST-007** (PHASE-03):
  `uv run python -m pytest -q tests/test_plan4_phase3_bess_sizing.py -v` → the replaced
  `test_size_bess_for_constraints_clears_backfeed` and `test_bess_actually_absorbs_export` pass.
- **TEST-008** (PHASE-03): `uv run dss-grid stochastic tests/fixtures/mini/Master.dss --sweep 0,25,50,100 --n-trials 10 --seed 0 --output-dir runs/verify-stochastic`
  → exit 0; `runs/verify-stochastic/stochastic.json` contains a `criteria_evaluated` list of
  exactly five strings.
- **TEST-009** (PHASE-04): `uv run python -m pytest -q tests/test_config_field_consumption.py` →
  passes for all four config models.
- **TEST-010** (PHASE-04): `uv run dss-grid tea tests/fixtures/mini/Master.dss --scenario private-wire --tornado --output-dir runs/verify-tornado`
  → exit 0; `runs/verify-tornado/tea_tornado.csv` has a header plus exactly 10 data rows;
  `python -c "import pandas; d=pandas.read_csv('runs/verify-tornado/tea_tornado.csv'); print(sorted(d.columns))"`
  → `['case', 'npv_usd', 'parameter', 'value']`.
- **TEST-011** (PHASE-05): `uv run python -m pytest -q tests/test_engine_session.py` → passes,
  including exclusivity under two threads.
- **TEST-012** (every phase): `uv run ruff check src tests && uv run mypy` → both exit 0 with no
  findings.
- **MANUAL-001** (PHASE-01): register the server with an MCP client using
  `{"command": "dss-grid", "args": ["mcp", "--root", "./examples"]}`, issue two
  `sweep_hosting_capacity` calls in quick succession against
  `examples/feeder-4160/Master.dss`, and confirm both return results and the server process is
  still alive afterwards (`Get-Process -Name dss-grid` on Windows, `pgrep -f "dss-grid mcp"` on
  Linux/macOS).
- **MANUAL-002** (PHASE-02): open `tests/fixtures/README.md` and confirm every criterion in
  `dss_grid.criteria.CRITERIA` is named against a fixture, with no criterion listed as
  "not currently bound".
- **MANUAL-003** (PHASE-04): read the generated `runs/verify-tornado/STUDY_REPORT.md` and confirm
  the TEA section states the tornado is computed on the recomputed cashflow rather than on a REopt
  re-solve, so a client reader is not misled about its provenance.
- **OBS-001** (PHASE-01): the CHANGELOG entry for `v1.17.1` must name the failing run id
  (`30154125137`) and the passing run id that replaced it, so the fix is auditable against CI
  history rather than against a claim.
- **OBS-002** (PHASE-03): the CHANGELOG entry for `v1.19.0` must state the before/after
  stochastic P10/P50/P90 on `tests/fixtures/mini/Master.dss`, since RISK-03-01 makes those numbers
  move for a correct reason.
- **OBS-003** (PHASE-05): the CHANGELOG entry for `v1.21.0` must state the measured `Solve`-command
  count before and after cache generalization for one representative `dss-grid hca` run.

## Risks and Alternatives

- **RISK-001:** PHASE-02 may reveal that a criterion cannot be made to bind with any reasonable
  synthetic feeder (most likely `protection`, which depends on the sidecar path and on fault
  current rising with PV). *Mitigation:* the criterion's matrix entry may be satisfied by a
  **unit-level** test that constructs `HCSample` objects directly, provided the fixture-level
  attempt is documented in `tests/fixtures/README.md` with the measured numbers explaining why.
  A documented unit-level guard is acceptable; a silently missing criterion is not.
- **RISK-002:** The plan spans five releases. Partial execution leaves the repo in a coherent but
  incomplete state. *Mitigation:* every phase is independently shippable and ends with a green CI
  and a tagged release. PHASE-01 alone is a complete, valuable change. PHASE-03 and PHASE-04 are
  mutually independent.
- **RISK-003:** `activeContext.md` and the phase reports have asserted a green suite without
  checking CI, which is how the current failure went unnoticed for a full release.
  *Mitigation:* OBS-001 makes the run id a required artifact of the PHASE-01 CHANGELOG entry;
  apply the same rule to every subsequent phase's report.
- **ALT-001:** *Fix the MCP crash with a `threading.Lock` around `reg.call`, keeping
  `asyncio.to_thread`.* **Not chosen.** A lock restores exclusivity but still enters the engine
  from arbitrary pool threads. The single-dedicated-thread variant was verified working on
  Windows (8 calls, sequential and contended) but the CI segfault occurred on **Linux** with a
  single call, so thread affinity behaves differently per platform and cannot be relied on.
  Process isolation was verified end-to-end locally (correct results under four concurrent
  submits, errors surfacing as data, pool usable after an error) and matches `solver.py`'s own
  documented invariant. See ASM-001.
- **ALT-002:** *Lower `--cov-fail-under` to 75 so CI passes without changing the extras.*
  **Not chosen.** It would make the gate pass while leaving `mcp_server.py` and `deck.py`
  genuinely untested in the job that gates merges — and it would leave the MCP segfault in
  `test-locked` unaddressed, so `main` would stay red anyway.
- **ALT-003:** *Vendor the IEEE 13-bus benchmark feeder as the primary new fixture.*
  **Not chosen for this plan.** Its licensing and provenance need checking before committing it
  (ASM-005), and a benchmark's value is external validation, not criterion coverage — a published
  13-bus case is not designed to bind this tool's eight criteria. Purpose-built synthetic fixtures
  do that job directly. External benchmark validation is deferred to ALT-004's follow-on plan.
- **ALT-004:** *Fold QSTS-based hosting capacity, Monte-Carlo TEA, the `Experiment` abstraction,
  the `hosting_capacity.py` split, static run-site export, and unbalanced analysis into this plan.*
  **Not chosen.** Each depends on this plan's foundations (a green suite, falsifiable fixtures, a
  session-owned engine, honest config threading). They belong to a follow-on plan written after
  PHASE-05 lands, when `DssSession` exists and the module split's boundaries are obvious rather
  than arbitrary.

## Suggested Next Step

Execute **PHASE-01**. It is a hotfix with two file changes in `src/`, two in `.github/workflows/`,
and two new tests; it is independently shippable as `v1.17.1`; and its exit criteria (all seven CI
jobs green, with the run id recorded) are verifiable before PHASE-02 begins. Do not start PHASE-02
until `gh run list --branch main --limit 1 --json conclusion` returns `success`.
