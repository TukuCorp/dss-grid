---
title: "dss-grid v1.12→v1.17 — Criteria Integrity, Validation Guard, Provenance Consolidation, Locational HC Performance"
date: "2026-07-25"
status: "complete — all six phases shipped as v1.12.0–v1.17.0 (tags present; commits 51bbdd1, 1821db4, 3d9d1f5, abc5a12, 1f1bbd0, b5a002f; reports/2026-07-25-final-criteria-integrity-provenance-consolidation.html)."
request: "Turn research/2026-07-25-dss-grid-criteria-integrity-brainstorm.md into a multi-phase implementation plan; save to plans/ at the project root."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-25-dss-grid-criteria-integrity-brainstorm.md"
---

# Plan: dss-grid v1.12→v1.17 — Criteria Integrity, Validation Guard, Provenance Consolidation, Locational HC Performance

## Objective
Repair five verified defects in which `dss-grid` reports numbers and sentences that are not true —
a replication validation that can PASS having compared zero buses, a hosting-capacity criterion
(losses) that never binds the headline figure, a binding-criterion function that cannot name it,
study reports that describe a protection behavior removed in v1.6.0, and an arithmetically wrong
payback year printed in the client-facing techno-economic table — and remove the structural cause
so the next criterion cannot arrive half-connected. Then consolidate the two competing run
provenance layers into one universal write, and cut roughly half the wall-clock out of the slowest
command in the tool. Six independently-shippable releases, v1.12.0 through v1.17.0.

## Context Snapshot
- **Current state:** `main` @ commit `89e7020`, tag `v1.11.0`, 20 top-level CLI commands plus one
  `runs` command group, 275 tests passing in ~79 s, measured line coverage **80%**
  (`cli.py` 42%, `agent.py` 75%, `tea.py` 77%, `hosting_capacity.py` 80%). The working tree has two
  **untracked, never-executed** files: `research/2026-07-20-dss-grid-next-level-brainstorm.md` and
  `plans/2026-07-20-next-level-credibility-distribution-plan.md`. That earlier plan claims version
  numbers v1.12.0–v1.17.0 for different work (QSTS validation, Monte-Carlo TEA, CI hygiene,
  `hosting_capacity.py` split, static site export, IEEE 13-bus benchmark); **none of its outputs
  exist in the tree** (`validate_timeseries`, `monte_carlo_tea`, `site_export.py`,
  `hosting_capacity/` package, `.github/dependabot.yml`, `examples/ieee13/` are all absent).
  This plan claims v1.12.0–v1.17.0; PHASE-06 renumbers that earlier plan to v1.18.0+ so the two
  do not collide.
- **Desired state:** six tagged releases. `dss-grid validate` cannot report PASS with zero shared
  buses. A single declarative criteria registry (`src/dss_grid/criteria.py`) is the only definition
  of "what counts as a violation", consumed by the sweep engine, the run registry, and the study
  report. Study reports state the protection and losses criteria's *actual* configured state.
  `simple_payback` is correct. Every output-producing CLI command writes exactly one provenance
  manifest, whose input hashes follow `Redirect` statements and include the
  `interrupting_ratings.yaml` sidecar. `locational_hosting_capacity` stops recomputing an
  invariant base case on every candidate evaluation. CI runs on Windows, gates on coverage, scans
  dependencies, and the release workflow cannot publish an untested commit.
- **Key repo surfaces:** `src/dss_grid/{validation.py,hosting_capacity.py,checks.py,tea.py,
  protection.py,results.py,runs_registry.py,solve_cache.py,cli.py,studies.py,mcp_server.py,
  reporting/{study.py,csv.py,meta.py},reporter.py,templates/report.md.j2}`, `tests/`,
  `.github/workflows/{ci.yml,release.yml}`, `pyproject.toml`, `README.md`, `CHANGELOG.md`,
  `activeContext.md`.
- **Out of scope:** everything scoped by `plans/2026-07-20-next-level-credibility-distribution-plan.md`
  — QSTS/timeseries validation, Monte-Carlo TEA, splitting `hosting_capacity.py` into a
  subpackage, static run-site export, and the IEEE 13-bus benchmark feeder. Also out of scope:
  unbalanced/per-phase analysis, protection time-current coordination, multi-year load growth,
  grid-upgrade deferral value in TEA, PyPI auto-publish, a `Dockerfile`, MCP HTTP transport,
  committing a real-site PVWatts 8760 cache, and any change to a default numeric threshold or
  tolerance not explicitly listed in a phase below.

## Environment & Conventions
- **Stack:** Python **3.11–3.12 only** (the OpenDSS backend wheels do not cover 3.13/3.14).
  uv-managed virtualenv with a committed `uv.lock`. Core dependencies: `opendssdirect.py>=0.9.4`,
  `pandapower>=2.14`, `numpy`, `pandas`, `scipy`, `networkx`, `matplotlib`, `pydantic>=2.6`,
  `typer>=0.12`, `rich`, `pyyaml`. Optional extras: `report` (plotly, kaleido, jinja2), `tea`
  (httpx), `agent` (anthropic, openai, instructor), `mcp`, `deck` (python-pptx), `docs`
  (mkdocs-material), `dev` (pytest, pytest-cov, ruff, mypy). Build backend: hatchling. Console
  script: `dss-grid` → `dss_grid.cli:app` (Typer renders underscores in function names as dashes
  in command names, e.g. `smart_inverter` → `dss-grid smart-inverter`).
- **Setup:**
  ```sh
  uv sync --extra dev --extra report --extra tea --extra deck --extra mcp --extra docs
  ```
  Fallback without uv, inside a Python 3.11 or 3.12 virtualenv:
  ```sh
  pip install -e ".[dev,report,tea,deck,mcp,docs]"
  ```
- **Build / Run:**
  ```sh
  PYTHONPATH= uv run dss-grid --help
  ```
- **Test:** full suite (~80 s; runs real OpenDSS solves):
  ```sh
  PYTHONPATH= uv run python -m pytest -q
  ```
  Single test:
  ```sh
  PYTHONPATH= uv run python -m pytest -q tests/test_validation.py::test_compare_snapshot_perfect_agreement
  ```
  Fast tier (deselects the heavy multi-solve tests):
  ```sh
  PYTHONPATH= uv run python -m pytest -q -m "not slow"
  ```
  Lint: `PYTHONPATH= uv run ruff check src tests` · Types: `PYTHONPATH= uv run mypy`
  Coverage: `PYTHONPATH= uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing`
  - **CRITICAL ENVIRONMENT TRAP:** a globally-set `PYTHONPATH` shadows packaged dependencies
    (e.g. `pydantic_core`) and breaks pytest collection on Windows hosts. Prefix every command
    with `PYTHONPATH= ` in bash/sh, or `$env:PYTHONPATH=''; ` in PowerShell. Linux CI is
    unaffected. Every command in this plan is written for bash/sh.
- **Conventions & traps:**
  - ruff line length **100**, rules `E,F,I,B,UP,RUF`; `typer.Option`/`typer.Argument` are declared
    immutable in `[tool.ruff.lint.flake8-bugbear]`.
  - `from __future__ import annotations` heads **every** module in `src/`.
  - mypy targets `src` only, `python_version = "3.12"`, `ignore_missing_imports = false`. Any new
    stub-less third-party import needs a `[[tool.mypy.overrides]]` entry in `pyproject.toml`.
  - pytest `addopts = "-ra --strict-markers"`; the only registered marker is `slow`.
  - The version string lives in **two** places that must stay in lockstep: `pyproject.toml`
    (`[project] version`) and `src/dss_grid/__init__.py` (`__version__`). The manifest writer reads
    `__version__`.
  - Every `cli.py` command body and every `studies.py` function imports its dependencies **lazily,
    inside the function body**. Follow that pattern; module-level imports of OpenDSS-touching
    modules break the `import dss_grid` smoke path.
  - Units: fault currents in **kA**; power in **kW**; energy in **kWh**; voltages in **per-unit
    (p.u.)** unless a column name says otherwise; distances in **km**; currency **USD** with VND
    tariffs converted at a default FX of 25,000 VND/USD; percentages are whole numbers (e.g.
    `5.0` means 5%, not 0.05) **except** `voltage_step_pct`, which is a p.u. step (default `0.03`
    = 3%).
  - All persisted JSON is UTF-8 with `json.dumps(..., indent=2, default=str)`.
  - `tests/test_cli_surface.py` asserts that the README line
    `The CLI exposes N top-level subcommands plus N command group` matches
    `len(app.registered_commands)` and `len(app.registered_groups)`. **This plan adds no new
    top-level command and no new command group**, so that README line does not change. Verify this
    by reading `tests/test_cli_surface.py` before relying on it.
  - `runs/` is git-ignored — no run artifact in the repository is a committed golden. The only
    committed result goldens are `tests/fixtures/validation/udico_fingerprint.json`,
    `tests/fixtures/validation/udico_fingerprint_477.json`, and the literals inside
    `tests/test_golden_mini_feeder.py`.
  - The partner reference tree `ref/` is git-ignored and absent in CI; tests that need it are
    guarded with `@pytest.mark.skipif(not REF_ROOT.exists(), ...)`.
- **Repo map (the files this plan touches):**
  - `src/dss_grid/validation.py` (240 ln) — `DEFAULT_TOLERANCES`, `ValidationMetrics`,
    `compare_snapshot`, `validate`, `write_fingerprint`, `check_fingerprint`. PHASE-01 works here.
  - `src/dss_grid/hosting_capacity.py` (1,238 ln) — `HCSample`, `sweep`, `hosting_capacity_sg/of`,
    `binding_criterion`, `exact_hosting_capacity`, `locational_hosting_capacity`,
    `stochastic_hosting_capacity`. PHASE-02 and PHASE-05 work here.
  - `src/dss_grid/criteria.py` — **does not exist**; PHASE-02 creates it.
  - `src/dss_grid/run_context.py` — **does not exist**; PHASE-04 creates it.
  - `src/dss_grid/checks.py` (291 ln) — pure violation checks. PHASE-03 deletes one dead function.
  - `src/dss_grid/tea.py` (454 ln) — `simple_payback` at line 193. PHASE-03 fixes it.
  - `src/dss_grid/results.py` (134 ln) — `sha256_file`, `collect_input_files`, `git_commit`,
    `write_manifest`, `dump_result_json`. PHASE-04 works here.
  - `src/dss_grid/runs_registry.py` (212 ln) — `_hc_from_result_samples`, `scan_runs`, `diff_runs`,
    `RunDiff.same_inputs_different_results`. PHASE-02 and PHASE-04 work here.
  - `src/dss_grid/reporting/study.py` (559 ln) — `CRITERIA_CITATIONS`, `write_study_report`,
    `_binding_from_rows`. PHASE-02 and PHASE-03 work here.
  - `src/dss_grid/templates/report.md.j2` — the study report Jinja2 template. PHASE-03 works here.
  - `src/dss_grid/reporter.py` (102 ln) — a pure re-export façade over `reporting/` and
    `results.py`, with an explicit `__all__`. Any symbol renamed in `reporting/` must be updated
    here too.
  - `src/dss_grid/cli.py` (857 ln) — 20 `@app.command()` functions plus a `runs_app` group with
    `list` and `diff`. PHASE-01, PHASE-04, PHASE-06 work here.
  - `.github/workflows/ci.yml` — three jobs: `test` (3.11/3.12 matrix, installs `.[dev,report]`),
    `test-locked` (uv, 3.12, `--extra dev --extra report --extra mcp --extra deck`), `docs`
    (`mkdocs build --strict`). PHASE-06 works here.

## Research Inputs
From `research/2026-07-25-dss-grid-criteria-integrity-brainstorm.md` (findings inlined below; the
brief is provenance only and is not required to execute this plan):

- **`dss-grid validate` can return PASS having compared zero buses.** `compare_snapshot` computes
  every metric over the *intersection* of computed and partner keys, and every empty-intersection
  branch degrades to the perfect value rather than to a failure: `voltage_rmse_pu = 0.0`,
  `voltage_max_abs_err_pu = 0.0`, `violation_jaccard = 1.0` (`1.0 if not union`), and
  `_loading_max_abs_err → 0.0` when the shared set is empty. `ValidationMetrics.passes()` never
  checks `n_buses > 0`. Reproduced against the bundled mini feeder with partner CSVs identical
  except every `Bus`/`Name` value suffixed `_XX`: `passed=True`, `n_buses=0`, every metric perfect.
  Against a wholly empty partner directory it happens to fail, but only incidentally — because
  `_summary_loss` returns `0.0` for a missing file and the relative error explodes against the
  `1e-9` denominator floor.
- **The losses criterion does not bind the headline HC number.** `HCSample.total_violations`
  includes `n_losses_violations`, but `hosting_capacity_sg()` re-enumerates the criteria by hand
  and omits it. Reproduced: an `HCSample` at 100% penetration carrying `n_losses_violations=1`
  yields `total_violations == 1` yet `hosting_capacity_sg([...]) == 100.0`.
  `hosting_capacity_of()` *does* use `total_violations`, so OF binds on losses while SG does not.
- **`binding_criterion()` cannot ever return `"losses"`** — the key is absent from its
  `criteria_flags` map. Reproduced: returns `"none"` for a sweep bound solely by losses. Its
  `criteria` dict (built immediately above `criteria_flags`) is dead code, populated and never read.
- **The criteria set is re-implemented four times and the copies disagree:**
  `HCSample.total_violations` (losses ✅), `hosting_capacity_sg()` (losses ❌),
  `runs_registry._hc_from_result_samples()` (losses ❌), and
  `reporting/study.py::_binding_from_rows()` plus its hardcoded `criteria_results` list (which
  enumerates six criteria and omits **both** protection and losses). The two binding-criterion
  implementations also use different tie-break orders.
- **Every study report asserts the pre-v1.6.0 protection behavior.** `reporting/study.py` passes
  the hardcoded literal `interrupting_ratings_status="not available — 'rating unknown' flagged"`,
  and `templates/report.md.j2` states *"Protection criterion flags 'rating unknown' when
  interrupting ratings are absent."* v1.6.0 removed exactly that behavior
  (`check_fault_current_violations(..., flag_unknown=False)` is the default and
  `protection.check_protection_impact` never flags unrated buses). The same template lists power
  losses as "Reported (informational)" although it is now a binding criterion.
- **`checks.check_fault_current_violations` contradicts its own docstring** for partial ratings
  dicts — it flags unrated buses unconditionally, e.g.
  `check_fault_current_violations({'a':1.0,'b':2.0}, {'a':5.0})` returns `{'b': -1.0}`. The
  function is called from no `src/` code path (the live path is
  `protection.check_protection_impact`); its only caller is `tests/test_phase2_protection.py`.
- **`tea.simple_payback` mirrors the fractional year.** It returns
  `year - |cum_before| / cashflow_that_year` instead of `(year - 1) + |cum_before| / cashflow`.
  Reproduced: `simple_payback([-100, 60, 60])` returns `1.333` (correct: `1.667`);
  `simple_payback([-100, 10, 100])` returns `1.100` (correct: `1.900`). The value is printed as
  the `simple_payback_years` column of the TEA table in `STUDY_REPORT.md`.
- **`sweep()` is order-dependent on its penetration ladder.** Both the protection baseline and the
  losses baseline are captured with `if p == min_pen` while iterating the caller's list order, so
  a descending or shuffled ladder silently disables both criteria for every level preceding the
  minimum.
- **Provenance is split and neither layer is universal.** `run_meta.json` (from `reporting/meta.py`)
  and `manifest.json` (from `results.py`) coexist. Only `study`, `validate`, `protection`, and
  `stochastic` call `write_manifest`. An audit of the 22 directories under `runs/` found
  **5 with a `manifest.json`**, 12 with a `run_meta.json`, and 8 with neither — so README's claim
  *"Every run directory produced since v1.4.0 carries a manifest.json"* is false, and `runs diff`
  raises `FileNotFoundError` for most local run pairs.
- **`collect_input_files` hashes only sibling `*.dss` files** and never parses `Redirect`
  statements, so models redirecting into subdirectories are partially unhashed; it also never
  hashes the `interrupting_ratings.yaml` sidecar, which materially changes protection results.
  `git_commit()` does not record working-tree dirtiness.
- **`RunDiff.same_inputs_different_results` ignores `commit_change`** — it checks `version_change`
  only, so the "regression" alarm fires on ordinary development commits.
- **`SolveCache.key()` has no invalidation salt** — it hashes model inputs and parameters but not
  any logic version, so `runs/.solve-cache` survives a change to the violation-check semantics and
  serves pre-change verdicts.
- **The locational HC hot path recomputes an invariant.** `_evaluate_bus_pv_detail` evaluates the
  no-PV base case (which depends on neither `bus` nor `kva`) on *every* call, then evaluates the
  with-PV case. `exact_hosting_capacity` calls it roughly 20 times per bus (6-step coarse scan
  plus ~14 bisection steps at `tol_kva=1.0`, `hi=10000.0`), and `locational_hosting_capacity`
  calls that once per candidate bus — on the order of thousands of redundant
  `Clear`/`Redirect`/`Solve` cycles per feeder. Additionally, when the base case already violates,
  the function returns the *base-case* violation name (e.g. `"undervoltage"`) as the binding
  criterion, which a reader will interpret as "PV causes undervoltage here."
- **`exact_hosting_capacity(dss=...)` is decorative**: the argument is forwarded to `_coarse_scan`,
  which ignores its own `dss` parameter and calls `_load_dss()` internally; the bisection loop also
  calls `_load_dss()` per step. `_load_dss()` returns the process-global `opendssdirect` **module**,
  so none of these are independent engines — isolation comes solely from `ProcessPoolExecutor`.
- **CI and release gaps:** no coverage flag despite `pytest-cov` being a declared dev dependency,
  no `.github/dependabot.yml`, no dependency-vulnerability scan, no Windows job (despite
  `.gitattributes` having been added in v1.6.0 specifically to stabilise manifest hashes across
  platforms), `[tea]` never installed in any CI job, and `release.yml` builds and publishes on a
  `v*` tag without running tests, lint, or type-check first.
- **MCP surface properties that stdio hid:** every tool takes `master_file` and `output_dir` as
  free strings with no path confinement, and `handle_call_tool` awaits nothing, so a long tool such
  as `locational_hc_map` blocks the event loop entirely.

## Assumptions and Constraints
- **DEC-001:** The criteria registry is introduced *before* any split of `hosting_capacity.py`
  into a subpackage. The split is out of scope here; the registry gives that future split a clean
  module seam instead of hardening the current duplication into package boundaries.
- **DEC-002:** This plan claims versions v1.12.0 (PHASE-01) through v1.17.0 (PHASE-06), one minor
  version and one git tag per phase, matching the repository's existing practice (v1.6.0–v1.11.0
  were one tag per phase).
- **DEC-003:** `hosting_capacity_sg()` will be corrected to include the losses criterion. Its own
  docstring already says *"HC ignoring reverse-flow violations"*, which implies every other
  criterion counts; the docstring is right and the code is wrong. The registry field that encodes
  this is `Criterion.in_sg_envelope`, which is `True` for every criterion except `reverse_flow`.
- **ASM-001:** No committed artifact depends on the current (losses-excluding) value of
  `hosting_capacity_sg`, because `losses_max_increase_pct` defaults to `None` (criterion off), no
  file under `examples/` sets it, and `runs/` is git-ignored. — **BINDING DEFAULT:** the executor
  MUST confirm this before landing PHASE-02 by running
  `grep -rn "losses_max_increase_pct" examples/ tests/fixtures/` and confirming zero hits outside
  `tests/`. If a hit is found in `examples/`, the executor updates that example's expected values
  in the same commit and records the change in `CHANGELOG.md` under a `### Changed` heading.
- **ASM-002:** Unifying the two binding-criterion tie-break orders changes which criterion is
  reported when two criteria first violate at the *same* penetration level in the study-report path
  (`reporting/study.py::_binding_from_rows` currently orders flicker before reverse_flow before
  protection; `hosting_capacity.binding_criterion` orders reverse_flow before protection before
  flicker). — **BINDING DEFAULT:** adopt `hosting_capacity.binding_criterion`'s existing order as
  the single canonical order, because it is the one reached by `dss-grid hca`, `dss-grid
  sensitivity`, and the agent registry, i.e. the more widely exercised path. Declaration order in
  `CRITERIA` is therefore: `overvoltage, undervoltage, xfmr_overload, line_overload, reverse_flow,
  protection, flicker, losses`.
- **ASM-003:** The correct interpretation of `interrupting_ratings_status` for a run whose
  provenance file records no ratings. — **BINDING DEFAULT:** render the literal string
  `none supplied — protection criterion inactive (no buses flagged)`. When ratings are present,
  render `N device rating(s) supplied; protection criterion active`, substituting the count, and
  append `; coordination-margin threshold M%` when a margin percentage is recorded.
- **ASM-004:** Whether `SolveCache` should be invalidated by the package version or by an explicit
  schema constant. — **BINDING DEFAULT:** use an explicit module constant `CACHE_SCHEMA` that is
  bumped by hand whenever violation-check semantics change, **not** `__version__`. Keying on the
  package version would discard the entire cache on every patch release even when no check
  semantics moved. `CACHE_SCHEMA` starts at `"2"` in PHASE-04 (`"1"` is the implicit current,
  unsalted format).
- **ASM-005:** Which CLI commands must write provenance. — **BINDING DEFAULT:** every
  `@app.command()` function whose signature declares an `output_dir` parameter. Commands without
  one (`discover`, `agent`, `mcp`, `report`, `charts`, and both `runs` subcommands) are exempt:
  `report` and `charts` write into a run directory that another command already provenanced, and
  the rest produce no run directory. PHASE-04 adds an introspection test that enforces exactly this
  rule so the list cannot drift.
- **ASM-006:** Whether deleting `checks.check_fault_current_violations` breaks an external caller.
  — **BINDING DEFAULT:** delete it. It is not exported from `reporter.py`'s `__all__` nor from
  `reporting/__init__.py`, no module under `src/` calls it, and the package has no published API
  contract beyond the CLI. Its only caller is `tests/test_phase2_protection.py`, which PHASE-03
  deletes alongside it. Before deleting, the executor MUST re-verify with
  `grep -rn "check_fault_current_violations" src tests docs README.md` and confirm the only hits
  are the definition, that one test file, and the `protection.py` module docstring.
- **CON-001:** Python 3.11 and 3.12 only. Do not use syntax or standard-library APIs newer than
  3.11 in `src/` (mypy is configured for 3.12 solely so it can parse dependency stubs; the runtime
  floor is enforced by the CI matrix).
- **CON-002:** OpenDSS via `opendssdirect` is a **process-global singleton**. `_load_dss()` returns
  the module itself, not a new engine. Any parallelism must use processes
  (`ProcessPoolExecutor`), never threads. Do not "fix" the `dss: Any | None = None` dependency
  injection seams by trying to instantiate multiple engines.
- **CON-003:** Preserve the exact column names and column *order* of `hosting_capacity.csv` as
  written by `reporting/csv.py::write_hca_csv`. The `"Losses violations"` column trails
  `"Converged"` because it was appended in v1.10.0; this ordering is load-bearing for downstream
  readers and must not be normalised while performing the PHASE-02 refactor.
- **CON-004:** No phase may change a default numeric threshold, tolerance, or golden literal
  except where a phase explicitly says so. `tests/test_golden_mini_feeder.py` must pass unmodified
  at every phase boundary.

## Specification

### S1 — Simple payback (PHASE-03)

Let `c[0], c[1], …, c[N]` be the annual net cashflow series in USD, where `c[0]` is the year-0
capital outlay (negative) and `c[y]` for `y ≥ 1` is the net cashflow in year `y`. Let
`C[y] = Σ(k=0..y) c[k]` be the cumulative cashflow through year `y`.

Let `y*` be the smallest `y ≥ 1` such that `C[y] ≥ 0`. Then:

```
payback_years = (y* − 1) + |C[y* − 1]| / c[y*]
```

Symbol meanings, in plain English:
- `y*` — the first whole year at whose **end** the project has recovered its outlay.
- `C[y* − 1]` — the cumulative cashflow at the **start** of that year; it is negative by
  definition of `y*`, so `|C[y* − 1]|` is the amount still to recover.
- `c[y*]` — the cashflow earned **during** year `y*`.
- `|C[y* − 1]| / c[y*]` — the fraction of year `y*` needed to recover the remainder. It lies in
  `[0, 1]` because `C[y*] ≥ 0` implies `c[y*] ≥ |C[y* − 1]|`.
- `(y* − 1) + fraction` — full years already elapsed, plus the partial year.

Edge cases, in order of evaluation:
1. If `c` is empty → return `None`.
2. If `c[0] ≥ 0` → return `0.0` (nothing to pay back).
3. If `c[y*] == 0` for the identified `y*` → return `float(y* − 1)` (avoid division by zero; this
   can only occur when `C[y* − 1] == 0` exactly).
4. If no `y ≥ 1` satisfies `C[y] ≥ 0` → return `None` (never pays back within the series).

The current implementation returns `y* − |C[y* − 1]| / c[y*]`, which mirrors the fractional part
about the year boundary. The error in years is `1 − 2f` where `f` is the true fraction, so it is
zero only when the project happens to pay back exactly mid-year.

### S2 — Criterion counting and binding selection (PHASE-02)

Each `Criterion` record carries a `sample_field` (the `HCSample` attribute name), a `csv_column`
(the `hosting_capacity.csv` header), and two booleans: `is_boolean` (the underlying value is a
`bool`, not a count — true only for `reverse_flow`) and `in_sg_envelope` (the criterion counts
toward `HCSample.total_violations` and therefore toward ICA-SG — true for every criterion except
`reverse_flow`).

**Counting.** For a criterion `k` and a source object `s`:
```
count(k, s) = 1 if k.is_boolean and bool(value) else int(value or 0)
```
where `value` is looked up as follows, first hit wins:
1. `getattr(s, k.sample_field)` when `s` exposes that attribute (the `HCSample` path);
2. `s[k.csv_column]` when `s` is a mapping containing that key (the CSV-row path);
3. `s[k.sample_field]` when `s` is a mapping containing that key (the `hosting_capacity.json`
   envelope path, whose keys are the dataclass field names produced by `dataclasses.asdict`);
4. otherwise `0`.
A `None` or NaN value (pandas writes NaN for a missing numeric cell) counts as `0`.

**SG total.** `total_sg_violations(s) = Σ count(k, s)` over every `k` where `k.in_sg_envelope`.

**Hosting capacity.**
- `hosting_capacity_sg(samples)` = the maximum `penetration_pct` over samples where
  `converged` is true and `total_sg_violations(sample) == 0`; `0.0` if no such sample exists.
- `hosting_capacity_of(samples)` = the maximum `penetration_pct` over samples where `converged` is
  true, `total_sg_violations(sample) == 0`, **and** `reverse_flow` is false; `0.0` otherwise.

**Binding selection.** Given `entries`, a sequence of `(penetration_pct, counts)` pairs restricted
to converged samples, where `counts` maps each criterion key to its integer count:
1. For each criterion key `k`, let `P(k)` be the set of `penetration_pct` values whose `counts[k]`
   is greater than zero.
2. Discard every `k` with `P(k)` empty.
3. If nothing remains, return the literal string `"none"`.
4. Otherwise return the `k` minimising `min(P(k))`. Ties are broken by **declaration order in
   `CRITERIA`** (see ASM-002), i.e. the earlier-declared criterion wins.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | `dss-grid validate` cannot PASS with zero shared buses | None | `MIN_SHARED_BUSES`, `failure_reasons()`, `n_shared_loading_elements`, `tests/test_validation_integrity.py`, tag `v1.12.0` |
| PHASE-02 | One declarative criteria registry; losses actually binds | PHASE-01 | `src/dss_grid/criteria.py`, corrected `hosting_capacity_sg`/`binding_criterion`/`_hc_from_result_samples`/`_binding_from_rows`, `tests/test_criteria_registry.py`, tag `v1.13.0` |
| PHASE-03 | Study reports and TEA numbers stop asserting untrue things | PHASE-02 | Config-derived criterion status in report + template, corrected `simple_payback`, dead protection function removed, tag `v1.14.0` |
| PHASE-04 | One universal provenance write with complete input hashing | PHASE-02 | `src/dss_grid/run_context.py`, `Redirect`-aware `collect_input_files`, `git_dirty`, salted `SolveCache`, tag `v1.15.0` |
| PHASE-05 | Locational HC stops recomputing an invariant; infeasible baselines are named | PHASE-02 | Hoisted base case, `"baseline_infeasible"` binding criterion, `tests/test_locational_baseline.py`, tag `v1.16.0` |
| PHASE-06 | CI, release, and MCP surface hardening | PHASE-04 | Windows CI job, coverage gate at 80, Dependabot, `pip-audit`, gated release workflow, `--root` confinement + non-blocking MCP handlers, tag `v1.17.0` |

## Detailed Phases

### PHASE-01 - Validation integrity guard
**Goal**
Make it impossible for `dss-grid validate` to report PASS when it compared no buses, and make a
failing validation say *why* it failed. This phase must land before any future work extends
`validate()` (for example to a timeseries variant), because the empty-intersection pattern would
otherwise be copied verbatim.

**Tasks**
- [x] TASK-01-01: In `src/dss_grid/validation.py`, add two module-level constants immediately below
      `DEFAULT_TOLERANCES`: `MIN_SHARED_BUSES: int = 1` and
      `COUNT_FIELDS: tuple[str, ...] = ("n_buses", "n_shared_loading_elements")`. Add a comment
      stating that `COUNT_FIELDS` names the `ValidationMetrics` fields that are sample *counts*,
      not error metrics, and therefore have no entry in `DEFAULT_TOLERANCES`.
- [x] TASK-01-02: Add a field `n_shared_loading_elements: int = 0` to `ValidationMetrics`, declared
      **last** so the existing positional constructions in `tests/test_validation.py` keep working.
      Do not reorder or rename any existing field.
- [x] TASK-01-03: Change the private helper `_loading_max_abs_err` to return
      `tuple[float, int]` — `(max_abs_error, n_shared)` — instead of a bare float. Update both call
      sites in `compare_snapshot` and sum the two `n_shared` values into
      `n_shared_loading_elements`. Leave the error arithmetic itself unchanged.
- [x] TASK-01-04: Add `self.n_buses >= MIN_SHARED_BUSES` as the **first** condition of
      `ValidationMetrics.passes()`. Leave every existing tolerance comparison unchanged.
- [x] TASK-01-05: Add a module-level function `failure_reasons(metrics, tolerances=None)` returning
      one human-readable sentence per failed check, in a stable order: the shared-bus check first,
      then the six tolerance checks in `DEFAULT_TOLERANCES` declaration order. Return `[]` when
      everything passes. The shared-bus message MUST begin with the exact substring
      `0 buses in common` when `n_buses == 0` — the CLI and the tests both key on it. Suggested
      full text: `0 buses in common between computed and partner snapshots — check bus naming
      conventions match between the partner export and this model.` For a non-zero but
      below-threshold count, substitute the actual count.
- [x] TASK-01-06: In `_write_validation_md`, skip every field in `COUNT_FIELDS` in the metric table
      loop (currently it skips only `"n_buses"`, so the new field would raise `KeyError` against
      `tolerances`). Change the trailing summary line to
      `Compared over {n_buses} shared buses and {n_shared_loading_elements} shared loading
      elements.` When `passed` is false, append a `### Why this failed` heading followed by one
      markdown bullet per entry from `failure_reasons`.
- [x] TASK-01-07: In `write_fingerprint`, change the metrics comprehension filter from
      `if k != "n_buses"` to `if k not in COUNT_FIELDS`, and add
      `"n_shared_loading_elements": metrics.n_shared_loading_elements` beside the existing
      top-level `"n_buses"` key. Do not change the rounding (`round(v, 6)`) or the
      `partner_files` block. The committed fingerprints under `tests/fixtures/validation/` are
      **not** regenerated in this phase — `check_fingerprint` iterates the *stored* keys, so older
      fingerprints continue to validate unchanged.
- [x] TASK-01-08: In `src/dss_grid/cli.py`, in the `validate` command, import `COUNT_FIELDS` and
      `failure_reasons` from `dss_grid.validation` (lazily, inside the function body, matching the
      surrounding style). Change the table loop's guard from `if key == "n_buses": continue` to
      `if key in COUNT_FIELDS: continue`. Before `raise typer.Exit(code=1)`, print each entry from
      `failure_reasons` on its own line in red. Leave the exit code and the PASS/FAIL line
      unchanged.
- [x] TASK-01-09: Create `tests/test_validation_integrity.py` implementing the Test Specs below.
- [x] TASK-01-10: Bump `version` in `pyproject.toml` and `__version__` in
      `src/dss_grid/__init__.py` to `1.12.0`. Add a `## [1.12.0]` section to `CHANGELOG.md` under
      a `### Fixed` heading describing the vacuous-pass defect and its reproduction.

**File Changes**
- `src/dss_grid/validation.py` (modify): add `MIN_SHARED_BUSES` and `COUNT_FIELDS`; add the
  `n_shared_loading_elements` field; change `_loading_max_abs_err`'s return type; add the shared-bus
  guard to `passes()`; add `failure_reasons`; update `_write_validation_md` and `write_fingerprint`.
  Leave `compare_snapshot`'s voltage/Jaccard/loss arithmetic, `DEFAULT_TOLERANCES`' six values, and
  `check_fingerprint` untouched.
- `src/dss_grid/cli.py` (modify): the `validate` command only — the `COUNT_FIELDS` skip and the
  failure-reason printing. Touch no other command in this phase.
- `tests/test_validation_integrity.py` (create): the specs below.
- `pyproject.toml` (modify): `version = "1.12.0"`.
- `src/dss_grid/__init__.py` (modify): `__version__ = "1.12.0"`.
- `CHANGELOG.md` (modify): prepend a `## [1.12.0] - 2026-XX-XX` section.

**Function Signatures**
- `failure_reasons(metrics: ValidationMetrics, tolerances: dict[str, float] | None = None) -> list[str]`
  — one sentence per failed check, empty list when the metrics pass.
- `_loading_max_abs_err(computed_dir: Path, partner_dir: Path, fname: str) -> tuple[float, int]`
  — `(maximum absolute loading error in p.u. over shared element names, number of shared element
  names)`; returns `(0.0, 0)` when no names are shared.
- `ValidationMetrics.passes(self, tolerances: dict[str, float] | None = None) -> bool` — unchanged
  signature; now returns `False` whenever `n_buses < MIN_SHARED_BUSES`.

**Test Specs**
- `ValidationMetrics(n_buses=0, voltage_rmse_pu=0.0, voltage_max_abs_err_pu=0.0,
  violation_jaccard=1.0, xfmr_loading_max_abs_err_pu=0.0, line_loading_max_abs_err_pu=0.0,
  summary_loss_rel_err=0.0, n_shared_loading_elements=0).passes()` → `False`
- The same metrics with `n_buses=1` → `passes()` is `True`
- `failure_reasons` on the `n_buses=0` metrics above → a list of length `1` whose single element
  starts with `"0 buses in common"`
- `failure_reasons` on the `n_buses=1` metrics above → `[]`
- `failure_reasons(ValidationMetrics(n_buses=5, voltage_rmse_pu=0.5,
  voltage_max_abs_err_pu=0.0, violation_jaccard=1.0, xfmr_loading_max_abs_err_pu=0.0,
  line_loading_max_abs_err_pu=0.0, summary_loss_rel_err=0.0, n_shared_loading_elements=0))` → a
  list of length `1` mentioning `voltage_rmse_pu`
- End-to-end renamed-bus scenario: solve `tests/fixtures/mini/Master.dss` via
  `dss_grid.solver.analyze_snapshot` and write its snapshot CSVs into `tmp_path/"computed"` with
  `dss_grid.reporter.write_snapshot_csvs`; copy every `*.csv` into `tmp_path/"partner"` with each
  value in a `Bus` column and each value in a `Name` column suffixed `_XX`; then call
  `dss_grid.validation.validate(Path("tests/fixtures/mini/Master.dss"), tmp_path/"partner",
  tmp_path/"out")` → the returned payload has `payload["passed"] is False` and
  `payload["metrics"]["n_buses"] == 0`, and `(tmp_path/"out"/"VALIDATION.md").read_text()`
  contains both `**Overall: FAIL**` and `0 buses in common`
- Empty partner directory (`tmp_path/"empty"`, created but containing no files) → `passed` is
  `False` and `metrics["n_buses"] == 0`
- Regression guard: `tests/test_validation.py::test_compare_snapshot_perfect_agreement` and
  `tests/test_validation.py`'s fingerprint tests pass **unmodified**

**Dependencies**
- None.

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → all tests pass, count is `275 + <new tests>`
- [ ] `PYTHONPATH= uv run ruff check src tests` → `All checks passed!`
- [ ] `PYTHONPATH= uv run mypy` → `Success: no issues found`
- [ ] `tests/test_validation.py` is unmodified (`git diff --stat tests/test_validation.py` is empty)
- [ ] `pyproject.toml` and `src/dss_grid/__init__.py` both report `1.12.0`
- [ ] Tag `v1.12.0` is created on the phase commit

**Phase Risks**
- **RISK-01-01:** Adding a `ValidationMetrics` field changes `to_dict()`, which feeds both
  `validation.json` and the fingerprint metrics block. Mitigation: the new field is in
  `COUNT_FIELDS` and therefore excluded from the fingerprint metrics; `check_fingerprint` iterates
  the *stored* keys, so pre-existing fingerprint files remain valid. Verify by running the
  fingerprint tests before and after.
- **RISK-01-02:** The CLI table loop and `_write_validation_md` both index `tolerances[key]`; a
  missed `COUNT_FIELDS` skip in either produces a `KeyError` only on the `validate` path, which is
  `ref/`-gated in CI and could ship unnoticed. Mitigation: the end-to-end test above exercises
  `_write_validation_md` on the mini feeder with no `ref/` requirement; add a CLI-level test
  invoking `typer.testing.CliRunner` against the same fixture.

### PHASE-02 - Criteria registry
**Goal**
Replace four hand-maintained copies of "what counts as a violation" with one declarative registry,
fixing as a consequence: the losses criterion not binding ICA-SG, `binding_criterion()` being
unable to name it, the run registry recomputing HC without it, and the study report's per-criterion
table omitting both protection and losses.

**Tasks**
- [x] TASK-02-01: Create `src/dss_grid/criteria.py`. It MUST NOT import `opendssdirect`,
      `pandas`, or any module that does, so it stays importable without the engine — mirror the
      module docstring style of `src/dss_grid/solve_cache.py`, which makes the same guarantee.
      Define the frozen dataclass `Criterion` and the `CRITERIA` tuple in the declaration order
      fixed by ASM-002, with these exact values:

      | key | sample_field | csv_column | label | is_boolean | in_sg_envelope |
      |---|---|---|---|---|---|
      | `overvoltage` | `n_overvoltages` | `Overvoltages` | `Overvoltage` | False | True |
      | `undervoltage` | `n_undervoltages` | `Undervoltages` | `Undervoltage` | False | True |
      | `xfmr_overload` | `n_xfmr_overloads` | `Transformer overloads` | `Transformer Overload` | False | True |
      | `line_overload` | `n_line_overloads` | `Line overloads` | `Line Overload` | False | True |
      | `reverse_flow` | `reverse_flow` | `Reverse flow` | `Reverse Power Flow (ICA-OF)` | True | **False** |
      | `protection` | `n_protection_violations` | `Protection violations` | `Protection / Fault Current` | False | True |
      | `flicker` | `n_flicker_violations` | `Flicker violations` | `Voltage Fluctuation (Flicker)` | False | True |
      | `losses` | `n_losses_violations` | `Losses violations` | `Network Losses` | False | True |

      Carry over the `description` and `citation` strings verbatim from their current homes:
      descriptions from the `criteria_results` list in `src/dss_grid/reporting/study.py`
      (supplying new one-line descriptions for `protection` — `"Buses whose fault current exceeds
      their interrupting rating."` — and `losses` — `"Network losses exceed the scenario baseline
      by more than the configured percentage."`), and citations from the existing
      `CRITERIA_CITATIONS` dict in the same file.
- [x] TASK-02-02: Implement the counting and selection helpers in `criteria.py` exactly as
      specified in `## Specification` §S2. Include NaN handling: a value `v` for which
      `v != v` (the float NaN identity test — avoids importing numpy or pandas) counts as `0`.
- [x] TASK-02-03: In `src/dss_grid/hosting_capacity.py`, rewrite `HCSample.total_violations` to
      return `criteria.total_sg_violations(self)`. The numeric result must be identical to today
      for every existing sample (today's hand-written sum already includes all seven SG criteria).
- [x] TASK-02-04: In the same file, rewrite `hosting_capacity_sg` to use
      `criteria.total_sg_violations(s) == 0`. **This is the behavior fix**: samples with
      `n_losses_violations > 0` now stop binding SG. Leave `hosting_capacity_of` and
      `hosting_capacity` structurally as they are, but route both through
      `criteria.total_sg_violations` so all three share one definition.
- [x] TASK-02-05: In the same file, rewrite `binding_criterion` to build
      `[(s.penetration_pct, {k.key: criteria.count_from(s, k) for k in criteria.CRITERIA})
      for s in samples if s.converged]` and delegate to
      `criteria.binding_criterion_from_counts`. **Delete the dead `criteria` dict** (the local
      variable populated at the top of the function and never read) and the now-redundant
      `criteria_flags` / `first_violation_pct` blocks. Keep the function's name, signature, and
      return type.
- [x] TASK-02-06: In the same file, in `sweep`, iterate `sorted(penetrations_pct)` rather than the
      caller's order, and compute `min_pen` from that sorted list. This removes the order-dependence
      of the protection and losses baselines. Add a one-line comment recording why. The returned
      `list[HCSample]` is now always in ascending-penetration order within each scenario; note this
      in the docstring.
- [x] TASK-02-07: In `src/dss_grid/runs_registry.py`, replace the local `total_violations` closure
      inside `_hc_from_result_samples` with `criteria.total_sg_violations(s)`. Import
      `dss_grid.criteria` at module top level — this is safe and preserves the module's
      no-OpenDSS-import guarantee, because `criteria.py` imports nothing heavy. Keep the
      `hc_sg`/`hc_of` return shape.
- [x] TASK-02-08: In `src/dss_grid/reporting/study.py`, replace the hardcoded `criteria_results`
      list with a comprehension over `criteria.CRITERIA` producing, for each criterion, a dict with
      keys `name` (from `Criterion.label`), `description`, `violations_peak`, `violations_min_load`,
      and `binding`. Use `_count_col(hca_rows, criterion.csv_column, scenario)` for count criteria
      and the existing `_count_rev(hca_rows, scenario)` for the `reverse_flow` criterion.
      This adds Protection and Losses rows to the report's section 6, which currently omits both.
- [x] TASK-02-09: In the same file, replace `_binding_from_rows`'s hardcoded `criteria_map` with a
      delegation to `criteria.binding_criterion_from_counts`, building the counts per row via
      `criteria.count_from`. Keep the function name and signature — `reporter.py`'s `__all__`
      re-exports `_binding_from_rows` and tests import it from there.
- [x] TASK-02-10: In the same file, redefine `CRITERIA_CITATIONS` as
      `{c.key: c.citation for c in criteria.CRITERIA}` instead of a hardcoded dict literal. Keep the
      module-level name and the `dict[str, str]` type — `reporter.py`'s `__all__` re-exports it.
- [x] TASK-02-11: Do **not** modify `write_hca_csv` in `src/dss_grid/reporting/csv.py` (see
      CON-003 — the `"Losses violations"` column must stay last). Instead add a drift-guard test
      asserting that every `Criterion.csv_column` appears in the written CSV header.
- [x] TASK-02-12: Create `tests/test_criteria_registry.py` implementing the Test Specs below.
- [x] TASK-02-13: Extend `tests/test_losses_criterion.py` with a test asserting that a losses
      violation actually lowers `hosting_capacity_sg` — the current strongest assertion is
      `s.total_violations >= s.n_losses_violations`, which cannot catch this class of defect.
- [x] TASK-02-14: Execute the ASM-001 verification (`grep -rn "losses_max_increase_pct" examples/
      tests/fixtures/`) and record the result in the CHANGELOG entry.
- [x] TASK-02-15: Bump to `1.13.0` in `pyproject.toml` and `src/dss_grid/__init__.py`; add a
      `## [1.13.0]` CHANGELOG section with `### Added` (the registry) and `### Fixed` (losses
      binding SG, `binding_criterion` naming losses, registry HC recompute, report criteria table)
      headings. Explicitly record under `### Changed` that ICA-SG now binds on losses, and that the
      study report's binding-criterion tie-break order now matches `hosting_capacity`'s.

**File Changes**
- `src/dss_grid/criteria.py` (create): `Criterion` dataclass, `CRITERIA` tuple, and the pure helper
  functions listed under Function Signatures. No OpenDSS, pandas, or numpy imports.
- `src/dss_grid/hosting_capacity.py` (modify): `HCSample.total_violations`, `hosting_capacity`,
  `hosting_capacity_sg`, `hosting_capacity_of`, `binding_criterion`, and the penetration-ordering
  line in `sweep`. Leave every other function — placement, protection reporting, locational,
  stochastic, load, and the comparison helpers — untouched in this phase.
- `src/dss_grid/runs_registry.py` (modify): `_hc_from_result_samples` only.
- `src/dss_grid/reporting/study.py` (modify): `CRITERIA_CITATIONS`, the `criteria_results` list
  inside `write_study_report`, and `_binding_from_rows`. Leave the validation, protection, and
  stochastic section renderers alone — PHASE-03 handles the report's protection wording.
- `tests/test_criteria_registry.py` (create): the specs below.
- `tests/test_losses_criterion.py` (modify): add the SG-binding assertion; leave existing tests.
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): version `1.13.0`.

**Function Signatures**
- `Criterion` — frozen dataclass with fields `key: str`, `sample_field: str`, `csv_column: str`,
  `label: str`, `description: str`, `citation: str`, `is_boolean: bool = False`,
  `in_sg_envelope: bool = True`.
- `CRITERIA: tuple[Criterion, ...]` — the eight criteria in canonical declaration order.
- `criterion_by_key(key: str) -> Criterion` — the matching criterion; raises `KeyError` for an
  unknown key.
- `sg_criteria() -> tuple[Criterion, ...]` — the criteria with `in_sg_envelope=True`.
- `count_from(source: Any, criterion: Criterion) -> int` — the criterion's violation count for an
  `HCSample`, a CSV row mapping, or a `hosting_capacity.json` sample mapping; `0` when absent.
- `total_sg_violations(source: Any) -> int` — sum of `count_from` over `sg_criteria()`.
- `binding_criterion_from_counts(entries: Sequence[tuple[float, Mapping[str, int]]]) -> str`
  — the key of the criterion that first violates as penetration rises, or `"none"`.

**Test Specs**
- `len(CRITERIA)` → `8`; `[c.key for c in CRITERIA]` → `["overvoltage", "undervoltage",
  "xfmr_overload", "line_overload", "reverse_flow", "protection", "flicker", "losses"]`
- `[c.key for c in sg_criteria()]` → the same list with `"reverse_flow"` removed (7 entries)
- `count_from(HCSample(penetration_pct=0.0, scenario="peak", n_overvoltages=3,
  n_undervoltages=0, n_xfmr_overloads=0, n_line_overloads=0, reverse_flow=True,
  min_pu_voltage=1.0, max_pu_voltage=1.0, converged=True), criterion_by_key("overvoltage"))` → `3`
- `count_from(<that same sample>, criterion_by_key("reverse_flow"))` → `1` (boolean coerced)
- `count_from({"Losses violations": 2}, criterion_by_key("losses"))` → `2` (CSV-column path)
- `count_from({"n_losses_violations": 2}, criterion_by_key("losses"))` → `2` (JSON-envelope path)
- `count_from({}, criterion_by_key("losses"))` → `0`
- `count_from({"Losses violations": float("nan")}, criterion_by_key("losses"))` → `0`
- `binding_criterion_from_counts([])` → `"none"`
- `binding_criterion_from_counts([(0.0, {"overvoltage": 0}), (100.0, {"overvoltage": 0})])` →
  `"none"`
- `binding_criterion_from_counts([(50.0, {"losses": 1}), (100.0, {"overvoltage": 1})])` →
  `"losses"` (lower penetration wins)
- `binding_criterion_from_counts([(50.0, {"overvoltage": 1, "flicker": 1})])` → `"overvoltage"`
  (tie broken by declaration order)
- `binding_criterion_from_counts([(50.0, {"flicker": 1, "reverse_flow": 1})])` → `"reverse_flow"`
  (declaration order places `reverse_flow` before `flicker`)
- **The regression this phase exists to prevent** — with
  `s0 = HCSample(0.0, "peak", 0, 0, 0, 0, False, 1.0, 1.0, True)` and
  `s1 = HCSample(100.0, "peak", 0, 0, 0, 0, False, 1.0, 1.0, True, n_losses_violations=1)`:
  `hosting_capacity_sg([s0, s1])` → `0.0` (was `100.0` before this phase) and
  `binding_criterion([s0, s1])` → `"losses"` (was `"none"`)
- `runs_registry._hc_from_result_samples([{"penetration_pct": 100.0, "converged": True,
  "n_losses_violations": 1, "reverse_flow": False}])` → `(0.0, 0.0)`
- Order-independence: `sweep(Path("tests/fixtures/mini/Master.dss"), [100.0, 0.0, 50.0])` and
  `sweep(Path("tests/fixtures/mini/Master.dss"), [0.0, 50.0, 100.0])` produce equal
  `[(s.penetration_pct, s.total_violations) for s in samples]` lists (mark `slow`)
- CSV drift guard: after `write_hca_csv(tmp_path, [<one HCSample>])`, every `Criterion.csv_column`
  from `CRITERIA` is present in `pandas.read_csv(tmp_path/"hosting_capacity.csv").columns`, **and**
  the full column list equals the current 15-column order with `"Losses violations"` last
- Regression guard: `tests/test_golden_mini_feeder.py` and `tests/test_phase4_binding.py` pass
  **unmodified**

**Dependencies**
- PHASE-01 (sequencing only — no code dependency; keeps one behavior change per release).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → all pass
- [ ] `PYTHONPATH= uv run python -c "import dss_grid.criteria"` succeeds in an environment where
      `opendssdirect` is **not** importable (verify with
      `PYTHONPATH= uv run python -c "import sys; sys.modules['opendssdirect']=None; import dss_grid.criteria; print('ok')"` → prints `ok`)
- [ ] `grep -n "criteria_flags" src/dss_grid/hosting_capacity.py` → no output (dead code removed)
- [ ] `grep -rn "n_losses_violations" src/dss_grid/` → hits only in `hosting_capacity.py`'s
      `HCSample` field declaration, `sweep`, and `criteria.py`'s registry table
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` both clean
- [ ] Tag `v1.13.0` is created on the phase commit

**Phase Risks**
- **RISK-02-01:** `hosting_capacity_sg` including losses is a genuine behavior change. Mitigation:
  ASM-001's grep proves no committed artifact depends on the old value; the criterion defaults to
  `None` (off) so no default-configured run changes at all; `tests/test_golden_mini_feeder.py`
  must pass unmodified as the guard.
- **RISK-02-02:** `reporter.py` re-exports `CRITERIA_CITATIONS`, `_binding_from_rows`, `_count_col`,
  and `_count_rev` through an explicit `__all__`; renaming any of them breaks importers.
  Mitigation: keep every public and private name exactly as it is; change only the bodies.
- **RISK-02-03:** `reporting/study.py`'s `criteria_results` currently orders sections as
  Overvoltage, Undervoltage, Transformer, Line, Flicker, Reverse Flow. Generating from `CRITERIA`
  reorders them (Reverse Flow moves before Protection and Flicker) and adds two sections, so
  section numbers `6.N` shift. Mitigation: this is intended and cosmetic; note it in the CHANGELOG
  under `### Changed`, and check `tests/test_plan3_phase2_report.py` and
  `tests/test_report_integration.py` for any assertion on section numbering before landing.

### PHASE-03 - Report truthfulness and TEA payback
**Goal**
Stop the study report from describing a protection behavior the tool abandoned in v1.6.0, stop it
from calling losses "informational" now that it binds, correct the payback arithmetic printed in
the client-facing TEA table, and delete the dead protection function whose docstring contradicts
its behavior.

**Tasks**
- [x] TASK-03-01: In `src/dss_grid/reporting/study.py`, add a private helper
      `_criterion_status_strings(run_dir: Path) -> tuple[str, str]` returning
      `(interrupting_ratings_status, losses_criterion_status)`. It reads `run_dir/"manifest.json"`
      when present and takes `manifest.get("config", {})`; ratings are looked up as
      `config.get("interrupting_ratings") or config.get("ratings") or {}` (the `study` command
      writes the former key, the `protection` command the latter), the margin as
      `config.get("protection_margin_pct")` or `config.get("margin_pct")`, and the losses threshold
      as `config.get("losses_max_increase_pct")`. Render exactly the strings fixed by ASM-003 for
      ratings, and for losses: `not configured — losses criterion inactive` when the threshold is
      `None` or absent, otherwise `active — flags a sample whose losses exceed the scenario
      baseline by more than {threshold}%`.
- [x] TASK-03-02: In `write_study_report`, replace the hardcoded
      `interrupting_ratings_status="not available — 'rating unknown' flagged"` argument with the
      value from `_criterion_status_strings(run_dir)`, and pass the second value as a new template
      variable `losses_criterion_status`.
- [x] TASK-03-03: In `src/dss_grid/templates/report.md.j2`, in the "Assumptions" list (currently
      around line 51), keep the `Interrupting ratings: {{ interrupting_ratings_status }}` line and
      add `- Losses criterion: {{ losses_criterion_status }}` immediately after it.
- [x] TASK-03-04: In the same template, in the "Criteria & Thresholds" table, change the
      `Power losses` row's threshold cell from `Reported (informational)` to
      `{{ losses_criterion_status }}`, and change the `Protection / fault current` row's threshold
      cell from `Exceeds interrupting rating` to
      `Exceeds interrupting rating ({{ interrupting_ratings_status }})`.
- [x] TASK-03-05: In the same template, in the "Limitations" list (currently around line 182),
      replace the bullet `- Protection criterion flags "rating unknown" when interrupting ratings
      are absent.` with `- The protection criterion is inactive unless interrupting ratings are
      supplied (via a sidecar `interrupting_ratings.yaml` beside the master file, or the study
      config's `interrupting_ratings` mapping); with no ratings, no bus is flagged.`
- [x] TASK-03-06: In `src/dss_grid/tea.py`, rewrite `simple_payback` per `## Specification` §S1,
      handling all four edge cases in the order listed. Keep the signature
      `simple_payback(cashflows: Sequence[float]) -> float | None`.
- [x] TASK-03-07: Delete `check_fault_current_violations` from `src/dss_grid/checks.py` after
      completing the ASM-006 verification grep. Delete `tests/test_phase2_protection.py`. Update
      `src/dss_grid/protection.py`'s module docstring, which currently references the deleted
      function by name — replace the reference with a plain statement that the criterion is
      inactive when no ratings are supplied.
- [x] TASK-03-08: Create `tests/test_tea_payback.py` and add report-wording assertions to
      `tests/test_report_integration.py`, per the Test Specs below.
- [x] TASK-03-09: In `README.md`, in the "Reproducible runs" section, change
      `full test suite (~3 min; runs real OpenDSS solves)` to
      `full test suite (~80 s; runs real OpenDSS solves)`. In `activeContext.md`, update the
      "Review / results" bullet that states the suite is green to also record the measured test
      count and coverage figure from the current run.
- [x] TASK-03-10: Bump to `1.14.0`; add a `## [1.14.0]` CHANGELOG section. Under `### Fixed`,
      state the payback formula change explicitly with a worked example
      (`simple_payback([-100, 60, 60])`: was `1.333`, now `1.667`) so a reader comparing a
      pre-v1.14.0 report to a post-v1.14.0 one understands why the number moved.

**File Changes**
- `src/dss_grid/reporting/study.py` (modify): add `_criterion_status_strings`; use it in
  `write_study_report`; pass the new `losses_criterion_status` template variable. Leave the
  criteria-results generation from PHASE-02 alone.
- `src/dss_grid/templates/report.md.j2` (modify): four edits — one added Assumptions bullet, two
  changed table cells, one replaced Limitations bullet. Change nothing else in the template.
- `src/dss_grid/tea.py` (modify): `simple_payback` body only. Leave `calculate_irr`,
  `recompute_cashflow`, `extract_metrics`, and `tornado_sensitivity` untouched.
- `src/dss_grid/checks.py` (modify): delete `check_fault_current_violations` entirely.
- `src/dss_grid/protection.py` (modify): module docstring only.
- `tests/test_phase2_protection.py` (delete).
- `tests/test_tea_payback.py` (create).
- `tests/test_report_integration.py` (modify): add the wording assertions.
- `README.md`, `activeContext.md` (modify): the doc-accuracy edits above.
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): version `1.14.0`.

**Function Signatures**
- `_criterion_status_strings(run_dir: Path) -> tuple[str, str]` — `(interrupting-ratings status
  sentence, losses-criterion status sentence)` derived from the run's `manifest.json`; falls back
  to the "inactive" wording for both when no manifest exists.
- `simple_payback(cashflows: Sequence[float]) -> float | None` — years until cumulative cashflow
  first turns non-negative, with the partial final year interpolated; `None` when the series never
  pays back.

**Test Specs**
- `simple_payback([-100.0, 60.0, 60.0])` → `1.6666666666666667` (assert with
  `pytest.approx(1.6667, abs=1e-4)`)
- `simple_payback([-100.0, 10.0, 100.0])` → `pytest.approx(1.9, abs=1e-9)`
- `simple_payback([-100.0, 150.0])` → `pytest.approx(0.6666666666666666, abs=1e-9)`
- `simple_payback([-100.0, 10.0, 10.0])` → `None` (never recovers)
- `simple_payback([])` → `None`
- `simple_payback([50.0, 10.0])` → `0.0` (positive year-0 cashflow: nothing to pay back)
- `simple_payback([-100.0, 100.0])` → `0.0` — verify against the formula: `y*=1`,
  `|C[0]|=100`, `c[1]=100`, so `(1-1) + 100/100 = 1.0`. **Expected value is `1.0`**, not `0.0`;
  assert `pytest.approx(1.0, abs=1e-9)`
- Monotonicity property: for `c = [-100.0, k, 100.0]` with `k` in `[0.0, 25.0, 50.0, 75.0]`, the
  returned payback is non-increasing as `k` increases
- Report wording, run against a completed study directory produced by
  `dss_grid.studies.run_study` on `tests/fixtures/mini/Master.dss` with no
  `interrupting_ratings` and no `losses_max_increase_pct`:
  `(run_dir/"STUDY_REPORT.md").read_text()` contains
  `none supplied — protection criterion inactive (no buses flagged)` and
  `not configured — losses criterion inactive`, and does **not** contain the substring
  `rating unknown`
- Report wording with ratings: same run with `StudyConfig(..., interrupting_ratings={"src": 10.0},
  losses_max_increase_pct=5.0)` → the report contains `1 device rating(s) supplied; protection
  criterion active` and `by more than 5.0%`
- `grep -rn "check_fault_current_violations" src tests` after the deletion → no output

**Dependencies**
- PHASE-02 (the report's criteria table is registry-generated before its wording is corrected).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → all pass; the test count drops by the 5 tests in
      the deleted `tests/test_phase2_protection.py` and rises by the new payback and wording tests
- [ ] `grep -rn "rating unknown" src/` → no output
- [ ] `grep -rn "Reported (informational)" src/dss_grid/templates/report.md.j2` → no output
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` both clean
- [ ] Tag `v1.14.0` is created on the phase commit

**Phase Risks**
- **RISK-03-01:** Fixing `simple_payback` changes a number in every TEA output. Mitigation: no
  committed golden contains a payback value (`runs/` is git-ignored; the REopt fixtures are
  request/response payloads, not derived metrics), but the executor MUST confirm with
  `grep -rn "simple_payback" tests/ | grep -v test_tea_payback` and update any literal found.
- **RISK-03-02:** `_criterion_status_strings` reads `manifest.json`, which — until PHASE-04 — only
  four commands write. A run directory from `dss-grid hca` will have no manifest and will render
  the "inactive" wording even if ratings were supplied on a different command. Mitigation: this is
  strictly better than today's unconditionally-false text, and PHASE-04 closes the gap; state the
  fallback behavior in the helper's docstring.

### PHASE-04 - Provenance consolidation
**Goal**
Give every output-producing command exactly one provenance write, make the recorded input hashes
actually cover the model (following `Redirect` statements and the ratings sidecar), record
working-tree dirtiness, stop the run-registry regression alarm firing on ordinary commits, and salt
the solve cache so it cannot serve pre-change verdicts.

**Tasks**
- [x] TASK-04-01: Create `src/dss_grid/run_context.py` with a single public function
      `write_run_provenance` (signature below) that calls `results.write_manifest` and
      `reporting.meta.write_run_meta` and returns both paths. Import both lazily inside the
      function body. This is the only place either writer is called from CLI or study code after
      this phase.
- [x] TASK-04-02: In `src/dss_grid/results.py`, extend `collect_input_files` with an
      `extra_inputs: Sequence[Path] | None = None` keyword. Add `Redirect`/`Compile` resolution:
      parse each collected `.dss` file line by line, case-insensitively matching a line whose first
      token is `redirect` or `compile`, take the remainder as a path (stripping surrounding double
      quotes and any trailing OpenDSS inline comment introduced by `!`), resolve it relative to the
      **containing file's** directory, and recurse. Guard with a visited-set against cycles and a
      hard depth limit of `10`. Silently skip paths that do not exist (an OpenDSS model may
      reference optional files). Additionally include `<master_dir>/interrupting_ratings.yaml`
      when it exists, and every path in `extra_inputs` that exists. Return the list sorted by
      resolved path string, de-duplicated, with the master file first.
- [x] TASK-04-03: In the same file, add `git_dirty(cwd: Path | None = None) -> bool` running
      `git status --porcelain` with the same `capture_output`/`timeout=10`/exception handling as
      `git_commit`, returning `True` when stdout is non-empty and `False` on any failure. Add
      `"git_dirty": git_dirty()` to the manifest dict written by `write_manifest`, immediately
      after `"git_commit"`. Bump `SCHEMA_VERSION` from `"1.0"` to `"1.1"`.
- [x] TASK-04-04: In `src/dss_grid/runs_registry.py`, change
      `RunDiff.same_inputs_different_results` to also return `False` when `commit_change is not
      None`, so the alarm fires only when the code is provably identical. Add a companion property
      `code_changed -> bool` returning `self.version_change is not None or self.commit_change is
      not None`. Update the property docstring to say the signal now requires an identical commit.
- [x] TASK-04-05: In `src/dss_grid/cli.py`, in the `runs_diff` command, keep exit code `2` keyed on
      `same_inputs_different_results`, and add a distinct printed line when `code_changed` is true
      and a result delta exists: `Results differ, but the code changed (version/commit) — not
      flagged as a regression.` Do not change the exit code for that case (it stays `0`).
- [x] TASK-04-06: In `src/dss_grid/solve_cache.py`, add a module constant
      `CACHE_SCHEMA: str = "2"` with a docstring stating the bump rule: increment whenever the
      semantics of what is cached change, so stale entries can never be served. Prefix the hashed
      payload in `SolveCache.key` with `f"{CACHE_SCHEMA}|"`.
- [x] TASK-04-07: Replace every `write_run_meta(...)` + optional `write_manifest(...)` pair in
      `src/dss_grid/cli.py` with a single `write_run_provenance(...)` call, for every
      `@app.command()` function whose signature declares an `output_dir` parameter (per ASM-005).
      Map the existing `extra=` dicts to the new `extra=` parameter and the existing manifest
      `config=` dicts to the new `config=` parameter; where a command previously wrote only
      `run_meta.json`, synthesise a `config` dict from the command's own resolved arguments (for
      example, `hca` passes `{"sweep": penetrations, "scenarios": scenarios}`).
- [x] TASK-04-08: Do the same in `src/dss_grid/studies.py` for `run_tea_study`,
      `run_private_wire_study`, and `run_study`. In `run_study`, pass
      `extra_inputs=[cfg.master_file.parent / "interrupting_ratings.yaml"]` is unnecessary (TASK-04-02
      picks the sidecar up automatically); instead pass the study YAML path when the caller knows
      it — add an optional `config_path: Path | None = None` parameter to `run_study`, forwarded
      from the `study` CLI command, and thread it into `extra_inputs`.
- [x] TASK-04-09: Create `tests/test_run_provenance.py` implementing the Test Specs below,
      including the introspection test that enforces ASM-005's rule.
- [x] TASK-04-10: In `README.md`, correct the run-registry section. Replace *"Every run directory
      produced since v1.4.0 carries a `manifest.json`"* with *"Every run directory produced by a
      command that takes an `--output-dir` carries a `manifest.json` (universally since v1.15.0;
      before that, only `study`, `validate`, `protection`, and `stochastic` wrote one)."* Correct
      the `runs list` sentence that attributes a missing manifest to "pre-v1.4.0 runs".
- [x] TASK-04-11: Bump to `1.15.0`; add a `## [1.15.0]` CHANGELOG section noting the
      `SCHEMA_VERSION` bump to `1.1`, the `CACHE_SCHEMA` bump to `2` (and that it invalidates
      existing `runs/.solve-cache` entries by design), and the corrected README claim.

**File Changes**
- `src/dss_grid/run_context.py` (create): `write_run_provenance` only.
- `src/dss_grid/results.py` (modify): `collect_input_files` gains `Redirect` resolution, sidecar
  inclusion, and `extra_inputs`; new `git_dirty`; `write_manifest` records `git_dirty`;
  `SCHEMA_VERSION` → `"1.1"`. Leave `sha256_file` and `dump_result_json` unchanged.
- `src/dss_grid/runs_registry.py` (modify): `RunDiff.same_inputs_different_results` and the new
  `code_changed` property. Leave `scan_runs`, `_scan_one`, and `diff_runs` structurally unchanged.
- `src/dss_grid/solve_cache.py` (modify): `CACHE_SCHEMA` constant and the `key` prefix.
- `src/dss_grid/cli.py` (modify): every command with an `output_dir` parameter, plus `runs_diff`'s
  new printed line and the `study` command forwarding `config_path`.
- `src/dss_grid/studies.py` (modify): the three study functions' provenance calls; `run_study`
  gains `config_path`.
- `tests/test_run_provenance.py` (create).
- `README.md` (modify): the two corrected run-registry sentences.
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): version `1.15.0`.

**Function Signatures**
- `write_run_provenance(run_dir: Path, *, command: str, master_file: Path, config: dict[str, Any] | None = None, scenarios: list[dict[str, Any]] | None = None, voltage: dict[str, Any] | None = None, loading: dict[str, Any] | None = None, voltage_step_pct: float = 0.03, extra: dict[str, Any] | None = None, extra_inputs: Sequence[Path] | None = None) -> tuple[Path, Path]`
  — writes both provenance files and returns `(manifest_path, run_meta_path)`.
- `collect_input_files(master_file: Path, extra_inputs: Sequence[Path] | None = None) -> list[Path]`
  — the master file first, then every `Redirect`/`Compile`-reachable `.dss` file, every sibling
  `.dss` file, the `interrupting_ratings.yaml` sidecar when present, and every existing
  `extra_inputs` path; de-duplicated and sorted after the master file.
- `git_dirty(cwd: Path | None = None) -> bool` — `True` when `git status --porcelain` reports any
  change; `False` on any error.
- `RunDiff.code_changed` (property) `-> bool` — `True` when the dss-grid version or the git commit
  differs between the two runs.

**Test Specs**
- Redirect resolution: create `tmp_path/"m"/"Master.dss"` containing the two lines
  `Redirect "sub/Lines.dss"` and `Redirect Loads.dss`, plus `tmp_path/"m"/"sub"/"Lines.dss"` and
  `tmp_path/"m"/"Loads.dss"`; `collect_input_files(tmp_path/"m"/"Master.dss")` → a list of length
  `3` whose first entry is the master file and which contains both redirected paths
- Inline-comment and quote handling: a line `Redirect "sub/Lines.dss"   ! the line definitions`
  resolves to `tmp_path/"m"/"sub"/"Lines.dss"`
- Missing redirect target: `Redirect nope.dss` with no such file → not present in the result, no
  exception raised
- Cycle guard: `a.dss` containing `Redirect b.dss` and `b.dss` containing `Redirect a.dss` →
  returns both exactly once and terminates
- Sidecar: with `tmp_path/"m"/"interrupting_ratings.yaml"` present,
  `collect_input_files(tmp_path/"m"/"Master.dss")` includes it; without it, the result is unchanged
- `extra_inputs=[tmp_path/"study.yaml"]` where that file exists → included; where it does not →
  omitted without error
- Manifest schema: `write_manifest(tmp_path, command="test", master_file=<mini master>)` then
  `json.loads((tmp_path/"manifest.json").read_text())` → `["schema_version"] == "1.1"` and
  `"git_dirty" in manifest`
- Cache salt: two `SolveCache` instances over the same directory produce the same key for the same
  arguments; and `SolveCache(...).key(["h"], {"a": 1})` differs from the digest of the unsalted
  payload `"h|{\"a\": 1}"` (assert the salted key is not equal to
  `hashlib.sha256(b'h|{"a": 1}').hexdigest()`)
- Regression signal: two manifests with identical `input_files`, identical `config`, identical
  `dss_grid_version`, **different** `git_commit`, and differing `hc_sg_pct` → `diff_runs(...)`
  gives `same_inputs_different_results is False` and `code_changed is True`
- Same as above but with identical `git_commit` → `same_inputs_different_results is True`
- ASM-005 enforcement (introspection, no OpenDSS solve required): for every command function in
  `dss_grid.cli.app.registered_commands`, if `inspect.signature(fn).parameters` contains
  `output_dir`, then `inspect.getsource(fn)` contains `write_run_provenance` — assert this for all
  such commands, and assert the set of exempt command names equals exactly
  `{"discover", "agent", "mcp", "report", "charts"}`
- End-to-end: invoke `dss-grid hca tests/fixtures/mini/Master.dss --output-dir <tmp>` through
  `typer.testing.CliRunner` → `<tmp>/manifest.json` exists and its `config` contains a `sweep` key
  (mark `slow`)

**Dependencies**
- PHASE-02 (sequencing only; `_criterion_status_strings` from PHASE-03 gets a manifest on more
  run directories as a side effect, which is why this follows PHASE-03).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → all pass
- [ ] `grep -c "write_run_meta" src/dss_grid/cli.py` → `0` (all call sites moved to
      `write_run_provenance`)
- [ ] `grep -c "write_manifest" src/dss_grid/cli.py` → `0`
- [ ] Running `dss-grid solve`, `dss-grid hca`, and `dss-grid timeseries` against
      `tests/fixtures/mini/Master.dss` into three fresh directories, then
      `dss-grid runs list <parent>` → three rows, each showing a command name (no name-only
      degraded rows)
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` both clean
- [ ] Tag `v1.15.0` is created on the phase commit

**Phase Risks**
- **RISK-04-01:** `Redirect` resolution changes the input-hash set for existing models, so a
  `manifest.json` written before this phase and one written after are not comparable by
  `diff_runs` — every input will appear "changed". Mitigation: the `SCHEMA_VERSION` bump to `1.1`
  marks the boundary; add a note to the CHANGELOG that runs must be re-generated to be diffable
  across the v1.15.0 boundary. `runs/` is git-ignored so no committed artifact is affected.
- **RISK-04-02:** `write_run_meta`'s signature carries `scenarios`/`voltage`/`loading` defaults
  that `reporting/study.py` and `tea.read_run_inputs` both read out of `run_meta.json`. Mitigation:
  `write_run_provenance` forwards all of them unchanged, and `run_meta.json` keeps being written
  with identical content — this phase adds `manifest.json`, it does not remove `run_meta.json`.
- **RISK-04-03:** Touching all ~15 CLI commands in one phase risks a copy-paste error in a
  rarely-tested command (`cli.py` is at 42% coverage). Mitigation: the introspection test in the
  specs above catches an omitted call statically, without needing to execute every command.

### PHASE-05 - Locational hosting-capacity performance and baseline honesty
**Goal**
Stop `exact_hosting_capacity` from re-evaluating the PV-free base case on every candidate size, and
report an infeasible base case as `"baseline_infeasible"` rather than mislabelling it with the
base case's own violation name — which currently reads as "PV causes undervoltage here."

**Tasks**
- [x] TASK-05-01: In `src/dss_grid/hosting_capacity.py`, extract the base-case block currently
      inlined at the top of `_evaluate_bus_pv_detail` (the `Clear`/`Redirect`/`Solve` and the six
      early-return checks that run **before** any PV is placed) into a new private function
      `_evaluate_base_case` (signature below). Its behavior must be byte-identical to the extracted
      block, including the check order: convergence, overvoltage, undervoltage, transformer
      overload, line overload, reverse flow.
- [x] TASK-05-02: Add a keyword-only parameter `base_verdict: str | None = None` to
      `_evaluate_bus_pv_detail`. When it is `None`, call `_evaluate_base_case` per scenario exactly
      as today (preserving current behavior for any caller that does not pass it). When it is
      supplied and is not `"none"`, return the literal string `"baseline_infeasible"` immediately
      without solving. When it is `"none"`, skip the base-case block and go straight to the
      with-PV evaluation.
- [x] TASK-05-03: Thread the same `base_verdict` keyword through `_evaluate_bus_pv` and
      `_coarse_scan` to `_evaluate_bus_pv_detail`.
- [x] TASK-05-04: In `exact_hosting_capacity`, compute the base verdict **once** before the coarse
      scan via `_evaluate_base_case`. If it is not `"none"`, return `lo` immediately (no coarse
      scan, no bisection). Otherwise pass `base_verdict="none"` into the coarse scan and every
      bisection evaluation.
- [x] TASK-05-05: In `_locational_hc_one`, compute the base verdict once and pass it to
      `exact_hosting_capacity` via a new keyword-only parameter
      `base_verdict: str | None = None` on that function. When the base verdict is not `"none"`,
      set `binding_criterion="baseline_infeasible"` on the returned `LocationalHCResult` without
      calling `_evaluate_bus_pv_detail` again.
- [x] TASK-05-06: Remove the unused `dss` parameter from `_coarse_scan` (it is accepted and never
      read; the function calls `_load_dss()` internally). Update its single call site in
      `exact_hosting_capacity`. Leave `exact_hosting_capacity`'s own `dss` parameter in place for
      signature compatibility, but add a docstring line stating plainly that `opendssdirect` is a
      process-global singleton, that `_load_dss()` returns that module rather than a new engine,
      and that isolation across buses comes from `ProcessPoolExecutor` in
      `locational_hosting_capacity`.
- [x] TASK-05-07: In `src/dss_grid/reporting/study.py`, ensure the locational-HC table renders the
      `baseline_infeasible` binding value without special-casing (it is a plain string in the
      `Binding_criterion` CSV column). Add one sentence to the locational section's prose when any
      row carries that value: `One or more buses report 'baseline_infeasible': the feeder already
      violates a criterion with no PV present, so no hosting capacity can be attributed to PV at
      those buses.`
- [x] TASK-05-08: Create `tests/test_locational_baseline.py` implementing the Test Specs below,
      including a solve-count instrumentation test that proves the redundant work is gone.
- [x] TASK-05-09: Bump to `1.16.0`; add a `## [1.16.0]` CHANGELOG section under `### Changed`
      recording the new `baseline_infeasible` binding-criterion value (a value consumers of
      `locational_hca.csv` may not have seen before) and under `### Performance` the measured
      before/after runtime of `dss-grid hca-map` on the bundled mini feeder.

**File Changes**
- `src/dss_grid/hosting_capacity.py` (modify): add `_evaluate_base_case`; add the `base_verdict`
  keyword to `_evaluate_bus_pv_detail`, `_evaluate_bus_pv`, `_coarse_scan`, and
  `exact_hosting_capacity`; short-circuit in `exact_hosting_capacity` and `_locational_hc_one`;
  drop `_coarse_scan`'s unused `dss` parameter. Leave `sweep`, `protection_report`,
  `stochastic_hosting_capacity`, `load_sweep`, and the comparison helpers untouched.
- `src/dss_grid/reporting/study.py` (modify): the locational-section prose sentence only.
- `tests/test_locational_baseline.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): version `1.16.0`.

**Function Signatures**
- `_evaluate_base_case(dss: Any, master_file: Path, scenarios: list[dict[str, Any]] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0) -> str`
  — the first criterion violated by the feeder with **no** PV placed, across all scenarios, as one
  of `"no_convergence"`, `"overvoltage"`, `"undervoltage"`, `"xfmr_overload"`, `"line_overload"`,
  `"reverse_flow"`, or `"none"`.
- `_evaluate_bus_pv_detail(dss: Any, master_file: Path, bus: str, kva: float, kv: float, phases: int, scenarios: list[dict[str, Any]] | None = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0, voltage_step_pct: float = 0.03, *, base_verdict: str | None = None) -> str`
  — unchanged return vocabulary plus the new `"baseline_infeasible"` value.
- `_coarse_scan(master_file: Path, bus: str, kv: float, phases: int, hi: float, scenarios: list[dict[str, Any]] | None = None, n_steps: int = 5, *, base_verdict: str | None = None) -> list[bool]`
  — the `dss` parameter is removed; otherwise unchanged.
- `exact_hosting_capacity(master_file: Path, bus: str, kv: float, phases: int, *, lo: float = 0.0, hi: float = 10000.0, tol_kva: float = 1.0, scenarios: list[dict[str, Any]] | None = None, dss: Any | None = None, base_verdict: str | None = None) -> float`
  — returns `lo` immediately when the base case is infeasible.

**Test Specs**
- `_evaluate_base_case(_load_dss(), Path("tests/fixtures/mini/Master.dss"))` → `"none"` (the
  bundled mini feeder is clean at its base case; if this assertion fails, the fixture changed and
  the whole phase's premise must be re-checked)
- Equivalence guard: `exact_hosting_capacity(Path("tests/fixtures/mini/Master.dss"), <a load bus>,
  <its kv>, <its phases>, hi=500.0, tol_kva=25.0)` returns the same value with and without the
  hoisting (capture the pre-change value as a literal in the test and assert it; mark `slow`)
- Infeasible baseline: monkeypatch `_evaluate_base_case` to return `"undervoltage"`, then
  `exact_hosting_capacity(..., hi=500.0)` → `0.0`, and `_evaluate_bus_pv_detail(...,
  base_verdict="undervoltage")` → `"baseline_infeasible"`
- Redundancy proof: monkeypatch `dss_grid.solver._command` with a counting wrapper, run
  `exact_hosting_capacity(Path("tests/fixtures/mini/Master.dss"), <bus>, <kv>, <phases>,
  hi=100.0, tol_kva=50.0)`, and assert the number of `"Solve"` commands issued is **strictly less
  than** the count recorded before this phase (capture that pre-change count as a literal in the
  test with a comment naming the commit it was measured at; mark `slow`)
- `_coarse_scan` no longer accepts a `dss` argument:
  `"dss" not in inspect.signature(_coarse_scan).parameters`
- `locational_hosting_capacity` on the mini feeder returns no result whose `binding_criterion` is
  `"baseline_infeasible"` (the fixture's base case is clean), and every result's
  `binding_criterion` is one of the documented vocabulary strings (mark `slow`)

**Dependencies**
- PHASE-02 (`binding_criterion` vocabulary is settled first; note that `"baseline_infeasible"` and
  `"no_convergence"` belong to the *locational* vocabulary and are deliberately **not** entries in
  the `CRITERIA` registry, which describes sweep criteria — record this distinction in
  `criteria.py`'s module docstring).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → all pass
- [ ] The redundancy-proof test passes, demonstrating a strictly lower solve count
- [ ] `time PYTHONPATH= uv run dss-grid hca-map tests/fixtures --output-dir <tmp>` completes faster
      than the same command measured on the PHASE-04 commit; both numbers recorded in the CHANGELOG
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` both clean
- [ ] Tag `v1.16.0` is created on the phase commit

**Phase Risks**
- **RISK-05-01:** The base case is invariant per `(feeder, scenario set, bounds)` but **not** per
  `voltage_step_pct` — the flicker check runs only in the with-PV branch, so hoisting is safe.
  Mitigation: the equivalence guard test asserts an identical HC value before and after; do not
  extend the hoist to cover the flicker evaluation.
- **RISK-05-02:** `_locational_hc_one` is a `ProcessPoolExecutor` worker and must remain
  picklable for the `spawn` start method used on Windows and macOS. Mitigation: pass
  `base_verdict` as a plain `str` inside the existing args tuple; do not introduce a closure,
  a lambda, or a shared object.
- **RISK-05-03:** Removing `_coarse_scan`'s `dss` parameter is a signature change to a private
  function. Mitigation: `grep -rn "_coarse_scan" src tests` before landing and update every call
  site; the name is underscore-prefixed and not in any `__all__`.

### PHASE-06 - CI, release, and MCP surface hardening
**Goal**
Make the pipeline enforce what the previous five phases established: coverage cannot silently fall,
dependencies are scanned, the platform that motivated `.gitattributes` is actually tested, a tag
cannot publish an untested commit, and the MCP server — the surface other people's agent hosts run
— confines paths and does not block its own event loop.

**Tasks**
- [x] TASK-06-01: In `.github/workflows/ci.yml`, change the `test` job's `runs-on` to a matrix
      including both `ubuntu-latest` and `windows-latest`, keeping the existing `python-version`
      matrix of `["3.11", "3.12"]`. Add `fail-fast: false` so a Windows-only failure still reports
      the Linux result.
- [x] TASK-06-02: In the same job, change the pytest step to
      `pytest -q --cov=dss_grid --cov-report=term-missing --cov-fail-under=80`. The floor is `80`
      because that is the measured `TOTAL` at v1.11.0, rounded down to the nearest multiple of 5.
      Do **not** raise the floor above whatever the suite measures at the time this phase runs; if
      the preceding phases moved coverage upward, re-measure and round down again.
- [x] TASK-06-03: Add `--extra tea` to the `test-locked` job's `uv sync` line so the
      `[tea]`-gated code paths are installed in at least one CI job.
- [x] TASK-06-04: Create `.github/dependabot.yml` with two `package-ecosystem` entries —
      `pip` (directory `/`, weekly schedule) and `github-actions` (directory `/`, weekly schedule).
- [x] TASK-06-05: Add a `security` job to `.github/workflows/ci.yml` running
      `uvx pip-audit --strict --progress-spinner=off` after a `uv sync --frozen --extra dev`.
      Set `continue-on-error: true` on the audit step so a newly-published advisory in a transitive
      dependency does not block unrelated pull requests; the job's purpose is visibility.
- [x] TASK-06-06: In `.github/workflows/release.yml`, add a `test` job (checkout, Python 3.12,
      `pip install -e ".[dev,report]"`, `ruff check src tests`, `mypy`, `pytest -q`) and add
      `needs: test` to the existing `release` job so a tag cannot publish artifacts from a commit
      that does not pass CI.
- [x] TASK-06-07: In `src/dss_grid/cli.py`, add a `--root` option to the `mcp` command
      (`root: Path | None = typer.Option(None, "--root", help="Confine every tool's file access to
      this directory tree")`) and forward it to `serve_stdio`.
- [x] TASK-06-08: In `src/dss_grid/mcp_server.py`, add `root: Path | None = None` parameters to
      `build_server` and `serve_stdio`. When `root` is not `None`, resolve it and, in
      `handle_call_tool`, reject any argument value that is a string parsing to a path escaping
      that tree — check with `Path(value).resolve().is_relative_to(root.resolve())` for every
      argument whose key ends in `_file`, `_dir`, or equals `root`/`partner_dir`/`poc` is excluded
      (`poc` is a bus name, not a path — check only keys ending in `_file` or `_dir`). On rejection
      return the existing error shape: `[types.TextContent(type="text", text=json.dumps({"error":
      "..."}))]`. Document in the `dss-grid mcp` help text and in the README's MCP section that
      solving a supplied model executes the OpenDSS script it contains, so models from untrusted
      sources should be treated as untrusted input.
- [x] TASK-06-09: In the same file, wrap the synchronous `reg.call(...)` in
      `await asyncio.to_thread(reg.call, name, **(arguments or {}))` so a long tool such as
      `locational_hc_map` does not block the event loop. Keep the existing broad `except Exception`
      error-surfacing behavior.
- [x] TASK-06-10: Add `"ARG"` to `[tool.ruff.lint] select` in `pyproject.toml`, then run
      `PYTHONPATH= uv run ruff check src tests` and resolve every new finding by either deleting
      the unused parameter or adding an inline `# noqa: ARG001` (or `ARG002` for methods) with a
      trailing comment naming the reason — the dependency-injection seams such as
      `dss: Any | None = None` are the expected legitimate suppressions. Add
      `[tool.ruff.lint.per-file-ignores]` with `"tests/*" = ["ARG001"]` so pytest fixtures
      requested for their side effects do not need per-line suppressions.
- [x] TASK-06-11: Update `plans/2026-07-20-next-level-credibility-distribution-plan.md`: change its
      title, `## Objective`, and `## Phase Summary` version references from v1.12.0–v1.17.0 to
      v1.18.0–v1.23.0, and add a line under its front-matter `status:` field reading
      `superseded-sequencing: this plan's phases follow
      plans/2026-07-25-criteria-integrity-provenance-consolidation-plan.md; its PHASE-03 (CI
      coverage gate + dependency scanning) is fully absorbed by that plan's PHASE-06 and should be
      dropped.` Also `git add` both previously-untracked 2026-07-20 files so they are versioned.
- [x] TASK-06-12: Bump to `1.17.0`; add a `## [1.17.0]` CHANGELOG section. Update
      `activeContext.md`'s "Current state" section to describe v1.12.0–v1.17.0 and add a
      "Scope decisions" bullet recording the `CACHE_SCHEMA` bump rule and the ASM-003 status-string
      wording.

**File Changes**
- `.github/workflows/ci.yml` (modify): OS matrix, coverage flags, `--extra tea`, new `security` job.
- `.github/workflows/release.yml` (modify): new `test` job plus `needs: test` on `release`.
- `.github/dependabot.yml` (create): pip and github-actions ecosystems, weekly.
- `src/dss_grid/cli.py` (modify): the `mcp` command's `--root` option only.
- `src/dss_grid/mcp_server.py` (modify): `root` parameters, path confinement, `asyncio.to_thread`.
- `pyproject.toml` (modify): ruff `ARG` rule, `per-file-ignores`, version `1.17.0`.
- `README.md` (modify): the MCP section gains the `--root` flag and the untrusted-model note.
- `plans/2026-07-20-next-level-credibility-distribution-plan.md` (modify): version renumbering and
  the sequencing note.
- `src/dss_grid/__init__.py`, `CHANGELOG.md`, `activeContext.md` (modify).

**Function Signatures**
- `build_server(registry: ToolRegistry | None = None, root: Path | None = None) -> Server`
  — an MCP server whose tool handler rejects path arguments escaping `root` when `root` is given.
- `serve_stdio(registry: ToolRegistry | None = None, root: Path | None = None) -> None`
  — blocks serving over stdio until disconnect.

**Test Specs**
- Path confinement, accept: with `root=tmp_path`, calling the server's tool handler with
  `{"master_file": str(tmp_path/"m"/"Master.dss"), "output_dir": str(tmp_path/"out")}` does **not**
  return an error payload for the confinement reason (it may still fail for a missing file — assert
  the returned JSON's `error` value, if present, does not contain `outside the permitted root`)
- Path confinement, reject: with `root=tmp_path`, an argument
  `{"output_dir": str(tmp_path.parent/"escape")}` → the returned JSON has an `error` key whose
  value contains `outside the permitted root`
- No confinement when `root is None`: the same escaping argument is accepted (behavior unchanged
  from v1.11.0)
- Non-path arguments are never confinement-checked: `{"poc": "bus1", "n_trials": 5}` passes
  through untouched
- The existing `tests/test_mcp_server.py` tests pass **unmodified**
- `[c.key for c in ...]`-style registry tests from PHASE-02 still pass (no interaction, asserted as
  a full-suite run)

**Dependencies**
- PHASE-04 (the coverage floor and the release gate should sit on the final code shape; the MCP
  changes are independent but are batched here to keep one release per phase).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q --cov=dss_grid --cov-fail-under=80` → passes
- [ ] `PYTHONPATH= uv run ruff check src tests` → `All checks passed!` with `ARG` enabled
- [ ] `PYTHONPATH= uv run mypy` → `Success: no issues found`
- [ ] `.github/dependabot.yml` exists and is valid YAML
      (`PYTHONPATH= uv run python -c "import yaml,pathlib; yaml.safe_load(pathlib.Path('.github/dependabot.yml').read_text())"`
      exits 0)
- [ ] `grep -n "needs: test" .github/workflows/release.yml` → one match
- [ ] `grep -n "windows-latest" .github/workflows/ci.yml` → at least one match
- [ ] `git status --porcelain plans/` → no untracked files remain under `plans/`
- [ ] Tag `v1.17.0` is created on the phase commit

**Phase Risks**
- **RISK-06-01:** The Windows CI job may surface pre-existing platform failures unrelated to this
  plan (path separators in test assertions, `ProcessPoolExecutor` spawn semantics, OpenDSS wheel
  availability). Mitigation: run the full suite on Windows locally *before* adding the job; if a
  pre-existing failure is found, fix it in this phase and record it in the CHANGELOG under
  `### Fixed`. If a failure proves to be an OpenDSS wheel limitation rather than a repo bug, mark
  the affected test `@pytest.mark.skipif(sys.platform == "win32", reason="<specific reason>")`
  with the reason spelled out — never a bare skip.
- **RISK-06-02:** `--cov-fail-under=80` will fail the build if any earlier phase's new code is
  under-tested. Mitigation: measure with
  `PYTHONPATH= uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing` before adding
  the flag, and if the number dropped below 80, add tests for the specific uncovered lines rather
  than lowering the floor.
- **RISK-06-03:** `Path.is_relative_to` requires both paths to be resolved; on Windows a path on a
  different drive raises `ValueError` in some Python versions rather than returning `False`.
  Mitigation: wrap the check in `try/except (ValueError, OSError)` and treat any exception as a
  rejection.

## Gotchas
- **`PYTHONPATH` shadowing.** A globally-set `PYTHONPATH` breaks pytest collection on Windows by
  shadowing `pydantic_core`. Every command in this plan is prefixed with `PYTHONPATH= ` for that
  reason. In PowerShell use `$env:PYTHONPATH=''; ` instead.
- **Two version strings.** `pyproject.toml` and `src/dss_grid/__init__.py` must be bumped together
  in every phase; `write_manifest` reads `__version__`, so a mismatch produces manifests that
  disagree with the package metadata.
- **`reporter.py` is a façade with an explicit `__all__`** that re-exports private helpers
  (`_binding_from_rows`, `_count_col`, `_count_rev`, `_narrative`, `_read_run_csvs`,
  `_study_executive_summary`, and every `_fig_*`). Tests import these from `dss_grid.reporter`.
  Renaming any of them in `reporting/` without updating the façade breaks imports at collection
  time, not at call time.
- **CSV column order is load-bearing.** `hosting_capacity.csv` has `"Losses violations"` as its
  15th and final column, after `"Converged"`, because it was appended in v1.10.0. Do not normalise
  it while refactoring (CON-003).
- **Percent conventions differ by field.** `losses_max_increase_pct`, `protection_margin_pct`, and
  every penetration level are whole-number percentages (`5.0` means 5%). `voltage_step_pct` is a
  **per-unit step**, default `0.03`, meaning a 3% voltage change — despite the `_pct` suffix. Do
  not "fix" one to match the other.
- **`total_violations` deliberately excludes reverse flow.** ICA-SG counts every criterion except
  reverse flow; ICA-OF adds it. The registry encodes this as `in_sg_envelope=False` for
  `reverse_flow` only. Do not add a second boolean for it.
- **`_load_dss()` returns the `opendssdirect` module, not a new engine.** Code that reads as if it
  creates fresh engines (`dss_inner = _load_dss()`, `d = _load_dss()`) is operating on one global
  circuit. Parallelism comes exclusively from `ProcessPoolExecutor`.
- **Fault studies must run in place mid-sweep.** `sweep()` calls
  `solver.fault_study_in_place(dss)` *before* the flicker block zeroes PV irradiance, so the
  protection criterion sees DER fault contribution. Do not reorder those two blocks.
- **`check_fingerprint` iterates the stored keys, not the current ones.** Adding a metric field is
  backward compatible with committed fingerprints; removing or renaming one is not.
- **The partner tree `ref/` is absent in CI.** Any test that needs it must be guarded with
  `@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")`, matching
  the existing pattern in `tests/test_phase1_snapshot.py` and `tests/test_validation.py`.
- **Optional extras gate several test modules** via `pytest.importorskip` at module scope
  (`pptx`, `mcp`, `plotly`, `kaleido`, `pandapower`, `opendssdirect`). A locally-passing suite may
  be skipping modules a CI job runs; check the `-ra` summary lines for skip reasons rather than
  trusting the pass count.
- **`runs/` is git-ignored.** No run artifact is a committed golden. The only committed result
  goldens are the two fingerprint JSON files and the literals in
  `tests/test_golden_mini_feeder.py`.
- **`typer` maps underscores to dashes.** The function `smart_inverter` becomes the command
  `dss-grid smart-inverter`; `hca_map` becomes `dss-grid hca-map`. Introspection tests must use
  the Python function names, shell commands the dashed names.
- **Lazy imports inside function bodies are a convention, not an accident** — they keep
  `import dss_grid` working without the OpenDSS engine and keep the CLI's startup fast. Follow it
  in every new CLI command body and `studies.py` function.

## Verification Strategy
- **TEST-001:** `PYTHONPATH= uv run python -m pytest -q` → `N passed` with zero failures and zero
  errors, at every phase boundary.
- **TEST-002:** `PYTHONPATH= uv run ruff check src tests` → `All checks passed!`
- **TEST-003:** `PYTHONPATH= uv run mypy` → `Success: no issues found in N source files`
- **TEST-004:** `PYTHONPATH= uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing`
  → `TOTAL` coverage is at least `80%` after PHASE-06.
- **TEST-005 (PHASE-01, the defect this plan opens with):**
  ```sh
  mkdir -p /tmp/dssgrid-check && PYTHONPATH= uv run python - <<'PY'
  from pathlib import Path
  import pandas as pd
  from dss_grid.solver import analyze_snapshot
  from dss_grid.reporter import write_snapshot_csvs
  from dss_grid.validation import validate
  out = Path("/tmp/dssgrid-check")
  a = analyze_snapshot(Path("tests/fixtures/mini/Master.dss"))
  write_snapshot_csvs(out / "computed", a)
  partner = out / "partner"; partner.mkdir(parents=True, exist_ok=True)
  for f in (out / "computed").glob("*.csv"):
      df = pd.read_csv(f)
      for col in ("Bus", "Name"):
          if col in df.columns:
              df[col] = df[col].astype(str) + "_XX"
      df.to_csv(partner / f.name, index=False)
  r = validate(Path("tests/fixtures/mini/Master.dss"), partner, out / "result")
  print("passed:", r["passed"], "n_buses:", r["metrics"]["n_buses"])
  PY
  ```
  → prints `passed: False n_buses: 0`. Before PHASE-01 this prints `passed: True n_buses: 0`.
- **TEST-006 (PHASE-02, the losses defect):**
  ```sh
  PYTHONPATH= uv run python -c "
  from dss_grid.hosting_capacity import HCSample, binding_criterion, hosting_capacity_sg
  s0 = HCSample(0.0,'peak',0,0,0,0,False,1.0,1.0,True)
  s1 = HCSample(100.0,'peak',0,0,0,0,False,1.0,1.0,True,n_losses_violations=1)
  print(hosting_capacity_sg([s0,s1]), binding_criterion([s0,s1]))"
  ```
  → prints `0.0 losses`. Before PHASE-02 this prints `100.0 none`.
- **TEST-007 (PHASE-03, the payback defect):**
  ```sh
  PYTHONPATH= uv run python -c "
  from dss_grid.tea import simple_payback
  print(round(simple_payback([-100,60,60]),4), round(simple_payback([-100,10,100]),4))"
  ```
  → prints `1.6667 1.9`. Before PHASE-03 this prints `1.3333 1.1`.
- **TEST-008 (PHASE-03, report wording):**
  ```sh
  grep -rn "rating unknown" src/ ; echo "exit=$?"
  ```
  → prints `exit=1` (grep found nothing).
- **TEST-009 (PHASE-04, universal provenance):**
  ```sh
  rm -rf /tmp/dssgrid-runs && \
  PYTHONPATH= uv run dss-grid solve tests/fixtures/mini/Master.dss --output-dir /tmp/dssgrid-runs/a && \
  PYTHONPATH= uv run dss-grid hca tests/fixtures/mini/Master.dss --output-dir /tmp/dssgrid-runs/b && \
  ls /tmp/dssgrid-runs/a/manifest.json /tmp/dssgrid-runs/b/manifest.json && \
  PYTHONPATH= uv run dss-grid runs list /tmp/dssgrid-runs
  ```
  → both manifest files exist and `runs list` shows two rows each carrying a command name (no
  name-only degraded row).
- **TEST-010 (PHASE-04, redirect-aware hashing):**
  ```sh
  PYTHONPATH= uv run python -c "
  from pathlib import Path
  from dss_grid.results import collect_input_files
  print(len(collect_input_files(Path('tests/fixtures/mini/Master.dss'))))"
  ```
  → prints a count greater than or equal to the number of `.dss` files in
  `tests/fixtures/mini/`; run `ls tests/fixtures/mini/*.dss | wc -l` to compare.
- **TEST-011 (PHASE-05, performance):** record wall-clock before and after with
  ```sh
  time PYTHONPATH= uv run dss-grid hca-map tests/fixtures --output-dir /tmp/dssgrid-hcamap
  ```
  → the post-PHASE-05 elapsed time is lower than the pre-PHASE-05 time on the same machine; both
  figures are recorded in the `## [1.16.0]` CHANGELOG entry.
- **TEST-012 (PHASE-06, release gate):**
  ```sh
  PYTHONPATH= uv run python -c "
  import yaml, pathlib
  wf = yaml.safe_load(pathlib.Path('.github/workflows/release.yml').read_text())
  print(wf['jobs']['release'].get('needs'))"
  ```
  → prints `test`.
- **MANUAL-001:** After PHASE-03, generate a study report on the bundled mini feeder
  (`PYTHONPATH= uv run dss-grid study examples/study.yaml`) and read
  `runs/study-mini/STUDY_REPORT.md` end to end. Confirm section 4 "Assumptions" lists both an
  interrupting-ratings status and a losses-criterion status, that section 5's criteria table shows
  the configured state rather than a generic phrase, that section 6 now contains Protection and
  Losses subsections, and that the Limitations list no longer claims unknown ratings are flagged.
- **MANUAL-002:** After PHASE-04, delete `runs/.solve-cache`, run
  `PYTHONPATH= uv run dss-grid stochastic tests/fixtures/mini/Master.dss --n-trials 5 --seed 0`
  twice, and confirm the second invocation is faster (cache hits) and produces identical
  P10/P50/P90 values — proving the salt did not break memoisation, only invalidated the old
  namespace.
- **MANUAL-003:** After PHASE-06, open the GitHub Actions run for the phase commit and confirm four
  jobs report: `test` (four cells: ubuntu/windows × 3.11/3.12), `test-locked`, `docs`, `security`.
- **OBS-001:** After PHASE-04, `manifest.json` gains a `git_dirty` boolean. Spot-check that a run
  produced from a modified working tree records `"git_dirty": true` — this is the field that stops
  a manifest from over-claiming reproducibility.

## Risks and Alternatives
- **RISK-001:** This plan changes numbers that appear in client-facing outputs — ICA-SG hosting
  capacity when the losses criterion is enabled, the binding-criterion name, and every payback
  year. **Mitigation:** each change is isolated to its own tagged release with a CHANGELOG entry
  carrying a worked before/after example, so a reader comparing two reports can attribute any
  movement precisely. No default-configured run changes, because the losses criterion is off by
  default.
- **RISK-002:** Six sequential releases is a long chain, and a defect introduced early compounds.
  **Mitigation:** every phase ends at a green full suite, clean ruff, clean mypy, and a tag, so any
  phase can be reverted independently. Phases 01, 04, and 06 have no behavioral coupling to each
  other; only 02→03 and 02→05 are true dependencies.
- **RISK-003:** `cli.py` sits at 42% coverage and PHASE-04 touches roughly fifteen of its commands.
  **Mitigation:** the introspection test specified in PHASE-04 catches an omitted provenance call
  statically without executing every command, and TEST-009 exercises two commands end to end.
- **RISK-004:** The `plans/2026-07-20-...` renumbering in PHASE-06 could be missed, leaving two
  plans claiming the same version numbers. **Mitigation:** it is an explicit exit criterion
  (`git status --porcelain plans/` must be clean), and the renumbering task names the exact
  sections to edit.
- **ALT-001:** Patch the five defects individually without building the criteria registry.
  Rejected: three of the five are the *same* defect expressed in different copies of the criteria
  set, and the duplication would remain to re-create them on the next criterion. The registry costs
  roughly the same as the five separate patches and removes the mechanism.
- **ALT-002:** Split `hosting_capacity.py` into a subpackage first (as
  `plans/2026-07-20-next-level-credibility-distribution-plan.md` PHASE-04 proposes), then add the
  registry. Rejected: the criteria definition is currently smeared across `hosting_capacity.py`,
  `runs_registry.py`, and `reporting/study.py`, so splitting first hardens that smear into package
  boundaries. Registry first gives the later split an obvious seam.
- **ALT-003:** Key `SolveCache` on `dss_grid.__version__` rather than an explicit `CACHE_SCHEMA`
  constant. Rejected per ASM-004: it would discard the entire cache on every patch release even
  when no check semantics moved, which penalises exactly the Monte-Carlo workload the cache exists
  to accelerate.
- **ALT-004:** Make `n_buses == 0` a warning rather than a failure in PHASE-01. Rejected: the
  command's contract is a pass/fail replication claim with a non-zero exit code, and a validation
  that compared nothing has not demonstrated agreement. A warning on a green exit code is exactly
  the false confidence being removed.

## Suggested Next Step
Execute PHASE-01. Begin by reproducing the defect with TEST-005 on the current commit and
confirming it prints `passed: True n_buses: 0` — that failing reproduction is the red test the
phase turns green. Each phase's exit criteria are verifiable before the next begins.
