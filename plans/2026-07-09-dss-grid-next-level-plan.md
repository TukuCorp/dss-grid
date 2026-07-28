---
title: "dss-grid Next Level — Foundation-First Hardening"
date: "2026-07-09"
status: "complete — all five phases shipped through v1.0.0: green suite + golden regression + uv.lock, reporting/ subpackage behind the reporter façade, studies.py, StudyConfig + `dss-grid study`, second example feeder and CHANGELOG (commits 82e9e66, 8023189, 2837f46, c56379c)."
request: "Multi-phase plan to take dss-grid to the next level via the Foundation-first (A→B→C) roadmap: health & reproducibility, reporting refactor, thin CLI, unified study driver, generalization/packaging."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-09-dss-grid-next-level-brainstorm.md"
---

# Plan: dss-grid Next Level — Foundation-First Hardening

## Objective
Take `dss-grid` from a plan-driven, feature-rich but debt-laden analysis codebase to a
product-grade, reproducible, releasable tool. Restore a green test suite and lock
reproducibility (Phase 1), pay down the largest structural debt by decomposing the
1,598-line `reporter.py` behind a stable API (Phase 2), then thin the CLI, add a unified
config-driven study driver, and generalize/package for reuse (Phases 3–5). Foundation
before flash: nothing new is built until the suite is green and the worst module is split.

## Context Snapshot
- **Current state:** `main` @ `41b8f3b`. 165 tests, but the suite is RED — one stale test
  (`tests/test_plan4_phase2_private_wire.py::test_build_private_wire_far_raises_not_implemented`)
  asserts the far case raises `NotImplementedError`, though the far case was implemented in
  commit `b3a6455`. No dependency lockfile. `reporter.py` is a 1,598-line god-module. CLI
  embeds orchestration logic. Model IDs in `agent.py` are stale (`claude-sonnet-4-6`).
- **Desired state:** Green suite (`165 passed`), committed `uv.lock`, a golden end-to-end
  regression on the bundled mini feeder, refreshed model IDs centralized in one constant,
  a README Quick Start listing all 13 CLI commands, and `reporter.py` decomposed into a
  `reporting/` subpackage with `dss_grid.reporter` preserved as a re-export façade (zero
  behavior change, guarded by the golden test).
- **Key repo surfaces:** `src/dss_grid/{reporter.py,agent.py,cli.py,private_wire.py}`,
  `tests/test_plan4_phase2_private_wire.py`, `tests/fixtures/mini/Master.dss`, `README.md`,
  `pyproject.toml`, `.github/workflows/ci.yml`.
- **Out of scope (this plan file covers all 5 phases, but the immediate execution target is
  Phases 1–2):** no new analysis physics; no live REopt calls (fixture replay stays);
  no change to numeric check thresholds; no packaging/publish to PyPI in Phases 1–2.

## Environment & Conventions
- **Stack:** Python 3.11–3.12 (OpenDSS wheels do not cover 3.14). uv-managed virtualenv at
  `.venv` (created from a uv-managed CPython 3.12). Libraries: `opendssdirect.py`,
  `pandapower`, `numpy`, `pandas`, `scipy`, `networkx`, `matplotlib`, `pydantic>=2`,
  `typer`, `rich`, `pyyaml`; optional extras `[report]` (plotly, kaleido, jinja2),
  `[agent]` (anthropic, openai, instructor), `[tea]` (httpx), `[dev]` (pytest, pytest-cov,
  ruff, mypy).
- **Setup:** `uv sync --extra dev --extra report` (creates/updates `.venv` and, on first
  run, writes `uv.lock`). If `uv` is unavailable: `pip install -e ".[dev,report]"` in a
  3.11/3.12 venv.
- **Build / Run:** Console entry point is `dss-grid` (maps to `dss_grid.cli:app`). Run a
  command with `uv run dss-grid <subcommand> ...`.
- **Test:** Full suite: `uv run python -m pytest -q`. Single test:
  `uv run python -m pytest -q tests/test_plan4_phase2_private_wire.py::test_build_private_wire_far_dispatches_far_builder`.
  Lint: `uv run ruff check src tests`. Types: `uv run mypy`.
  - **CRITICAL ENV TRAP:** On this Windows host a global `PYTHONPATH` (pointing at an
    unrelated `hermes-agent` site-packages) shadows `pydantic_core` and breaks collection.
    Always clear it for the run: prefix every command with `PYTHONPATH=` in bash, e.g.
    `PYTHONPATH= uv run python -m pytest -q`. In PowerShell use
    `$env:PYTHONPATH=''; uv run python -m pytest -q`. CI (Linux, GitHub Actions) is not
    affected and uses `pip install -e ".[dev,report]"` then `ruff`/`mypy`/`pytest -q`.
  - The full suite runs a real OpenDSS solve many times and takes ~170 s. Budget for it.
- **Conventions & traps:** ruff line length 100, rule set `E,F,I,B,UP,RUF`. mypy runs over
  `src` only (`files = ["src"]`), `ignore_missing_imports=false` with per-module overrides
  for untyped scientific libs. `from __future__ import annotations` at the top of every
  module. Tests import some **private** reporter symbols directly (see Gotchas) — the
  refactor must keep them importable. Currency in TEA is USD with VND tariffs; FX default
  25,000 VND/USD. Voltage p.u. bounds default 1.05/0.95.
- **Repo map:**
  - `src/dss_grid/` — library + CLI. `cli.py` (Typer, 13 commands), `reporter.py`
    (CSV/Plotly/PNG/markdown/study — the refactor target), `hosting_capacity.py`,
    `solver.py`, `checks.py`, `private_wire.py`, `tea.py`, `reopt_client.py`,
    `crosscheck.py`, `discover.py`, `config.py`, `agent.py`, `data/tea_defaults.yaml`,
    `templates/report.md.j2`.
  - `tests/` — per-phase unit tests + `fixtures/mini/Master.dss` (synthetic feeder so CI
    needs no partner data) + `fixtures/reopt/*.json` (REopt replay fixtures).
  - `reports/` — per-phase HTML/markdown reports (this plan adds Phase 1 & 2 reports here).
  - `.hermes/plans/` — this plan.
  - `.github/workflows/ci.yml` — ruff + mypy + pytest on 3.11 and 3.12.

## Research Inputs
- From `research/2026-07-09-dss-grid-next-level-brainstorm.md`:
  - The suite is RED on `main`: the far-case private-wire test still expects
    `NotImplementedError`, but `build_private_wire(..., scenario="far")` now dispatches to
    `_build_far_private_wire` (`src/dss_grid/private_wire.py:166`). Local run: 164 passed, 1
    failed. Fixing this is the single highest-trust first action.
  - No `uv.lock` committed; the working env only runs via `PYTHONPATH= uv run` because a
    host `PYTHONPATH` shadows `pydantic_core`. Reproducibility must be locked and documented.
  - `reporter.py` (1,598 lines) is the clearest structural smell: it mixes CSV writers, ~20
    `_fig_*` Plotly builders, PNG export, markdown narrative, and the full study report.
    Split into a `reporting/` subpackage.
  - The agent registry exposes only 4 tools and uses the legacy single-number
    `hosting_capacity(samples)`; model IDs are stale (`claude-sonnet-4-6`, `gpt-4o-mini`).
  - Config models exist but are half-connected; the CLI hard-codes scenarios and
    `Set Voltagebases=[22, 0.4]`. Unified `study.yaml` driver is the flagship later leap.
  - Chosen direction: **Foundation-first (A→B→C)** — Phases 1–2 are the safe, foundational
    ones and must be especially concrete.

## Assumptions and Constraints
- **DEC-001:** Roadmap is Foundation-first (A→B→C), fixed by the brainstorm decision.
- **DEC-002:** The far-case private-wire behavior is CORRECT as implemented; the *test* is
  stale and must be updated to match the implementation (not the reverse).
- **ASM-001:** The replacement for the stale model ID `claude-sonnet-4-6` is the current
  Sonnet generation. — **BINDING DEFAULT:** use `claude-sonnet-5` as the default Anthropic
  model, defined once as a module-level constant `DEFAULT_ANTHROPIC_MODEL` in
  `src/dss_grid/agent.py`, still overridable via the `DSS_GRID_MODEL` environment variable.
  Leave the OpenAI-compatible default as `gpt-4o-mini` but likewise centralize it as
  `DEFAULT_OPENAI_MODEL`.
- **ASM-002:** Golden end-to-end regression scope. — **BINDING DEFAULT:** the golden test
  runs `analyze_snapshot(tests/fixtures/mini/Master.dss)` + a small HCA sweep
  `[0, 50, 100]` and asserts stable, rounded scalar outputs (converged flag, violation
  counts, and hosting-capacity value) against literals embedded in the test, with p.u.
  voltages compared at 3-decimal rounding to absorb solver noise. It does NOT snapshot full
  CSV/HTML byte-for-byte (too brittle).
- **ASM-003:** `uv.lock` generation. — **BINDING DEFAULT:** generate with
  `PYTHONPATH= uv lock` at repo root and commit the resulting `uv.lock`. If `uv lock`
  cannot resolve in the sandbox, fall back to committing `uv sync`'s lock; if neither works,
  record the blocker in the phase report and skip only the lockfile task (all other Phase 1
  tasks still apply).
- **ASM-004:** Reporting subpackage layout. — **BINDING DEFAULT:** create
  `src/dss_grid/reporting/` with `__init__.py`, `csv.py`, `figures.py`, `narrative.py`,
  `study.py`, `meta.py`; move code by responsibility; keep `src/dss_grid/reporter.py` as a
  thin façade that `from dss_grid.reporting import *`-style re-exports every symbol other
  modules and tests currently import (see Gotchas for the exact list).
- **CON-001:** No behavior change in Phase 2 — the Phase 1 golden test plus the existing
  suite must pass identically before and after the refactor.
- **CON-002:** `dss_grid.reporter` must remain importable with the same public AND
  currently-imported private names; several tests import
  `_binding_from_rows`, `_narrative`, `_fig_hc_map`, `CRITERIA_CITATIONS` from it.
- **CON-003:** mypy runs over `src` only; every new module must type-check clean under the
  existing overrides (no new `ignore_missing_imports` entries unless a genuinely new untyped
  import is introduced — none is expected).

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Green suite + locked, documented reproducibility + golden regression + fresh model IDs + README refresh | None | Passing `pytest`; `uv.lock`; new golden test; `agent.py` model constants; README Quick Start; `reports/2026-07-09-phase-1-health.html` |
| PHASE-02 | Decompose `reporter.py` into a `reporting/` subpackage behind a stable façade, zero behavior change | PHASE-01 | `src/dss_grid/reporting/*`; `reporter.py` façade; unchanged green suite; `reports/2026-07-09-phase-2-reporting-refactor.html` |
| PHASE-03 | Thin the CLI; move `tea`/`private_wire` orchestration into library `run_*_study` functions | PHASE-02 | `src/dss_grid/studies.py`; slimmer `cli.py` |
| PHASE-04 | Unified `dss-grid study study.yaml` driver producing one coherent multi-section study | PHASE-03 | `study` CLI command; `StudyConfig`; example `study.yaml` |
| PHASE-05 | Generalize UDICO hard-codes; second example feeder; `v1.0` packaging + CHANGELOG | PHASE-04 | Config-driven voltage bases; `CHANGELOG.md`; version bump |

## Detailed Phases

### PHASE-01 - Health & Reproducibility
**Goal**
Make the suite green, lock and document reproducibility, add a golden end-to-end regression
that guards the Phase 2 refactor, refresh stale model IDs, and refresh the README Quick
Start to reflect all 13 CLI commands.

**Tasks**
- [x] TASK-01-01: Replace the stale far-case test with one asserting the *correct* current
  behavior (far dispatches to the far builder and emits a private-wire line + PV, and does
  NOT raise).
- [x] TASK-01-02: Add a golden end-to-end regression test on the bundled mini feeder.
- [x] TASK-01-03: Centralize and refresh model IDs in `agent.py` into
  `DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"` and `DEFAULT_OPENAI_MODEL = "gpt-4o-mini"`,
  and use them in all three places currently hard-coding a model string.
- [x] TASK-01-04: Generate and commit `uv.lock` (per ASM-003).
- [x] TASK-01-05: Refresh `README.md` Quick Start to list all 13 CLI commands and add the
  `PYTHONPATH= uv run` reproducibility note; correct the stale "all seven plan phases"
  status line.
- [x] TASK-01-06: Run full suite, ruff, and mypy; confirm all green.
- [x] TASK-01-07: Write `reports/2026-07-09-phase-1-health.html` summarizing the phase.

**File Changes**
- `tests/test_plan4_phase2_private_wire.py` (modify): delete
  `test_build_private_wire_far_raises_not_implemented` (the body using
  `pytest.raises(NotImplementedError, match="Far-case")`, ~lines 78–88). Add
  `test_build_private_wire_far_dispatches_far_builder` that builds with `scenario="far"`,
  `line_length_km=50.0`, `remote_pv_kw=1000.0` against the file's existing `_FakeDss`, and
  asserts a `New Line.` command and a `New PVSystem.` command are recorded and no exception
  is raised. Leave every other test in the file unchanged. (Confirm the exact fake API and
  helper names by reading the top of the file first; reuse whatever the near-case test uses.)
- `tests/test_golden_mini_feeder.py` (create): the golden regression (see Test Specs).
- `src/dss_grid/agent.py` (modify): add module-level constants near the top
  (`DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"`, `DEFAULT_OPENAI_MODEL = "gpt-4o-mini"`);
  replace `os.environ.get("DSS_GRID_MODEL", "claude-sonnet-4-6")` (two occurrences, in
  `_run_anthropic` and `narrate_run`) with
  `os.environ.get("DSS_GRID_MODEL", DEFAULT_ANTHROPIC_MODEL)` and
  `os.environ.get("DSS_GRID_MODEL", "gpt-4o-mini")` (in `_run_openai`) with
  `os.environ.get("DSS_GRID_MODEL", DEFAULT_OPENAI_MODEL)`. Change no logic.
- `uv.lock` (create): committed lockfile from `PYTHONPATH= uv lock`.
- `README.md` (modify): expand the Quick Start block so each of the 13 commands appears with
  a one-line example: `discover`, `solve`, `batch`, `hca`, `hca_map`, `private_wire`,
  `crosscheck`, `controls`, `timeseries`, `sensitivity`, `report`, `charts`, `agent`, `tea`
  (note: that is 14 registered commands — list all of them; the "13" figure in the brief
  under-counted, so enumerate whatever `dss-grid --help` prints). Add a "Reproducible runs"
  note documenting `PYTHONPATH= uv run ...`. Update the status blockquote to reflect Plans
  1–4 + TEA rather than "all seven plan phases." Leave the architecture table and license
  sections intact.
- `reports/2026-07-09-phase-1-health.html` (create): standalone phase report.

**Function Signatures**
- `DEFAULT_ANTHROPIC_MODEL: str` — module constant, value `"claude-sonnet-5"`.
- `DEFAULT_OPENAI_MODEL: str` — module constant, value `"gpt-4o-mini"`.
- No public function signatures change.

**Test Specs**
- `test_build_private_wire_far_dispatches_far_builder`: build `build_private_wire(dss,
  point_of_connection="src", line_length_km=50.0, remote_pv_kw=1000.0, scenario="far")`
  where `dss` is the file's `_FakeDss()` → returns without raising; the recorded commands
  include at least one string starting `"New Line."` and one starting `"New PVSystem."`.
- Golden `test_golden_mini_feeder.py`:
  - `analyze_snapshot(Path("tests/fixtures/mini/Master.dss")).result.converged` → `True`.
  - The snapshot's violation counts and `pct_losses` (rounded to 2 decimals) equal the
    literals captured on first green run and pasted into the test as constants. Capture them
    by running the analysis once, then hard-code the observed values so the test pins them.
  - `sweep(Path("tests/fixtures/mini/Master.dss"), [0.0, 50.0, 100.0])` returns 3 samples
    per scenario; assert `hosting_capacity_sg(samples)` and `hosting_capacity_of(samples)`
    equal the captured literals, and each sample's `min_pu_voltage`/`max_pu_voltage` rounded
    to 3 decimals equal the captured literals. (Use the same scenario list the `hca` CLI
    uses: `[{"name": "peak", "load_mult": 1.0}, {"name": "min_load", "load_mult": 0.3}]`.)
  - Edge case: the test must clear/reload OpenDSS state so it is order-independent when run
    with the rest of the suite (reuse the existing pattern from `tests/test_phase7_mini_feeder.py`).

**Dependencies**
- None (first phase).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` prints `165 passed` (164 prior + 1 new far
  test replacing the deleted one + the new golden test; exact count may differ by the number
  of assertions grouped — the key criterion is **0 failed, 0 errors**).
- [ ] `PYTHONPATH= uv run ruff check src tests` → `All checks passed!`.
- [ ] `PYTHONPATH= uv run mypy` → `Success: no issues found`.
- [ ] `grep -rn "claude-sonnet-4-6" src/` returns nothing.
- [ ] `uv.lock` exists and is committed (or the blocker is documented per ASM-003).
- [ ] `README.md` Quick Start enumerates every command printed by `dss-grid --help`.
- [ ] `reports/2026-07-09-phase-1-health.html` exists.

**Phase Risks**
- **RISK-01-01:** The golden literals differ between OpenDSS wheel versions/platforms.
  Mitigation: round aggressively (2 dp for losses, 3 dp for p.u.), pin only integer
  violation counts and the converged flag exactly, and add a comment noting the capture
  platform.
- **RISK-01-02:** `uv lock` fails in the sandbox. Mitigation: ASM-003 fallback — document
  and skip only that task; all other exit criteria still hold.

### PHASE-02 - Reporting Refactor
**Goal**
Decompose the 1,598-line `src/dss_grid/reporter.py` into a `src/dss_grid/reporting/`
subpackage split by responsibility, while keeping `dss_grid.reporter` as a stable
re-export façade so no caller (library, CLI, tests) changes. Zero behavior change, proven by
the Phase 1 golden test and the full suite passing identically.

**Tasks**
- [x] TASK-02-01: Create the `reporting/` subpackage and move code by responsibility
  (csv writers, figure builders, narrative, study report, run-meta), preserving function
  bodies verbatim.
- [x] TASK-02-02: Rewrite `reporter.py` as a façade re-exporting every symbol currently
  imported elsewhere (public + the four private ones in CON-002).
- [x] TASK-02-03: Fix internal cross-references between the moved functions (imports within
  the new subpackage) without changing logic.
- [x] TASK-02-04: Run full suite, ruff, mypy; confirm identical green result to Phase 1.
- [x] TASK-02-05: Write `reports/2026-07-09-phase-2-reporting-refactor.html`.

**File Changes**
- `src/dss_grid/reporting/__init__.py` (create): re-export the package's public surface.
- `src/dss_grid/reporting/meta.py` (create): move `write_run_meta`.
- `src/dss_grid/reporting/csv.py` (create): move `write_snapshot_csvs`, `write_hca_csv`,
  `write_locational_hca_csv`, `write_sensitivity_csv`, `write_timeseries_csv`,
  `write_controls_comparison_csv`, and the `_read_run_csvs` helper.
- `src/dss_grid/reporting/figures.py` (create): move all `_fig_*` builders
  (`_fig_voltage_hist`, `_fig_voltage_percentiles`, `_fig_distance_scatter`,
  `_fig_hca_curve`, `_fig_violation_summary`, `_fig_hc_map`, `_fig_crosscheck`,
  `_fig_sensitivity`, `_fig_timeseries`, `_fig_controls`, `_fig_private_wire`,
  `_fig_tea_metrics`, `_fig_breakeven_distance`, `_fig_tea_tornado`, `_fig_tea_dispatch_day`),
  plus `write_html_report` and `write_chart_pngs`.
- `src/dss_grid/reporting/narrative.py` (create): move `write_markdown_report`,
  `_narrative`, and any narration helpers it uses (keep the `dss_grid.agent.narrate_run`
  import lazy exactly as today).
- `src/dss_grid/reporting/study.py` (create): move `write_study_report`,
  `CRITERIA_CITATIONS`, `_count_col`, `_count_rev`, `_controls_val`,
  `_study_executive_summary`, `_binding_from_rows`.
- `src/dss_grid/reporter.py` (modify → façade): replace the module body with imports that
  re-export everything above. Must expose at least these names (verified as imported by
  callers/tests): `write_snapshot_csvs`, `write_hca_csv`, `write_run_meta`,
  `write_locational_hca_csv`, `write_controls_comparison_csv`, `write_timeseries_csv`,
  `write_sensitivity_csv`, `write_html_report`, `write_markdown_report`,
  `write_study_report`, `write_chart_pngs`, `CRITERIA_CITATIONS`, `_binding_from_rows`,
  `_narrative`, `_fig_hc_map`. Include an `__all__` covering the public names.
- `reports/2026-07-09-phase-2-reporting-refactor.html` (create): phase report.

**Function Signatures**
- No signatures change. Every moved function keeps its exact name, parameters, and return
  type. Example preserved interfaces:
  - `write_snapshot_csvs(result_dir: Path, analysis: SnapshotAnalysis) -> list[Path]`
  - `write_html_report(run_dir: Path) -> Path`
  - `write_markdown_report(run_dir: Path, *, use_llm: bool = False) -> Path`
  - `write_study_report(run_dir: Path, *, use_llm: bool = False) -> Path`
  - `write_chart_pngs(run_dir: Path, output_dir: Path = ...) -> list[Path]`
  - `_binding_from_rows(rows: list[dict[str, Any]]) -> str`
  - `_fig_hc_map(lhca: pd.DataFrame) -> go.Figure | None`

**Test Specs**
- None — no testable behavior changes in this phase. Correctness is proven by the existing
  suite (including the Phase 1 golden test) passing unchanged. Specifically:
  - `PYTHONPATH= uv run python -m pytest -q tests/test_phase4_report.py tests/test_plan2_phase4_map.py tests/test_plan3_phase2_report.py` must pass — these import the private
    symbols `_binding_from_rows`, `_narrative`, `_fig_hc_map`, `CRITERIA_CITATIONS` from
    `dss_grid.reporter` and are the sharpest guard on the façade.

**Dependencies**
- PHASE-01 (the golden test and green baseline must exist first).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q` → same pass count as end of Phase 1, 0 failed.
- [ ] `PYTHONPATH= uv run ruff check src tests` → `All checks passed!`.
- [ ] `PYTHONPATH= uv run mypy` → `Success: no issues found`.
- [ ] `python -c "import dss_grid.reporter as r; [getattr(r,n) for n in ['write_snapshot_csvs','write_html_report','write_study_report','_binding_from_rows','_narrative','_fig_hc_map','CRITERIA_CITATIONS']]"`
  runs with no `AttributeError` (run it as `PYTHONPATH= uv run python -c "..."`).
- [ ] `src/dss_grid/reporter.py` is now under ~60 lines (façade only).
- [ ] `reports/2026-07-09-phase-2-reporting-refactor.html` exists.

**Phase Risks**
- **RISK-02-01:** A moved private helper is referenced by another moved function across new
  module boundaries and breaks at import. Mitigation: after each move, run
  `PYTHONPATH= uv run python -c "import dss_grid.reporter"` before running the full suite;
  fix intra-package imports immediately.
- **RISK-02-02:** Circular import between `narrative.py` and `agent.py`. Mitigation: keep the
  `from dss_grid.agent import narrate_run` import lazy (inside the function), exactly as the
  current `reporter.py` does.

### PHASE-03 - Thin CLI + Library Study Functions
**Goal**
Move orchestration logic embedded in the CLI (`tea` and `private_wire` commands) into
library functions so commands become thin adapters.

**Tasks**
- [x] TASK-03-01: Create `src/dss_grid/studies.py` with `run_tea_study(...)` and
  `run_private_wire_study(...)` containing the orchestration currently inline in `cli.py`.
- [x] TASK-03-02: Rewrite the `tea` and `private_wire` CLI commands to call those functions
  and only handle argument parsing + rich table rendering.

**File Changes**
- `src/dss_grid/studies.py` (create): orchestration functions returning result objects.
- `src/dss_grid/cli.py` (modify): replace inline bodies of `tea` (lines ~16–104) and
  `private_wire` (lines ~330–458) with calls into `studies.py`. Leave other commands alone.

**Function Signatures**
- `run_tea_study(master_file: Path, scenario: str, from_run: Path | None, output_dir: Path, sweep_distance: bool) -> list[dict]` — returns per-scenario metric rows.
- `run_private_wire_study(master_file: Path, *, poc: str, distance_km: float, remote_pv_kw: float, remote_bess_kw: float, remote_bess_kwh: float, allow_export: bool, scenario: str, substation_sc_mva: float, substation_xr_ratio: float, size_bess: bool, output_dir: Path) -> dict` — returns the baseline/augmented summary.

**Test Specs**
- Add `tests/test_studies.py`: `run_private_wire_study(Path("tests/fixtures/mini/Master.dss"),
  poc=<a valid mini-feeder bus>, distance_km=5.0, remote_pv_kw=100.0, ...)` returns a dict
  with `baseline` and `with_private_wire` net-kW entries; the CLI test in
  `tests/test_plan4_phase4_cli.py` continues to pass unchanged.

**Dependencies**
- PHASE-02.

**Exit Criteria**
- [ ] Full suite green; `cli.py` `tea`/`private_wire` bodies are < ~25 lines each.

**Phase Risks**
- **RISK-03-01:** Hidden coupling to `typer.BadParameter` inside moved code. Mitigation:
  raise plain `ValueError` in the library and translate to `typer.BadParameter` in the CLI.

### PHASE-04 - Unified `study.yaml` Driver
**Goal**
Add a single `dss-grid study study.yaml` command that runs HCA + private-wire + TEA from one
validated config and emits one coherent multi-section study.

**Tasks**
- [x] TASK-04-01: Add `StudyConfig` Pydantic model composing existing configs.
- [x] TASK-04-02: Add a `study` CLI command that loads YAML, runs the sub-studies via
  `studies.py`, and writes a combined report.
- [x] TASK-04-03: Ship an example `examples/study.yaml`.

**File Changes**
- `src/dss_grid/config.py` (modify): add `StudyConfig`.
- `src/dss_grid/studies.py` (modify): add `run_study(cfg: StudyConfig) -> Path`.
- `src/dss_grid/cli.py` (modify): add `study` command.
- `examples/study.yaml` (create): example driving the mini feeder.

**Function Signatures**
- `run_study(cfg: StudyConfig) -> Path` — returns the path to the combined study report.

**Test Specs**
- `tests/test_study_driver.py`: loading `examples/study.yaml` against the mini feeder
  produces a report file containing HCA, private-wire, and TEA sections.

**Dependencies**
- PHASE-03.

**Exit Criteria**
- [ ] `dss-grid study examples/study.yaml` writes a combined report; suite green.

**Phase Risks**
- **RISK-04-01:** Scope creep into new physics. Mitigation: `study` only composes existing
  study functions; no new analysis.

### PHASE-05 - Generalization + Packaging
**Goal**
Remove UDICO-specific hard-codes, add a second example feeder, and prepare a `v1.0` release.

**Tasks**
- [x] TASK-05-01: Move `Set Voltagebases=[22, 0.4]` and far-source assumptions into config
  with the UDICO values as defaults.
- [x] TASK-05-02: Add a second bundled example feeder distinct from the mini fixture.
- [x] TASK-05-03: Add `CHANGELOG.md`; bump `__version__`/`pyproject` to `1.0.0`; update the
  `Development Status` classifier.

**File Changes**
- `src/dss_grid/solver.py`, `src/dss_grid/cli.py`, `src/dss_grid/private_wire.py` (modify):
  replace hard-coded voltage bases with a config value (default `[22, 0.4]`).
- `pyproject.toml`, `src/dss_grid/__init__.py` (modify): version bump.
- `CHANGELOG.md` (create).

**Function Signatures**
- None — configuration threading only; no new public interfaces expected.

**Test Specs**
- Existing suite plus a test that a non-UDICO voltage base is honored end-to-end on the
  second example feeder.

**Dependencies**
- PHASE-04.

**Exit Criteria**
- [ ] `grep -rn "Voltagebases=\[22, 0.4\]" src/` returns nothing (all via config).
- [ ] `__version__ == "1.0.0"`; `CHANGELOG.md` exists; suite green.

**Phase Risks**
- **RISK-05-01:** Changing voltage-base wiring perturbs golden literals. Mitigation: keep
  `[22, 0.4]` as the default so the mini-feeder golden values are unchanged.

## Gotchas
- **Tests import PRIVATE reporter symbols.** `tests/test_phase4_report.py` imports
  `_binding_from_rows`, `_narrative`, `write_markdown_report`;
  `tests/test_plan2_phase4_map.py` imports `_fig_hc_map`;
  `tests/test_plan3_phase2_report.py` imports `CRITERIA_CITATIONS`. The Phase 2 façade MUST
  re-export these exact private names from `dss_grid.reporter` or the suite breaks.
- **PYTHONPATH pollution.** Always prefix shell commands with `PYTHONPATH=` on this host or
  `pydantic_core` import fails during collection. This is environmental, not a repo bug.
- **The `.venv` Python shim can appear broken** (`No module named 'numpy._core._multiarray_umath'`)
  when invoked directly; use `uv run` (which resolves the correct interpreter) rather than
  `.venv/Scripts/python` directly.
- **Suite runtime ~170 s.** OpenDSS solves dominate; don't assume a hang.
- **Fix the test, not the code (DEC-002).** The far case is intentionally implemented; the
  failing assertion is the stale artifact.
- **`from __future__ import annotations`** must head every new module (repo-wide convention),
  or ruff/mypy behavior around annotations shifts.
- **mypy scope is `src` only** — new `src` modules are type-checked; new `tests` modules are
  not, but must still pass ruff.
- The brief said "13 commands"; `cli.py` actually registers 14 (`tea`, `discover`, `batch`,
  `solve`, `hca`, `hca_map`, `private_wire`, `crosscheck`, `controls`, `timeseries`,
  `sensitivity`, `report`, `charts`, `agent`). Enumerate whatever `dss-grid --help` prints.

## Verification Strategy
- **TEST-001:** `PYTHONPATH= uv run python -m pytest -q` → `0 failed, 0 errors` (Phase 1
  makes it green; Phase 2 keeps it green with the same pass count).
- **TEST-002:** `PYTHONPATH= uv run python -m pytest -q tests/test_plan4_phase2_private_wire.py`
  → all pass, including the new `test_build_private_wire_far_dispatches_far_builder`.
- **TEST-003:** `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py`
  → passes; run it again to confirm determinism (same result twice).
- **TEST-004 (Phase 2 façade):** `PYTHONPATH= uv run python -c "import dss_grid.reporter as r; import inspect; print(all(hasattr(r,n) for n in ['write_snapshot_csvs','write_html_report','write_study_report','write_markdown_report','write_chart_pngs','write_run_meta','_binding_from_rows','_narrative','_fig_hc_map','CRITERIA_CITATIONS']))"`
  → prints `True`.
- **LINT-001:** `PYTHONPATH= uv run ruff check src tests` → `All checks passed!`.
- **TYPE-001:** `PYTHONPATH= uv run mypy` → `Success: no issues found`.
- **GREP-001:** `grep -rn "claude-sonnet-4-6" src/` → no output (model IDs refreshed).
- **MANUAL-001:** Open `reports/2026-07-09-phase-1-health.html` and
  `reports/2026-07-09-phase-2-reporting-refactor.html` in a browser; confirm each summarizes
  its phase (tasks done, before/after test counts, files changed).
- **MANUAL-002:** `PYTHONPATH= uv run dss-grid --help` lists every command enumerated in the
  refreshed README Quick Start.

## Risks and Alternatives
- **RISK-001:** Refactor introduces a subtle import-time regression not caught by unit tests.
  Mitigation: the Phase 1 golden test + the private-symbol import tests + an explicit
  `import dss_grid.reporter` smoke check after every move.
- **RISK-002:** `uv.lock` cannot be generated in the sandbox. Mitigation: ASM-003 fallback
  (document + skip only that task).
- **ALT-001:** Split `reporter.py` by output *format* (html/md/csv) rather than by
  *responsibility*. Rejected: figure builders are shared across html and png, and the study
  report spans csv+narrative, so a responsibility split (`figures`/`csv`/`narrative`/`study`)
  yields cleaner seams.
- **ALT-002:** Leave `reporter.py` monolithic and only fix the test. Rejected: the
  god-module is the top structural debt flagged by the brainstorm and blocks later phases
  (thin CLI, study driver) that build on the reporting layer.

## Suggested Next Step
Execute PHASE-01. Its exit criteria (green suite, committed `uv.lock`, golden test, refreshed
model IDs, README) are independently verifiable before PHASE-02 begins. PHASE-02 then relies
on the Phase 1 golden test to prove the reporting refactor changed no behavior.
