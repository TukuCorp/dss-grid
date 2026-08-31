---
title: "Hosting-Capacity Metric Fidelity, Analysis Parity, and Scale"
date: "2026-08-26"
status: "complete — all five phases verified in the codebase at v2.4.0 (criteria.hosting_capacity_overall, damped volt-var with both strict xfails gone, LOCATIONAL_CRITERIA/--config parity, DssSession.trial + pre_inplace goldens, evaluation.py and 20 agent tools); suite re-run 475 passed / 0 xfailed. The four per-phase release tasks stay unticked: shipped as one squashed commit with only the v2.4.0 tag, so tags v2.0.0–v2.3.0 were never pushed."
request: "Turn research/2026-08-26-dss-grid-metric-fidelity-and-scale-brainstorm.md into a multi-phase implementation plan: fix the hosting-capacity aggregation, close the ASM-004 volt-var gap, bring the locational path to parity, cut the per-trial model reload, and separate the engine from criteria evaluation"
plan_type: "multi-phase"
research_inputs:
  - "research/2026-08-26-dss-grid-metric-fidelity-and-scale-brainstorm.md"
---

# Plan: Hosting-Capacity Metric Fidelity, Analysis Parity, and Scale

## Objective

`dss-grid` computes one headline number — the ICA-SG hosting capacity — that every
CSV, study report, slide deck, agent tool, and run-diff quotes. That number is
aggregated across operating scenarios with `max()`, so it reports the capacity of
the **most permissive** scenario instead of the binding one. This plan replaces the
aggregation with the conservative definition every cited standard uses, fixes the
two downstream conclusions the bug was masking (a fabricated controls delta and a
falsely-declared-impossible smart-inverter uplift), brings the per-bus locational
path up to the same criteria and scenario coverage as the sweep, removes the
8×-measured per-trial model reload, and separates engine ownership from criteria
evaluation.

## Context Snapshot

- **Current state:**
  - `hosting_capacity_sg` / `hosting_capacity_of` / `hosting_capacity`
    (`src/dss_grid/hosting_capacity.py:1117-1147`) return
    `max(penetration_pct for clean samples)` over a sample list that spans **every
    scenario**. Measured on the bundled fixtures with the ladder
    `0,25,50,100,150,200` and scenarios `peak` (`load_mult=1.0`) + `min_load`
    (`load_mult=0.3`): `mini` reports 200.0 where the binding scenario allows 150.0;
    `regulated` reports 100.0 where the binding scenario allows 50.0.
  - The same `max(clean)` formula is duplicated in
    `runs_registry._hc_from_result_samples` (`src/dss_grid/runs_registry.py:64-88`)
    and inline in `reporting/study.py` (`src/dss_grid/reporting/study.py:101-124`).
    The 2026-07-25 criteria-registry consolidation unified *which criteria count*
    but never unified *how penetration levels aggregate*, so three copies now agree
    on the same wrong answer.
  - `binding_criterion` (`src/dss_grid/hosting_capacity.py:1477`) uses the opposite
    convention — the **minimum** penetration at which any criterion first violates,
    across all scenarios, over **all 8 criteria including `reverse_flow`**. Since
    `reverse_flow` is declared `in_sg_envelope=False`, `dss-grid hca` prints an
    "ICA-SG HC" and a "Binding criterion" that cannot refer to the same envelope.
    Measured: `binding_criterion` returned `"reverse_flow"` for all seven bundled
    fixtures.
  - `tests/test_feature_efficacy_matrix.py` certifies the `controls` feature as
    falsifiable via a `+50.0` pp delta on `tests/fixtures/regulated/Master.dss`.
    Measured: under correct aggregation both control modes yield 50.0 and the delta
    is 0.0 — the certified delta is an artifact of the bug.
  - Two `xfail(strict=True)` markers
    (`tests/test_criteria_binding_matrix.py:167`,
    `tests/test_feature_efficacy_matrix.py:97`) record ASM-004: "the OpenDSS
    volt-var `InvControl` fails to converge once it absorbs reactive power … no
    tuning produced a stable nonzero uplift." Measured: the tuning campaign varied
    the circuit and never the controller —
    `_issue_inverter_control_commands` (`src/dss_grid/hosting_capacity.py:184`)
    never sets `deltaQ_factor` (OpenDSS default `0.7`, the canonical cause of
    `InvControl` limit-cycling). Adding `deltaQ_factor=0.1` plus tolerances
    converged every previously-raising case.
  - `locational_hosting_capacity` (`src/dss_grid/hosting_capacity.py:1079`) accepts
    no criteria bounds and no scenarios; `_exact_hosting_capacity`
    (`src/dss_grid/hosting_capacity.py:867`) hardcodes `upper_pu=1.05`,
    `lower_pu=0.95`, `transformer_max_pu=1.0`, `line_max_pu=1.0`,
    `voltage_step_pct=0.03` at three internal call sites. Every `dss-grid hca-map`
    number is therefore peak-load-only at ANSI Range A. Measured on
    `tests/fixtures/branched/Master.dss`: peak-only over-states per-bus HC by up to
    14.4% (`lv_b` 486 kVA vs 416 kVA at min-load).
  - `_evaluate_bus_pv_detail` (`src/dss_grid/hosting_capacity.py:520`) issues
    `Clear` + `Redirect "<master>"` before **every** trial solve. Measured on the
    944-bus SMART-DS feeder under `ref/`: 190 ms/trial reloading vs 23 ms/trial
    in-place — **8.1×**.
  - `SolveCache` is passed by exactly one of twenty CLI commands
    (`dss-grid stochastic`, `src/dss_grid/cli.py:729-757`).
  - `DssSession.sample()` (`src/dss_grid/engine.py:127-228`) evaluates all eight
    criteria, runs the fault study and the flicker DER-off re-solve, and builds an
    `HCSample`, forcing `engine.py` to lazily import `hosting_capacity`, `checks`,
    and `protection` from inside its own methods to dodge a circular import.
    `hosting_capacity.sweep` mutates `session._last_losses_kw` and
    `session._last_faults` from outside behind seven `# type: ignore[attr-defined]`
    comments — 7 of the 10 `type: ignore` comments in the whole `src/` tree (the
    remaining three are one `[index]` in `_evaluate_bus_pv_detail` and two
    `[attr-defined]` in `mcp_server.py`).
  - The agent tool registry exposes 15 tools; the CLI exposes 20 commands plus the
    `runs` group. `study`, `batch`, `charts`, `runs list`, and `runs diff` are
    unreachable from the agent and MCP surfaces.
- **Desired state:**
  - One aggregation implementation, in `src/dss_grid/criteria.py`, used by every
    consumer: per scenario, the largest penetration such that that level **and every
    lower evaluated level** is converged and violation-free; overall, the **minimum**
    across scenarios.
  - `dss-grid hca` reports an ICA-SG binding criterion and an ICA-OF binding
    criterion separately, each restricted to its own envelope.
  - `tests/fixtures/regulated/Master.dss` shows a nonzero controls delta under the
    corrected metric; both ASM-004 `xfail(strict=True)` markers are gone, replaced
    by passing assertions backed by a measured volt-var uplift.
  - `dss-grid hca-map` honours the same criteria bounds and the same scenario set as
    `dss-grid hca`, and records its criteria set in run provenance.
  - Every CLI command that runs a sweep accepts `--config <study.yaml>` and a
    `--cache-dir` / `--no-cache` pair.
  - Trial solves reuse the loaded circuit instead of re-parsing the master file.
  - `DssSession` owns engine access only; criteria evaluation lives in a separate
    module that takes a session.
- **Key repo surfaces:** `src/dss_grid/criteria.py`, `src/dss_grid/hosting_capacity.py`,
  `src/dss_grid/engine.py`, `src/dss_grid/solver.py`, `src/dss_grid/cli.py`,
  `src/dss_grid/studies.py`, `src/dss_grid/runs_registry.py`,
  `src/dss_grid/reporting/study.py`, `src/dss_grid/reporting/csv.py`,
  `src/dss_grid/agent.py`, `src/dss_grid/config.py`, `src/dss_grid/solve_cache.py`,
  `tests/fixtures/regulated/Master.dss`, `tests/fixtures/reactive/Master.dss`,
  `tests/fixtures/README.md`, `tests/test_criteria_binding_matrix.py`,
  `tests/test_feature_efficacy_matrix.py`, `tests/test_golden_mini_feeder.py`,
  `CHANGELOG.md`, `README.md`, `activeContext.md`, `docs/cli.md`,
  `docs/study-config.md`.
- **Out of scope:**
  - Porting `src/dss_grid/mcp_server.py` to the `mcp` 2.x API and unpinning
    `mcp>=1.2,<2`. Deferred deliberately; the extra installs and works today.
  - QSTS-based hosting capacity (making the time-series path produce the headline
    number).
  - Unbalanced / per-phase DER siting on single-phase laterals.
  - Geographic mapping from `Buscoords.dss`.
  - Publishing to PyPI, and generating an API reference into `docs/`.
  - Splitting `src/dss_grid/hosting_capacity.py` into submodules.
  - Any change to REopt, TEA, private-wire economics, or the deck builder.

## Environment & Conventions

- **Stack:** Python 3.11–3.12 only (`requires-python = ">=3.11,<3.13"`; the OpenDSS
  backend has no 3.13/3.14 wheels). Package manager: **`uv` with a committed
  `uv.lock`**; `pip` also works for a dev install. Build backend: `hatchling`.
  CLI: `typer`. Config models: `pydantic` v2. Engine: `opendssdirect.py>=0.9.4`.
  Cross-check engine: `pandapower>=2.14`. `mypy` is configured with
  `python_version = "3.12"` and `files = ["src"]`; the CI pytest matrix enforces
  real 3.11 compatibility.
- **Setup:** install **every** optional extra — several test files call
  `pytest.importorskip` and vanish from both the pass count and the coverage
  denominator otherwise:
  ```bash
  uv sync --extra dev --extra report --extra mcp --extra deck --extra tea
  ```
  or, equivalently, in an activated 3.11/3.12 virtualenv:
  ```bash
  pip install -e ".[dev,report,mcp,deck,tea]"
  ```
- **Build / Run:**
  ```bash
  uv run dss-grid --help
  uv run python -m build          # only if a local sdist/wheel is needed
  ```
- **Test:** full suite —
  ```bash
  uv run python -m pytest -q
  ```
  with the CI coverage gate —
  ```bash
  uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=86
  ```
  single test —
  ```bash
  uv run python -m pytest -q tests/test_feature_efficacy_matrix.py::test_every_feature_moves_its_own_number
  ```
  deselect the heavy multi-solve tests —
  ```bash
  uv run python -m pytest -q -m "not slow"
  ```
  Lint and type-check (both must be clean before any push):
  ```bash
  uv run ruff check src tests
  uv run mypy
  ```
  If a global `PYTHONPATH` is set in the shell it can shadow packaged dependencies;
  clear it for the command: `PYTHONPATH= uv run python -m pytest -q`.
- **Conventions & traps:**
  - `ruff` line-length 100, `target-version = "py311"`, rule set
    `["E","F","I","B","UP","RUF","ARG"]`. `tests/*` ignores `ARG001`/`ARG002`.
  - `pytest` runs with `--strict-markers`; the only registered custom marker is
    `slow`. Any new marker must be declared in `[tool.pytest.ini_options].markers`
    in `pyproject.toml` or collection fails.
  - `src/dss_grid/criteria.py` and `src/dss_grid/solve_cache.py` **must not** import
    `opendssdirect`, `pandas`, or anything that does — `runs_registry` imports them
    without the engine installed. Keep this invariant.
  - `opendssdirect` is a process-global singleton. Every engine entry in `src/`
    goes through `dss_grid.engine.DssSession`; `tests/test_engine_ownership.py`
    runs an `ast` scan that fails on any `_load_dss(...)` call outside
    `src/dss_grid/engine.py`. Do not add one.
  - Penetration levels are **percent of load kVA** (`float`, e.g. `150.0` means
    150%), never fractions. Hosting-capacity returns are also percent.
  - Per-bus locational hosting capacity is in **kVA** (`float`), not percent.
  - Voltages are **per-unit** (`float`, e.g. `1.05`). Loading limits are per-unit of
    rating. `voltage_step_pct` is a **fraction**, not a percent: the shipped default
    `0.03` means a 3% step.
  - Currency in the TEA layer is USD unless a field name ends in `_vnd`; not touched
    by this plan.
  - Release convention (used by every prior phase in this repo): one phase = one
    version bump in `pyproject.toml` + a `## [x.y.z]` entry at the top of
    `CHANGELOG.md` + a push + a **single-tag** push once CI is green.
    `.github/workflows/ci.yml` has a `version-tag` job running
    `python scripts/check_version_tag.py`, which fails when `pyproject.toml`'s
    version does not match the newest `v*` tag reachable from `HEAD`. It is red **by
    design** between a version-bump push and its tag push. Escape hatch for
    in-development commits: `DSS_GRID_ALLOW_UNTAGGED=1`.
    Push tags **one at a time** (`git push origin vX.Y.Z`); a single push carrying
    more than three tags creates no workflow events at all.
- **Repo map:**
  ```
  src/dss_grid/
    criteria.py          8-criterion registry + shared aggregation helpers (no engine imports)
    hosting_capacity.py  sweep, exact/locational HC, stochastic HC, load HC, comparisons (1663 lines)
    engine.py            DssSession — the only door into opendssdirect
    solver.py            snapshot solve, QSTS, fault study, bus voltages
    checks.py            per-node violation checks (voltage, thermal, reverse flow, flicker)
    cli.py               20 typer commands + the `runs` group
    studies.py           run_study / run_tea_study / run_private_wire_study
    config.py            pydantic models incl. StudyConfig, load_study_config
    runs_registry.py     manifest scan + run diff (imports criteria, never the engine)
    solve_cache.py       content-addressed solve memoisation (no engine imports)
    reporting/           csv.py, study.py, figures.py, narrative.py, meta.py
  tests/
    fixtures/            7 synthetic .dss feeders + golden/ JSON + README.md inventory
    _golden.py           shared golden comparison helpers (field-kind split)
  ```

## Research Inputs

- From `research/2026-08-26-dss-grid-metric-fidelity-and-scale-brainstorm.md`:
  - `hosting_capacity_sg` aggregates with `max()` across all scenarios. Measured
    shipped-vs-correct on the bundled fixtures (ladder `0,25,50,100,150,200`,
    scenarios peak + min_load): `mini` 200.0 vs 150.0; `regulated` 100.0 vs 50.0;
    `weak` 50.0/50.0; `constrained` 200.0/200.0; `lossy` 25.0/25.0; `branched`
    200.0/200.0; `reactive` 200.0/200.0.
  - The `+50.0` pp controls delta on `regulated` is entirely an artifact: under
    correct aggregation, `control_mode="default"` gives per-scenario
    `{min_load: 50.0, peak: 100.0}` → 50.0 and `control_mode="off"` gives
    `{min_load: 50.0, peak: 50.0}` → 50.0, so `delta_sg = 0.0`.
  - ASM-004 is a controller-tuning defect, not an OpenDSS limitation. Adding
    `deltaQ_factor=0.1 VarChangeTolerance=0.005 VoltageChangeTolerance=0.0005
    RefReactivePower=VARMAX` with `Set MaxControlIter=500` converged every case that
    previously raised `(#485) Max Control Iterations Exceeded`, including on
    `tests/fixtures/weak/Master.dss`.
  - The shipped `reactive/` fixture is tuned to X/R = 8, where no export overvoltage
    forms at all — measured max p.u. voltage *falls* with penetration (1.0067 at
    300% → 0.9953 at 800%). Volt-var needs both an `R·P`-driven rise and enough `X`
    for `Q` to have leverage; measured effective band X/R ≈ 0.7–2.2.
  - `locational_hosting_capacity` runs peak-only at hardcoded ANSI limits.
    Measured on `branched` with `hi=6000, tol_kva=10`: `end_b` 996 kVA peak-only vs
    891 kVA with min_load; `lv_a` 498 vs 428; `lv_b` 486 vs 416.
  - Trial solves re-parse the master file: 190 ms/trial (`Clear` + `Redirect`) vs
    23 ms/trial in-place on a 944-bus SMART-DS feeder — 8.1×. A locational map on
    that feeder is ~20 trials/bus × 944 buses ≈ 60 minutes single-threaded, of which
    ~53 minutes is re-parsing an unchanged file.
  - `_evaluate_qsts_step` calls `checks.check_voltage_violations` twice per step
    (once for the `"overvoltage"` key, once for `"undervoltage"`), doing two full
    `AllBusNames` × `SetActiveBus` × `puVmagAngle` passes for one result that
    already returns both.

## Assumptions and Constraints

- **ASM-001:** The intended ICA-SG definition is the conservative one — minimum
  across evaluated scenarios, monotone from the lowest evaluated level. Grounded in
  `criteria.py`'s own citations (CA Rule 21 ICA, EPRI DRIVE) and in the fact that
  `binding_criterion_from_counts` and `_evaluate_bus_pv_detail` already implement
  the conservative convention. — **BINDING DEFAULT:** implement exactly this; treat
  the `max()` in `hosting_capacity_sg` as the outlier.
- **ASM-002:** Penetration levels below the lowest evaluated level are **not**
  assumed clean. If a ladder starts at `25.0` and `25.0` is clean, the reported HC
  for that scenario is `25.0`. — **BINDING DEFAULT:** report the last clean level
  actually evaluated; never extrapolate below the ladder.
- **ASM-003:** A scenario whose lowest evaluated level already violates yields
  `0.0` for that scenario, and therefore `0.0` overall. — **BINDING DEFAULT:** yes,
  `0.0`; do not fall back to any other scenario's value.
- **ASM-004:** Duplicate `(scenario, penetration_pct)` entries can occur when a
  caller passes a ladder with repeats. — **BINDING DEFAULT:** a level is clean only
  if **every** entry for that `(scenario, penetration_pct)` pair is converged and
  violation-free.
- **ASM-005:** Changing the headline number is acceptable and is the point of
  PHASE-01. — **BINDING DEFAULT:** ship it as a **major** version bump (`v2.0.0`)
  with a `### Changed — breaking` block in `CHANGELOG.md` listing the before/after
  value for every bundled fixture.
- **ASM-006:** The damped volt-var settings generalise beyond the fixtures they were
  measured on. Not verified against the `ref/` SMART-DS feeders (that tree is
  git-ignored and may be absent from a fresh checkout). — **BINDING DEFAULT:** ship
  the damped values as the default **and** expose `deltaq_factor`,
  `var_change_tolerance`, `voltage_change_tolerance`, and `max_control_iter` as
  keyword parameters so a per-feeder override is possible without editing source.
- **ASM-007:** Locational hosting capacity should default to the same scenario set
  the sweep uses. — **BINDING DEFAULT:** default `scenarios=None` resolves to
  `[{"name": "peak", "load_mult": 1.0}, {"name": "min_load", "load_mult": 0.3}]`,
  matching `dss-grid hca` and `ScenarioConfig`.
- **ASM-008:** The in-place trial refactor must not change any analysis value.
  — **BINDING DEFAULT:** capture pre-change golden JSON fixtures **before** editing
  (the pattern already used by `tests/fixtures/golden/*_pre_port.json`) and assert
  byte-equality of discrete fields plus `rel=1e-8` on continuous fields via
  `tests/_golden.py`.
- **ASM-009:** The `ref/UDICO Hosting Capacity Analysis/` tree is git-ignored and
  may not exist in the executor's checkout. — **BINDING DEFAULT:** every test and
  verification command in this plan must pass using only `tests/fixtures/`; treat
  any `ref/`-based timing as optional and non-blocking.
- **CON-001:** `src/dss_grid/criteria.py` must remain importable without
  `opendssdirect`, `pandas`, or `numpy`. The new aggregation helpers go there and
  must use only the standard library.
- **CON-002:** `tests/test_engine_ownership.py` fails the build on any
  `_load_dss(...)` call outside `src/dss_grid/engine.py`. All new engine access goes
  through `DssSession`.
- **CON-003:** Every fixture under `tests/fixtures/` is a synthetic `.dss` file
  authored in this repo. Do not add a third-party or proprietary model.
- **CON-004:** `pytest` runs with `--strict-markers`. Declare any new marker in
  `pyproject.toml` before using it.
- **DEC-001:** `hosting_capacity`, `hosting_capacity_sg`, and `hosting_capacity_of`
  keep their names and signatures; only their arithmetic changes. External callers
  (`agent.py`, `cli.py`, `studies.py`, `mcp_server.py`) need no signature updates.
- **DEC-002:** `binding_criterion(samples)` keeps its current meaning (all eight
  criteria, i.e. the ICA-OF envelope) so existing assertions in
  `tests/test_criteria_binding_matrix.py:122,163` stay green. Two new functions
  `binding_criterion_sg` and `binding_criterion_of` make the envelope explicit, and
  the CLI and study report switch to them.
- **DEC-003:** The `regulated` fixture re-tune is a single-token change:
  `pu=1.0` → `pu=1.01` on the `New Circuit.regulated` line. Measured under correct
  aggregation with the default ladder `0,25,50,100,150,200`: controls-on
  `{min_load: 50.0, peak: 50.0}` → 50.0, controls-off `{min_load: 25.0, peak: 50.0}`
  → 25.0, `delta_sg = +25.0`, stable across repeated runs. Do not change `kvar`,
  the `CapControl` settings, or the `RegControl` settings.
- **DEC-004:** The `reactive` fixture re-tune changes the line to
  `R1=0.60 X1=0.90 … normamps=800` and the transformer to `kvas=[5000, 5000]`, and
  the smart-inverter ladder to `[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]`.
  Measured under correct aggregation with the damped controller: no control
  `{min_load: 150.0, peak: 100.0}` → 100.0, volt-var
  `{min_load: 150.0, peak: 150.0}` → 150.0, `delta_sg = +50.0`, stable across
  repeated runs. The shipped 3-point ladder `[0.0, 100.0, 200.0]` is too coarse and
  yields `delta_sg = 0.0` — it must be replaced wherever the smart-inverter
  assertion uses it.
- **DEC-005:** Versions for this plan: PHASE-01 → `2.0.0`, PHASE-02 → `2.1.0`,
  PHASE-03 → `2.2.0`, PHASE-04 → `2.3.0`, PHASE-05 → `2.4.0`.

## Specification

### S1 — Hosting-capacity aggregation

Let a sweep produce entries `E = {(s, p, c, v)}` where

- `s` — scenario name (string, e.g. `"peak"`, `"min_load"`)
- `p` — penetration level in **percent of load kVA** (float, e.g. `150.0`)
- `c` — converged flag (bool)
- `v` — violation count for the envelope being measured (int ≥ 0)

For the **ICA-SG** envelope, `v = Σ count_from(sample, criterion)` over
`criteria.sg_criteria()` — the seven criteria with `in_sg_envelope=True`
(`overvoltage`, `undervoltage`, `xfmr_overload`, `line_overload`, `protection`,
`flicker`, `losses`).

For the **ICA-OF** envelope, `v = v_SG + (1 if reverse_flow else 0)`.

Define, for each scenario `s`, the ascending distinct level list
`P_s = sort({p : (s,p,·,·) ∈ E})`, and

    clean(s, p) = AND over every entry (s,p,c,v) ∈ E of (c is True AND v = 0)

(the conjunction over duplicates is ASM-004). Then

    HC(s) = max{ p ∈ P_s : clean(s, q) is True for every q ∈ P_s with q ≤ p }
          = 0.0 when clean(s, min(P_s)) is False

In words: walk that scenario's levels from lowest to highest and stop at the first
level that failed to converge or recorded any violation; the hosting capacity for
that scenario is the last level before the stop. If the very lowest evaluated level
already fails, the scenario's hosting capacity is `0.0`.

Finally

    HC_overall = min over all scenarios s of HC(s)
               = 0.0 when E is empty

**Worked example** (measured on `tests/fixtures/regulated/Master.dss` after the
DEC-003 re-tune, ladder `0,25,50,100,150,200`, `control_mode="off"`):

| scenario | 0% | 25% | 50% | 100% | 150% | 200% | HC(s) |
|---|---|---|---|---|---|---|---|
| `peak` | clean | clean | clean | violates | violates | violates | 50.0 |
| `min_load` | clean | clean | violates | violates | violates | violates | 25.0 |

`HC_overall = min(50.0, 25.0) = 25.0`. The shipped formula returns
`max(0,25,50 [peak] ∪ 0,25 [min_load]) = 50.0`.

### S2 — Binding criterion, per envelope

`binding_criterion_from_counts(entries, keys)` ranks criteria by the **lowest**
penetration at which each first records a nonzero count, across all scenarios, and
breaks ties by declaration order in `CRITERIA`. `keys` restricts which criteria are
considered:

- `binding_criterion_sg(samples)` passes `keys = tuple(c.key for c in sg_criteria())`
  — the seven SG criteria, excluding `reverse_flow`.
- `binding_criterion_of(samples)` passes `keys = tuple(c.key for c in CRITERIA)` —
  all eight.

`binding_criterion(samples)` remains an alias for `binding_criterion_of` (DEC-002).

### S3 — Volt-var control command set

`_issue_inverter_control_commands(dss, mode, *, deltaq_factor, var_change_tolerance,
voltage_change_tolerance, max_control_iter)` emits, for `mode="volt-var"`:

```
New XYCurve.dssgrid_vv1547b npts=4 Xarray=(0.92,0.98,1.02,1.08) Yarray=(0.44,0,0,-0.44)
New InvControl.dssgrid_vv mode=VOLTVAR voltage_curvex_ref=rated
    vvc_curve1=dssgrid_vv1547b deltaQ_factor=<deltaq_factor>
    VarChangeTolerance=<var_change_tolerance>
    VoltageChangeTolerance=<voltage_change_tolerance>
    RefReactivePower=VARMAX eventlog=no
Set MaxControlIter=<max_control_iter>
```

and, for `mode="volt-watt"`:

```
New XYCurve.dssgrid_vw1547 npts=2 Xarray=(1.06,1.10) Yarray=(1.0,0.0)
New InvControl.dssgrid_vw mode=VOLTWATT voltage_curvex_ref=rated
    voltwatt_curve=dssgrid_vw1547 deltaQ_factor=<deltaq_factor>
    VarChangeTolerance=<var_change_tolerance>
    VoltageChangeTolerance=<voltage_change_tolerance> eventlog=no
Set MaxControlIter=<max_control_iter>
```

Symbol meanings, all dimensionless unless stated:

- `deltaQ_factor` — the fraction of the computed reactive-power correction applied
  per control iteration. OpenDSS default `0.7`; **new default `0.1`**. Lower damps
  the control loop and is what stops the limit cycle.
- `VarChangeTolerance` — convergence tolerance on the per-iteration change in
  reactive power, as a fraction of the inverter's `VARMAX`. New default `0.005`.
- `VoltageChangeTolerance` — convergence tolerance on the per-iteration change in
  terminal voltage, in per-unit. New default `0.0005`.
- `RefReactivePower=VARMAX` — the reference the volt-var curve's Y-axis is taken
  against; pins the curve to the inverter's maximum reactive capability rather than
  to available watts, so the curve means the same thing at every irradiance.
- `MaxControlIter` — control-loop iteration cap. New default `500`.

Any `mode` other than `"volt-var"` or `"volt-watt"` still raises `ValueError`.

### S4 — In-place trial protocol (PHASE-04)

Replacing `Clear` + `Redirect` per trial. For one bus and one scenario:

1. Load the circuit **once**: `Clear`, `Redirect "<master>"`, and — only when
   `load_mult != 1.0` — `Set LoadMult=<load_mult>`.
2. For each trial value `kva`:
   a. If a trial PVSystem from a previous iteration exists, re-enable and re-size
      it: `Edit PVSystem.<name> enabled=yes bus1=<bus> phases=<phases> kV=<kv>
      kVA=<kva> Pmpp=<kva>`.
   b. Otherwise create it via the existing `place_pv_at_bus`.
   c. `Solve`.
   d. Read the criteria.
   e. Disable it before the next trial: `Edit PVSystem.<name> enabled=no`.
3. After the last trial, disable the trial element and, if the caller needs the
   pristine base circuit again, reload once.

Constraint: OpenDSS rejects `kVA=0`. A trial at `kva <= 0` must **not** create or
re-enable the element; it is equivalent to the base case with the trial element
disabled.

Constraint: the flicker check needs a DER-off re-solve. With the trial element
disabled, that is `Edit PVSystem.<name> enabled=no` followed by `Solve` — no
reload, and no `irradiance=0` edit to undo.

## Phase Summary

| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | One correct hosting-capacity aggregation, used everywhere; ICA-SG/ICA-OF binding criteria split; `regulated` re-tuned | None | `criteria.hosting_capacity_by_scenario`/`_overall`, corrected `hosting_capacity_sg`/`_of`, `binding_criterion_sg`/`_of`, `tests/test_hc_aggregation.py`, v2.0.0 |
| PHASE-02 | Close ASM-004: damped volt-var controller and a correctly-tuned `reactive` fixture; delete both `xfail(strict=True)` markers | PHASE-01 | Tunable `_issue_inverter_control_commands`, re-tuned `tests/fixtures/reactive/Master.dss`, passing smart-inverter assertions, v2.1.0 |
| PHASE-03 | Locational path honours criteria bounds and scenarios; `--config` on every sweep command; `run_study` composes the remaining analyses | PHASE-01 | `LOCATIONAL_CRITERIA`, parameterised `exact_hosting_capacity`/`locational_hosting_capacity`, `--config` flags, extended `StudyConfig`, v2.2.0 |
| PHASE-04 | Remove the per-trial model reload; memoise QSTS probes; wire `SolveCache` into every sweep command | PHASE-03 | `DssSession.trial()`, in-place `_evaluate_bus_pv_detail`, solve-count regression tests, v2.3.0 |
| PHASE-05 | Separate engine ownership from criteria evaluation; close agent/CLI tool parity | PHASE-04 | `src/dss_grid/evaluation.py`, `SweepBaseline`, 5 new agent tools, v2.4.0 |

## Detailed Phases

### PHASE-01 - One Correct Hosting-Capacity Aggregation (v2.0.0)

**Goal**
Replace the `max()`-across-scenarios aggregation with the S1 definition in a single
shared implementation, route all four existing copies through it, split the binding
criterion by envelope, and re-tune `tests/fixtures/regulated/Master.dss` so the
controls delta survives the correction.

**Tasks**
- [x] TASK-01-01: Add `hosting_capacity_by_scenario` and `hosting_capacity_overall`
      to `src/dss_grid/criteria.py`, implementing S1 exactly, using only the
      standard library (CON-001).
- [x] TASK-01-02: Add `sg_violation_count(source)` and `of_violation_count(source)`
      to `src/dss_grid/criteria.py` so every caller derives `v` the same way.
      `of_violation_count` is `total_sg_violations(source)` plus `1` when the
      `reverse_flow` criterion counts nonzero.
- [x] TASK-01-03: Add a `keys: Sequence[str] | None = None` keyword parameter to
      `criteria.binding_criterion_from_counts`; when supplied, only criteria whose
      key is in `keys` are considered, in `CRITERIA` declaration order.
- [x] TASK-01-04: Rewrite `hosting_capacity`, `hosting_capacity_sg`, and
      `hosting_capacity_of` in `src/dss_grid/hosting_capacity.py` to build the S1
      entry list from the sample list and delegate to
      `criteria.hosting_capacity_overall`. Keep the three names and signatures
      (DEC-001). `hosting_capacity` stays an alias for the ICA-SG value, matching
      today's behaviour asserted by `tests/test_agent_registry_parity.py:59`.
- [x] TASK-01-05: Add `hosting_capacity_sg_by_scenario(samples)` and
      `hosting_capacity_of_by_scenario(samples)` to
      `src/dss_grid/hosting_capacity.py`, returning the per-scenario dict, so the
      CLI and the study report can show the breakdown that explains the overall
      number.
- [x] TASK-01-06: Add `binding_criterion_sg(samples)` and
      `binding_criterion_of(samples)` to `src/dss_grid/hosting_capacity.py` per S2;
      leave `binding_criterion` as an alias for `binding_criterion_of` (DEC-002).
- [x] TASK-01-07: Replace `_hc_from_result_samples` in
      `src/dss_grid/runs_registry.py` with a delegation to
      `criteria.hosting_capacity_overall`, preserving its
      `tuple[float | None, float | None]` return type and its `None, None` result
      for an empty sample list.
- [x] TASK-01-08: Replace the inline aggregation block in
      `src/dss_grid/reporting/study.py` (the `hc_sg_peak` / `hc_sg_min` /
      `hc_of_peak` / `hc_of_min` computation) with
      `criteria.hosting_capacity_by_scenario`, and add `hc_sg_overall` /
      `hc_of_overall` values taken from `criteria.hosting_capacity_overall`.
- [x] TASK-01-09: Change `_study_executive_summary` in
      `src/dss_grid/reporting/study.py` to quote the **overall** ICA-SG and ICA-OF
      numbers, to name the SG-binding and OF-binding criteria separately, and to
      state which scenario binds. Add `binding_sg`, `binding_of`, and
      `binding_scenario` parameters; keep `hc_sg_peak` / `hc_of_peak` parameters so
      the per-scenario table keeps rendering.
- [x] TASK-01-10: Update `dss-grid hca` in `src/dss_grid/cli.py` to print the
      per-scenario breakdown and both binding criteria, replacing the single
      `Binding criterion:` line.
- [x] TASK-01-11: Re-tune `tests/fixtures/regulated/Master.dss` per DEC-003 —
      change `pu=1.0` to `pu=1.01` on the `New Circuit.regulated` line and update the
      fixture's header comment to record the new measured numbers.
- [x] TASK-01-12: Update the `regulated` section of `tests/fixtures/README.md` with
      the DEC-003 measured numbers and add a short paragraph explaining that the
      controls delta is measured against the **binding** scenario.
- [x] TASK-01-13: Add `tests/test_hc_aggregation.py` covering the S1 rules with
      hand-constructed `HCSample` lists (no engine required beyond the dataclass
      import) plus one engine-backed regression on `tests/fixtures/mini/Master.dss`.
- [x] TASK-01-14: Run the full suite. Record which existing tests changed value and
      update only those whose literals the corrected metric legitimately moves; do
      not weaken any assertion.
- [ ] TASK-01-15: Bump `pyproject.toml` to `2.0.0`, add a `## [2.0.0]` CHANGELOG
      entry with a `### Changed — breaking` block listing shipped-vs-corrected
      hosting capacity for all seven bundled fixtures, push, verify CI green, then
      push the tag `v2.0.0` alone.

**File Changes**
- `src/dss_grid/criteria.py` (modify): append the four new functions after
  `binding_criterion_from_counts`; add the `keys` parameter to
  `binding_criterion_from_counts`. Do not change `CRITERIA`, `Criterion`,
  `validate_subset`, `STOCHASTIC_CRITERIA`, `QSTS_CRITERIA`, `count_from`, or
  `total_sg_violations`. Do not add any import beyond `collections.abc` and
  `typing`.
- `src/dss_grid/hosting_capacity.py` (modify): replace the bodies of
  `hosting_capacity` (line ~1117), `hosting_capacity_sg` (~1123), and
  `hosting_capacity_of` (~1139); add the four new module-level functions after
  them; leave `HCSample`, `sweep`, `controls_comparison`,
  `smart_inverter_comparison`, and every locational function untouched in this
  phase.
- `src/dss_grid/runs_registry.py` (modify): rewrite the body of
  `_hc_from_result_samples` (line ~64). Leave `RunRecord`, `_scan_one`,
  `scan_runs`, `diff_runs`, and `_input_hash_keys` untouched.
- `src/dss_grid/reporting/study.py` (modify): replace the `if hca_rows:` block at
  lines ~103-124; extend `_study_executive_summary`'s signature and body; update
  its call site (~line 311). Leave `_render_validation_section`,
  `_render_protection_section`, `_render_stochastic_section`, `_count_col`,
  `_count_rev`, and `_binding_from_rows`'s row-parsing untouched except to pass
  `keys`.
- `src/dss_grid/cli.py` (modify): in `hca` (line ~196), import
  `binding_criterion_sg` / `binding_criterion_of` /
  `hosting_capacity_sg_by_scenario` and replace the three `console.print` lines
  after the table. Leave every other command untouched in this phase.
- `tests/fixtures/regulated/Master.dss` (modify): `pu=1.0` → `pu=1.01` on the
  `New Circuit.regulated` line; update the header comment block. Change nothing
  else — not `kvar=1400`, not the `CapControl` `ONsetting`/`OFFsetting`, not the
  `RegControl`.
- `tests/fixtures/README.md` (modify): rewrite the `regulated/Master.dss` section's
  measured numbers.
- `tests/test_hc_aggregation.py` (create): the S1 unit tests plus one engine-backed
  regression.
- `CHANGELOG.md` (modify): new `## [2.0.0]` section at the top.
- `pyproject.toml` (modify): `version = "2.0.0"`.
- `README.md` (modify): in the status blockquote, add one sentence stating that
  ICA-SG/ICA-OF are reported as the minimum across evaluated scenarios.
- `activeContext.md` (modify): record PHASE-01 shipped with the CI run id.

**Function Signatures**
- `criteria.hosting_capacity_by_scenario(entries: Sequence[tuple[str, float, bool, int]]) -> dict[str, float]`
  — maps scenario name to that scenario's hosting capacity in percent, per S1;
  `{}` for an empty input.
- `criteria.hosting_capacity_overall(entries: Sequence[tuple[str, float, bool, int]]) -> float`
  — the minimum over `hosting_capacity_by_scenario`'s values in percent; `0.0` for
  an empty input.
- `criteria.sg_violation_count(source: Any) -> int` — the summed violation count
  over the seven `in_sg_envelope=True` criteria for one sample, CSV row, or JSON
  sample mapping.
- `criteria.of_violation_count(source: Any) -> int` — `sg_violation_count(source)`
  plus `1` when `reverse_flow` counts nonzero.
- `criteria.binding_criterion_from_counts(entries: Sequence[tuple[float, Mapping[str, int]]], keys: Sequence[str] | None = None) -> str`
  — the key of the criterion that first binds, restricted to `keys` when supplied;
  `"none"` when nothing violates.
- `hosting_capacity.hosting_capacity_sg_by_scenario(samples: list[HCSample]) -> dict[str, float]`
  — per-scenario ICA-SG hosting capacity in percent.
- `hosting_capacity.hosting_capacity_of_by_scenario(samples: list[HCSample]) -> dict[str, float]`
  — per-scenario ICA-OF hosting capacity in percent.
- `hosting_capacity.binding_criterion_sg(samples: list[HCSample]) -> str`
  — the first-binding criterion restricted to the ICA-SG envelope.
- `hosting_capacity.binding_criterion_of(samples: list[HCSample]) -> str`
  — the first-binding criterion over all eight criteria.
- `reporting.study._study_executive_summary(*, hc_sg_overall: float, hc_of_overall: float, hc_sg_peak: float, hc_of_peak: float, binding_sg: str, binding_of: str, binding_scenario: str, n_under: int, n_over: int, n_xfmr: int, n_line: int, n_rev: int, use_llm: bool) -> str`
  — the executive-summary paragraph.

**Test Specs**
All `HCSample` literals below omit optional fields, which default to `0`/`0.0`.
Write a small helper in the new test module that builds an `HCSample` from
`(scenario, penetration_pct, n_overvoltages, reverse_flow)` with
`converged=True, min_pu_voltage=1.0, max_pu_voltage=1.0`.

- `hosting_capacity_by_scenario([("peak",0.0,True,0), ("peak",50.0,True,0), ("peak",100.0,True,1), ("min_load",0.0,True,0), ("min_load",50.0,True,1)])`
  → `{"peak": 50.0, "min_load": 0.0}`
- `hosting_capacity_overall(<same entries>)` → `0.0`
- `hosting_capacity_overall([])` → `0.0`
- `hosting_capacity_by_scenario([])` → `{}`
- Non-monotonic recovery — `hosting_capacity_by_scenario([("peak",0.0,True,0), ("peak",50.0,True,1), ("peak",100.0,True,0)])`
  → `{"peak": 0.0}` (the walk stops at 50.0; the clean 100.0 level is **not**
  promoted)
- Ladder not starting at zero — `hosting_capacity_by_scenario([("peak",25.0,True,0), ("peak",50.0,True,0)])`
  → `{"peak": 50.0}` (ASM-002: no extrapolation below 25.0)
- Non-convergence counts as a stop —
  `hosting_capacity_by_scenario([("peak",0.0,True,0), ("peak",50.0,False,0), ("peak",100.0,True,0)])`
  → `{"peak": 0.0}`
- Duplicate levels, conservative —
  `hosting_capacity_by_scenario([("peak",0.0,True,0), ("peak",50.0,True,0), ("peak",50.0,True,1)])`
  → `{"peak": 0.0}` (ASM-004: the dirty duplicate poisons the 50.0 level, so the
  walk stops there and 0.0 is the last clean level)
- Unsorted input — the same entries supplied in descending penetration order
  produce the identical result as ascending order.
- `sg_violation_count(HCSample(..., n_overvoltages=2, reverse_flow=True))` → `2`
- `of_violation_count(HCSample(..., n_overvoltages=2, reverse_flow=True))` → `3`
- `of_violation_count(HCSample(..., n_overvoltages=0, reverse_flow=True))` → `1`
- Engine-backed, on `tests/fixtures/mini/Master.dss` with ladder
  `[0.0, 25.0, 50.0, 100.0, 150.0, 200.0]` and scenarios
  `peak(1.0)` + `min_load(0.3)`: `hosting_capacity_sg(samples)` → `150.0` (the
  pre-change value was `200.0`), and `hosting_capacity_sg_by_scenario(samples)` →
  `{"peak": 200.0, "min_load": 150.0}`.
- Engine-backed, on `tests/fixtures/regulated/Master.dss` after the DEC-003 re-tune
  with the same ladder and scenarios: `hosting_capacity_sg` with
  `control_mode="default"` → `50.0`; with `control_mode="off"` → `25.0`;
  `controls_comparison(REGULATED)["delta_sg"]` → `25.0`.
- `binding_criterion_sg` on a sample list whose only violation is `reverse_flow`
  → `"none"`; `binding_criterion_of` on the same list → `"reverse_flow"`.
- Regression on the existing golden — `tests/test_golden_mini_feeder.py` with
  ladder `[0.0, 50.0, 100.0]`: `hosting_capacity_sg` stays `100.0` and
  `hosting_capacity_of` stays `50.0` (both scenarios are clean through that
  shorter ladder, so the correction does not move it). Do not edit that test.

**Dependencies**
- None.

**Exit Criteria**
- [ ] `uv run python -m pytest -q` passes with no `xfail` count change (still 2, both
      ASM-004; PHASE-02 removes them).
- [ ] `uv run ruff check src tests` and `uv run mypy` are clean.
- [ ] `grep -rn "max(clean" src/` returns nothing.
- [ ] The shipped-vs-corrected table for all seven bundled fixtures is recorded in
      `CHANGELOG.md` under `## [2.0.0]`.
- [ ] `controls_comparison(Path("tests/fixtures/regulated/Master.dss"))["delta_sg"]`
      returns `25.0`.
- [ ] `pyproject.toml` reads `version = "2.0.0"`, CI is green, and the tag `v2.0.0`
      exists on `origin`.

**Phase Risks**
- **RISK-01-01:** Fixing the aggregation turns
  `tests/test_feature_efficacy_matrix.py::test_every_feature_moves_its_own_number[controls]`
  red until the `regulated` re-tune lands. Mitigation: TASK-01-11 and TASK-01-04
  must be committed together; do not push an intermediate state.
- **RISK-01-02:** Several tests assert exact HC literals
  (`tests/test_golden_mini_feeder.py:66-67`,
  `tests/test_phase1_operating_envelope.py:155-157`,
  `tests/test_phase4_binding.py:91-92`, `tests/test_losses_criterion.py:59,71-72`,
  `tests/test_criteria_registry.py:168`,
  `tests/test_provenance_manifest.py:133`, `tests/test_runs_registry.py:51`).
  All of these use either a single scenario or the short `[0.0, 50.0, 100.0]` ladder
  on `mini`, where the corrected and shipped values coincide, so none is expected to
  move. Mitigation: run the suite before editing any literal, and change a literal
  only after confirming from the per-scenario breakdown that the corrected value is
  the right one.
- **RISK-01-03:** `criteria.py` must not gain a heavyweight import.
  `tests/test_criteria_registry.py` already guards importability; keep the new code
  standard-library only.

### PHASE-02 - Close ASM-004: Damped Volt-Var and a Correctly-Tuned Reactive Fixture (v2.1.0)

**Goal**
Make the IEEE 1547-2018 `InvControl` converge by damping the control loop, re-tune
`tests/fixtures/reactive/Master.dss` to a feeder where volt-var can actually
arrest a voltage rise, and replace both `xfail(strict=True)` markers with passing
assertions backed by a measured uplift.

**Tasks**
- [x] TASK-02-01: Add the four damping keyword parameters to
      `_issue_inverter_control_commands` in `src/dss_grid/hosting_capacity.py` and
      emit the S3 command set. Defaults: `deltaq_factor=0.1`,
      `var_change_tolerance=0.005`, `voltage_change_tolerance=0.0005`,
      `max_control_iter=500`.
- [x] TASK-02-02: Thread the same four parameters through
      `DssSession.place_pv` (`src/dss_grid/engine.py`), `hosting_capacity.sweep`,
      and `hosting_capacity.smart_inverter_comparison`, defaulting to the S3 values
      at every level (ASM-006).
- [x] TASK-02-03: Re-tune `tests/fixtures/reactive/Master.dss` per DEC-004:
      `New Line.l1 … R1=0.60 X1=0.90 C1=3.0 length=15 units=km normamps=800` and
      `New Transformer.t1 … kvas=[5000, 5000]`. Replace the entire ASM-004 header
      comment block with the new measured numbers and the explanation that volt-var
      needs both an `R·P` rise and `X` leverage.
- [x] TASK-02-04: Change `smart_inverter_comparison`'s default
      `penetrations_pct` from `[0.0, 25.0, 50.0, 100.0, 150.0, 200.0]` to
      `[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]` so the default ladder can
      resolve the uplift (DEC-004).
- [x] TASK-02-05: Delete the `@pytest.mark.xfail(strict=True, …)` decorator on
      `test_smart_inverter_uplift_is_nonzero_on_reactive_feeder` in
      `tests/test_criteria_binding_matrix.py` (line ~167) and change its ladder from
      `[0.0, 100.0, 200.0]` to `[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]`.
      Tighten the assertion to `result["delta_sg"] >= 25.0`.
- [x] TASK-02-06: Delete `_REACTIVE_XFAIL` and its use in the `parametrize` list in
      `tests/test_feature_efficacy_matrix.py`; change `_smart_inverter_delta`'s
      ladder to the DEC-004 ladder; raise the `smart_inverter` case's
      `min_abs_delta` from `1.0` to `25.0`.
- [x] TASK-02-07: Update the module docstring of
      `tests/test_feature_efficacy_matrix.py` — it currently states the ASM-004
      exception as fact. Replace it with the measured resolution.
- [x] TASK-02-08: Rewrite the "Measured finding: smart-inverter (volt-var)
      comparison" and "`reactive/Master.dss`" sections of
      `tests/fixtures/README.md` with the new numbers and root cause. Keep the
      `weak` fixture's `R·P` counter-example paragraph but correct its conclusion:
      the rise is arrested only partially, and the previous
      "cannot converge" claim was a controller-tuning artifact.
- [x] TASK-02-09: Add a unit test asserting the emitted command strings contain the
      damping tokens, so a future edit cannot silently drop them.
- [ ] TASK-02-10: Bump `pyproject.toml` to `2.1.0`, add the `## [2.1.0]` CHANGELOG
      entry recording the root cause and the measured uplift, push, verify CI green,
      then push the tag `v2.1.0` alone.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (modify): rewrite
  `_issue_inverter_control_commands` (line ~184); add the four parameters to
  `sweep` (~220) and `smart_inverter_comparison` (~1561) and forward them; change
  `smart_inverter_comparison`'s default ladder. Leave `place_pv_at_bus`,
  `place_bess_at_bus`, `_scale_existing_pv`, and `_synthesize_pv` untouched.
- `src/dss_grid/engine.py` (modify): add the four parameters to `place_pv` and
  forward them to `_issue_inverter_control_commands`. Leave `load`, `solve`,
  `sample`, `raw`, and the lock untouched.
- `tests/fixtures/reactive/Master.dss` (modify): the `Line.l1` and `Transformer.t1`
  lines plus the header comment block. Leave `Circuit.reactive`, both `Load`
  elements, `PVSystem.pv_mid`, `Set Voltagebases`, and `Calcvoltagebases`
  untouched.
- `tests/test_criteria_binding_matrix.py` (modify): remove one `xfail` decorator;
  change one ladder; tighten one assertion; update the affected docstring.
- `tests/test_feature_efficacy_matrix.py` (modify): remove `_REACTIVE_XFAIL` and
  its `parametrize` branch; change `_smart_inverter_delta`'s ladder; raise
  `min_abs_delta`; rewrite the module docstring.
- `tests/test_smart_inverter.py` (modify): add the command-string unit test from
  TASK-02-09.
- `tests/fixtures/README.md` (modify): the two smart-inverter sections.
- `CHANGELOG.md`, `pyproject.toml`, `activeContext.md` (modify): release bookkeeping.

**Function Signatures**
- `hosting_capacity._issue_inverter_control_commands(dss: Any, mode: str, *, deltaq_factor: float = 0.1, var_change_tolerance: float = 0.005, voltage_change_tolerance: float = 0.0005, max_control_iter: int = 500) -> None`
  — issues the S3 command set; raises `ValueError` for any `mode` other than
  `"volt-var"` or `"volt-watt"`.
- `engine.DssSession.place_pv(self, factor: float, *, synthesize_if_missing: bool = True, inverter_control: str = "none", deltaq_factor: float = 0.1, var_change_tolerance: float = 0.005, voltage_change_tolerance: float = 0.0005, max_control_iter: int = 500) -> None`
  — scales or synthesizes PV and, when `inverter_control != "none"`, issues the
  damped control commands.
- `hosting_capacity.smart_inverter_comparison(master_file: Path, penetrations_pct: list[float] | None = None, mode: str = "volt-var", *, deltaq_factor: float = 0.1, var_change_tolerance: float = 0.005, voltage_change_tolerance: float = 0.0005, max_control_iter: int = 500) -> dict[str, Any]`
  — the plain-vs-smart hosting-capacity comparison dict; `penetrations_pct=None`
  resolves to `[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]`.

**Test Specs**
- `smart_inverter_comparison(Path("tests/fixtures/reactive/Master.dss"), penetrations_pct=[0.0,50.0,100.0,150.0,200.0,300.0,400.0], mode="volt-var")`
  → `hc_plain_sg == 100.0`, `hc_smart_sg == 150.0`, `delta_sg == 50.0`.
- The same call repeated in the same process returns identical values
  (determinism).
- `smart_inverter_comparison(Path("tests/fixtures/weak/Master.dss"), penetrations_pct=[0.0,100.0,200.0], mode="volt-var")`
  → returns without raising, and `delta_sg >= 0.0`. (Before this phase the same
  call raised `(#485) Max Control Iterations Exceeded` on Windows. The existing
  test `test_smart_inverter_uplift_is_not_fabricated_on_resistive_feeder` already
  accepts both branches, so it stays green either way — do not weaken it.)
- `sweep(Path("tests/fixtures/reactive/Master.dss"), [0.0,50.0,100.0,150.0,200.0,300.0,400.0], scenarios=[{"name":"peak","load_mult":1.0},{"name":"min_load","load_mult":0.3}], inverter_control="volt-var")`
  → every returned `HCSample` has `converged is True`.
- Command-string test: capture the strings passed to `_command` by
  `_issue_inverter_control_commands(fake_dss, "volt-var")` and assert the
  `InvControl` line contains all of `deltaQ_factor=0.1`,
  `VarChangeTolerance=0.005`, `VoltageChangeTolerance=0.0005`,
  `RefReactivePower=VARMAX`, and that a `Set MaxControlIter=500` command is issued.
- `_issue_inverter_control_commands(fake_dss, "volt-var", deltaq_factor=0.3)`
  → the `InvControl` line contains `deltaQ_factor=0.3`.
- `_issue_inverter_control_commands(fake_dss, "not-a-mode")` → raises `ValueError`
  whose message contains `not-a-mode`.

**Dependencies**
- PHASE-01 (the uplift is invisible under the old aggregation — both readings are
  150.0).

**Exit Criteria**
- [ ] `uv run python -m pytest -q` reports **0 xfailed**.
- [ ] `grep -rn "ASM-004" tests/ src/` returns only historical CHANGELOG references.
- [ ] `uv run ruff check src tests` and `uv run mypy` are clean.
- [ ] `pyproject.toml` reads `version = "2.1.0"`, CI is green, tag `v2.1.0` pushed.

**Phase Risks**
- **RISK-02-01:** `deltaQ_factor=0.1` slows the control loop, so a feeder that
  converged in few iterations now needs more. Mitigation: `MaxControlIter=500`
  (up from 100) and the exposed override (ASM-006). If a bundled fixture's runtime
  grows materially, mark the affected test `@pytest.mark.slow` rather than
  loosening the damping.
- **RISK-02-02:** The re-tuned `reactive` fixture must still bind on *some*
  criterion within the ladder, or the efficacy assertion becomes vacuous.
  Mitigation: the measured result has `flicker` binding at 200% peak with control
  and 150% peak without — assert `hc_smart_sg < max(ladder)` in the test so a
  fixture that stops binding fails loudly.
- **RISK-02-03:** `tests/fixtures/README.md` and the fixture header currently assert
  a conclusion this phase reverses. Leaving them stale would be worse than the
  original bug. Mitigation: TASK-02-07 and TASK-02-08 are exit-blocking.

### PHASE-03 - Analysis Parity: Locational Criteria, Scenarios, and One Config (v2.2.0)

**Goal**
Make `dss-grid hca-map` evaluate the same criteria bounds and the same operating
scenarios as `dss-grid hca`, record its criteria set in provenance, give every
sweep-running command a `--config` flag, and let `run_study` compose the analyses it
currently omits.

**Tasks**
- [x] TASK-03-01: Add `LOCATIONAL_CRITERIA` to `src/dss_grid/criteria.py`, validated
      at import via `validate_subset`, with value
      `("overvoltage", "undervoltage", "xfmr_overload", "line_overload",
      "reverse_flow", "flicker")`, and a docstring recording that protection and
      losses are excluded because each needs a per-bus baseline the bisection cannot
      afford.
- [x] TASK-03-02: Add `upper_pu`, `lower_pu`, `transformer_max_pu`, `line_max_pu`,
      and `voltage_step_pct` keyword parameters to `exact_hosting_capacity` and
      `_exact_hosting_capacity` in `src/dss_grid/hosting_capacity.py`, and forward
      them to `_coarse_scan` and to both `_evaluate_bus_pv_cached` call sites inside
      `_exact_hosting_capacity`. Remove the hardcoded `1.05` / `0.95` / `1.0` /
      `1.0` / `0.03` literals from those three call sites.
- [x] TASK-03-03: Replace `_locational_hc_one`'s positional `args: tuple` with a
      frozen dataclass `LocationalJob` so the growing parameter set stays readable
      and picklable under the Windows `spawn` start method.
- [x] TASK-03-04: Add `scenarios`, `upper_pu`, `lower_pu`, `transformer_max_pu`,
      `line_max_pu`, and `voltage_step_pct` to `locational_hosting_capacity`, with
      `scenarios=None` resolving to the ASM-007 default pair, and forward them into
      every `LocationalJob`.
- [x] TASK-03-05: Add `--upper-pu`, `--lower-pu`, `--xfmr-max-pu`, `--line-max-pu`,
      `--voltage-step-pct`, `--config`, `--cache-dir`, and `--no-cache` options to
      `hca_map` in `src/dss_grid/cli.py`, and record `criteria_evaluated` (from
      `LOCATIONAL_CRITERIA`) plus the resolved scenarios and bounds in the run
      provenance `config` block.
- [x] TASK-03-06: Add a `--config <path>` option to `hca`, `controls`,
      `smart_inverter`, `sensitivity`, `stochastic`, and `timeseries` in
      `src/dss_grid/cli.py`. When supplied, load it with
      `config.load_study_config` and take `voltage`, `loading`, `scenarios`,
      `hca_penetrations_pct`, `interrupting_ratings`, `protection_margin_pct`, and
      `losses_max_increase_pct` from it; explicit command-line options still win.
- [x] TASK-03-07: Add `run_locational`, `run_controls`, `run_smart_inverter`, and
      `run_stochastic` boolean fields (all defaulting to `False`) plus
      `stochastic_trials: int = 50` and `stochastic_seed: int = 0` to `StudyConfig`
      in `src/dss_grid/config.py`, and extend `run_study` in
      `src/dss_grid/studies.py` to run each enabled analysis into the study output
      directory using the study's own bounds and scenarios.
- [x] TASK-03-08: Update `examples/study.yaml` and `examples/study-4160.yaml` with
      the new optional keys, commented out, and update `docs/study-config.md` and
      `docs/cli.md` to document every new flag and field.
- [x] TASK-03-09: Add `tests/test_locational_parity.py` asserting the locational
      path honours bounds and scenarios.
- [ ] TASK-03-10: Bump `pyproject.toml` to `2.2.0`, add the `## [2.2.0]` CHANGELOG
      entry — including a `### Changed` note that `dss-grid hca-map` numbers now
      reflect the binding scenario and are therefore lower than v2.1.0's — push,
      verify CI green, then push the tag `v2.2.0` alone.

**File Changes**
- `src/dss_grid/criteria.py` (modify): add `LOCATIONAL_CRITERIA` next to
  `STOCHASTIC_CRITERIA` and `QSTS_CRITERIA`.
- `src/dss_grid/hosting_capacity.py` (modify): `exact_hosting_capacity` (~785),
  `_exact_hosting_capacity` (~867), `_locational_hc_one` (~1006),
  `locational_hosting_capacity` (~1079), and the new `LocationalJob` dataclass.
  Leave `_coarse_scan`'s existing signature (it already accepts the bounds) and
  `_evaluate_bus_pv_detail`/`_evaluate_bus_pv`/`_evaluate_bus_pv_cached`
  signatures alone — only the arguments passed to them change.
- `src/dss_grid/cli.py` (modify): `hca` (~196), `hca_map` (~267), `controls`
  (~476), `timeseries` (~509), `sensitivity` (~582), `smart_inverter` (~687),
  `stochastic` (~724). Leave `tea`, `study`, `discover`, `batch`, `solve`,
  `private_wire`, `crosscheck`, `protection`, `report`, `charts`, `validate`,
  `agent`, `mcp`, and the `runs` group untouched.
- `src/dss_grid/config.py` (modify): add the six new `StudyConfig` fields. Leave
  `VoltageBounds`, `LoadingBounds`, `ScenarioConfig`, `PrivateWireConfig`, and
  `TEAConfig` untouched.
- `src/dss_grid/studies.py` (modify): extend `run_study` (~299). Leave
  `run_tea_study` and `run_private_wire_study` untouched.
- `examples/study.yaml`, `examples/study-4160.yaml` (modify): commented-out new keys.
- `docs/study-config.md`, `docs/cli.md` (modify): document the new fields and flags.
- `tests/test_locational_parity.py` (create): the parity tests.
- `CHANGELOG.md`, `pyproject.toml`, `activeContext.md` (modify): release bookkeeping.

**Function Signatures**
- `hosting_capacity.exact_hosting_capacity(master_file: Path, bus: str, kv: float, phases: int, *, lo: float = 0.0, hi: float = 10000.0, tol_kva: float = 1.0, scenarios: list[dict[str, Any]] | None = None, dss: Any | None = None, base_verdict: str | None = None, base_der_on_v: list[dict[str, float]] | None = None, cache: Any | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, voltage_step_pct: float = 0.03) -> float`
  — the maximum DER kVA at `bus` with zero violations across every supplied
  scenario.
- `hosting_capacity.LocationalJob` — frozen dataclass with fields
  `master_file: str`, `bus: str`, `kv: float`, `phases: int`, `hi: float`,
  `tol_kva: float`, `feeder: str`, `cache_dir: str | None`,
  `scenarios: tuple[tuple[str, float], ...]`, `upper_pu: float`,
  `lower_pu: float`, `transformer_max_pu: float`, `line_max_pu: float`,
  `voltage_step_pct: float`. Scenarios are carried as a tuple of
  `(name, load_mult)` pairs so the dataclass stays hashable and pickles cleanly.
- `hosting_capacity._locational_hc_one(job: LocationalJob) -> LocationalHCResult`
  — one bus's locational result.
- `hosting_capacity.locational_hosting_capacity(master_file: Path, buses: list[tuple[str, float, int]] | None = None, *, hi: float = 10000.0, tol_kva: float = 1.0, max_workers: int | None = None, feeder_label: str = "", cache: Any | None = None, scenarios: list[dict[str, Any]] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, voltage_step_pct: float = 0.03) -> list[LocationalHCResult]`
  — per-bus locational results sorted by bus name; `scenarios=None` resolves to
  peak(1.0) + min_load(0.3).

**Test Specs**
- `exact_hosting_capacity(Path("tests/fixtures/branched/Master.dss"), "lv_b", 0.4, 3, hi=6000.0, tol_kva=10.0, scenarios=[{"name":"peak","load_mult":1.0}])`
  → a value in the closed interval `[480.0, 500.0]` (measured 486).
- The same call with
  `scenarios=[{"name":"peak","load_mult":1.0},{"name":"min_load","load_mult":0.3}]`
  → a value in `[405.0, 425.0]` (measured 416), and strictly less than the
  peak-only value.
- `locational_hosting_capacity(Path("tests/fixtures/branched/Master.dss"), max_workers=2)`
  → with the new ASM-007 default, `end_b` is strictly less than `end_a`, and
  `end_b` is strictly less than the value the same call returns when passed
  `scenarios=[{"name":"peak","load_mult":1.0}]`.
- `exact_hosting_capacity(..., "lv_b", 0.4, 3, hi=6000.0, tol_kva=10.0, upper_pu=1.03)`
  → strictly less than the same call with `upper_pu=1.05` (the tightened bound must
  actually reach the search).
- `criteria.LOCATIONAL_CRITERIA` → the exact 6-tuple from TASK-03-01; importing
  `dss_grid.criteria` with a typo in it raises `KeyError`.
- CLI: `dss-grid hca-map tests/fixtures/branched --output-dir <tmp>` writes a
  `manifest.json` whose `config` block contains a `criteria_evaluated` list equal to
  `list(LOCATIONAL_CRITERIA)` and a `scenarios` entry naming both `peak` and
  `min_load`.
- CLI: `dss-grid hca tests/fixtures/mini/Master.dss --config examples/study.yaml
  --output-dir <tmp>` exits `0` and writes a `hosting_capacity.csv` whose
  `PV penetration (%)` column equals the YAML's `hca_penetrations_pct`.
- `run_study` with `run_controls: true` writes `controls.csv` into the study output
  directory; with the default `false` it does not.

**Dependencies**
- PHASE-01 (the parity tests compare hosting-capacity values, which must already be
  aggregated correctly).

**Exit Criteria**
- [ ] `grep -n "upper_pu=1.05" src/dss_grid/hosting_capacity.py` returns only
      parameter defaults in `def` lines, never a call-site literal.
- [ ] `dss-grid hca-map tests/fixtures/branched --output-dir <tmp>` reports
      `lv_b` strictly below its v2.1.0 value.
- [ ] Every command listed in TASK-03-06 accepts `--config` and exits `0` with
      `examples/study.yaml`.
- [ ] `uv run python -m pytest -q`, `uv run ruff check src tests`, and
      `uv run mypy` are clean.
- [ ] `pyproject.toml` reads `version = "2.2.0"`, CI is green, tag `v2.2.0` pushed.

**Phase Risks**
- **RISK-03-01:** Adding `min_load` to the locational default doubles the number of
  solves per bus, so `tests/test_feature_efficacy_matrix.py::test_locational_spread_is_strictly_nonuniform`
  and `tests/test_plan2_phase2_locational.py` get slower. Mitigation: PHASE-04
  removes the reload cost; until then, mark any test that exceeds ~30 s
  `@pytest.mark.slow`.
- **RISK-03-02:** `LocationalJob` crosses a process boundary under the Windows
  `spawn` start method. It must contain only picklable primitives — no `Path`, no
  `DssSession`, no open cache handle. Mitigation: carry `master_file` and
  `cache_dir` as `str`, and construct the `SolveCache` and `DssSession` inside the
  worker, as `_locational_hc_one` already does.
- **RISK-03-03:** `--config` plus explicit flags can conflict. Mitigation: state the
  precedence in each command's help text — explicit command-line option beats the
  config file, which beats the built-in default — and add one test per command that
  passes both and asserts the flag wins.

### PHASE-04 - Scale: In-Place Trial Solves and Cache Wiring (v2.3.0)

**Goal**
Stop re-parsing the master file on every trial solve, remove the duplicated voltage
probe in the QSTS step evaluator, and make the existing `SolveCache` reachable from
every command that runs a sweep — all without moving a single analysis value.

**Tasks**
- [x] TASK-04-01: Before changing any behaviour, capture pre-change golden JSON for
      every path this phase touches (ASM-008): `sweep` on `mini` and `regulated`,
      `exact_hosting_capacity` on `branched`, `locational_hosting_capacity` on
      `branched`, `solve_timeseries` on `mini`, and `controls_comparison` on
      `regulated`. Write them to `tests/fixtures/golden/*_pre_inplace.json`.
- [x] TASK-04-02: Add a `trial` context manager to `DssSession` implementing S4 —
      it yields a handle that places, re-sizes, solves, and disables a single
      trial PVSystem without reloading the circuit.
- [x] TASK-04-03: Rewrite `_evaluate_bus_pv_detail` in
      `src/dss_grid/hosting_capacity.py` to load the circuit once per scenario and
      use the trial handle for the PV-on solve, the flicker DER-off re-solve, and
      the base case. Preserve the existing early-return order exactly:
      `no_convergence`, `overvoltage`, `undervoltage`, `xfmr_overload`,
      `line_overload`, `reverse_flow` for the base case, then `no_convergence`,
      `overvoltage`, `undervoltage`, `xfmr_overload`, `line_overload`, `flicker`
      for the PV case.
- [x] TASK-04-04: Replace the 200-step linear scan in the `transitions > 1` branch
      of `_exact_hosting_capacity` with a bounded search: scan the coarse grid for
      the **highest** index whose prefix is all-clean, then bisect between that
      index and the next, capped at `ceil(log2(hi / tol_kva))` evaluations.
- [x] TASK-04-05: Memoise the per-step probes in `_evaluate_qsts_step`
      (`src/dss_grid/solver.py`) so `check_voltage_violations`,
      `check_transformer_overloads`, and `check_line_overloads` each run at most
      once per step regardless of how many criteria consume them.
- [x] TASK-04-06: Add `--cache-dir` (default `runs/.solve-cache`) and `--no-cache`
      options to `hca`, `hca_map`, `controls`, `smart_inverter`, and `sensitivity`
      in `src/dss_grid/cli.py`, matching the existing `stochastic` command's option
      names exactly, and forward a `SolveCache` into the underlying call.
- [x] TASK-04-07: Add a `cache` parameter to `run_study` in
      `src/dss_grid/studies.py` and a `cache_dir: Path | None = None` field to
      `StudyConfig`, forwarding into `sweep`.
- [x] TASK-04-08: Add a solve-count regression test module using a counting wrapper
      around `dss_grid.solver._command`, pinning the number of `Solve` commands for
      a fixed workload before and after a warm cache.
- [x] TASK-04-09: Add the pre-change goldens as assertions via
      `tests/_golden.py::assert_hcsamples_match` and
      `assert_timeseries_match`, proving the refactor is value-neutral.
- [ ] TASK-04-10: Bump `pyproject.toml` to `2.3.0`, add the `## [2.3.0]` CHANGELOG
      entry with the measured solve-count and wall-clock deltas, push, verify CI
      green, then push the tag `v2.3.0` alone.

**File Changes**
- `src/dss_grid/engine.py` (modify): add the `trial` context manager and its handle
  class. Leave `load`, `place_pv`, `solve`, `sample`, `sample_to_dict`, `raw`, and
  `_ENGINE_LOCK` untouched.
- `src/dss_grid/hosting_capacity.py` (modify): `_evaluate_bus_pv_detail` (~520),
  `_evaluate_base_case_full` (~432), `_evaluate_base_case` (~497), the
  `transitions > 1` branch of `_exact_hosting_capacity` (~885-910). Leave `sweep`,
  the stochastic path, and the load-HC path untouched.
- `src/dss_grid/solver.py` (modify): `_evaluate_qsts_step` (~456). Leave
  `_solve_timeseries`, `solve_snapshot`, `analyze_snapshot`, and
  `fault_study_in_place` untouched.
- `src/dss_grid/cli.py` (modify): the five commands named in TASK-04-06.
- `src/dss_grid/config.py` (modify): add `cache_dir` to `StudyConfig`.
- `src/dss_grid/studies.py` (modify): `run_study` forwards a cache.
- `tests/fixtures/golden/*_pre_inplace.json` (create): six golden files.
- `tests/test_inplace_trials.py` (create): the value-neutrality and solve-count
  tests.
- `CHANGELOG.md`, `pyproject.toml`, `activeContext.md` (modify): release bookkeeping.

**Function Signatures**
- `engine.DssSession.trial(self, *, bus: str, kv: float, phases: int, name: str = "dssgrid_trial") -> AbstractContextManager[TrialHandle]`
  — yields a handle that owns one reusable trial PVSystem on the loaded circuit and
  guarantees the element is disabled on exit.
- `engine.TrialHandle.set_kva(self, kva: float) -> None` — creates, re-sizes, and
  enables the trial PVSystem; disables it instead when `kva <= 0`.
- `engine.TrialHandle.disable(self) -> None` — disables the trial PVSystem without
  removing it.
- `engine.TrialHandle.solve(self, *, load_mult: float = 1.0) -> bool` — solves and
  returns the converged flag.
- `hosting_capacity._evaluate_bus_pv_detail(dss: Any, master_file: Path, bus: str, kva: float, kv: float, phases: int, scenarios: list[dict[str, Any]] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, voltage_step_pct: float = 0.03, *, base_verdict: str | None = None, base_der_on_v: list[dict[str, float]] | None = None) -> str`
  — unchanged signature; only the body changes.
- `solver._evaluate_qsts_step(dss: Any, *, upper_pu: float, lower_pu: float, transformer_max_pu: float, line_max_pu: float) -> dict[str, int]`
  — unchanged signature; only the body changes.

**Test Specs**
- `assert_hcsamples_match(sweep(MINI, [0.0,25.0,50.0,100.0,150.0,200.0], scenarios=[peak, min_load]), json.loads(Path("tests/fixtures/golden/sweep_mini_pre_inplace.json").read_text()))`
  → passes with exact equality on the discrete fields (`n_overvoltages`,
  `n_undervoltages`, `n_xfmr_overloads`, `n_line_overloads`, `reverse_flow`,
  `converged`, `n_protection_violations`, `n_flicker_violations`,
  `n_losses_violations`) and `rel=1e-8` plus `abs=1e-9` on the continuous fields
  (`min_pu_voltage`, `max_pu_voltage`, `losses_kw`, `pv_kw`).
- `exact_hosting_capacity(BRANCHED, "end_b", 22.0, 3, hi=6000.0, tol_kva=10.0)`
  → within `abs=10.0` (one `tol_kva` step) of the pre-change golden value.
- `locational_hosting_capacity(BRANCHED, max_workers=2)` → every bus's `hc_kva`
  within `abs=10.0` of the pre-change golden, and every `binding_criterion` string
  exactly equal.
- Solve-count regression: `exact_hosting_capacity(BRANCHED, "end_b", 22.0, 3, hi=6000.0, tol_kva=10.0)`
  issues **strictly fewer** `Redirect` commands than it did before this phase, and
  the number of `Redirect` commands is at most `2 × len(scenarios)` (one per
  scenario for the base case plus one per scenario for the trial series).
- Trial handle at zero — `handle.set_kva(0.0)` followed by `handle.solve()` produces
  the same `Circuit.TotalPower()` as the base case with no trial element, to
  `rel=1e-9`.
- Trial handle reuse — `set_kva(500.0)`, `solve()`, `set_kva(1000.0)`, `solve()`
  leaves exactly one PVSystem named `dssgrid_trial` on the circuit
  (`len([n for n in dss.PVsystems.AllNames() if n.startswith("dssgrid_trial")]) == 1`).
- QSTS probe memoisation — with a counting wrapper around
  `checks.check_voltage_violations`, `solve_timeseries(MINI, n_steps=24)` calls it
  exactly `24` times (was `48`).
- `dss-grid hca tests/fixtures/mini/Master.dss --cache-dir <tmp>/cache
  --output-dir <tmp>/run1` followed by the same command into `<tmp>/run2` issues
  strictly fewer `Solve` commands on the second invocation.
- `dss-grid hca tests/fixtures/mini/Master.dss --no-cache --output-dir <tmp>/run3`
  creates no cache directory.

**Dependencies**
- PHASE-03 (the locational signature settles there; refactoring its internals first
  would force a second rewrite).

**Exit Criteria**
- [ ] All six pre-change goldens pass as assertions.
- [ ] `_evaluate_bus_pv_detail` contains no `Redirect` inside its per-trial loop.
- [ ] The `transitions > 1` branch performs at most `ceil(log2(hi / tol_kva)) + 6`
      evaluations.
- [ ] `uv run python -m pytest -q`, `uv run ruff check src tests`, and
      `uv run mypy` are clean.
- [ ] `pyproject.toml` reads `version = "2.3.0"`, CI is green, tag `v2.3.0` pushed.

**Phase Risks**
- **RISK-04-01:** Reusing a circuit across trials can leak state — a `CapControl`
  that latched during a previous trial, or a regulator tap that moved. Mitigation:
  the trial handle disables the PV between trials but does **not** reset controls;
  the `regulated` fixture goldens from TASK-04-01 are the detector. If they move,
  reload once per trial on circuits where `controls_present` is true and record the
  exception in the CHANGELOG rather than accepting a changed value.
- **RISK-04-02:** `OpenDSS` rejects `kVA=0`. Mitigation: S4's rule — `set_kva(0.0)`
  disables rather than creates — with the explicit test above.
- **RISK-04-03:** The bounded search in TASK-04-04 could return a different value
  than the 200-step scan on a genuinely non-monotonic feeder. Mitigation: the
  branch is currently unreachable on every bundled fixture; add a synthetic unit
  test over a stubbed `_evaluate_bus_pv_cached` that returns a hand-written
  non-monotonic pattern, and assert the bounded search returns the **highest
  all-clean prefix** boundary, which is the conservative answer.

### PHASE-05 - Layering and Agent Parity (v2.4.0)

**Goal**
Move criteria evaluation out of the engine session into its own module, replace the
private-attribute baseline passing with an explicit object, and close the gap
between the 20 CLI commands and the 15 agent tools.

**Tasks**
- [x] TASK-05-01: Create `src/dss_grid/evaluation.py` holding a `SweepBaseline`
      dataclass and an `evaluate_sample` function that takes a `DssSession` plus the
      criteria bounds and returns an `HCSample`. Move the body of
      `DssSession.sample` there verbatim before changing anything else.
- [x] TASK-05-02: Reduce `DssSession` to engine primitives — `load`, `place_pv`,
      `solve`, `trial`, `raw` — deleting `sample`, `sample_to_dict`,
      `_last_losses_kw`, and `_last_faults`. Remove the now-unnecessary lazy
      imports of `hosting_capacity`, `checks`, and `protection` from
      `src/dss_grid/engine.py`.
- [x] TASK-05-03: Update `hosting_capacity.sweep` to hold a `SweepBaseline` local
      and pass it into `evaluate_sample`, deleting all seven
      `# type: ignore[attr-defined]` comments in that file. Leave the single
      `# type: ignore[index]` on `base_der_on_v[idx]` alone — it is unrelated.
- [x] TASK-05-04: Update `src/dss_grid/mcp_server.py`'s child-process worker and any
      other `sample`/`sample_to_dict` caller to use `evaluate_sample`.
- [x] TASK-05-05: Derive agent tool JSON schemas from the `_tool_*` function
      signatures using `inspect.signature` and `typing.get_type_hints`, replacing
      the hand-written schema literals in `build_default_registry`
      (`src/dss_grid/agent.py:301-554`). Map `str`→`"string"`, `int`→`"integer"`,
      `float`→`"number"`, `bool`→`"boolean"`, `list[float]`→
      `{"type": "array", "items": {"type": "number"}}`; a parameter without a
      default is `required`.
- [x] TASK-05-06: Register five new agent tools wrapping the existing library
      functions: `run_study`, `batch_solve`, `write_charts`, `runs_list`, and
      `runs_diff`.
- [x] TASK-05-07: Update `EXPECTED_TOOL_NAMES` and the `len(...) == 15` assertion in
      `tests/test_agent_registry_parity.py` to 20, and add a test asserting every
      derived schema's `required` list matches the wrapped function's
      no-default parameters.
- [x] TASK-05-08: Update the module docstrings of `src/dss_grid/engine.py` and
      `src/dss_grid/solver.py` to describe the new layering, and update
      `tests/test_engine_ownership.py`'s docstring. Do not weaken its AST scan.
- [x] TASK-05-09: Bump `pyproject.toml` to `2.4.0`, add the `## [2.4.0]` CHANGELOG
      entry, push, verify CI green, then push the tag `v2.4.0` alone.

**File Changes**
- `src/dss_grid/evaluation.py` (create): `SweepBaseline` and `evaluate_sample`.
- `src/dss_grid/engine.py` (modify): delete `sample`, `sample_to_dict`, and the two
  baseline attributes; delete the lazy imports they required. Keep `_ENGINE_LOCK`,
  `__enter__`, `__exit__`, `raw`, `load`, `place_pv`, `solve`, and `trial`.
- `src/dss_grid/hosting_capacity.py` (modify): `sweep` (~220) uses `SweepBaseline`.
- `src/dss_grid/mcp_server.py` (modify): the child-process tool dispatch path only.
  Leave `_escapes_root`, `_path_arg_keys`, `shutdown_all_executors`, and the
  `ProcessPoolExecutor(max_workers=1)` isolation untouched.
- `src/dss_grid/agent.py` (modify): `build_default_registry` and five new `_tool_*`
  functions. Leave `Agent`, `_run_anthropic`, `_run_openai`, `_run_scripted`,
  `narrate_run`, and `narrate_tea` untouched.
- `tests/test_agent_registry_parity.py` (modify): the expected name set and count.
- `tests/test_engine_session.py`, `tests/test_engine_ownership.py` (modify): update
  for the moved `sample`.
- `CHANGELOG.md`, `pyproject.toml`, `activeContext.md` (modify): release bookkeeping.

**Function Signatures**
- `evaluation.SweepBaseline` — dataclass with fields `losses_kw: float | None = None`
  and `faults: dict[str, float] | None = None`; carries the per-scenario baselines
  captured at the minimum penetration level.
- `evaluation.evaluate_sample(session: DssSession, *, upper_pu: float, lower_pu: float, transformer_max_pu: float, line_max_pu: float, voltage_step_pct: float, penetration_pct: float, scenario: str, interrupting_ratings: dict[str, float] | None, protection_margin_pct: float | None, losses_max_increase_pct: float | None, baseline: SweepBaseline) -> HCSample`
  — evaluates all eight criteria on the already-solved circuit, updates `baseline`
  in place with this level's losses and fault currents, and returns the sample.
- `agent._schema_from_signature(fn: Callable[..., Any]) -> dict[str, Any]`
  — the JSON Schema `{"type": "object", "properties": {...}, "required": [...]}`
  derived from `fn`'s annotations.
- `agent._tool_run_study(config_file: str) -> dict` — runs a study from a YAML path
  and returns the report path plus the headline hosting capacities.
- `agent._tool_batch_solve(root: str, output_dir: str) -> list[dict[str, Any]]`
  — solves every discovered feeder and returns one summary row per feeder.
- `agent._tool_write_charts(run_dir: str) -> dict` — writes slide-ready PNGs and
  returns their paths.
- `agent._tool_runs_list(runs_root: str) -> list[dict[str, Any]]` — one record per
  run directory.
- `agent._tool_runs_diff(run_a: str, run_b: str) -> dict` — the structured diff
  including a `regression: bool` field.

**Test Specs**
- `evaluate_sample` on a session that has loaded and solved
  `tests/fixtures/mini/Master.dss` at `penetration_pct=100.0` returns an `HCSample`
  equal, field for field, to what `DssSession.sample` returned before the move
  (assert against a golden captured in TASK-05-01 before the refactor).
- `SweepBaseline()` starts with `losses_kw is None` and `faults is None`; after one
  `evaluate_sample` call both are populated.
- `hasattr(DssSession, "sample")` → `False`.
- `import ast; ast.parse(Path("src/dss_grid/engine.py").read_text())` contains no
  `ImportFrom` node whose `module` is `dss_grid.hosting_capacity`,
  `dss_grid.checks`, or `dss_grid.protection`.
- `grep -c "type: ignore\[attr-defined\]" src/dss_grid/hosting_capacity.py` → `0`
  (the file's one remaining `type: ignore[index]` is out of scope).
- `set(build_default_registry().names())` → the 20-name set; `len(...) == 20`.
- `_schema_from_signature(_tool_sweep_hosting_capacity)` →
  `{"type": "object", "properties": {"master_file": {"type": "string"}, "output_dir": {"type": "string"}, "penetrations": {"type": "array", "items": {"type": "number"}}}, "required": ["master_file", "output_dir"]}`
  (`penetrations` has a default, so it is not required).
- Every schema from `build_default_registry().schemas()` satisfies: `name`
  non-empty, `description` non-empty, `input_schema["type"] == "object"`, and every
  entry in `required` present in `properties` — the existing
  `test_registry_schemas_are_wellformed` assertion must still pass unchanged.
- `_tool_runs_diff` on two run directories with different hosting capacities returns
  `regression` as a `bool`.

**Dependencies**
- PHASE-04 (`DssSession.trial` must exist before `DssSession` is trimmed, or the
  trim and the addition collide).

**Exit Criteria**
- [ ] `src/dss_grid/evaluation.py` exists and `DssSession` no longer has a `sample`
      method.
- [ ] `grep -c "type: ignore\[attr-defined\]" src/dss_grid/hosting_capacity.py`
      returns `0` (down from 7).
- [ ] `build_default_registry()` returns 20 tools and
      `tests/test_agent_registry_parity.py` passes.
- [ ] `tests/test_engine_ownership.py` still passes with its AST scan unmodified.
- [ ] `uv run python -m pytest -q`, `uv run ruff check src tests`, and
      `uv run mypy` are clean.
- [ ] `pyproject.toml` reads `version = "2.4.0"`, CI is green, tag `v2.4.0` pushed.

**Phase Risks**
- **RISK-05-01:** `mcp_server.py` dispatches tools in a child process and caches the
  registry in a module global (`_child_registry`). A schema-derivation change that
  raises at import time would break every MCP call with a confusing traceback.
  Mitigation: `_schema_from_signature` must raise a `TypeError` naming the offending
  function and parameter, and a unit test must call it over every registered tool.
- **RISK-05-02:** Deleting `DssSession.sample` breaks any external caller.
  Mitigation: `grep -rn "\.sample(" src/ tests/` before deleting, and update every
  hit in the same commit.

## Gotchas

- **Percent vs fraction.** `penetration_pct` and every hosting-capacity return are
  **percent** (`150.0` = 150%). `voltage_step_pct` is a **fraction** (`0.03` = 3%),
  despite the `_pct` suffix. Do not "fix" the naming in this plan's phases — several
  goldens and CSV columns depend on the current values.
- **kVA vs percent.** Sweep hosting capacity is percent of load kVA; locational
  hosting capacity is absolute kVA. `hi=10000.0` in the locational path is a kVA
  search ceiling, and a bus returning exactly `hi` means "no violation found up to
  the ceiling", reported as `binding_criterion == "none"` — not as an unbounded
  capacity.
- **`max(clean)` reads correct at a glance.** Reviewing the aggregation change, it
  is tempting to write `min(max(clean_per_scenario))`. That is still wrong: it
  recovers the cross-scenario minimum but keeps the non-monotonic hole (F2 / the S1
  "non-monotonic recovery" test). Implement the ascending walk with an early stop.
- **`total_violations` already excludes reverse flow.** `HCSample.total_violations`
  delegates to `criteria.total_sg_violations`, which iterates `sg_criteria()`. A row
  with `Total violations == 0` may still have `Reverse flow == True`. The ICA-OF
  count must add reverse flow explicitly — do not assume `total_violations` covers
  it.
- **`hca` currently runs only 6 of 8 criteria.** `dss-grid hca` passes no
  `interrupting_ratings` and no `losses_max_increase_pct`, so protection and losses
  are off. This is why its numbers can exceed a `study` run's on the same feeder.
  PHASE-03's `--config` closes it; until then, do not compare `hca` and `study`
  output as if they measured the same thing.
- **OpenDSS rejects `kVA=0`.** `_scale_existing_pv` already guards this
  (`new_kva = base_kva * factor if factor > 0 else base_kva`). Any new code path
  that sizes a PVSystem must guard it too.
- **`PVSystem` with `Model=1` contributes no fault current in a snapshot fault
  study.** This is a documented OpenDSS behaviour, not a bug in this repo, and it is
  why the protection criterion's matrix entry uses a unit-level guard. Do not
  "fix" it.
- **`InvControl` `deltaQ_factor` is the damping knob, not `Qmax`.** Raising `Qmax`
  or `MaxControlIter` alone will not stop the limit cycle; the previous tuning
  campaign proved that empirically.
- **Windows uses the `spawn` start method.** Anything crossing into a
  `ProcessPoolExecutor` worker must be picklable. Never pass a `DssSession`, an open
  `SolveCache` handle, or a `Path` inside a frozen dataclass that also needs
  hashing.
- **`--strict-markers`.** Adding `@pytest.mark.slow` is fine (already declared);
  any other new marker must be added to `[tool.pytest.ini_options].markers` in
  `pyproject.toml` first or collection fails outright.
- **The `version-tag` CI job is red between a bump and its tag.** That is by design.
  Push the version bump, wait for the other seven jobs to go green, then push the
  single tag. Do not add `version-tag` to another job's `needs`.
- **Push tags one at a time.** A single `git push` carrying more than three tags
  creates no workflow events at all, which is why six early tags produced zero
  releases.
- **`ref/` is git-ignored.** Any timing figure quoted from a SMART-DS feeder is
  informational. Every assertion in this plan runs on `tests/fixtures/`.

## Verification Strategy

- **TEST-001:** `uv run python -m pytest -q` → after PHASE-01: all pass, `2 xfailed`.
  After PHASE-02 and every later phase: all pass, `0 xfailed`.
- **TEST-002:** `uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=86`
  → passes. If TOTAL coverage rises by more than 2 points at the end of PHASE-05,
  raise `--cov-fail-under` in `.github/workflows/ci.yml` to
  `floor(measured) - 2`, never above a freshly measured value.
- **TEST-003:** `uv run ruff check src tests` → `All checks passed!`
- **TEST-004:** `uv run mypy` → `Success: no issues found in 31 source files`
  (32 after PHASE-05 adds `evaluation.py`).
- **TEST-005:** `grep -rn "max(clean" src/` → no output (PHASE-01 exit criterion).
- **TEST-006:**
  ```bash
  uv run python -c "
  from pathlib import Path
  from dss_grid.hosting_capacity import sweep, hosting_capacity_sg, hosting_capacity_sg_by_scenario
  sc=[{'name':'peak','load_mult':1.0},{'name':'min_load','load_mult':0.3}]
  s=sweep(Path('tests/fixtures/mini/Master.dss'),[0.0,25.0,50.0,100.0,150.0,200.0],scenarios=sc)
  print(hosting_capacity_sg(s), hosting_capacity_sg_by_scenario(s))"
  ```
  → `150.0 {'min_load': 150.0, 'peak': 200.0}`
- **TEST-007:**
  ```bash
  uv run python -c "
  from pathlib import Path
  from dss_grid.hosting_capacity import controls_comparison
  print(controls_comparison(Path('tests/fixtures/regulated/Master.dss'))['delta_sg'])"
  ```
  → `25.0` (PHASE-01, after the DEC-003 re-tune)
- **TEST-008:**
  ```bash
  uv run python -c "
  from pathlib import Path
  from dss_grid.hosting_capacity import smart_inverter_comparison
  r=smart_inverter_comparison(Path('tests/fixtures/reactive/Master.dss'),
      [0.0,50.0,100.0,150.0,200.0,300.0,400.0],'volt-var')
  print(r['hc_plain_sg'], r['hc_smart_sg'], r['delta_sg'])"
  ```
  → `100.0 150.0 50.0` (PHASE-02)
- **TEST-009:**
  ```bash
  uv run python -c "
  from pathlib import Path
  from dss_grid.hosting_capacity import exact_hosting_capacity as e
  m=Path('tests/fixtures/branched/Master.dss')
  peak=[{'name':'peak','load_mult':1.0}]
  both=[{'name':'peak','load_mult':1.0},{'name':'min_load','load_mult':0.3}]
  print(e(m,'lv_b',0.4,3,hi=6000.0,tol_kva=10.0,scenarios=peak),
        e(m,'lv_b',0.4,3,hi=6000.0,tol_kva=10.0,scenarios=both))"
  ```
  → two numbers, the first near `486` and the second near `416`, with the second
  strictly smaller (PHASE-03)
- **TEST-010:** `uv run dss-grid hca-map tests/fixtures/branched --output-dir /tmp/hcamap`
  then
  `uv run python -c "import json;print(json.load(open('/tmp/hcamap/manifest.json'))['config']['criteria_evaluated'])"`
  → `['overvoltage', 'undervoltage', 'xfmr_overload', 'line_overload', 'reverse_flow', 'flicker']`
  (PHASE-03)
- **TEST-011:** `uv run python -m pytest -q tests/test_inplace_trials.py` → all pass
  (PHASE-04); the solve-count assertions are the regression guard for the reload
  removal.
- **TEST-012:** `uv run python -c "from dss_grid.agent import build_default_registry; print(len(build_default_registry().names()))"`
  → `20` (PHASE-05)
- **TEST-013:** `uv run python scripts/check_version_tag.py` → exits `0` after each
  phase's tag is pushed; exits non-zero between the bump push and the tag push,
  which is expected.
- **MANUAL-001:** After PHASE-01, open the study report generated by
  `uv run dss-grid study examples/study.yaml` and confirm the executive summary
  names both binding criteria, states which scenario binds, and quotes an ICA-SG
  number equal to the minimum of the per-scenario table immediately below it.
- **MANUAL-002:** After PHASE-02, re-read `tests/fixtures/README.md` and
  `tests/fixtures/reactive/Master.dss` end to end and confirm no sentence still
  claims volt-var cannot be made to converge.
- **MANUAL-003:** After PHASE-03, run
  `uv run dss-grid hca tests/fixtures/mini/Master.dss --config examples/study.yaml --output-dir /tmp/hca-cfg`
  and confirm the printed penetration ladder matches the YAML rather than the
  built-in default.
- **OBS-001:** Each phase's CHANGELOG entry must record the measured before/after
  numbers it changes — hosting capacity per fixture (PHASE-01), the volt-var uplift
  (PHASE-02), per-bus locational values (PHASE-03), `Solve`/`Redirect` counts
  (PHASE-04). A phase that changes published results without recording them is not
  complete.
- **OBS-002:** After each phase, record the successful GitHub Actions run id and the
  release tag in `activeContext.md`, matching the convention already used there.

## Risks and Alternatives

- **RISK-001:** PHASE-01 changes a number that has already been reported to
  stakeholders. Mitigation: ship it as `v2.0.0` with an explicit
  `### Changed — breaking` block, and keep the per-scenario breakdown visible in
  both the CLI and the study report so the old number remains derivable as
  "the peak-scenario value."
- **RISK-002:** The plan revises two documented "measured findings" the repository
  previously certified (the `+50` pp controls delta and ASM-004). If either revision
  is wrong, the repo loses trust in its own fixture inventory. Mitigation: every
  claim in PHASE-01 and PHASE-02 has a one-line reproduction command in
  `## Verification Strategy`; run each before editing the corresponding prose.
- **RISK-003:** PHASE-03 doubles locational solve counts before PHASE-04 removes the
  reload cost, so the middle of this plan is the slowest the test suite will ever
  be. Mitigation: PHASE-03's new tests use `tests/fixtures/branched/Master.dss`
  (6 candidate buses) and `max_workers=2`; mark anything over ~30 s
  `@pytest.mark.slow` and rely on `-m "not slow"` locally.
- **RISK-004:** PHASE-04 is a behaviour-preserving refactor of the most numerically
  sensitive code in the repo. Mitigation: ASM-008's pre-change goldens are captured
  in TASK-04-01 **before** any edit; if a golden moves and the cause is not
  understood within two attempts, stop and reload per trial on the affected path
  rather than accepting the new value.
- **ALT-001:** Keep `hosting_capacity_sg` as-is and add a new
  `hosting_capacity_sg_binding` alongside it. Rejected: it leaves the wrong number
  as the default everywhere it is already consumed (CLI, CSV, deck, agent, run
  registry), and the repo's own precedent — the 2026-07-25 criteria consolidation —
  is to have exactly one definition rather than two that must be kept in sync.
- **ALT-002:** Delete the `reactive/` fixture and assert the volt-var uplift on
  `weak/` instead. Rejected: `weak` is deliberately the `R·P` counter-example, and
  its `interrupting_ratings.yaml` sidecar and several goldens depend on its current
  values. Re-tuning `reactive` changes one fixture that nothing else pins.
- **ALT-003:** Solve the reload cost with `Save Circuit` / `Redirect` of a saved
  snapshot instead of in-place element edits. Rejected: it still round-trips through
  the filesystem and the text parser, so it recovers only part of the measured 8×,
  and it adds a temp-file lifecycle to a code path that runs inside worker
  processes.
- **ALT-004:** Do PHASE-04 before PHASE-03 to make the slower parity tests cheap
  first. Rejected: PHASE-03 changes `locational_hosting_capacity`'s and
  `exact_hosting_capacity`'s signatures, and PHASE-04 rewrites their internals —
  doing the internals first means rewriting them twice.

## Suggested Next Step

Execute PHASE-01. Start by running the current values so the before/after table in
the CHANGELOG is measured rather than recalled:

```bash
uv sync --extra dev --extra report --extra mcp --extra deck --extra tea
uv run python -c "
from pathlib import Path
from dss_grid.hosting_capacity import sweep, hosting_capacity_sg
sc=[{'name':'peak','load_mult':1.0},{'name':'min_load','load_mult':0.3}]
for fx in ('mini','weak','constrained','lossy','regulated','branched','reactive'):
    s=sweep(Path(f'tests/fixtures/{fx}/Master.dss'),[0.0,25.0,50.0,100.0,150.0,200.0],scenarios=sc)
    print(fx, hosting_capacity_sg(s))"
```

Then implement TASK-01-01 through TASK-01-15 in order, committing TASK-01-04 and
TASK-01-11 together (RISK-01-01), and do not begin PHASE-02 until every PHASE-01
exit criterion is checked.
