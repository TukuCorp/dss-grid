---
title: "Surface Parity, Solve Protocol, and Hourly Hosting Capacity"
date: "2026-09-01"
status: "draft"
request: "Turn research/2026-08-31-dss-grid-surface-parity-and-fidelity-frontier-brainstorm.md into a multi-phase implementation plan: Arc A (surface parity + solve protocol repair), then the hosting_capacity.py split, then hourly hosting capacity, then the IEEE 13-bus credibility fixture."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-08-31-dss-grid-surface-parity-and-fidelity-frontier-brainstorm.md"
---

# Plan: Surface Parity, Solve Protocol, and Hourly Hosting Capacity

## Objective

`dss-grid` computes one headline number — the ICA-SG hosting capacity — and currently
reports **two different values for it depending on which surface you ask**. The CLI
returns 150% on the bundled `mini` fixture; the agent/MCP tool returns 200% for the same
model and the same penetration ladder, because `hosting_capacity.sweep()` is the only
function in its family that still defaults to a peak-only scenario set. This plan makes
every surface produce the same number from one shared definition, brings the Monte-Carlo
path onto the same aggregation rule and the same in-place solve protocol as everything
else, closes the `--root` confinement hole that five tools escape, splits the
1,971-line `hosting_capacity.py` into a package, and then adds the capability all of that
unlocks: **hourly (time-series) hosting capacity**, validated on the first committed
feeder this project did not author itself — the IEEE 13 Node Test Feeder.

## Context Snapshot

- **Current state:**
  - `hosting_capacity.sweep(scenarios=None)` resolves to `[{"name": "peak", "load_mult": 1.0}]`
    (`src/dss_grid/hosting_capacity.py:329-330`). Its five siblings —
    `locational_hosting_capacity` (`:1274-1279`), `controls_comparison` (`:1775-1780`),
    `smart_inverter_comparison` (`:1854-1859`), `sensitivity_sweep` (`:1926-1931`) — and
    both front-ends (`cli.py:280-285`, `cli.py:425-430`, `config.py:18-22`) all resolve to
    `peak(1.0) + min_load(0.3)`.
  - `agent.py:118` calls `sweep(Path(master_file), pens)` with no `scenarios`. Measured on
    `tests/fixtures/mini/Master.dss` with ladder `0,25,50,100,150,200`:
    the agent/MCP tool returns **ICA-SG 200 / ICA-OF 50**; `dss-grid hca` returns
    **ICA-SG 150 / ICA-OF 25**.
  - `stochastic_hosting_capacity` (`:1450`) has **no `scenarios` parameter at all** and
    aggregates each trial with `max(violation_free_levels)` (`:1536`) — the
    non-monotone `max()` rule that v2.0.0 replaced everywhere else. The v2.0.0 verification
    `grep "max(clean" src/` missed it because the local variable is named
    `violation_free_levels`.
  - `mcp_server.py:39` confines tool arguments by the name suffixes `("_file", "_dir")`.
    Six path-shaped arguments across five of twenty tools escape it:
    `discover_feeders(root)`, `batch_solve(root)`, `runs_list(runs_root)`,
    `runs_diff(run_a)`, `runs_diff(run_b)`, `tea_study(from_run)`.
  - `_stochastic_trial_violation_free` (`:1387`) issues `Clear` + `Redirect` per solve.
    Measured on `mini`, `n_trials=10`, ladder `0,25,50,100`: **41 `Redirect` / 40 `Solve`**.
    `_coarse_scan` (`:806`) opens its own `DssSession` even when the caller holds a live
    handle; one `LocationalJob` on `branched` costs **3 `Redirect` / 66 `Solve`**.
  - `studies.py:358-420` — the four opt-in analyses (`run_locational`, `run_controls`,
    `run_smart_inverter`, `run_stochastic`) are **entirely uncovered** by tests
    (`studies.py 84%; missing 359-372, 389-400, 403-420`) and neither `run_locational` nor
    `run_stochastic` forwards the `cache` that `run_study` constructs.
  - `smart_inverter.csv` is written by `reporting/csv.py:218` and read by no report
    renderer and no figure builder.
  - The published wheel contains no REopt replay fixtures (verified: `uv build --wheel`
    yields 39 files whose only data payload is `data/tea_defaults.yaml` and
    `templates/report.md.j2`), so `dss-grid tea --scenario all` — a README quickstart line —
    raises `FixtureMissingError` on a `pip install`.
  - `README.md:302` says the MCP server serves "15 tools"; it has served 20 since v2.4.0.
  - All seven bundled fixtures are 4-10 element synthetic feeders authored by this repo,
    two of which were re-tuned by it (`regulated` in v2.0.0, `reactive` in v2.1.0) to make
    specific criteria bind.
- **Desired state:** one operating-envelope default and one penetration-ladder default,
  referenced by every entry point; identical headline numbers from CLI, agent, MCP, and
  `run_study`; a declared (not name-guessed) path-confinement contract; the stochastic
  path on the S1 aggregation rule and the in-place trial protocol; `hosting_capacity.py`
  split into `hosting_capacity/`; a working `dss-grid hca --hourly` that reports hosting
  capacity per hour and names the binding hour; and `tests/fixtures/ieee13/` as an
  unbalanced, regulator-equipped, externally-sourced benchmark.
- **Key repo surfaces:** `src/dss_grid/hosting_capacity.py`, `criteria.py`, `cli.py`,
  `agent.py`, `mcp_server.py`, `studies.py`, `config.py`, `engine.py`, `solver.py`,
  `profiles.py`, `reporting/study.py`, `reporting/csv.py`, `reporting/figures.py`,
  `tests/`, `docs/`, `pyproject.toml`, `README.md`, `CHANGELOG.md`.
- **Out of scope:** unbalanced three-phase power flow in `crosscheck.py`; a voltage-unbalance
  criterion; the mitigation-ladder / cost-of-hosting-capacity command; a generalized
  `Experiment` runner; Monte-Carlo TEA; a static run-site export; `mypy` over `tests/`;
  removing the committed `present/` render artifacts. Each is named in the research brief
  and deferred to its own plan.

## Environment & Conventions

- **Stack:** Python **3.11-3.12 only** (`requires-python = ">=3.11,<3.13"`; the OpenDSS
  backend wheels do not cover 3.13+). Managed with **[uv](https://docs.astral.sh/uv/)** and a
  committed `uv.lock` — use `uv`, not bare `pip`, for anything reproducible. Build backend is
  `hatchling`. Core deps: `opendssdirect.py>=0.9.4`, `pandapower>=2.14`, `numpy`, `pandas`,
  `scipy`, `networkx`, `matplotlib`, `pydantic>=2.6`, `typer>=0.12`, `rich`, `pyyaml`.
  Optional extras: `tea` (httpx), `agent` (anthropic/openai/instructor), `report`
  (plotly/kaleido/jinja2), `mcp` (`mcp>=1.2,<2` — 2.x removed `Server.list_tools`), `deck`
  (python-pptx), `docs` (mkdocs-material), `dev` (pytest/pytest-cov/ruff/mypy).
- **Setup:**
  ```bash
  uv sync --extra dev --extra report --extra mcp --extra deck --extra tea
  ```
- **Build / Run:**
  ```bash
  uv run dss-grid --help          # CLI entry point (project.scripts: dss-grid = dss_grid.cli:app)
  uv build                        # sdist + wheel into dist/
  uv run mkdocs build --strict    # docs gate CI runs
  ```
- **Test:** full suite —
  ```bash
  uv run python -m pytest -q
  ```
  with the coverage gate CI enforces —
  ```bash
  uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=86
  ```
  single test —
  ```bash
  uv run python -m pytest tests/test_hc_aggregation.py::test_overall_is_min_across_scenarios -q
  ```
  Baseline before this plan: **475 passed, 0 xfailed, ~110 s**, coverage **89% TOTAL**.
  Heavy multi-solve tests carry `@pytest.mark.slow`; deselect with `-m "not slow"`.
- **Lint / type gates (both run in CI and must stay clean):**
  ```bash
  uv run ruff check src tests
  uv run mypy
  ```
  `ruff` line-length 100, target py311, rules `E,F,I,B,UP,RUF,ARG`. `mypy` checks `src`
  only (`files = ["src"]`), `python_version = 3.12`, `ignore_missing_imports = false` with
  an explicit override list for stub-less scientific/optional deps.
- **Conventions & traps:**
  - **Units:** penetration is **percent of connected load kVA** (`penetration_pct`); PV and
    BESS ratings are **kW / kVA / kWh**; hosting capacity in the locational path is
    **kVA per bus** (`hc_kva`); voltages are **per-unit**; loading limits are **per-unit of
    rating** (`transformer_max_pu`, `line_max_pu`); `voltage_step_pct` is a **fraction, not a
    percent** (default `0.03` = 3%); fault currents are **kA**; money is **USD** with a VND
    equivalent rendered in the report only.
  - **Scenario dicts** are `{"name": str, "load_mult": float}`. `load_mult` multiplies load,
    never generation.
  - **`OpenDSS` options survive `Clear`/`Redirect`.** `LoadMult` must be set on every solve
    even when it is `1.0` (`engine.py:229-236`); a scenario multiplier otherwise leaks into
    later solves on the same engine. Do not "optimise" that away.
  - **`opendssdirect` is a process-global singleton.** Every engine entry goes through
    `DssSession` (`engine.py`); `tests/test_engine_ownership.py` enforces this with an AST
    scan for `_load_dss(...)` call sites outside `engine.py`. Do not weaken that scan.
  - **Criteria live in one registry** (`src/dss_grid/criteria.py`): 8 criteria, plus the
    subsets `LOCATIONAL_CRITERIA` (6), `STOCHASTIC_CRITERIA` (5), `QSTS_CRITERIA` (5), each
    validated at import by `validate_subset`. Never re-implement a criterion inline.
  - **Aggregation rule (S1)** is defined once in `criteria.hosting_capacity_by_scenario` /
    `hosting_capacity_overall`. Never write `max(...)` over clean levels.
  - **Releases:** push **one tag per push** (`git push origin vX.Y.Z`); a single push
    carrying more than three tags creates no workflow events and the GitHub Release silently
    never happens. Never tag a commit whose tests are red. CI's `version-tag` job runs
    `scripts/check_version_tag.py` and is red **by design** between a version-bump push and
    its tag push.
  - **Windows is a first-class CI target** (matrix: ubuntu-latest + windows-latest × 3.11 +
    3.12). Multiprocessing uses the `spawn` start method, so worker payloads must be
    picklable module-level types (see the frozen `LocationalJob` dataclass).
  - If a global `PYTHONPATH` is set it can shadow packaged deps; prefix with `PYTHONPATH=`
    to clear it for one command.
- **Repo map:**
  ```
  src/dss_grid/
    criteria.py         # the single criteria registry + S1 aggregation (328 lines)
    hosting_capacity.py # sweep / exact / locational / stochastic / comparisons (1,971 lines)
    engine.py           # DssSession + TrialHandle — the only door into OpenDSS (259 lines)
    evaluation.py       # SweepBaseline + evaluate_sample — criteria evaluation (141 lines)
    solver.py           # snapshot solve, QSTS, fault study, pandapower bridge (612 lines)
    checks.py           # violation probes (voltage/thermal/flicker/reverse flow)
    cli.py              # 20 Typer commands + the `runs` group (1,249 lines)
    agent.py            # 20-tool registry, schema derivation, LLM loops (871 lines)
    mcp_server.py       # MCP stdio server + --root confinement (191 lines)
    studies.py          # run_study: HCA + private-wire + TEA + 4 opt-in analyses (450 lines)
    config.py           # Pydantic Scenario/Bounds/StudyConfig models (182 lines)
    profiles.py         # real load CSV + cached PVWatts shape ingestion (142 lines)
    reporting/          # csv.py, figures.py, study.py, narrative.py, meta.py
  tests/                # 475 tests; _golden.py holds the field-kind comparison helpers
    fixtures/           # mini, weak, regulated, branched, reactive, constrained, lossy,
                        #   golden/, profiles/, reopt/, validation/
  docs/                 # mkdocs: index.md, cli.md, study-config.md
  plans/  research/  reports/   # planning + brief + per-plan HTML/MD reports
  ```

## Research Inputs

- From `research/2026-08-31-dss-grid-surface-parity-and-fidelity-frontier-brainstorm.md`:
  - **The v2.0.0 aggregation fix is correct and holds** (one shared implementation, five
    call sites routed through it, `grep "max(clean" src/` returns nothing). The defect is
    that the fix landed in the aggregation function and not in the **scenario set** being
    aggregated: `sweep()` alone still defaults to peak-only, and it is what the agent/MCP
    tool calls. Measured divergence on `mini`: agent 200/50 vs CLI 150/25.
  - **Seven copies of the operating-envelope default** (`{"name": "min_load", "load_mult": 0.3}`
    at `cli.py:284`, `cli.py:429`, `hosting_capacity.py:1277`, `:1778`, `:1857`, `:1929`,
    `config.py:21`) and **four of the penetration ladder** (`cli.py:277`, `config.py:49`,
    `config.py:157`, `hosting_capacity.py:1774`). This is the same defect class the repo
    already eliminated twice — for *which criteria count* (2026-07-25) and for *how levels
    aggregate* (2026-08-26). Both times the fix was one definition plus delegation.
  - **`--root` confinement is a name-suffix heuristic that fails open.** Six path-shaped
    arguments across five of twenty tools are unconfined, including `batch_solve(root=…)`,
    which *solves* — i.e. executes arbitrary OpenDSS script — outside the declared boundary.
    Four of the five arrived with v2.4.0's new tools because nothing checks this property.
  - **PHASE-04's in-place trial protocol never reached the stochastic path**, the most
    solve-intensive command in the tool: 41 `Redirect` for 40 `Solve`. At the shipped default
    `n_trials=50` with a six-level ladder that is ~300 circuit reparses; at the 190 ms/parse
    figure measured on a 944-bus feeder, ~57 s of pure parsing per run.
  - **Hourly hosting capacity already works** — `criteria.hosting_capacity_by_scenario` is
    agnostic to what a scenario label means, so passing 24 load-shape scenarios yields a real
    hour-resolved profile with no change to the aggregation. Measured on `mini`: 144 samples
    in 1.8 s, overall ICA-SG 150, worst hours `h00`-`h03` at 150, best hours `h06`-`h08` at
    200. What is missing is the surface and the PV-shape pairing, not the math.
  - **The IEEE 13-bus fixture has been recommended and deferred four times** (2026-07-20 P06,
    2026-07-25 §4.1, 2026-08-16 §5, and again here). It is now wanted for five reasons:
    external ground truth, unbalanced topology, real voltage-control equipment, a first scale
    datapoint, and fixture independence — every current fixture was authored by this repo and
    two were re-tuned by it to make criteria bind.
  - **The `hosting_capacity.py` split is now unblocked.** It was deferred pending a complete
    engine port (delivered v2.4.0: `evaluation.py` exists, `DssSession` is primitives-only,
    all seven `type: ignore[attr-defined]` are gone) and value-neutrality goldens (delivered:
    six `tests/fixtures/golden/*_pre_inplace.json`). Both blockers cleared. Sequence it
    *after* the correctness work so those diffs stay reviewable against the current file.

## Assumptions and Constraints

- **ASM-001:** The shared operating-envelope default is `peak(load_mult=1.0)` +
  `min_load(load_mult=0.3)` and the shared penetration ladder is
  `[0.0, 25.0, 50.0, 100.0, 150.0, 200.0]` — the values six of seven and three of four
  existing sites already use. **BINDING DEFAULT:** adopt exactly these; do not renumber them
  while consolidating.
- **ASM-002:** `smart_inverter_comparison` keeps its own wider ladder
  `[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]` (set in v2.1.0 by DEC-004 of the
  2026-08-26 plan so the volt-var uplift is resolvable) and `sensitivity_sweep` keeps
  `[0.0, 50.0, 100.0, 150.0, 200.0]`. **BINDING DEFAULT:** consolidate only the
  *scenario* default across all five functions; consolidate the *ladder* default only where
  the current literal already equals `DEFAULT_PENETRATIONS_PCT`
  (`cli.py:277`, `config.py:49`, `config.py:157`, `hosting_capacity.py:1774`). Leave the two
  deliberately different ladders alone and add a one-line comment at each saying why.
- **ASM-003:** Changing `sweep()`'s default lowers hosting-capacity numbers on the agent/MCP
  surface and in any test that called `sweep()` without `scenarios`. **BINDING DEFAULT:**
  treat every such movement as the fix working. Update the literal to the newly measured
  value; never weaken an assertion (e.g. never relax `== 150.0` to `>= 100.0`) and never
  re-add a peak-only scenario set to keep an old number.
- **ASM-004:** The path-confinement marker mechanism. **BINDING DEFAULT:** use
  `typing.Annotated[str, "dss-grid:path"]` on tool-function parameters, exported from
  `dss_grid.agent` as `PathArg`. Verified compatible with the existing schema derivation:
  `typing.get_type_hints(fn)` (no `include_extras`) unwraps `Annotated[str, ...]` to plain
  `str`, so `_schema_from_signature` needs no change, while
  `typing.get_type_hints(fn, include_extras=True)` recovers the marker.
- **ASM-005:** Hourly hosting capacity needs a PV multiplier per scenario, not only a load
  multiplier — scaling load hourly while holding irradiance at 1.0 is a worst case at every
  hour, not an operating envelope. **BINDING DEFAULT:** extend the scenario dict with an
  optional `"pv_mult": float` defaulting to `1.0`, applied as a multiplier on the synthesized
  PV size. A scenario dict without `pv_mult` behaves exactly as today.
- **ASM-006:** Hourly resolution. **BINDING DEFAULT:** 24 steps (one representative day),
  not 8760. `--hourly` accepts `--n-steps` (default 24) and reuses
  `solver.synthetic_load_shape` / `synthetic_pv_shape` when no real profile is supplied.
  8760 is explicitly out of scope for this plan.
- **ASM-007:** IEEE 13 provenance. **BINDING DEFAULT:** vendor the model from
  `https://github.com/dss-extensions/electricdss-tst` at
  `Version8/Distrib/IEEETestCases/13Bus/`, which is BSD-3-Clause (© 2008-2024 Electric Power
  Research Institute, Inc.; © 2018-2024 DSS-Extensions contributors — see that repo's
  `License.txt`). Commit the files verbatim together with
  `tests/fixtures/ieee13/LICENSE-NOTICE.md` reproducing the copyright notice, the licence
  text, and the source URLs. If the network is unavailable at execution time, stop and
  report — do not hand-transcribe the model.
- **ASM-008:** IEEE 13 is **not violation-free under dss-grid's default ANSI-A bounds**.
  Measured at the base case: `rg60` = 1.0560 pu (overvoltage vs `upper_pu=1.05`),
  `Transformer.xfm1` = 1.1801 pu, `Line.650632` = 1.4794 pu, `Line.632670` = 1.2047 pu,
  `Line.670671` = 1.1844 pu. **BINDING DEFAULT:** ship `tests/fixtures/ieee13/study.yaml`
  declaring `upper_pu: 1.06`, `lower_pu: 0.90`, `transformer_max_pu: 1.25`,
  `line_max_pu: 1.55`; hosting-capacity tests on this fixture use that config, and the
  fixture README records the measured base-case loadings above as the reason. Snapshot and
  cross-check tests use default bounds and assert the published solution, not cleanliness.
- **ASM-009:** Version numbering. **BINDING DEFAULT:** PHASE-01 ships as **3.0.0** (it
  changes the headline number the agent/MCP surface returns — a breaking change to a
  documented output), then 3.1.0, 3.2.0, 3.3.0, 3.4.0, 3.5.0 for PHASE-02 through PHASE-06.
- **ASM-010:** REopt fixture packaging destination. **BINDING DEFAULT:** move the replay
  fixtures to `src/dss_grid/data/reopt/` (inside the package hatchling ships) and keep
  `tests/fixtures/reopt/` working as a source-checkout fallback by having
  `_default_seed_dir()` return the packaged path first and the source-tree path second.
- **CON-001:** No new runtime dependencies. Everything in this plan is implementable with
  the standard library plus the already-declared dependency set.
- **CON-002:** No network calls in tests. The IEEE 13 model is **vendored into the repo**, not
  fetched at test time. The existing REopt client is offline-fixture-replay by design; keep it
  that way.
- **CON-003:** Backward compatibility of public names. `hosting_capacity.py` must keep
  exporting every name it exports today (PHASE-04 leaves a re-export shim), and
  `hosting_capacity`, `hosting_capacity_sg`, `hosting_capacity_of` keep their current
  signatures.
- **DEC-001:** `hosting_capacity` remains an alias for the ICA-SG value and
  `binding_criterion` remains an alias for `binding_criterion_of` (fixed by the 2026-08-26
  plan's DEC-001/DEC-002; do not revisit).
- **DEC-002:** The conservative ICA convention is settled: per scenario, the largest evaluated
  penetration such that that level **and every lower evaluated level** is converged and
  violation-free; overall, the **minimum across scenarios**. Every path adopts it, including
  the stochastic path, which currently does not.
- **DEC-003:** The `hosting_capacity.py` split is a **pure move**. No behaviour change, no
  signature change, proven value-neutral by the six existing `*_pre_inplace.json` goldens.
  Any behaviour change discovered mid-split is a bug to file, not to fix in that phase.

## Specification

### S1 — The shared analysis defaults (PHASE-01)

Two module-level constants become the single source of truth. They live in
`src/dss_grid/criteria.py` beside `CRITERIA` and the existing criteria subsets, because that
module is already the registry every analysis path imports and it has no OpenDSS dependency.

```python
DEFAULT_SCENARIOS: tuple[dict[str, float | str], ...] = (
    {"name": "peak",     "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
)
DEFAULT_PENETRATIONS_PCT: tuple[float, ...] = (0.0, 25.0, 50.0, 100.0, 150.0, 200.0)
```

Resolution rule, applied identically at every call site:

1. If the caller passed an explicit value, use it unchanged.
2. Otherwise, if a `--config` study YAML was supplied, use its value.
3. Otherwise, use `DEFAULT_SCENARIOS` / `DEFAULT_PENETRATIONS_PCT`.

`default_scenarios()` returns a **fresh mutable list of fresh dicts** on every call.
The constants are tuples of dicts; callers historically mutate the list they receive
(`cli.py` appends nothing today but `sweep` sorts its ladder in place), so handing out the
module-level object would let one call corrupt the default for the process.

### S2 — Stochastic trial aggregation (PHASE-01)

Replace `max(violation_free_levels) if violation_free_levels else 0.0`
(`hosting_capacity.py:1536`) with the S1 clean-prefix walk. For one trial, given the ladder
sorted ascending and `clean[p] ∈ {True, False}`:

```
hc = 0.0
for p in sorted(ladder):
    if not clean[p]:
        break            # stop at the first violating level — never promote a clean level above it
    hc = p
```

Symbols: `p` = a penetration level in percent of connected load kVA; `clean[p]` = the trial
solved at `p` converged **and** had zero violations across `STOCHASTIC_CRITERIA`; `hc` = that
trial's hosting capacity in percent. Implement by calling
`criteria.hosting_capacity_overall([(trial_scenario_label, p, converged, violations), ...])`
rather than re-deriving the walk, so there remains exactly one implementation.

With a scenario axis added, a trial's entries span every `(scenario, level)` pair and
`hosting_capacity_overall` already takes the minimum across scenarios — no extra logic.

### S3 — Declared path confinement (PHASE-02)

```
PathArg = Annotated[str, "dss-grid:path"]
```

1. Every tool-function parameter that names a filesystem path is annotated `PathArg`.
2. `_path_args_from_signature(fn)` returns the ordered tuple of parameter names whose
   `typing.get_type_hints(fn, include_extras=True)` entry carries the metadata string
   `"dss-grid:path"`.
3. `Tool` gains `path_args: tuple[str, ...]`, populated at registration.
4. `build_server`'s confinement loop iterates `tool.path_args` instead of
   `_path_arg_keys(args)`.
5. A structural test fails when any parameter whose name matches
   `(^|_)(file|dir|path|root|run_[ab]|from_run|runs_root)($|_)` is absent from that tool's
   `path_args` and absent from an explicit `_NOT_A_PATH: dict[tuple[str, str], str]`
   exemption map keyed by `(tool_name, param_name)` with a written reason.

`_path_arg_keys` and `_PATH_ARG_SUFFIXES` are deleted; nothing else may infer a path from a
name.

### S4 — The hourly scenario set (PHASE-05)

Given `n_steps` (default 24), a load shape `L = [l₀ … l_{n-1}]` and a PV shape
`P = [p₀ … p_{n-1}]`, both normalised to a `0.0-1.0` fraction of peak:

```
scenarios = [ {"name": f"h{i:02d}", "load_mult": lᵢ, "pv_mult": pᵢ} for i in range(n_steps) ]
```

- `lᵢ` — load multiplier for hour `i`; multiplies every `Load` element via OpenDSS `LoadMult`,
  exactly as today.
- `pᵢ` — PV multiplier for hour `i`; multiplies the **synthesized PV size** for that scenario,
  i.e. a sample at nominal penetration `p` percent places `p/100 × pᵢ × load_kVA` of PV.
  It scales the placed rating, not the ladder label, so `penetration_pct` on the resulting
  `HCSample` still means "nameplate percent of connected load", which is what the report and
  every existing test quote.
- An hour with `pᵢ == 0.0` places no PV and is therefore always at least as clean as the base
  case; such hours never bind and are reported as such.

The hourly hosting capacity is `criteria.hosting_capacity_overall(entries)` over all
`(hour_label, penetration_pct, converged, violations)` tuples — the **minimum across hours**.
The binding hour is `min(hosting_capacity_by_scenario(entries), key=…)`, ties broken by the
lowest hour index so the result is deterministic.

### S5 — Hosting capacity in kilowatts (PHASE-03)

`HCSample.pv_kw` already records the PV actually placed for that sample.

```
hc_kw = max({ s.pv_kw : s ∈ samples, s.scenario == binding_scenario,
                        s.penetration_pct == hc_pct })   or 0.0 when the set is empty
```

- `binding_scenario` — the scenario whose per-scenario HC equals the overall HC (lowest, ties
  broken by sorted scenario name).
- `hc_pct` — the overall ICA-SG hosting capacity in percent.
- `hc_kw` — the PV nameplate in **kW** placed at that level in that scenario.

Report it as `f"{hc_kw/1000:.2f} MW ({hc_pct:g}% of connected load)"` when `hc_kw >= 1000`,
otherwise `f"{hc_kw:.0f} kW ({hc_pct:g}%)"`.

## Phase Summary

| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | One operating envelope, one aggregation rule; every surface agrees | None | `criteria.DEFAULT_SCENARIOS`/`DEFAULT_PENETRATIONS_PCT`; `sweep`/`stochastic` fixed; surface-parity test; v3.0.0 |
| PHASE-02 | Path confinement is declared, not guessed | PHASE-01 | `PathArg`, `Tool.path_args`, completeness test; v3.1.0 |
| PHASE-03 | Every output reaches the reader; the wheel works | PHASE-01 | Smart-inverter section + figure; `run_study` opt-in tests + cache; HC in MW; packaged REopt fixtures; v3.2.0 |
| PHASE-04 | Solve-protocol parity across every multi-solve path | PHASE-01, PHASE-03 | `DssSession.trials`; stochastic + coarse-scan in-place; `Redirect`:`Solve` ceiling test; v3.3.0 |
| PHASE-05 | Split `hosting_capacity.py` into a package (pure move) | PHASE-04 | `src/dss_grid/hosting_capacity/` with six modules + shim; v3.4.0 |
| PHASE-06 | Hourly hosting capacity, validated on IEEE 13 | PHASE-05 | `hosting_capacity_hourly`, `dss-grid hca --hourly`, `tests/fixtures/ieee13/`; v3.5.0 |

## Detailed Phases

### PHASE-01 - One Operating Envelope, One Aggregation Rule (v3.0.0)

**Goal**
Establish `DEFAULT_SCENARIOS` and `DEFAULT_PENETRATIONS_PCT` as the single source of truth,
route every call site through them, give the stochastic path a scenario axis and the S1
aggregation rule, and add the parity test that would have caught the divergence.

**Tasks**
- [ ] TASK-01-01: Add `DEFAULT_SCENARIOS`, `DEFAULT_PENETRATIONS_PCT`, `default_scenarios()`
      and `default_penetrations_pct()` to `src/dss_grid/criteria.py` per S1, placed
      immediately after `LOCATIONAL_CRITERIA`. Use only the standard library (CON-001).
      Document in each docstring that the accessors return fresh mutable copies and why.
- [ ] TASK-01-02: Change `sweep`'s `scenarios is None` branch
      (`src/dss_grid/hosting_capacity.py:329-330`) from
      `[{"name": "peak", "load_mult": 1.0}]` to `criteria.default_scenarios()`. This is the
      F1 fix. Leave every other line of `sweep` unchanged.
- [ ] TASK-01-03: Replace the four remaining inline `peak + min_load` literals in
      `src/dss_grid/hosting_capacity.py` (`:1274-1279` in `locational_hosting_capacity`,
      `:1775-1780` in `controls_comparison`, `:1854-1859` in `smart_inverter_comparison`,
      `:1926-1931` in `sensitivity_sweep`) with `criteria.default_scenarios()`.
- [ ] TASK-01-04: Replace the two inline `peak + min_load` literals in `src/dss_grid/cli.py`
      (`:280-285` in `hca`, `:425-430` in `hca_map`) with `criteria.default_scenarios()`,
      and the ladder literal at `:277` with `criteria.default_penetrations_pct()`.
- [ ] TASK-01-05: Change `ScenarioConfig.scenarios`' `default_factory`
      (`src/dss_grid/config.py:18-22`) to build `Scenario` models from
      `criteria.DEFAULT_SCENARIOS`, and both ladder `default_factory` lambdas
      (`config.py:49`, `config.py:157`) to `list(criteria.DEFAULT_PENETRATIONS_PCT)`.
      Keep the field names, types, and YAML schema byte-identical.
- [ ] TASK-01-06: Replace the ladder literal at `hosting_capacity.py:1774`
      (`controls_comparison`) with `criteria.default_penetrations_pct()`. Leave
      `smart_inverter_comparison`'s `[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]`
      (`:1853`) and `sensitivity_sweep`'s `[0.0, 50.0, 100.0, 150.0, 200.0]` (`:1924`)
      as literals per ASM-002, adding a one-line comment at each explaining that the wider /
      narrower ladder is deliberate and naming the reason.
- [ ] TASK-01-07: Add a `scenarios: list[dict[str, Any]] | None = None` keyword parameter to
      `stochastic_hosting_capacity` (`hosting_capacity.py:1450`), resolving `None` to
      `criteria.default_scenarios()`. Thread the resolved scenario's name and `load_mult`
      into `_stochastic_trial_violation_free`, replacing its hardcoded
      `scenario="peak"` (`:1437`) and adding a `load_mult: float` parameter it passes to the
      solve. Add the resolved scenarios to `StochasticHCResult` as
      `scenarios: list[dict[str, Any]]` so provenance can record them.
- [ ] TASK-01-08: Replace `max(violation_free_levels) if violation_free_levels else 0.0`
      (`hosting_capacity.py:1536`) with a call to `criteria.hosting_capacity_overall` over
      the trial's `(scenario, penetration_pct, converged, violations)` entries per S2. A
      trial evaluates every `(scenario, level)` pair, so its HC is already the minimum across
      scenarios. Extend the cache-key `params` dict (`:1508-1515`) with the scenario name and
      `load_mult` so a cached peak result is never reused for `min_load`.
- [ ] TASK-01-09: Record the resolved scenarios in `stochastic.json` beside the existing
      `criteria_evaluated`, via `src/dss_grid/cli.py`'s `stochastic` command provenance
      block and `dump_result_json`.
- [ ] TASK-01-10: Add `tests/test_surface_parity.py` asserting that, for
      `tests/fixtures/mini/Master.dss` and `tests/fixtures/regulated/Master.dss`, the
      hosting capacity returned by (a) `hosting_capacity.sweep` with no `scenarios`,
      (b) the agent registry's `sweep_hosting_capacity` tool, and (c) `dss-grid hca` invoked
      through `typer.testing.CliRunner` are all equal, for both ICA-SG and ICA-OF.
- [ ] TASK-01-11: Add `tests/test_default_envelope.py` — a structural guard asserting that
      `grep`-equivalent scans of `src/dss_grid/**/*.py` find no literal
      `"load_mult": 0.3` and no literal `[0.0, 25.0, 50.0, 100.0, 150.0, 200.0]` outside
      `criteria.py`. Implement with `pathlib.Path.rglob` + string search, no subprocess.
- [ ] TASK-01-12: Run the full suite. Record every test whose literal moved and update only
      those, to the newly measured value. Do not weaken any assertion (ASM-003). Expect
      movement in `tests/test_agent_registry_parity.py`, `tests/test_phase5_agent.py`, and
      any golden captured from a `scenarios`-less `sweep`.
- [ ] TASK-01-13: Update `README.md` and `docs/cli.md` to state that the peak+min_load
      envelope and the `0/25/50/100/150/200` ladder are single-sourced in
      `dss_grid.criteria`, and that the agent, MCP, CLI, and `dss-grid study` surfaces are
      guaranteed by test to return the same headline number.
- [ ] TASK-01-14: Bump `pyproject.toml` to `3.0.0`, add a `## [3.0.0]` CHANGELOG entry with a
      `### Changed — breaking` block giving the before/after agent-surface hosting capacity
      for `mini` (200→150 ICA-SG, 50→25 ICA-OF) and stating that stochastic P10/P50/P90 now
      bind on the minimum scenario. Push, verify CI green, then push the tag `v3.0.0` alone.

**File Changes**
- `src/dss_grid/criteria.py` (modify): add `DEFAULT_SCENARIOS`, `DEFAULT_PENETRATIONS_PCT`,
  `default_scenarios()`, `default_penetrations_pct()` after `LOCATIONAL_CRITERIA`
  (currently ends line 170). Leave `CRITERIA`, the subsets, `validate_subset`,
  `binding_criterion_from_counts`, `hosting_capacity_by_scenario`, and
  `hosting_capacity_overall` untouched.
- `src/dss_grid/hosting_capacity.py` (modify): `sweep` `:329-330`;
  `locational_hosting_capacity` `:1274-1279`; `controls_comparison` `:1774-1780`;
  `smart_inverter_comparison` `:1854-1859`; `sensitivity_sweep` `:1926-1931`;
  `stochastic_hosting_capacity` signature and body `:1450-1546`;
  `_stochastic_trial_violation_free` signature and body `:1387-1447`;
  `StochasticHCResult` `:49-60`. Leave `_evaluate_bus_pv_detail`, `_coarse_scan`, and
  `_exact_hosting_capacity` alone — PHASE-04 owns those.
- `src/dss_grid/cli.py` (modify): `hca` `:277`, `:280-285`; `hca_map` `:425-430`;
  `stochastic` provenance block. Leave all other commands' option lists unchanged.
- `src/dss_grid/config.py` (modify): three `default_factory` lambdas (`:18-22`, `:49`,
  `:157`). Do not rename fields or change YAML key names.
- `tests/test_surface_parity.py` (create): the three-surface equality test.
- `tests/test_default_envelope.py` (create): the literal-scan structural guard.
- `tests/test_agent_registry_parity.py` (modify): update moved hosting-capacity literals only.
- `README.md`, `docs/cli.md`, `CHANGELOG.md`, `pyproject.toml` (modify): as described above.

**Function Signatures**
- `criteria.default_scenarios() -> list[dict[str, Any]]` — a fresh mutable list of fresh
  scenario dicts equal to `DEFAULT_SCENARIOS`.
- `criteria.default_penetrations_pct() -> list[float]` — a fresh mutable list equal to
  `DEFAULT_PENETRATIONS_PCT`.
- `hosting_capacity.stochastic_hosting_capacity(master_file: Path, penetrations_pct: list[float], *, n_trials: int = 50, seed: int = 0, cache: Any | None = None, scenarios: list[dict[str, Any]] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0) -> StochasticHCResult`
  — Monte-Carlo PV-siting HC distribution evaluated across every resolved scenario.
- `hosting_capacity._stochastic_trial_violation_free(dss: Any, master_file: Path, subset: list[tuple[str, str, str, int, float]], penetration_pct: float, total_kva: float, upper_pu: float, lower_pu: float, transformer_max_pu: float, line_max_pu: float, *, scenario: str = "peak", load_mult: float = 1.0) -> bool`
  — True when that trial at that level in that scenario is converged and free of
  `STOCHASTIC_CRITERIA` violations.

**Test Specs**
- `criteria.default_scenarios()` → `[{"name": "peak", "load_mult": 1.0}, {"name": "min_load", "load_mult": 0.3}]`;
  mutating the returned list or its dicts and calling again returns the original values.
- `hosting_capacity_sg(sweep(tests/fixtures/mini/Master.dss, [0,25,50,100,150,200]))` → `150.0`
  (was `200.0` before this phase).
- `hosting_capacity_of(sweep(tests/fixtures/mini/Master.dss, [0,25,50,100,150,200]))` → `25.0`
  (was `50.0`).
- `build_default_registry().call("sweep_hosting_capacity", master_file="tests/fixtures/mini/Master.dss", output_dir=<tmp>)`
  → `hosting_capacity_sg_pct == 150.0` and `hosting_capacity_of_pct == 25.0`.
- Surface parity on `mini` and on `regulated`: library `sweep`, the agent tool, and the
  `dss-grid hca` CLI all report the same ICA-SG and the same ICA-OF.
- Structural guard: a temporary file under `src/dss_grid/` containing
  `{"name": "min_load", "load_mult": 0.3}` makes `tests/test_default_envelope.py` fail with a
  message naming that file. (Assert the scanner function directly on a string; do not write
  into `src/`.)
- Stochastic trial aggregation edge case: a trial whose per-level cleanliness is
  `{0: True, 25: True, 50: False, 100: True}` → trial HC `25.0` (was `100.0` under
  `max()`). Test the aggregation helper with a stubbed evaluator; no engine required.
- `stochastic_hosting_capacity(tests/fixtures/mini/Master.dss, [0,25,50,100], n_trials=5, seed=0)`
  → deterministic across repeated calls (identical `trial_hc_pct` list) and
  `result.scenarios == [{"name": "peak", "load_mult": 1.0}, {"name": "min_load", "load_mult": 0.3}]`.
- Cache-key separation: two `stochastic_hosting_capacity` runs sharing one `SolveCache`, one
  with `scenarios=[peak]` and one with `scenarios=[min_load]`, do not return identical
  `trial_hc_pct` merely from cache reuse.

**Dependencies**
- None. This phase is self-contained and must land first — every later phase assumes one
  scenario default.

**Exit Criteria**
- [ ] `uv run python -m pytest -q` → all tests pass, 0 xfailed.
- [ ] `uv run python -m pytest tests/test_surface_parity.py -q` → passes.
- [ ] `grep -rn '"load_mult": 0.3' src/` → matches only `src/dss_grid/criteria.py`.
- [ ] `grep -rn '0.0, 25.0, 50.0, 100.0, 150.0, 200.0' src/` → matches only
      `src/dss_grid/criteria.py`.
- [ ] `grep -rn 'max(violation_free_levels' src/` → no matches.
- [ ] `uv run ruff check src tests` and `uv run mypy` → clean.
- [ ] Coverage ≥ 86%.
- [ ] `pyproject.toml` version is `3.0.0`; tag `v3.0.0` pushed alone; the Release workflow run
      is green with sdist + wheel attached.

**Phase Risks**
- **RISK-01-01:** The stochastic scenario axis roughly doubles `dss-grid stochastic` runtime
  (two scenarios instead of one). *Mitigation:* PHASE-04 removes the per-solve reparse from
  this path, which more than repays it. If any test becomes slow enough to matter before then,
  mark it `@pytest.mark.slow` rather than reducing `n_trials` in a way that changes a
  documented default.
- **RISK-01-02:** A golden JSON captured from a `scenarios`-less `sweep` will now contain
  `min_load` rows it did not have. *Mitigation:* the six `*_pre_inplace.json` goldens were
  captured through paths that pass scenarios explicitly; verify each with
  `uv run python -m pytest tests/test_inplace_trials.py -q` before touching any golden, and
  regenerate only a golden that genuinely changed, recording the reason in the CHANGELOG.
- **RISK-01-03:** `config.py`'s `default_factory` now imports `criteria` at module import
  time. *Mitigation:* `criteria.py` imports only the standard library and must stay that way;
  confirm with `uv run python -c "import dss_grid.config"` completing without importing
  `opendssdirect` (check `"opendssdirect" not in sys.modules` afterwards).

---

### PHASE-02 - Declared Path Confinement (v3.1.0)

**Goal**
Replace the name-suffix confinement heuristic with a declared, test-enforced contract, so
`dss-grid mcp --root` confines every path-shaped tool argument rather than the ones that
happen to end in `_file` or `_dir`.

**Tasks**
- [ ] TASK-02-01: Add `PathArg = Annotated[str, "dss-grid:path"]` to `src/dss_grid/agent.py`
      near the `Provider` alias, and export it from the module's public names.
- [ ] TASK-02-02: Add `_path_args_from_signature(fn)` to `src/dss_grid/agent.py` per S3,
      raising `TypeError` naming the function when `typing.get_type_hints(fn, include_extras=True)`
      cannot be resolved — matching `_schema_from_signature`'s existing loud-failure contract.
- [ ] TASK-02-03: Add `path_args: tuple[str, ...] = ()` to the `Tool` dataclass
      (`agent.py:46-53`) and populate it in `build_default_registry`'s local `_register`
      helper (`agent.py:470-472`) from `_path_args_from_signature(fn)`.
- [ ] TASK-02-04: Annotate every path parameter of every `_tool_*` function in
      `src/dss_grid/agent.py` with `PathArg`: `discover_feeders(root)`,
      `solve_snapshot(master_file, output_dir)`, `sweep_hosting_capacity(master_file, output_dir)`,
      `write_report(run_dir)`, `locational_hc_map(master_file, output_dir)`,
      `controls_comparison(master_file)`, `sensitivity_sweep(master_file, output_dir)`,
      `run_timeseries(master_file, output_dir)`, `crosscheck_powerflow(master_file)`,
      `private_wire_study(master_file)`, `tea_study(master_file, from_run, output_dir)`,
      `validate_replication(master_file, partner_dir, output_dir)`,
      `protection_report(master_file, output_dir)`, `stochastic_hc(master_file)`,
      `smart_inverter_hc(master_file)`, `run_study(config_file)`,
      `batch_solve(root, output_dir)`, `write_charts(run_dir, output_dir)`,
      `runs_list(runs_root)`, `runs_diff(run_a, run_b)`. Verify no schema changes result
      (see Test Specs).
- [ ] TASK-02-05: Change `build_server`'s confinement loop (`src/dss_grid/mcp_server.py:147-159`)
      to iterate the tool's declared `path_args` intersected with the supplied arguments.
      Look the tool up by name from the registry; when a name is unknown, reject the call with
      the existing JSON error shape rather than dispatching it.
- [ ] TASK-02-06: Delete `_PATH_ARG_SUFFIXES` (`mcp_server.py:39`) and `_path_arg_keys`
      (`mcp_server.py:64-66`), and update the module docstring (`:14-16`) and
      `build_server`'s docstring (`:110-115`) to describe the declared contract instead of
      the suffix rule.
- [ ] TASK-02-07: Add `tests/test_path_confinement.py` with (a) the S3 completeness guard
      over the live registry including the `_NOT_A_PATH` exemption map, and (b) behavioural
      tests that a call to `batch_solve`, `discover_feeders`, `runs_diff`, `runs_list`, and
      `tea_study` with an argument outside `root` is rejected with the
      `"resolves outside the permitted root"` error and never reaches the tool.
- [ ] TASK-02-08: Update the MCP trust-boundary paragraph in `README.md` (currently
      "confine every tool's `*_file`/`*_dir` arguments") to state that confinement now covers
      every declared path argument and is test-enforced, and fix the stale "15 tools" in the
      same section to 20.
- [ ] TASK-02-09: Extend `tests/test_cli_surface.py` with
      `test_readme_tool_count_matches_registry`, parsing the MCP paragraph's tool count from
      `README.md` and asserting it equals `len(build_default_registry().names())`.
- [ ] TASK-02-10: Bump `pyproject.toml` to `3.1.0`, add the `## [3.1.0]` CHANGELOG entry
      naming the six previously-unconfined arguments. Push, verify CI green, then push the tag
      `v3.1.0` alone.

**File Changes**
- `src/dss_grid/agent.py` (modify): add `PathArg` and `_path_args_from_signature`; add
  `path_args` to `Tool`; annotate 20 tool functions' path parameters; populate `path_args`
  in `_register`. Leave `_schema_from_signature` completely unchanged.
- `src/dss_grid/mcp_server.py` (modify): confinement loop, docstrings; delete
  `_PATH_ARG_SUFFIXES` and `_path_arg_keys`. Leave the child-process dispatch,
  `_all_executors`, and `shutdown_all_executors` untouched.
- `tests/test_path_confinement.py` (create): completeness guard + five behavioural tests.
- `tests/test_cli_surface.py` (modify): add the tool-count guard beside the existing
  command-count guard; leave that test as it is.
- `README.md`, `CHANGELOG.md`, `pyproject.toml` (modify).

**Function Signatures**
- `agent.PathArg` — `Annotated[str, "dss-grid:path"]`; marks a tool parameter as a filesystem
  path for `--root` confinement.
- `agent._path_args_from_signature(fn: Callable[..., Any]) -> tuple[str, ...]` — the names of
  `fn`'s parameters annotated `PathArg`, in declaration order.
- `agent.Tool(name: str, description: str, schema: dict, fn: Callable, path_args: tuple[str, ...] = ())`
  — a registered tool plus its declared path-argument names.

**Test Specs**
- `_path_args_from_signature(_tool_batch_solve)` → `("root", "output_dir")`.
- `_path_args_from_signature(_tool_runs_diff)` → `("run_a", "run_b")`.
- `_path_args_from_signature(_tool_smart_inverter_hc)` → `("master_file",)` — `mode` is a
  plain `str` and must not appear.
- Schema neutrality: for every tool, `build_default_registry()` after this phase produces an
  `input_schema` byte-identical to the pre-phase one. Assert
  `schema["properties"]["root"] == {"type": "string"}` for `batch_solve` (the `Annotated`
  wrapper must not leak into the JSON Schema).
- Completeness guard: every tool parameter matching the S3 path-name pattern is in
  `path_args` or in `_NOT_A_PATH`; the test message names any offender as
  `"<tool>.<param>"`.
- Confinement behaviour, server built with `root=<tmp>/models`:
  `batch_solve(root="<tmp>/elsewhere")` → a single `TextContent` whose JSON has an `error`
  containing `"resolves outside the permitted root"`, and the tool function is never called
  (assert with a registry whose `batch_solve` is replaced by a spy that raises).
  Same for `discover_feeders(root=…)`, `runs_list(runs_root=…)`, `runs_diff(run_a=…)`,
  `runs_diff(run_b=…)`, `tea_study(from_run=…)`.
- Confinement passthrough: `solve_snapshot(master_file="<tmp>/models/f/Master.dss", output_dir="<tmp>/models/out")`
  reaches the tool.
- `root=None` → no confinement check runs and every argument reaches the tool (unchanged
  legacy behaviour).

**Dependencies**
- PHASE-01 (works on the same `agent.py` registry; sequencing avoids a merge conflict on the
  tool functions).
- The `mcp` extra must be installed for `tests/test_path_confinement.py` to run:
  `uv sync --extra dev --extra mcp`. Gate the behavioural tests with
  `pytest.importorskip("mcp")`, matching `tests/test_mcp_server.py`.

**Exit Criteria**
- [ ] `uv run python -m pytest tests/test_path_confinement.py -q` → passes.
- [ ] `grep -rn '_PATH_ARG_SUFFIXES\|_path_arg_keys' src/` → no matches.
- [ ] The reproduction from the research brief prints nothing:
      every path-shaped argument is now declared.
- [ ] `uv run python -m pytest -q` → all pass; `ruff` + `mypy` clean; coverage ≥ 86%.
- [ ] `pyproject.toml` is `3.1.0`; tag `v3.1.0` pushed alone; Release run green.

**Phase Risks**
- **RISK-02-01:** `typing.get_type_hints(fn, include_extras=True)` on a function using
  `from __future__ import annotations` (which `agent.py` does) resolves string annotations
  against the module globals; `PathArg` must therefore be defined at module scope in
  `agent.py`, not inside a function. *Mitigation:* define it beside `Provider` and assert
  resolution in TASK-02-02's own unit test before annotating all 20 tools.
- **RISK-02-02:** `build_server` must now resolve a tool by name to read `path_args`, so an
  unknown tool name changes from "dispatched and failing in the child" to "rejected at the
  boundary". *Mitigation:* that is the safer behaviour; assert it explicitly and note the
  change in the CHANGELOG.

---

### PHASE-03 - Every Output Reaches the Reader (v3.2.0)

**Goal**
Make the smart-inverter result visible in the client-facing report, give the four opt-in
study analyses real tests and the cache they were meant to use, state the headline hosting
capacity in megawatts, and make the published wheel able to run its own documented
quickstart.

**Tasks**
- [ ] TASK-03-01: Add `"smart_inverter": "smart_inverter.csv"` to `_read_run_csvs`'s file map
      (`src/dss_grid/reporting/csv.py:356-375`).
- [ ] TASK-03-02: Add `_render_smart_inverter_section(smart_inverter_path: Path) -> str` to
      `src/dss_grid/reporting/study.py`, modelled on `_render_protection_section`
      (`:486-517`). It renders a `## Smart-inverter hosting-capacity uplift` heading, the
      mode used, and a table of `hc_plain_sg` / `hc_smart_sg` / `delta_sg` and the ICA-OF
      trio. Wire it into `write_study_report` beside the existing
      `validation.json` / `protection.csv` / `stochastic.json` blocks (`:444-454`).
- [ ] TASK-03-03: Add `_fig_smart_inverter(df: pd.DataFrame) -> go.Figure` to
      `src/dss_grid/reporting/figures.py` — a grouped bar chart of plain vs smart ICA-SG and
      ICA-OF. Register it in `write_html_report` and in `write_chart_pngs`'s `jobs` list
      (`:574-648`) under the key `"smart_inverter"`, guarded by the same
      `if df is not None and len(df)` pattern the other figures use.
- [ ] TASK-03-04: Declare the deliberately raw-only outputs. Add
      `_RAW_ONLY_OUTPUTS: dict[str, str]` to `src/dss_grid/reporting/csv.py` mapping
      `blown_fuses.csv`, `de-energized_nodes.csv`, and `tea_cashflow.csv` to a written reason
      (they are diagnostic detail, not narrative content).
- [ ] TASK-03-05: Add `tests/test_output_reachability.py`: scan `src/dss_grid/**/*.py` for
      `/ "<name>.csv"` write targets, and assert each is either in `_read_run_csvs`'s map,
      rendered by a dedicated section renderer (`protection.csv`, `stochastic_hca.csv`), or
      in `_RAW_ONLY_OUTPUTS`. Fail naming any orphan.
- [ ] TASK-03-06: Forward `cache` into `locational_hosting_capacity` in `run_study`'s
      `run_locational` block (`src/dss_grid/studies.py:358-373`) and into
      `stochastic_hosting_capacity` in the `run_stochastic` block (`:402-420`). Also forward
      the resolved `scenarios` into `stochastic_hosting_capacity` now that it accepts them
      (PHASE-01).
- [ ] TASK-03-07: Add `tests/test_study_composition.py` covering all four opt-in flags on
      `tests/fixtures/mini/Master.dss` with a two-level ladder `[0.0, 25.0]` and
      `stochastic_trials=3` for speed: each flag set individually produces its CSV
      (`locational_hca.csv`, `controls_comparison.csv`, `smart_inverter.csv`,
      `stochastic_hca.csv` + `stochastic.json`), each CSV is non-empty, and with all four
      false none of them exists. Mark the all-four-enabled test `@pytest.mark.slow`.
- [ ] TASK-03-08: Add `hosting_capacity_kw(samples: list[HCSample]) -> float` and
      `binding_scenario(samples: list[HCSample]) -> str` to
      `src/dss_grid/hosting_capacity.py` per S5.
- [ ] TASK-03-09: Use them in `_study_executive_summary`
      (`src/dss_grid/reporting/study.py:579-640`) so the summary states the capacity in MW or
      kW alongside the percentage, per S5's formatting rule. Add `hc_sg_kw: float` as a
      parameter; keep every existing parameter so the per-scenario table keeps rendering.
      Print the same MW/kW figure in `dss-grid hca`'s console output (`cli.py:358-373`).
- [ ] TASK-03-10: Move `tests/fixtures/reopt/` to `src/dss_grid/data/reopt/` (git mv,
      preserving file names and contents). Update `reopt_client._default_seed_dir`
      (`src/dss_grid/reopt_client.py:21-29`) to return the packaged path
      `Path(__file__).resolve().parent / "data" / "reopt"` when it exists and the
      source-tree path otherwise, per ASM-010. Update every test that referenced the old
      location.
- [ ] TASK-03-11: Add `tests/test_wheel_contents.py` — build a wheel into a temporary
      directory with `subprocess.run([sys.executable, "-m", "build", "--wheel", ...])` or, if
      `build` is not a dependency, assert instead that
      `importlib.resources.files("dss_grid").joinpath("data/reopt")` exists and contains at
      least one `.json`. Prefer the second form (no new dependency, CON-001).
- [ ] TASK-03-12: Bump `pyproject.toml` to `3.2.0`, add the `## [3.2.0]` CHANGELOG entry.
      Push, verify CI green, then push the tag `v3.2.0` alone.

**File Changes**
- `src/dss_grid/reporting/csv.py` (modify): add the `smart_inverter` entry to
  `_read_run_csvs`; add `_RAW_ONLY_OUTPUTS`. Leave every writer function unchanged.
- `src/dss_grid/reporting/study.py` (modify): add `_render_smart_inverter_section`; wire it
  into `write_study_report`; extend `_study_executive_summary` with `hc_sg_kw`.
- `src/dss_grid/reporting/figures.py` (modify): add `_fig_smart_inverter`; register it in
  `write_html_report` and `write_chart_pngs`.
- `src/dss_grid/hosting_capacity.py` (modify): add `hosting_capacity_kw` and
  `binding_scenario` beside the existing aggregation wrappers (`:1330-1370`).
- `src/dss_grid/studies.py` (modify): `run_locational` and `run_stochastic` blocks only.
- `src/dss_grid/cli.py` (modify): `hca`'s console output block.
- `src/dss_grid/reopt_client.py` (modify): `_default_seed_dir` only.
- `src/dss_grid/data/reopt/` (create): moved from `tests/fixtures/reopt/`.
- `tests/fixtures/reopt/` (delete): moved.
- `tests/test_output_reachability.py`, `tests/test_study_composition.py`,
  `tests/test_wheel_contents.py` (create).
- `README.md`, `docs/study-config.md`, `CHANGELOG.md`, `pyproject.toml` (modify).

**Function Signatures**
- `hosting_capacity.hosting_capacity_kw(samples: list[HCSample]) -> float` — PV nameplate in
  kW placed at the overall ICA-SG level in the binding scenario; `0.0` when no level is clean.
- `hosting_capacity.binding_scenario(samples: list[HCSample]) -> str` — the scenario name whose
  per-scenario ICA-SG equals the overall value; ties broken by sorted scenario name; `"n/a"`
  for empty input.
- `reporting.study._render_smart_inverter_section(smart_inverter_path: Path) -> str` — the
  markdown section for a `smart_inverter.csv`.
- `reporting.figures._fig_smart_inverter(df: pd.DataFrame) -> go.Figure` — grouped bar chart
  of plain vs smart ICA-SG and ICA-OF.

**Test Specs**
- `hosting_capacity_kw` on a sample list where the binding scenario is `min_load`, its HC is
  `50.0`, and the `(min_load, 50.0)` sample has `pv_kw = 412.5` → `412.5`.
- `hosting_capacity_kw([])` → `0.0`; `binding_scenario([])` → `"n/a"`.
- `binding_scenario` with per-scenario HC `{"peak": 150.0, "min_load": 150.0}` → `"min_load"`
  (alphabetically first among ties).
- Executive-summary formatting: `hc_kw = 8_400.0`, `hc_pct = 150.0` → the summary contains
  `"8.40 MW (150% of connected load)"`; `hc_kw = 412.5`, `hc_pct = 50.0` → contains
  `"412 kW (50%)"`.
- A run directory containing `smart_inverter.csv` with rows
  `hc_plain_sg=100.0, hc_smart_sg=150.0, delta_sg=50.0` → `STUDY_REPORT.md` contains
  `## Smart-inverter hosting-capacity uplift` and the string `50` in the delta cell.
- A run directory with no `smart_inverter.csv` → `STUDY_REPORT.md` is byte-identical to the
  pre-phase output for that directory (the section is absent, not empty).
- `write_chart_pngs` on a run dir containing `smart_inverter.csv` → the returned list
  includes a path ending `smart_inverter.png`.
- Output-reachability guard: adding a fake writer target `"orphan.csv"` to the scanned set
  makes the test fail with a message containing `orphan.csv`. (Assert the checker function on
  a synthetic input; do not write into `src/`.)
- `run_study` with `run_smart_inverter=True` on `mini`, ladder `[0.0, 25.0]` → the output
  directory contains a non-empty `smart_inverter.csv`.
- `run_study` with all four opt-in flags `False` → none of `locational_hca.csv`,
  `controls_comparison.csv`, `smart_inverter.csv`, `stochastic_hca.csv` exists.
- `importlib.resources.files("dss_grid").joinpath("data/reopt")` exists and contains at least
  one `*.json` file.
- `REoptClient(cache_dir=<tmp>)._default_seed_dir()`-equivalent resolution finds the packaged
  fixtures when the source tree is absent.

**Dependencies**
- PHASE-01 (`stochastic_hosting_capacity` must already accept `scenarios` before TASK-03-06
  forwards them).
- The `report` extra (plotly + kaleido) for the figure test; gate with
  `pytest.importorskip("plotly")` as the existing figure tests do.

**Exit Criteria**
- [ ] `uv run python -m pytest tests/test_output_reachability.py tests/test_study_composition.py tests/test_wheel_contents.py -q`
      → passes.
- [ ] `uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing` shows
      `studies.py` coverage **> 90%** (was 84% with lines 359-372, 389-400, 403-420 missing).
- [ ] A `STUDY_REPORT.md` produced from a run with `smart_inverter.csv` contains the
      smart-inverter section; `charts` emits `smart_inverter.png`.
- [ ] `uv run dss-grid hca tests/fixtures/mini/Master.dss --output-dir <tmp>` prints a line
      containing both a `kW`/`MW` figure and the percentage.
- [ ] `uv build --wheel` then inspecting the wheel shows `dss_grid/data/reopt/` present.
- [ ] `uv run python -m pytest -q` all pass; `ruff` + `mypy` clean; coverage ≥ 86%.
- [ ] `pyproject.toml` is `3.2.0`; tag `v3.2.0` pushed alone; Release run green.

**Phase Risks**
- **RISK-03-01:** Moving `tests/fixtures/reopt/` breaks any test that hardcodes the old path.
  *Mitigation:* `grep -rn 'fixtures/reopt' tests/ src/` before the move and update every hit
  in the same commit.
- **RISK-03-02:** `run_study` with `run_stochastic=True` at the shipped default
  `stochastic_trials=50` is slow in tests. *Mitigation:* the new tests set
  `stochastic_trials=3`; do not change the production default.

---

### PHASE-04 - Solve-Protocol Parity (v3.3.0)

**Goal**
Bring every multi-solve path onto the in-place trial protocol, and add the structural guard
that keeps them there: a `Redirect`-per-`Solve` ceiling asserted for each entry point.

**Tasks**
- [ ] TASK-04-01: Before changing behaviour, capture pre-change goldens for the paths this
      phase touches: `stochastic_hosting_capacity` on `mini`
      (ladder `[0,25,50,100]`, `n_trials=10`, `seed=0`) and on `regulated` (same settings),
      and `locational_hosting_capacity` on `branched`. Write them to
      `tests/fixtures/golden/stochastic_mini_pre_multitrial.json`,
      `stochastic_regulated_pre_multitrial.json`, and
      `locational_branched_pre_multitrial.json`.
- [ ] TASK-04-02: Add `MultiTrialHandle` and `DssSession.trials(...)` to
      `src/dss_grid/engine.py`, generalising the existing single-element `TrialHandle`
      (`:36-104`). One PVSystem is created per declared site on first use and thereafter
      only `Edit`-ed; `set_kva(site_name, kva)` with `kva <= 0` disables that site's element
      (OpenDSS rejects `kVA=0`); `disable_all()` disables every site; the context manager
      guarantees every element is disabled on exit.
- [ ] TASK-04-03: Rewrite `_stochastic_trial_violation_free`
      (`src/dss_grid/hosting_capacity.py:1387-1447`) to accept a live `MultiTrialHandle`
      instead of opening its own `DssSession` and issuing `Clear` + `Redirect`. Preserve the
      existing semantics exactly: PV is synthesized fresh for the trial's subset only, any
      pre-existing PVSystem in the model stays at its authored size, and the verdict is
      `criteria.total_sg_violations(sample) == 0 and not sample.reverse_flow`.
- [ ] TASK-04-04: Rewrite `stochastic_hosting_capacity`'s trial loop
      (`hosting_capacity.py:1500-1536`) to open one `DssSession`, load the circuit once,
      open one `session.trials(...)` over every load bus, and iterate trials and levels
      inside it. Keep the `random.Random(seed)` draw order byte-identical — draw `k` and
      then `subset` in exactly the current order, before any solve.
- [ ] TASK-04-05: Thread the caller's live `dss` handle into `_coarse_scan`
      (`hosting_capacity.py:806-855`) as a new keyword parameter `dss: Any | None = None`,
      using it when supplied instead of opening a `DssSession`, and pass the handle from
      `_exact_hosting_capacity` (`:948`). Also reuse that session for
      `_evaluate_base_case_full` so one `LocationalJob` costs one circuit parse.
- [ ] TASK-04-06: Add `tests/test_solve_protocol.py` — a parametrized `Redirect`-per-`Solve`
      ceiling test over every multi-solve entry point (`sweep`, `exact_hosting_capacity`,
      `_locational_hc_one`, `stochastic_hosting_capacity`, `controls_comparison`,
      `smart_inverter_comparison`, `solve_timeseries`), wrapping `dss_grid.solver._command`
      with a counting proxy via `monkeypatch`, and asserting a declared per-entry-point
      maximum `Redirect` count. Use `max_workers=1` / in-process calls so the counter sees
      every command (a `ProcessPoolExecutor` worker is a separate interpreter and the
      monkeypatch does not reach it).
- [ ] TASK-04-07: Assert the pre-change goldens from TASK-04-01 with
      `tests/_golden.py::assert_hcsamples_match` where the payload is a sample list, and with
      exact equality on the discrete `trial_hc_pct` / `p10_pct` / `p50_pct` / `p90_pct` fields
      for the stochastic goldens, proving the refactor is value-neutral.
- [ ] TASK-04-08: Bump `pyproject.toml` to `3.3.0`, add the `## [3.3.0]` CHANGELOG entry
      recording the measured before/after `Redirect` counts. Push, verify CI green, then push
      the tag `v3.3.0` alone.

**File Changes**
- `src/dss_grid/engine.py` (modify): add `MultiTrialHandle`, `_MultiTrialContext`, and
  `DssSession.trials`. Leave `TrialHandle`, `_TrialContext`, `load`, `place_pv`, `solve`,
  `raw`, and `_ENGINE_LOCK` unchanged — `tests/test_engine_ownership.py`'s AST scan must keep
  passing unmodified.
- `src/dss_grid/hosting_capacity.py` (modify): `_stochastic_trial_violation_free` and
  `stochastic_hosting_capacity`'s loop; `_coarse_scan` signature and session handling;
  `_exact_hosting_capacity`'s calls to `_coarse_scan` and `_evaluate_base_case_full`.
- `tests/fixtures/golden/stochastic_mini_pre_multitrial.json`,
  `stochastic_regulated_pre_multitrial.json`,
  `locational_branched_pre_multitrial.json` (create).
- `tests/test_solve_protocol.py` (create).
- `tests/test_inplace_trials.py` (modify): add the three new golden assertions beside the
  existing six.
- `CHANGELOG.md`, `pyproject.toml` (modify).

**Function Signatures**
- `engine.DssSession.trials(self, *, sites: Sequence[tuple[str, str, float, int]], name_prefix: str = "dssgrid_mtrial") -> AbstractContextManager[MultiTrialHandle]`
  — owns one reusable PVSystem per site; `sites` entries are `(site_name, bus, kv, phases)`.
- `engine.MultiTrialHandle.set_kva(self, site_name: str, kva: float) -> None` — creates,
  re-enables, and re-sizes that site's PVSystem; `kva <= 0` disables it.
- `engine.MultiTrialHandle.disable_all(self) -> None` — disables every site's element without
  removing it.
- `engine.MultiTrialHandle.solve(self, *, load_mult: float = 1.0) -> bool` — solves with the
  current element states; returns the converged flag.
- `hosting_capacity._coarse_scan(master_file: Path, bus: str, kv: float, phases: int, hi: float, scenarios: list[dict[str, Any]] | None = None, n_steps: int = 5, *, dss: Any | None = None, base_verdict: str | None = None, base_der_on_v: list[dict[str, float]] | None = None, cache: Any | None = None, input_hashes: list[str] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, voltage_step_pct: float = 0.03) -> list[bool]`
  — per-coarse-grid-point cleanliness; reuses `dss` when supplied instead of opening a session.

**Test Specs**
- Value neutrality: `stochastic_hosting_capacity(mini, [0,25,50,100], n_trials=10, seed=0)`
  after the refactor → `trial_hc_pct`, `p10_pct`, `p50_pct`, `p90_pct` **exactly equal** to
  `tests/fixtures/golden/stochastic_mini_pre_multitrial.json`. Same for `regulated`.
- Value neutrality: `locational_hosting_capacity(branched, max_workers=1)` → per-bus `hc_kva`
  equal to `locational_branched_pre_multitrial.json` within `rel=1e-9, abs=1e-9`.
- `Redirect` ceilings (counted with a `solver._command` proxy, in-process,
  `max_workers=1`):
  - `stochastic_hosting_capacity(mini, [0,25,50,100], n_trials=10, seed=0)` → `Redirect` count
    **≤ 3** (was 41) and `Solve` count unchanged from the pre-refactor run.
  - `_locational_hc_one(branched, "end_b", 22.0, 3, hi=10000.0, tol_kva=1.0)` → `Redirect`
    count **≤ 1** (was 3).
  - `sweep(mini, [0,25,50,100,150,200])` → `Redirect` count **≤ 2** (one per scenario).
- `MultiTrialHandle` unit tests, no analysis involved: two sites, `set_kva("a", 100.0)` then
  `set_kva("a", 200.0)` issues one `New PVSystem` and one `Edit`; `set_kva("a", 0.0)` issues
  `Edit PVSystem.<name> enabled=no`; exiting the context leaves both sites disabled;
  `dss.PVsystems.AllNames()` contains both trial names after use.
- Determinism: two `stochastic_hosting_capacity(..., seed=0)` calls in the same process
  return identical `trial_hc_pct`; a call with `seed=1` differs on at least one fixture.
- Edge case: a trial whose drawn subset is empty (possible only when the feeder has no load
  buses) places no PV and every level is the base case.

**Dependencies**
- PHASE-01 (the stochastic path's scenario axis and aggregation must already be correct
  before its solve protocol is rewritten, so a value-neutrality golden is meaningful).
- PHASE-03 (the study-composition tests exercise `run_stochastic`, so they should exist
  before its internals change).

**Exit Criteria**
- [ ] `uv run python -m pytest tests/test_solve_protocol.py tests/test_inplace_trials.py -q`
      → passes.
- [ ] Measured `stochastic_hosting_capacity(mini, [0,25,50,100], n_trials=10)` issues **≤ 3**
      `Redirect` commands (baseline: 41).
- [ ] Measured `_locational_hc_one` on `branched` issues **≤ 1** `Redirect` (baseline: 3).
- [ ] The three pre-change goldens match exactly on discrete fields.
- [ ] `uv run python -m pytest -q` all pass; `ruff` + `mypy` clean; coverage ≥ 86%.
- [ ] `pyproject.toml` is `3.3.0`; tag `v3.3.0` pushed alone; Release run green.

**Phase Risks**
- **RISK-04-01:** Creating one trial PVSystem per load bus up front changes the circuit even
  for a trial that uses only a subset — a disabled PVSystem must contribute nothing.
  *Mitigation:* the value-neutrality goldens are the test. If any golden moves, the disable
  path is not clean; investigate before adjusting the golden. Verify explicitly that a
  circuit with all trial elements disabled produces the same `Circuit.TotalPower` as the
  freshly-loaded circuit.
- **RISK-04-02:** PV synthesized per trial today is named `pv_bus_<bus>_<loadname>`; the
  multi-trial elements will carry a different prefix. Any test or golden that asserts a
  PVSystem name will move. *Mitigation:* `grep -rn 'pv_bus_' tests/` before starting; the
  multi-trial prefix is `dssgrid_mtrial` and must not collide with `dssgrid_trial`.
- **RISK-04-03:** The `Redirect` counter cannot see child processes. *Mitigation:* every
  ceiling test calls the in-process entry point (`_locational_hc_one`, not
  `locational_hosting_capacity`) or passes `max_workers=1`; state this in the test module
  docstring so a future reader does not "fix" it into a parallel call.

---

### PHASE-05 - Split `hosting_capacity.py` Into a Package (v3.4.0)

**Goal**
Turn the 1,971-line, 40-function `hosting_capacity.py` into a six-module package with a
re-export shim, as a **pure move** with zero behaviour change (DEC-003).

**Tasks**
- [ ] TASK-05-01: Create the package directory `src/dss_grid/hosting_capacity/` and move
      `hosting_capacity.py` to `src/dss_grid/hosting_capacity/_legacy.py` as a first commit,
      with `src/dss_grid/hosting_capacity/__init__.py` doing `from ._legacy import *  # noqa`
      plus an explicit `__all__`. Run the full suite; it must pass unchanged before any
      function moves.
- [ ] TASK-05-02: Move the placement helpers to
      `src/dss_grid/hosting_capacity/placement.py`: `_existing_pv_names`, `_scale_existing_pv`,
      `_load_buses`, `place_pv_at_bus`, `_synthesize_pv`, `_existing_storage_names`,
      `place_bess_at_bus`, `_issue_inverter_control_commands`, `_synthesize_load`.
- [ ] TASK-05-03: Move the aggregation wrappers to
      `src/dss_grid/hosting_capacity/aggregate.py`: `_sg_entries`, `_of_entries`,
      `hosting_capacity`, `hosting_capacity_sg`, `hosting_capacity_of`,
      `hosting_capacity_sg_by_scenario`, `hosting_capacity_of_by_scenario`,
      `hosting_capacity_kw`, `binding_scenario`, `binding_criterion_sg`,
      `binding_criterion_of`, `binding_criterion`, `_percentiles_10_50_90`.
- [ ] TASK-05-04: Move the sweep paths to `src/dss_grid/hosting_capacity/sweep.py`:
      `HCSample`, `sweep`, `load_sweep`, `_load_sweep`, `load_hosting_capacity`,
      `_load_hosting_capacity`.
- [ ] TASK-05-05: Move the per-bus paths to `src/dss_grid/hosting_capacity/locational.py`:
      `_evaluate_base_case_full`, `_evaluate_base_case`, `_evaluate_bus_pv_detail`,
      `_evaluate_bus_pv`, `_evaluate_bus_pv_cached`, `_coarse_scan`,
      `exact_hosting_capacity`, `_exact_hosting_capacity`, `candidate_buses`,
      `LocationalHCResult`, `LocationalJob`, `_locational_hc_one`,
      `locational_hosting_capacity`.
- [ ] TASK-05-06: Move the comparison paths to
      `src/dss_grid/hosting_capacity/comparisons.py`: `StochasticHCResult`,
      `_stochastic_trial_violation_free`, `stochastic_hosting_capacity`,
      `controls_comparison`, `smart_inverter_comparison`, `sensitivity_sweep`.
- [ ] TASK-05-07: Move `protection_report` to `src/dss_grid/protection.py` (which already
      exists at 75 lines and is its natural home), re-exporting it from the
      `hosting_capacity` package so `from dss_grid.hosting_capacity import protection_report`
      keeps working.
- [ ] TASK-05-08: Delete `_legacy.py` once empty. `__init__.py` becomes explicit re-exports
      from the five modules plus `protection`, with an `__all__` listing every name the
      pre-split module exported. Verify the exported name set is unchanged (see Test Specs).
- [ ] TASK-05-09: Verify `LocationalJob` is still picklable under the `spawn` start method
      after the move — its module path changes from `dss_grid.hosting_capacity` to
      `dss_grid.hosting_capacity.locational`, which the pickle payload records.
- [ ] TASK-05-10: Update `tests/test_engine_ownership.py`'s `SRC.rglob("*.py")` scan comment
      if needed (it already recurses, so no logic change should be required) and confirm it
      passes unmodified.
- [ ] TASK-05-11: Update the repo-layout block in `README.md` and the repo map in
      `docs/index.md` to show the package.
- [ ] TASK-05-12: Bump `pyproject.toml` to `3.4.0`, add the `## [3.4.0]` CHANGELOG entry
      stating that this release moves code and changes no behaviour, and naming the goldens
      that prove it. Push, verify CI green, then push the tag `v3.4.0` alone.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (delete): replaced by the package.
- `src/dss_grid/hosting_capacity/__init__.py` (create): explicit re-exports + `__all__`.
- `src/dss_grid/hosting_capacity/placement.py` (create).
- `src/dss_grid/hosting_capacity/aggregate.py` (create).
- `src/dss_grid/hosting_capacity/sweep.py` (create).
- `src/dss_grid/hosting_capacity/locational.py` (create).
- `src/dss_grid/hosting_capacity/comparisons.py` (create).
- `src/dss_grid/protection.py` (modify): receives `protection_report`.
- No test file's imports change — that is the point of the shim. Do **not** update test
  imports to the new sub-module paths in this phase.

**Function Signatures**
None — no code interfaces change in this phase. Every signature moves verbatim.

**Test Specs**
- Export-set equality: capture `sorted(n for n in dir(dss_grid.hosting_capacity) if not n.startswith("__"))`
  before the split into a committed JSON file
  (`tests/fixtures/golden/hosting_capacity_exports.json`), and assert it after. The two sets
  must be **exactly equal**, including private names other modules import
  (`_load_buses`, `_synthesize_pv`, `_scale_existing_pv`, `_existing_pv_names`,
  `_issue_inverter_control_commands` — all imported by `engine.place_pv`).
- All six pre-existing `*_pre_inplace.json` goldens and the three
  `*_pre_multitrial.json` goldens from PHASE-04 still match exactly.
- `import dss_grid.hosting_capacity` does not import `opendssdirect` at module import time
  (assert `"opendssdirect" not in sys.modules` in a fresh subprocess) — the current module
  defers engine imports into function bodies and the split must preserve that.
- Pickling: `pickle.loads(pickle.dumps(LocationalJob(...)))` round-trips, and
  `locational_hosting_capacity(branched)` with the default `max_workers` (multi-process)
  returns the same per-bus values as `max_workers=1`.
- `from dss_grid.hosting_capacity import protection_report` still resolves.

**Dependencies**
- PHASE-04 (do the split after the last behaviour change, so the goldens that prove
  value-neutrality are the final ones).

**Exit Criteria**
- [ ] `uv run python -m pytest -q` → the same test count passes as before the split, with no
      test file's imports modified.
- [ ] `uv run python -c "import json,dss_grid.hosting_capacity as h; print(len([n for n in dir(h) if not n.startswith('__')]))"`
      matches the committed export-set golden.
- [ ] No file in `src/dss_grid/hosting_capacity/` exceeds 800 lines.
- [ ] `uv run ruff check src tests` and `uv run mypy` → clean.
- [ ] `pyproject.toml` is `3.4.0`; tag `v3.4.0` pushed alone; Release run green.

**Phase Risks**
- **RISK-05-01:** Circular imports. `sweep.py` needs `placement`, `locational.py` needs
  `placement` and `sweep`'s `HCSample`, `comparisons.py` needs `sweep` and `aggregate`.
  *Mitigation:* keep the dependency direction strictly
  `placement → (nothing) `, `aggregate → criteria`, `sweep → placement, aggregate`,
  `locational → placement, sweep, aggregate`, `comparisons → sweep, locational, aggregate`.
  `HCSample` lives in `sweep.py` and is imported downward only. If any upward import appears,
  the split is wrong — do not paper over it with a deferred import.
- **RISK-05-02:** `engine.place_pv` imports four private helpers from
  `dss_grid.hosting_capacity` (`engine.py:191-196`). *Mitigation:* the `__init__` re-export
  keeps that working; the export-set golden is what guarantees it.

---

### PHASE-06 - Hourly Hosting Capacity, Validated on IEEE 13 (v3.5.0)

**Goal**
Add time-series hosting capacity — the minimum across hours of a representative day, with the
binding hour named — and commit the IEEE 13 Node Test Feeder as the first feeder in this
repository it did not author, using it to validate the new path on an unbalanced,
regulator-equipped circuit.

**Tasks**
- [ ] TASK-06-01: Add `pv_mult` support to the sweep loop per ASM-005/S4. In
      `src/dss_grid/hosting_capacity/sweep.py`, read `sc.get("pv_mult", 1.0)` alongside
      `load_mult` and multiply the placement factor by it before calling
      `session.place_pv(factor)`. A scenario dict without `pv_mult` must behave exactly as
      today — assert this with the existing goldens.
- [ ] TASK-06-02: Add `hourly_scenarios(n_steps: int = 24, load_shape=None, pv_shape=None)`
      to `src/dss_grid/criteria.py`… **no** — put it in `src/dss_grid/profiles.py`, which
      already owns shape ingestion and has no OpenDSS dependency. It builds the S4 scenario
      list, defaulting to `solver.synthetic_load_shape(n_steps)` and
      `solver.synthetic_pv_shape(n_steps)` when shapes are not supplied, and validating that
      any supplied shape has length `n_steps` (raising `ValueError` naming the mismatch).
- [ ] TASK-06-03: Add `hosting_capacity_hourly(...)` to
      `src/dss_grid/hosting_capacity/sweep.py`, returning an `HourlyHCResult` dataclass
      carrying the sample list, the per-hour ICA-SG and ICA-OF dicts, the overall values, and
      the binding hour label (lowest HC, ties broken by lowest hour index).
- [ ] TASK-06-04: Add `--hourly`, `--n-steps` (default 24), and `--load-profile` /
      `--pv-profile` options to `dss-grid hca` in `src/dss_grid/cli.py`. With `--hourly`, the
      command sweeps the hourly scenario set instead of `peak + min_load`, prints the overall
      ICA-SG/ICA-OF plus the binding hour, and writes `hourly_hca.csv` (one row per hour with
      its ICA-SG, ICA-OF, `load_mult`, and `pv_mult`) beside the usual
      `hosting_capacity.csv`. Record `n_steps`, the profile sources, and the resolved
      scenarios in the run provenance `config` block.
- [ ] TASK-06-05: Add `write_hourly_hca_csv(result_dir: Path, result: HourlyHCResult) -> Path`
      to `src/dss_grid/reporting/csv.py`, add `"hourly_hca": "hourly_hca.csv"` to
      `_read_run_csvs`, add `_fig_hourly_hc(df)` to `src/dss_grid/reporting/figures.py`
      (hosting capacity vs hour, with the binding hour marked) and register it in
      `write_html_report` and `write_chart_pngs`, and add an
      `## Hourly hosting capacity` section to `src/dss_grid/reporting/study.py` naming the
      binding hour. The PHASE-03 output-reachability guard must pass with no new exemption.
- [ ] TASK-06-06: Fetch and vendor the IEEE 13 Node Test Feeder per ASM-007 into
      `tests/fixtures/ieee13/`:
      ```bash
      mkdir -p tests/fixtures/ieee13
      B=https://raw.githubusercontent.com/dss-extensions/electricdss-tst/master/Version8/Distrib/IEEETestCases
      curl -fsSL "$B/13Bus/IEEE13Nodeckt.dss"      -o tests/fixtures/ieee13/IEEE13Nodeckt.dss
      curl -fsSL "$B/13Bus/IEEE13Node_BusXY.csv"   -o tests/fixtures/ieee13/IEEE13Node_BusXY.csv
      curl -fsSL "$B/IEEELineCodes.DSS"            -o tests/fixtures/ieee13/IEEELineCodes.DSS
      ```
      Note the third file: the 13Bus directory's own `IEEELineCodes.DSS` contains only
      `redirect ../IEEELineCodes.DSS`, so the **parent-directory** file is the real one and is
      fetched directly into the fixture directory, flattening the redirect.
- [ ] TASK-06-07: Create `tests/fixtures/ieee13/Master.dss` containing exactly
      `Redirect IEEE13Nodeckt.dss` so the fixture matches the repo's `Master.dss` convention
      and can be passed to every entry point by path. Leave `IEEE13Nodeckt.dss` byte-identical
      to upstream — do not edit the vendored model.
- [ ] TASK-06-08: Create `tests/fixtures/ieee13/LICENSE-NOTICE.md` reproducing the BSD-3-Clause
      text and both copyright lines from
      `https://github.com/dss-extensions/electricdss-tst/blob/master/License.txt`
      (© 2018-2024 DSS-Extensions contributors; © 2008-2024 Electric Power Research Institute,
      Inc.), the three source URLs, and the date fetched. Add a corresponding
      third-party-notice paragraph to the repo's `README.md` Provenance section.
- [ ] TASK-06-09: Create `tests/fixtures/ieee13/study.yaml` declaring the ASM-008 bounds
      (`upper_pu: 1.06`, `lower_pu: 0.90`, `transformer_max_pu: 1.25`, `line_max_pu: 1.55`)
      and document them in `tests/fixtures/README.md` with the measured base-case loadings
      that motivate each: `rg60` 1.0560 pu, `Transformer.xfm1` 1.1801 pu,
      `Line.650632` 1.4794 pu, `Line.632670` 1.2047 pu, `Line.670671` 1.1844 pu.
      State plainly that IEEE 13 is a solver-validation case, not a realistic planning
      envelope, and that its value here is unbalanced topology, real voltage-control
      equipment, external provenance, and scale.
- [ ] TASK-06-10: Add `tests/test_ieee13_fixture.py` asserting the snapshot facts measured on
      this model (see Test Specs), all marked `@pytest.mark.slow` where they exceed ~1 s.
- [ ] TASK-06-11: Add `tests/test_hourly_hc.py` covering the S4 rules on `mini` and `ieee13`.
- [ ] TASK-06-12: Document `--hourly` in `docs/cli.md`, the new `hourly_hca.csv` in
      `docs/study-config.md`, and add a `docs/methodology.md` page assembling the criteria
      registry (all 8 criteria with their exact definitions and default thresholds), the
      ICA-SG vs ICA-OF envelope split, the S1 clean-prefix aggregation rule, why the overall
      value is the minimum across scenarios, and what the hourly path adds. Register it in
      `mkdocs.yml`'s `nav`.
- [ ] TASK-06-13: Bump `pyproject.toml` to `3.5.0`, add the `## [3.5.0]` CHANGELOG entry
      with the measured hourly results for `mini` and `ieee13`. Push, verify CI green, then
      push the tag `v3.5.0` alone.

**File Changes**
- `src/dss_grid/hosting_capacity/sweep.py` (modify): `pv_mult` in the placement factor; add
  `HourlyHCResult` and `hosting_capacity_hourly`.
- `src/dss_grid/profiles.py` (modify): add `hourly_scenarios`.
- `src/dss_grid/cli.py` (modify): `hca` gains `--hourly`, `--n-steps`, `--load-profile`,
  `--pv-profile`, and the hourly output branch. Leave the non-hourly path exactly as it is.
- `src/dss_grid/reporting/csv.py` (modify): `write_hourly_hca_csv`, `_read_run_csvs` entry.
- `src/dss_grid/reporting/figures.py` (modify): `_fig_hourly_hc` + registration.
- `src/dss_grid/reporting/study.py` (modify): `## Hourly hosting capacity` section.
- `tests/fixtures/ieee13/IEEE13Nodeckt.dss`, `IEEE13Node_BusXY.csv`, `IEEELineCodes.DSS`
  (create, vendored verbatim); `Master.dss`, `LICENSE-NOTICE.md`, `study.yaml` (create).
- `tests/fixtures/README.md` (modify): add the `ieee13` section.
- `tests/test_ieee13_fixture.py`, `tests/test_hourly_hc.py` (create).
- `docs/methodology.md` (create); `docs/cli.md`, `docs/study-config.md`, `mkdocs.yml`,
  `README.md`, `CHANGELOG.md`, `pyproject.toml` (modify).

**Function Signatures**
- `profiles.hourly_scenarios(n_steps: int = 24, load_shape: Sequence[float] | None = None, pv_shape: Sequence[float] | None = None) -> list[dict[str, Any]]`
  — `n_steps` scenario dicts `{"name": "h00".."hNN", "load_mult": float, "pv_mult": float}`;
  raises `ValueError` naming the offending shape when a supplied shape's length is not
  `n_steps`.
- `hosting_capacity.hosting_capacity_hourly(master_file: Path, penetrations_pct: list[float] | None = None, *, n_steps: int = 24, load_shape: Sequence[float] | None = None, pv_shape: Sequence[float] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, voltage_step_pct: float = 0.03, cache: Any | None = None) -> HourlyHCResult`
  — hosting capacity evaluated at every hour of a representative day.
- `HourlyHCResult` dataclass fields: `samples: list[HCSample]`, `n_steps: int`,
  `by_hour_sg: dict[str, float]`, `by_hour_of: dict[str, float]`, `hc_sg_pct: float`,
  `hc_of_pct: float`, `binding_hour: str`, `scenarios: list[dict[str, Any]]`.
- `reporting.csv.write_hourly_hca_csv(result_dir: Path, result: HourlyHCResult) -> Path`
  — writes `hourly_hca.csv` with columns
  `Hour, Load multiplier, PV multiplier, ICA-SG (%), ICA-OF (%)`; returns the path.

**Test Specs**
- `profiles.hourly_scenarios(4)` → 4 dicts named `h00, h01, h02, h03`, each with a
  `load_mult` and a `pv_mult` in `[0.0, 1.0]`.
- `profiles.hourly_scenarios(24, load_shape=[1.0]*23)` → raises `ValueError` whose message
  contains `"load_shape"` and `"23"` and `"24"`.
- Backward compatibility of `pv_mult`: `sweep(mini, [0,25,50,100,150,200])` (no `pv_mult` in
  any scenario) → output byte-identical to `tests/fixtures/golden/sweep_mini_pre_inplace.json`
  under `assert_hcsamples_match`.
- `pv_mult` semantics: a scenario with `load_mult=1.0, pv_mult=0.0` at any `penetration_pct`
  → the resulting `HCSample.pv_kw == 0.0` and its violation counts equal the base case's.
- `hosting_capacity_hourly(mini, [0,25,50,100,150,200], n_steps=24)` → 144 samples;
  `hc_sg_pct == 150.0`; `by_hour_sg["h00"] == 150.0`; `by_hour_sg["h06"] == 200.0`;
  `binding_hour == "h00"` (lowest HC, lowest index among ties). Runtime under 10 s.
- `hosting_capacity_hourly` overall value equals
  `min(result.by_hour_sg.values())` for every fixture tested.
- IEEE 13 snapshot facts, via `DssSession().load(...)` + `solve()`:
  `dss.Solution.Converged()` is `True`; `len(dss.Circuit.AllBusNames()) == 16`;
  `len(_load_buses(dss)) == 15`; `checks.controls_present(dss) == {"regulator": True, "capacitor": False}`;
  at least one load has `phases == 1` (the circuit is unbalanced).
- IEEE 13 base-case violations at **default** ANSI-A bounds:
  `check_voltage_violations(dss)` → overvoltages `{"rg60": ~1.0560}` (±0.001) and no
  undervoltages; `check_transformer_overloads(dss, 1.0)` → `Transformer.xfm1` at
  `~1.1801` p.u. (±0.001); `check_line_overloads(dss, 1.0)` → exactly
  `{Line.650632, Line.632670, Line.670671}`.
- IEEE 13 base case is **clean** under the `study.yaml` bounds
  (`upper_pu=1.06, lower_pu=0.90, transformer_max_pu=1.25, line_max_pu=1.55`): every
  `penetration_pct == 0.0` sample has `total_violations == 0` in both scenarios.
- IEEE 13 hosting capacity under those bounds with ladder `[0,25,50,100,150,200]` and the
  `peak + min_load` envelope → `hosting_capacity_sg == 25.0`,
  `hosting_capacity_of == 25.0`, `binding_criterion_sg(samples) == "flicker"`. Runtime
  under 5 s. (Mark `@pytest.mark.slow`.)
- IEEE 13 locational: `candidate_buses(ieee13/Master.dss)` → 10 buses;
  `locational_hosting_capacity(..., hi=2000.0, tol_kva=25.0, **bounds)` returns 10 results in
  under 30 s, with at least one bus at `0.0` kVA and at least one strictly positive — assert
  the *shape* of the result, not exact kVA, so solver noise does not make the test brittle.
  Mark `@pytest.mark.slow`.
- `write_hourly_hca_csv` on a 4-hour result → a CSV with 4 data rows and the header
  `Hour,Load multiplier,PV multiplier,ICA-SG (%),ICA-OF (%)`.
- `mkdocs build --strict` succeeds with `docs/methodology.md` in the nav.

**Dependencies**
- PHASE-05 (`sweep.py` must exist as its own module before `hosting_capacity_hourly` is added
  to it).
- Network access **once**, at TASK-06-06, to vendor the IEEE 13 model. After that commit the
  repository and its tests are fully offline (CON-002).

**Exit Criteria**
- [ ] `uv run dss-grid hca tests/fixtures/mini/Master.dss --hourly --output-dir <tmp>` prints
      an overall ICA-SG of `150`, names `h00` as the binding hour, and writes
      `<tmp>/hourly_hca.csv` with 24 data rows.
- [ ] `uv run python -m pytest tests/test_hourly_hc.py tests/test_ieee13_fixture.py -q`
      → passes.
- [ ] `tests/fixtures/ieee13/` contains `IEEE13Nodeckt.dss`, `IEEE13Node_BusXY.csv`,
      `IEEELineCodes.DSS`, `Master.dss`, `study.yaml`, and `LICENSE-NOTICE.md`.
- [ ] All existing goldens still match — the `pv_mult` extension changed no default behaviour.
- [ ] `uv run mkdocs build --strict` succeeds and `docs/methodology.md` is reachable from the
      nav.
- [ ] `uv run python -m pytest -q` all pass; `ruff` + `mypy` clean; coverage ≥ 86%.
- [ ] `pyproject.toml` is `3.5.0`; tag `v3.5.0` pushed alone; Release run green.

**Phase Risks**
- **RISK-06-01:** 24 scenarios × a 6-level ladder is 144 solves; on a large feeder that is
  slow. *Mitigation:* PHASE-04's in-place protocol keeps this to one circuit parse per
  scenario; wire `--cache-dir` through the hourly path exactly as `hca` already does; mark the
  IEEE 13 hourly test `@pytest.mark.slow`.
- **RISK-06-02:** IEEE 13's regulators act during the solve, so results depend on
  `ControlMode`. The upstream model runs with controls enabled and `MaxControlIter` at its
  default. *Mitigation:* do not change `ControlMode` for this fixture; assert the measured
  values above, which were taken with controls enabled. If a value drifts on another platform,
  widen the tolerance on that specific assertion and record the observed drift in the test's
  comment — do not disable the regulators.
- **RISK-06-03:** `tests/fixtures/ieee13/Master.dss` has no `Loads.dss` sibling, so
  `discover.find_feeders` will not classify it as a leaf feeder and `dss-grid discover` /
  `batch` will not see it. *Mitigation:* this is intended — the fixture is addressed by direct
  path. State it in `tests/fixtures/README.md`. Do not add a stub `Loads.dss` to game
  discovery.
- **RISK-06-04:** The vendored model ends with an inline `Solve` and a `BusCoords` directive.
  *Mitigation:* both are harmless under `DssSession.load` (which issues `Clear` + `Redirect`
  and then solves itself), and `BusCoords` resolves relative to the redirected file's
  directory, so `IEEE13Node_BusXY.csv` must sit beside `IEEE13Nodeckt.dss` — verified by the
  snapshot test converging.

---

## Gotchas

- **`voltage_step_pct` is a fraction, not a percent.** The default `0.03` means 3%. The CLI
  flag is `--voltage-step-pct` and takes `0.03`, not `3`. Every new call site must pass the
  fraction.
- **`LoadMult` must be set on every solve, including `1.0`.** OpenDSS options survive
  `Clear`/`Redirect`, so a scenario multiplier leaks forward otherwise. This was a real,
  fixed bug (v2.2.0) that made multi-bus locational results depend on worker scheduling.
  PHASE-04 and PHASE-06 both add scenario loops — neither may skip the unconditional set.
- **`opendssdirect` is a process-global singleton.** Never hold two `DssSession`s at once,
  never enter one from two threads. PHASE-04's `MultiTrialHandle` lives *inside* a session,
  it does not create one.
- **A `Redirect`-counting test cannot see child processes.** `ProcessPoolExecutor` workers are
  separate interpreters, so a `monkeypatch` of `solver._command` in the parent counts nothing
  from them. Every count-based assertion must call the in-process entry point
  (`_locational_hc_one`) or pass `max_workers=1`.
- **OpenDSS rejects `kVA=0`.** A zero-size trial must *disable* the element, not resize it to
  zero. The existing `TrialHandle.set_kva` already does this; `MultiTrialHandle` must too.
- **`penetration_pct` means nameplate percent of connected load kVA**, and it keeps that
  meaning under `pv_mult`. `pv_mult` scales the *placed rating* for that hour; it must not be
  folded into the ladder label, or every report, CSV column, and existing test literal changes
  meaning silently.
- **Aggregation is a clean-prefix walk, never `max()`.** A clean level above a violating level
  is never promoted. When adding any new aggregation, call
  `criteria.hosting_capacity_overall` rather than re-deriving the walk — the stochastic path's
  `max(violation_free_levels)` survived a `grep "max(clean" src/` audit precisely because it
  used a different variable name.
- **`Annotated` must not leak into the JSON Schema.** `_schema_from_signature` calls
  `typing.get_type_hints(fn)` without `include_extras`, which unwraps `Annotated[str, ...]` to
  `str`. Do not "helpfully" add `include_extras=True` there — it would emit invalid schemas to
  every MCP client.
- **One tag per push, and never tag a red commit.** A single `git push` carrying more than
  three tags creates no workflow events, so the GitHub Release silently never happens. Push
  `git push origin vX.Y.Z` and confirm with
  `gh run list --workflow=Release --limit 1`.
- **CI's `version-tag` job is red by design** between a version-bump push and its tag push.
  That is expected; do not add it to another job's `needs` and do not "fix" it by tagging
  early.
- **Coverage floor is 86 and must never be raised above a freshly measured total.** The gate
  is calibrated with every optional extra installed; running the suite without
  `--extra mcp --extra deck --extra tea` silently drops `importorskip`-gated files from both
  the numerator and the denominator.
- **Windows CI uses the `spawn` start method.** Any object crossing into a worker must be a
  picklable module-level type. PHASE-05 moves `LocationalJob` to a new module path, which the
  pickle payload records — re-verify multi-process locational runs after the move.
- **`criteria.py` must stay OpenDSS-free.** `config.py` will import it at module-import time
  after PHASE-01; if `criteria.py` ever grows an `opendssdirect` import, every config load
  pays for an engine import.

## Verification Strategy

- **TEST-001** (PHASE-01, the headline fix):
  ```bash
  uv run python -c "
  from dss_grid.agent import build_default_registry
  import tempfile
  o = build_default_registry().call('sweep_hosting_capacity',
        master_file='tests/fixtures/mini/Master.dss', output_dir=tempfile.mkdtemp())
  print(o['hosting_capacity_sg_pct'], o['hosting_capacity_of_pct'])"
  ```
  → `150.0 25.0` (before this plan: `200 50`).
- **TEST-002** (PHASE-01, single source of truth):
  ```bash
  grep -rn '"load_mult": 0.3' src/ ; grep -rn '0.0, 25.0, 50.0, 100.0, 150.0, 200.0' src/
  ```
  → every match is in `src/dss_grid/criteria.py`.
- **TEST-003** (PHASE-01, stochastic aggregation):
  ```bash
  grep -rn 'max(violation_free_levels' src/
  ```
  → no output.
- **TEST-004** (PHASE-02, confinement completeness):
  ```bash
  uv run python -c "
  from dss_grid.agent import build_default_registry
  reg = build_default_registry()
  bad = [(t.name, p) for t in reg._tools.values()
         for p in t.schema['properties']
         if p not in t.path_args and any(k in p for k in ('root','run','dir','file','path'))]
  print(bad)"
  ```
  → `[]`.
- **TEST-005** (PHASE-03, coverage of the composed analyses):
  ```bash
  uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing | grep studies
  ```
  → `studies.py` coverage above 90% with no missing range inside 358-420.
- **TEST-006** (PHASE-03, no orphaned outputs):
  ```bash
  uv run python -m pytest tests/test_output_reachability.py -q
  ```
  → passes.
- **TEST-007** (PHASE-04, solve protocol). Save as `check_redirects.py` and run
  `uv run python check_redirects.py`:
  ```python
  from pathlib import Path
  from dss_grid import solver
  import dss_grid.hosting_capacity as hc
  real = solver._command
  c = {"Redirect": 0, "Solve": 0}
  def spy(dss, cmd):
      for k in c:
          if cmd.strip().startswith(k):
              c[k] += 1
      return real(dss, cmd)
  solver._command = spy
  hc._command = spy
  hc.stochastic_hosting_capacity(Path("tests/fixtures/mini/Master.dss"),
                                 [0, 25, 50, 100], n_trials=10, seed=0)
  print(c)
  ```
  → `Redirect` ≤ 3 (before this plan: 41).
- **TEST-008** (PHASE-05, pure move):
  ```bash
  uv run python -m pytest -q
  ```
  → the same number of tests pass as before the split, with no test file's imports changed.
- **TEST-009** (PHASE-06, hourly path):
  ```bash
  uv run dss-grid hca tests/fixtures/mini/Master.dss --hourly --output-dir /tmp/hourly
  ```
  → prints overall ICA-SG `150`, names binding hour `h00`, and writes
  `/tmp/hourly/hourly_hca.csv` with 24 data rows.
- **TEST-010** (PHASE-06, IEEE 13):
  ```bash
  uv run python -m pytest tests/test_ieee13_fixture.py -q
  ```
  → passes; the fixture converges, reports 16 buses / 15 loads, detects the regulator, and
  yields ICA-SG `25.0` binding on `flicker` under its declared bounds.
- **TEST-011** (every phase, the standing gates):
  ```bash
  uv run ruff check src tests && uv run mypy && \
  uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=86
  ```
  → clean, clean, all pass with coverage ≥ 86%.
- **MANUAL-001:** After PHASE-03, open a `STUDY_REPORT.md` produced from a run that included
  a smart-inverter comparison and confirm the `## Smart-inverter hosting-capacity uplift`
  section renders with plain, smart, and delta values, and that the executive summary states
  the capacity in MW as well as percent.
- **MANUAL-002:** After PHASE-02, start `uv run dss-grid mcp --root ./tests/fixtures` from an
  MCP client and confirm a `batch_solve` call with a `root` outside `tests/fixtures` is
  rejected with the "resolves outside the permitted root" error.
- **MANUAL-003:** After PHASE-06, run `uv run mkdocs serve` and confirm `docs/methodology.md`
  renders, is reachable from the nav, and states all 8 criteria, both envelopes, the S1
  aggregation rule, and the hourly method.
- **OBS-001:** For each phase, confirm the CI run is green on all four `test` matrix legs
  (ubuntu/windows × 3.11/3.12) plus `test-locked` and `docs` **before** pushing that phase's
  tag: `gh run list --workflow=CI --limit 1`. The `version-tag` job is expected red between
  the bump push and the tag push.
- **OBS-002:** After each tag push, confirm the Release workflow produced artifacts:
  `gh run list --workflow=Release --limit 1` shows a successful run and the GitHub Release
  carries both an sdist and a wheel.

## Risks and Alternatives

- **RISK-001:** PHASE-01 lowers publicly-visible hosting-capacity numbers on the agent and MCP
  surfaces, and any downstream consumer that recorded a previous run's value will see a
  regression that is actually a correction. *Mitigation:* ship it as a major version (3.0.0)
  with a `### Changed — breaking` CHANGELOG block giving the before/after for `mini`, and
  state in the README that the agent, MCP, CLI, and study surfaces are now guaranteed equal by
  test. `dss-grid runs diff` will flag affected historical comparisons, which is correct
  behaviour.
- **RISK-002:** The plan is six sequential phases with six releases. If execution stops
  partway, the repository must still be coherent. *Mitigation:* every phase is independently
  shippable, ends green, and ends tagged. The ordering is chosen so the highest-value fix
  (PHASE-01) lands first and the largest-churn change (PHASE-05) lands after every behaviour
  change, never before.
- **RISK-003:** PHASE-04 rewrites the internals of the most solve-intensive path while
  PHASE-01 has just changed its results. A value-neutrality golden captured after PHASE-01 but
  before PHASE-04 is the only thing distinguishing "the refactor is correct" from "the
  refactor moved a number". *Mitigation:* TASK-04-01 captures those goldens as the phase's
  first action, before any behaviour change, and TASK-04-07 asserts them.
- **RISK-004:** Vendoring a BSD-3-Clause model into an MIT repository. *Mitigation:* BSD-3 is
  MIT-compatible for redistribution provided the copyright notice, licence text, and
  disclaimer are retained. TASK-06-08 commits them verbatim in
  `tests/fixtures/ieee13/LICENSE-NOTICE.md` and adds a third-party-notice paragraph to the
  README. The repo's own `LICENSE` (MIT) is unchanged and continues to cover this repo's own
  code.
- **RISK-005:** IEEE 13's measured base-case values were taken on Windows with the currently
  locked `opendssdirect` version. A different platform or a dependency bump could move them
  slightly. *Mitigation:* the assertions carry explicit ±0.001 tolerances on continuous
  values and exact equality only on discrete facts (bus count, load count, the identity of the
  overloaded elements). Record the observed value in a comment beside each tolerance.
- **ALT-001:** *Change the agent tool to pass `scenarios` explicitly and leave `sweep()`'s
  default alone.* Rejected: it fixes one caller of a library function whose default is wrong
  for every caller, and leaves the seven duplicated literals in place — the condition that
  produced the bug. Fixing the default and single-sourcing it removes the class.
- **ALT-002:** *Keep the `_file`/`_dir` suffix rule and just rename the offending parameters
  (`root` → `root_dir`, `run_a` → `run_a_dir`).* Rejected: it changes the public tool schema
  every MCP client depends on, and it leaves security correctness resting on a naming
  convention that the next contributor has no way to discover. A declared contract with a
  completeness test cannot silently fail open.
- **ALT-003:** *Go straight to 8760-hour hosting capacity rather than a 24-hour
  representative day.* Rejected for this plan: the report, the CSV writers, the figures, and
  the fixtures have never handled an hourly axis at all, and 8,760 scenarios would make every
  test in the new path slow before any of that is proven. The scenario machinery this plan
  builds is resolution-agnostic, so 8760 is a later `--n-steps` value, not a rewrite.
- **ALT-004:** *Split `hosting_capacity.py` first, so later phases edit smaller files.*
  Rejected: PHASE-01, PHASE-03, and PHASE-04 all touch that file, and reviewing a correctness
  change against a freshly-moved module is materially harder than against the file its
  goldens were captured from. The split is a consolidation of finished work.

## Suggested Next Step

Execute **PHASE-01**. Start with TASK-01-01 (`DEFAULT_SCENARIOS` / `DEFAULT_PENETRATIONS_PCT`
in `src/dss_grid/criteria.py`) and TASK-01-02 (the one-line `sweep()` default change that is
the F1 fix), then run TEST-001 to confirm the agent surface now reports `150.0 25.0`. Do not
begin PHASE-02 until every PHASE-01 exit criterion is checked, including the green CI run and
the `v3.0.0` tag.
