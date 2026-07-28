---
title: "dss-grid Next Frontier — Provenance, Validation, Real Profiles, Protection, Stochastic HC"
date: "2026-07-15"
status: "complete — results.py/manifest provenance (v1.4.0), validation.py measured agreement (v1.4.0), profiles.py real solar+load (v1.5.0), protection.py binding criterion (v1.6.0) and stochastic HC + solve_cache.py (v1.7.0) all shipped; PHASE-04/05 landed via the 2026-07-17 execution plan."
request: "Create a multi-phase implementation plan from research/2026-07-15-dss-grid-next-frontier-brainstorm.md."
plan_type: "multi-phase"
research_inputs:
  - "research/2026-07-15-dss-grid-next-frontier-brainstorm.md"
---

# Plan: dss-grid Next Frontier — Provenance, Validation, Real Profiles, Protection, Stochastic HC

## Objective
Take `dss-grid` from a faithful, well-engineered replication CLI (v1.1.0) to a **defensible,
audit-grade DER study platform**: persist typed, hash-stamped results (F3); turn the replication
claim into a *measured, published* agreement artifact (F1); run the economics on *real* solar and
load profiles instead of synthetic day-shapes (F2); make protection/fault-current a genuine binding
criterion instead of a stub that flags every bus (F4); and quantify hosting-capacity uncertainty
with P10/P50/P90 bands over a cached solve engine (F6+F7). Each phase is independently shippable and
increases the credibility of the numbers the tool emits before adding new surface.

## Context Snapshot
- **Current state:** `main` @ `6721638`, version **1.1.0**. ~6,000 LOC across 19 modules in
  `src/dss_grid/`. 16 Typer CLI commands. Results are `@dataclass`es written to CSV and re-read by
  column-name strings (`tea.py::read_run_inputs`, the figure builders); no JSON result schema, no
  per-run manifest of input hashes/commit. The replication-vs-partner agreement test
  (`tests/test_phase1_snapshot.py::test_snapshot_matches_partner`) is `skipif not REF_ROOT.exists()`
  — it never runs in CI and emits no artifact. TEA/QSTS run only on synthetic 24-step shapes
  (`solver._synthetic_load_shape`/`_synthetic_pv_shape` and a hard-coded PV bell in
  `studies.run_tea_study`). The protection criterion is a stub: `sweep()` calls
  `check_fault_current_violations(fault_currents)` with **no ratings**, which flags *every* bus with
  non-zero fault current as `-1.0` (`checks.py:199-203`); worse, `sweep()` computes the fault study
  via `fault_study(master_file, dss=dss)` which does `Clear`+`Redirect(master)` and so runs on the
  **PV-free base circuit**, making `n_protection_violations` constant across every penetration level
  and inert to PV. HC is deterministic-placement only (no uncertainty bands). Solves are never
  cached; the suite is ~110 s dominated by real OpenDSS solves.
- **Desired state:** every run writes `manifest.json` (schema version, dss-grid version, git commit,
  full input SHA-256 set, resolved config) and typed `*.json` results beside the CSVs;
  `dss-grid validate <master> <partner-dir>` computes voltage RMSE / max-abs-error / violation
  Jaccard / loading error / summary-loss error and writes `validation.json` + `VALIDATION.md`, with
  a committed *fingerprint* (metrics + partner-file hashes, not partner data) that CI regression-
  guards; TEA and QSTS can consume real 8760 profiles (CSV, or offline-cached PVWatts) that
  conserve energy and drive both grid impact and economics from the same shapes; protection is a
  real ratings-aware, PV-contribution-aware criterion that defaults OFF (no ratings ⇒ no spurious
  violations) and binds only against real interrupting ratings; `dss-grid stochastic` produces
  P10/P50/P90 HC over Monte-Carlo siting, backed by a content-addressed solve cache that skips
  identical re-solves.
- **Key repo surfaces:** `src/dss_grid/{hosting_capacity.py,solver.py,checks.py,studies.py,tea.py,
  config.py,cli.py,reporting/meta.py,reporting/csv.py,reporting/study.py}`, `tests/`,
  `tests/fixtures/mini/Master.dss`, `examples/`, `.github/workflows/ci.yml`, `pyproject.toml`,
  `CHANGELOG.md`, `src/dss_grid/__init__.py`.
- **Out of scope:** the queued 2026-07-11 backlog (agent tool-registry parity, `dss-grid mcp`
  server, smart-inverter volt-var/volt-watt HC uplift, the losses criterion, `study --deck`, docs
  site) — that work is separately specified in `plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md`
  phases 03–06 and is **not a dependency of this plan**; an interactive web surface (brainstorm F5);
  network-level DER co-siting / CADET analogue (F8); the DPPA policy-data engine (F9); any live
  REopt calls in CI (fixture replay stays); changing default numeric thresholds for existing
  criteria.

## Environment & Conventions
- **Stack:** Python 3.11–3.12 (OpenDSS backend wheels do not cover 3.13/3.14). uv-managed
  virtualenv at `.venv` with a committed `uv.lock`. Core deps: `opendssdirect.py`, `pandapower`,
  `numpy`, `pandas`, `scipy`, `networkx`, `matplotlib`, `pydantic>=2`, `typer`, `rich`, `pyyaml`.
  Optional extras: `report` (plotly, kaleido, jinja2), `agent` (anthropic, openai, instructor),
  `tea` (httpx), `dev` (pytest, pytest-cov, ruff, mypy). Build backend: hatchling. Console script:
  `dss-grid` → `dss_grid.cli:app` (Typer converts underscore function names to dash commands, e.g.
  a function `hca_map` becomes `hca-map`).
- **Setup:** `uv sync --extra dev --extra report --extra tea` (add `--extra agent` only when
  touching the agent). Fallback without uv: `pip install -e ".[dev,report,tea]"` in a 3.11/3.12 venv.
- **Build / Run:** `PYTHONPATH= uv run dss-grid <subcommand> ...`
- **Test:** Full suite: `PYTHONPATH= uv run python -m pytest -q` (~110 s; runs real OpenDSS solves —
  slow is normal, not a hang). Fast tier: `PYTHONPATH= uv run python -m pytest -q -m "not slow"`
  (< 30 s). Single test:
  `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py::test_golden_hosting_capacity_sweep`.
  Lint: `PYTHONPATH= uv run ruff check src tests`. Types: `PYTHONPATH= uv run mypy`.
  - **CRITICAL ENV TRAP:** on the authoring Windows host a global `PYTHONPATH` points at an
    unrelated site-packages and shadows `pydantic_core`, breaking test collection. Prefix every
    command with `PYTHONPATH= ` (bash/git-bash) or `$env:PYTHONPATH=''; ` (PowerShell). CI (Linux)
    is unaffected. On PowerShell, replace the bash `PYTHONPATH= uv run ...` with
    `$env:PYTHONPATH=''; uv run ...`.
- **Conventions & traps:** ruff line length 100, rule set `E,F,I,B,UP,RUF`;
  `from __future__ import annotations` heads every module; mypy runs over `src` only
  (`files = ["src"]`, `ignore_missing_imports=false` with per-module overrides in `pyproject.toml`
  — any new third-party import lacking stubs needs an override entry). pytest uses
  `addopts = "-ra --strict-markers"`; the `slow` marker is already registered — any *new* marker
  MUST be registered under `[tool.pytest.ini_options] markers` before use. Version lives in BOTH
  `pyproject.toml` (`[project] version`) and `src/dss_grid/__init__.py` (`__version__`) — keep them
  in lockstep. Currency USD with VND tariffs (default FX 25,000 VND/USD). Voltage p.u. bounds
  default 1.05/0.95. All new persisted JSON uses UTF-8 and `json.dumps(..., indent=2)` to match
  `reporting/meta.py`.
- **Repo map:**
  - `src/dss_grid/hosting_capacity.py` — `HCSample` dataclass, `sweep()`, `hosting_capacity_sg/of`,
    exact/locational/load HC, `controls_comparison`.
  - `src/dss_grid/solver.py` — `analyze_snapshot`, `solve_timeseries` (QSTS), `fault_study`,
    `_synthetic_load_shape`/`_synthetic_pv_shape`, `_command`/`_load_dss`.
  - `src/dss_grid/checks.py` — the violation checks incl. `check_fault_current_violations`.
  - `src/dss_grid/studies.py` — `run_study`, `run_tea_study`, `run_private_wire_study`.
  - `src/dss_grid/tea.py` — `build_8760_profiles`, `read_run_inputs`/`_harvest_run_dir`,
    `TEAResult`, scenario builders, REopt metric extraction.
  - `src/dss_grid/config.py` — pydantic models (`StudyConfig`, `HostingCapacityConfig` which already
    has `interrupting_ratings: dict[str,float]`, `TEAConfig`, etc.).
  - `src/dss_grid/cli.py` — 16 Typer commands; each imports its deps lazily inside the function body.
  - `src/dss_grid/reporting/{meta.py,csv.py,figures.py,study.py,narrative.py}` — `reporter.py` is a
    re-export façade over these.
  - `tests/` — per-phase tests; `tests/fixtures/mini/Master.dss` (synthetic 22 kV feeder);
    `tests/fixtures/reopt/*.json` (canned REopt responses); `tests/test_golden_mini_feeder.py`
    pins golden literals; `tests/test_phase1_snapshot.py` holds the ref-gated partner comparison;
    `tests/conftest.py`.

## Research Inputs
- From `research/2026-07-15-dss-grid-next-frontier-brainstorm.md`:
  - **F3 (typed results + provenance) is the deepest architectural win and should land first** — the
    stringly-typed CSV round-trip is exactly where the historical percent-as-kW and `pct_losses`
    unit bugs lived; add JSON result + a per-run manifest (input SHA-256s, resolved config, version,
    commit) *beside* the CSVs, never replacing them (ASM-4 in the brief: zero behavior change for
    existing consumers).
  - **F1 (measured validation) is the highest credibility-per-effort move** — the replication proof
    (`test_snapshot_matches_partner`, per-bus p.u. to `rel=1e-4`) is dev-only and un-published;
    convert it into a computed metric set + a license-safe committed fingerprint (hashes + scalar
    metrics, not the proprietary `ref/` CSVs) so CI regression-guards agreement (ASM-2 in the brief).
  - **F2 (real profiles) subsumes the queued "diurnal-shaped TEA profiles" idea** — bill savings are
    entirely driven by PV/load peak-coincidence under the EVN peak/standard/off-peak tariff, so
    synthetic flat/bell shapes make NPV indefensible; ingest the site's real solar resource and the
    IP's real load, offline-cached like the REopt fixtures (ASM-3: CI stays network-free), and drive
    QSTS and TEA from the *same* shapes.
  - **F4 (protection depth) is NREL criterion #4 and the shallowest of the five** — the brief flags
    that `ratings=None` flags every bus as `-1.0` (`checks.py:199-203`); make it a real ratings-aware,
    PV-fault-contribution-aware, *bindable* criterion.
  - **F6+F7 (stochastic HC + solve cache):** Monte-Carlo siting → P10/P50/P90 is the standard
    EPRI-DRIVE credibility rung and is embarrassingly parallel over the existing `sweep`; a
    content-addressed solve cache is the enabler once profile-driven QSTS and Monte-Carlo multiply
    solve volume.
  - **Sequencing / guiding principle from the brief §4:** integrity/credibility before new surface —
    do F3 (kill stringly-typed round-trips) and F1 (prove the replication) before chasing breadth;
    the queued 2026-07-11 backlog (agent parity, MCP, smart-inverter) is explicitly *not* a
    dependency of this frontier work.

## Assumptions and Constraints
- **ASM-001:** This plan is independent of `plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md`
  phases 03–06; none of its code (agent registry expansion, `mcp_server.py`, smart-inverter,
  losses criterion) is required or assumed present. — **BINDING DEFAULT:** implement every phase
  against `main` @ v1.1.0 as it stands; if a queued-backlog symbol is unexpectedly already present,
  leave it untouched.
- **ASM-002:** Release/version train for this plan. — **BINDING DEFAULT:** the 2026-07-11 backlog
  reserves v1.2.0–v1.3.0; this plan ships **v1.4.0** (PHASE-01+02), **v1.5.0** (PHASE-03),
  **v1.6.0** (PHASE-04), **v1.7.0** (PHASE-05). Bump BOTH `pyproject.toml` and
  `src/dss_grid/__init__.py`, add a dated `CHANGELOG.md` section, and create an annotated git tag
  `vX.Y.0` at each release commit in the final task of the phase.
- **ASM-003:** The set of files hashed into a run manifest. — **BINDING DEFAULT:** the master file
  itself plus every `*.dss` file in the master file's parent directory, sorted by filename (OpenDSS
  models are multi-file and `Redirect` targets conventionally live beside `Master.dss`); store full
  64-hex SHA-256 per file. Do not attempt to parse `Redirect` statements.
- **ASM-004:** git commit capture for the manifest. — **BINDING DEFAULT:** run
  `git rev-parse HEAD` via `subprocess.run([...], capture_output=True, text=True, cwd=<repo>)`;
  on non-zero exit or `FileNotFoundError` store the string `"unknown"`. Never raise.
- **ASM-005:** Real-PV-profile data source for F2. — **BINDING DEFAULT:** NREL **PVWatts v8**
  hourly `ac` output normalized to per-unit of `system_capacity` (a unitless 0..~1 shape). Fetch is
  offline-cached to `<cache_dir>/pvwatts_<lat>_<lon>_<year>.json` as a JSON list of 8760 floats;
  when no cache exists and no `PVWATTS_API_KEY` env var is set, raise `ProfileCacheMissing`
  (mirroring the REopt `FixtureMissingError` pattern) rather than making a network call. A tiny
  committed fixture profile makes tests hermetic.
- **ASM-006:** Industrial load archetype for F2 when no measured load CSV is supplied. — **BINDING
  DEFAULT:** a documented two-shift industrial 24-h shape (per-unit of peak): overnight base 0.55,
  ramp to a daytime plateau ~1.0 across 08:00–17:00, evening taper — exact 24 values in
  `## Specification` §4. Energy is renormalized so the shaped day conserves the caller's mean load.
- **ASM-007:** Protection default when interrupting ratings are unknown. — **BINDING DEFAULT:**
  change `check_fault_current_violations(fault_currents, ratings=None)` so that a new keyword
  `flag_unknown: bool = False` governs the legacy behavior; with `flag_unknown=False` (the new
  default) and `ratings=None` it returns `{}` (no violations). `sweep()` calls it with
  `flag_unknown=False`. **This intentionally changes the mini-feeder golden HC** (see CON-001) —
  the golden literals are re-captured in PHASE-04.
- **ASM-008:** Monte-Carlo siting model for F6. — **BINDING DEFAULT:** for `n_trials` trials, draw a
  uniform-random subset of load buses (subset size drawn uniformly from
  `1..len(load_buses)`), place synthesized PV totaling the sweep's `penetration_pct` split evenly
  across the chosen buses, and record the per-trial HC. Seed the RNG with an explicit `seed:int=0`
  for reproducibility. Report P10/P50/P90 of the per-trial HC distribution.
- **CON-001:** The mini-feeder golden (`tests/test_golden_mini_feeder.py`) currently binds HC at 0%
  **solely because** the protection stub flags every bus. PHASE-01..03 MUST NOT change protection
  and MUST keep the golden passing unmodified. PHASE-04 intentionally fixes protection and therefore
  MUST re-capture and update the golden HC literals in the same commit, with a docstring note.
- **CON-002:** CI and tests make **no network calls** (REopt fixture-replayed; PVWatts fixture/
  cache-only). New tests must not require API keys.
- **CON-003:** Existing CSV outputs and their column names (`"PV penetration (%)"`, `"PV (kW)"`,
  `"Total violations"`, `"Scenario"`, `"Bus"`, `"OpenDSS Value (p.u.)"`, `"Name"`,
  `"Loading (p.u.)"`, the private-wire and TEA columns) are load-bearing (read back by
  `read_run_inputs`, figure builders, and the ref-gated comparison). New JSON files are **additive**;
  never rename or drop an existing column or CSV.
- **CON-004:** `dss_grid.reporter` must keep re-exporting its current public names (`write_run_meta`,
  `write_snapshot_csvs`, `write_hca_csv`, `write_study_report`, and the others imported off the
  façade by tests). New functions may be added to the façade but nothing existing may be removed.
- **DEC-001:** `HostingCapacityConfig.interrupting_ratings: dict[str, float]` already exists
  (`config.py:58`) and `HCSample.n_protection_violations` already exists and is summed into
  `total_violations` — PHASE-04 threads the existing config field rather than inventing a new one.
- **DEC-002:** Provenance JSON lives *beside* existing outputs and the existing `run_meta.json` is
  preserved for backward compatibility; `manifest.json` is the new machine-truth, `run_meta.json`
  stays.

## Specification

**§1 — Run manifest (PHASE-01).** For a run directory `R`, command string `C`, master file `M`,
and resolved config dict `G`:
```
manifest = {
  "schema_version": SCHEMA_VERSION,          # module constant, string, starts at "1.0"
  "dss_grid_version": dss_grid.__version__,
  "git_commit": <`git rev-parse HEAD` or "unknown">,   # ASM-004
  "created_utc": <ISO-8601 UTC, e.g. "2026-07-15T00:00:00Z">,
  "command": C,
  "input_files": [ {"path": str(p), "sha256": <64-hex>} for p in inputs ],  # inputs per ASM-003
  "config": G,                               # JSON-safe dict; non-serializable values via default=str
  "output_dir": str(R),
}
```
Written as `R/manifest.json` with `json.dumps(manifest, indent=2, default=str)`, UTF-8.

**§2 — Typed result envelope (PHASE-01).** For any result object `obj` (dataclass, pydantic model,
or dict) and logical name `N`:
```
envelope = {
  "schema_version": SCHEMA_VERSION,
  "dss_grid_version": dss_grid.__version__,
  "kind": N,                                  # e.g. "hosting_capacity", "snapshot"
  "result": <obj as JSON-safe value>,         # dataclasses.asdict / model_dump / obj, via default=str
}
```
Written as `R/<N>.json`. Round-trip requirement: `json.loads(path.read_text())["result"]` equals the
serialized input payload.

**§3 — Validation metrics (PHASE-02).** Given computed per-bus voltages `vc[b]` and partner
per-bus voltages `vp[b]` over the shared bus set `B = keys(vc) ∩ keys(vp)` (p.u.):
```
voltage_rmse_pu        = sqrt( (1/|B|) * Σ_{b∈B} (vc[b] - vp[b])^2 )
voltage_max_abs_err_pu = max_{b∈B} |vc[b] - vp[b]|
```
Violation-set agreement, where `Sc` = set of buses we flag as any violation and `Sp` = set the
partner flags (union of under/over-voltage + transformer + line overload buses):
```
violation_jaccard = |Sc ∩ Sp| / |Sc ∪ Sp|      # define as 1.0 when Sc ∪ Sp is empty (perfect agreement, nothing flagged)
```
Loading errors are the max abs per-device difference in `"Loading (p.u.)"` over the shared device
set for transformers and for lines respectively. Summary-loss relative error:
```
summary_loss_rel_err = |loss_c - loss_p| / max(|loss_p|, 1e-9)
```
A run **passes** when: `voltage_rmse_pu ≤ 1e-3` AND `voltage_max_abs_err_pu ≤ 5e-3` AND
`violation_jaccard ≥ 1.0` AND `xfmr_loading_max_abs_err_pu ≤ 5e-3` AND
`line_loading_max_abs_err_pu ≤ 5e-3` AND `summary_loss_rel_err ≤ 1e-2`. Tolerances live in a
`DEFAULT_TOLERANCES` dict overridable per call.

**§4 — Profiles & energy conservation (PHASE-03).** The industrial 24-h archetype (per-unit of
peak, hours 00..23), ASM-006:
```
[0.55,0.55,0.55,0.55,0.55,0.60,0.70,0.85,0.95,1.00,1.00,1.00,
 0.95,1.00,1.00,1.00,0.95,0.85,0.75,0.70,0.65,0.60,0.58,0.55]
```
For a caller mean load `load_kw` (kW), the shaped 24-h load conserves daily energy:
```
mean_m       = (Σ_h m_h) / 24          # m_h = archetype[h]
load_24[h]   = load_kw * m_h / mean_m   # kW; Σ_h load_24[h] == 24 * load_kw
```
`build_8760_profiles(load_24, pv_24)` (already energy-conserving over the year) then expands to 8760.
When a real PV per-unit 8760 is supplied (PVWatts cache or CSV), it is resampled to a representative
24-h shape for `build_8760_profiles` by averaging each clock-hour across all days:
`pv_24[h] = mean_d pv_8760[24*d + h]`.

**§5 — Protection as a binding criterion (PHASE-04).** Within one `sweep()` iteration, after the
PV-scaled `Solve` (so the fault study reflects PV/DER contribution — do **not** re-`Redirect` the
master):
```
faults_pen[b] = per-bus max Isc (kA) with PV at penetration p    # from an in-place fault study on the current circuit
faults_base[b]= per-bus max Isc (kA) at p = min(penetrations)     # baseline, computed once per scenario
```
With interrupting ratings `Rt[b]` (kA) and coordination margin `margin_pct` (percent, default
`None` = criterion inactive):
```
n_protection_violations =
  Σ_b [ (b ∈ Rt) AND ( faults_pen[b] > Rt[b]
                        OR (margin_pct is not None AND faults_base[b] > 0
                            AND faults_pen[b] > faults_base[b] * (1 + margin_pct/100)
                            AND faults_pen[b] > Rt[b] * (1 - margin_pct/100)) ) ]
```
When `Rt` is empty (no ratings supplied): `n_protection_violations = 0` (criterion OFF). This is the
behavior change vs the stub; it is the sole cause of the golden HC update (CON-001).

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Typed result + provenance layer beside CSVs (F3); v1.4.0-part | None | `src/dss_grid/results.py`, `manifest.json` + `*.json` results in runs, tests |
| PHASE-02 | Measured validation artifact + committed fingerprint (F1); v1.4.0 | PHASE-01 | `src/dss_grid/validation.py`, `dss-grid validate`, `validation.json`/`VALIDATION.md`, fingerprint + CI-guarded test |
| PHASE-03 | Real solar/load profiles into QSTS + TEA (F2); v1.5.0 | PHASE-01 | `src/dss_grid/profiles.py`, profile-aware `run_tea_study`/`solve_timeseries`, CLI options, tests |
| PHASE-04 | Protection/fault-current as a real binding criterion (F4); v1.6.0 | PHASE-01 | `src/dss_grid/protection.py`, fixed `check_fault_current_violations`, PV-aware `sweep`, `dss-grid protection`, re-captured golden |
| PHASE-05 | Stochastic HC (P10/P50/P90) + content-addressed solve cache (F6+F7); v1.7.0 | PHASE-01 | `stochastic_hosting_capacity`, `src/dss_grid/solve_cache.py`, `dss-grid stochastic`, tests |

## Detailed Phases

### PHASE-01 - Typed Results & Provenance Layer
**Goal**
Persist a per-run `manifest.json` (schema version, dss-grid version, git commit, full input
SHA-256 set, resolved config) and typed `*.json` result envelopes beside the existing CSVs, without
changing any existing output. Foundation for validation, stochastic distributions, and audit.

**Tasks**
- [x] TASK-01-01: Create `src/dss_grid/results.py` with `SCHEMA_VERSION = "1.0"`, `sha256_file`,
  `collect_input_files` (ASM-003), `git_commit` (ASM-004), `write_manifest` (Spec §1), and
  `dump_result_json` (Spec §2).
- [x] TASK-01-02: In `studies.py::run_study`, after `write_run_meta(...)`, call
  `write_manifest(cfg.output_dir, command="study", master_file=cfg.master_file,
  config=cfg.model_dump(mode="json"))` and `dump_result_json(cfg.output_dir, "hosting_capacity",
  [asdict(s) for s in samples])` and `dump_result_json(cfg.output_dir, "snapshot",
  {"hc_sg_pct": hc_sg, "hc_of_pct": hc_of})`. Import `asdict` from `dataclasses` and the two new
  functions lazily inside `run_study` (consistent with the module's lazy-import style). Leave
  `run_meta.json` and all CSV writes exactly as they are (DEC-002, CON-003).
- [x] TASK-01-03: Add `dss_grid.reporter` re-exports for `write_manifest` and `dump_result_json`
  (extend `reporting/__init__.py` and the `reporter.py` façade) so downstream code and tests can
  import them from the façade (CON-004 — additive only).
- [x] TASK-01-04: Create `tests/test_provenance_manifest.py` per Test Specs. Register no new marker
  (these are fast, non-solve tests).
- [x] TASK-01-05: Run full suite + ruff + mypy; confirm the golden test passes unmodified (CON-001).

**File Changes**
- `src/dss_grid/results.py` (create): the five functions + `SCHEMA_VERSION`. `from __future__ import
  annotations` header. No OpenDSS import (keeps it importable in the smoke tests).
- `src/dss_grid/studies.py` (modify): three new calls inside `run_study` per TASK-01-02; nothing
  else in the file changes.
- `src/dss_grid/reporting/__init__.py` (modify) and `src/dss_grid/reporter.py` (modify): add the two
  re-exports; leave all existing exports intact.
- `tests/test_provenance_manifest.py` (create).

**Function Signatures**
- `sha256_file(path: Path) -> str` — full 64-hex SHA-256 of the file's bytes.
- `collect_input_files(master_file: Path) -> list[Path]` — `[master_file] + sorted(master_file.parent.glob("*.dss"))` deduplicated, existing files only (ASM-003).
- `git_commit(cwd: Path | None = None) -> str` — HEAD commit hex, or `"unknown"` on any failure (ASM-004).
- `write_manifest(run_dir: Path, *, command: str, master_file: Path, config: dict[str, Any] | None = None) -> Path` — writes `run_dir/manifest.json` (Spec §1), returns its path.
- `dump_result_json(run_dir: Path, kind: str, result: Any) -> Path` — writes `run_dir/<kind>.json` (Spec §2), returns its path.

**Test Specs**
- `test_manifest_has_full_hash_and_commit(tmp_path)`: copy `tests/fixtures/mini/Master.dss` into
  `tmp_path`, call `write_manifest(tmp_path, command="study", master_file=tmp_path/"Master.dss",
  config={"a": 1})` → parsed `manifest.json` has `schema_version == "1.0"`,
  `len(input_files[0]["sha256"]) == 64`, `input_files[0]["sha256"]` is all-hex, `command == "study"`,
  `config == {"a": 1}`, and `git_commit` is a non-empty string (may be `"unknown"` in a non-git
  checkout).
- `test_dump_result_json_round_trips(tmp_path)`:
  `dump_result_json(tmp_path, "snapshot", {"hc_sg_pct": 50.0})` →
  `json.loads((tmp_path/"snapshot.json").read_text())["result"] == {"hc_sg_pct": 50.0}` and
  `["kind"] == "snapshot"`.
- `test_collect_input_files_includes_siblings(tmp_path)`: create `tmp_path/Master.dss`,
  `tmp_path/Lines.dss`, `tmp_path/notes.txt` → `collect_input_files(tmp_path/"Master.dss")` returns
  exactly the two `.dss` paths (Master first per dedup/sort), excludes `notes.txt`.
- `test_run_study_emits_manifest(tmp_path)`: build a minimal `StudyConfig(master_file=Path(
  "tests/fixtures/mini/Master.dss"), output_dir=tmp_path, hca_penetrations_pct=[0.0, 50.0])`, run
  `run_study(cfg)` → `(tmp_path/"manifest.json").exists()` and
  `(tmp_path/"hosting_capacity.json").exists()`; `run_meta.json` still exists (back-compat).

**Dependencies**
- None (first phase).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_provenance_manifest.py` → all pass.
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py` passes unmodified.
- [ ] `PYTHONPATH= uv run ruff check src tests` and `PYTHONPATH= uv run mypy` both green.
- [ ] `PYTHONPATH= uv run dss-grid study examples/study-4160.yaml` writes `runs/study-4160/manifest.json`
  containing a 64-hex `input_files[*].sha256` (manual).

**Phase Risks**
- **RISK-01-01:** `cfg.model_dump(mode="json")` may contain `Path` objects that are not JSON-native.
  Mitigation: `write_manifest`/`dump_result_json` serialize with `default=str`; assert the file
  parses in the test.

### PHASE-02 - Measured Validation Artifact
**Goal**
Turn the dev-only partner-agreement assertion into a computed, reported deliverable
(`dss-grid validate`) that emits `validation.json` + `VALIDATION.md`, plus a committed *fingerprint*
(metrics + partner-file hashes, not partner data) that CI regression-guards. Ship v1.4.0.

**Tasks**
- [x] TASK-02-01: Create `src/dss_grid/validation.py`: `ValidationMetrics` dataclass, `compare_snapshot`,
  `validate`, `DEFAULT_TOLERANCES`, `write_fingerprint`, `check_fingerprint` (Spec §3).
- [x] TASK-02-02: `compare_snapshot` reads our written snapshot CSVs and the partner CSVs by the
  established column names (`"Bus"`/`"OpenDSS Value (p.u.)"` in `peak_voltages.csv`,
  `peak_under_voltages.csv`, `peak_over_voltages.csv`; `"Name"`/`"Loading (p.u.)"` in
  `peak_transformer_overloads.csv`, `peak_line_overloads.csv`; `Summary_data.csv` losses) — the same
  files `tests/test_phase1_snapshot.py::test_snapshot_matches_partner` uses — and computes Spec §3.
- [x] TASK-02-03: `validate` runs `analyze_snapshot(master_file, ...)`, writes our snapshot CSVs to a
  temp/working subdir via `write_snapshot_csvs`, calls `compare_snapshot`, writes
  `output_dir/validation.json` (metrics + pass booleans + tolerances) and `output_dir/VALIDATION.md`
  (a short human table), and also writes a `manifest.json` via PHASE-01's `write_manifest`.
- [x] TASK-02-04: Add a `validate` CLI command:
  `dss-grid validate <master_file> <partner_dir> --output-dir runs/validate` — prints a rich table
  and the overall PASS/FAIL, exits non-zero (`raise typer.Exit(code=1)`) when the run fails
  tolerances.
- [x] TASK-02-05: Add `write_fingerprint(metrics, partner_dir, path)` — writes
  `{"metrics": <rounded to 6 dp>, "partner_files": [{"name","sha256"}...], "tolerances": ...}`; and
  `check_fingerprint(current: ValidationMetrics, fingerprint_path) -> bool` comparing rounded
  metrics within `1e-6`.
- [x] TASK-02-06: Author `tests/fixtures/validation/udico_fingerprint.json` **only if** the partner
  `ref/` tree is present at authoring time (generate via a one-off `dss-grid validate` on
  `ref/.../475`); commit the fingerprint (it contains hashes + scalar metrics, never partner CSV
  rows). If `ref/` is absent, skip creating the file and note it in the test docstring so the
  fingerprint test self-skips (see Test Specs) — the executor is not blocked.
- [x] TASK-02-07: Create `tests/test_validation.py` per Test Specs.
- [x] TASK-02-08: Bump version to `1.4.0` (both files), add `CHANGELOG.md` `## [1.4.0]` section
  (Added: provenance manifest + typed result JSON, `dss-grid validate` + fingerprint), commit, tag
  `v1.4.0`.

**File Changes**
- `src/dss_grid/validation.py` (create): metrics + comparison + report writers + fingerprint.
- `src/dss_grid/cli.py` (modify): add the `validate` command only (lazy imports inside the function,
  matching the file's style).
- `tests/fixtures/validation/udico_fingerprint.json` (create — conditional per TASK-02-06).
- `tests/test_validation.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): release bookkeeping.
- `README.md` (modify): add a "Validation" subsection documenting `dss-grid validate` and the
  fingerprint (command count 16 → 17).

**Function Signatures**
- `ValidationMetrics` (dataclass): `n_buses: int`, `voltage_rmse_pu: float`,
  `voltage_max_abs_err_pu: float`, `violation_jaccard: float`, `xfmr_loading_max_abs_err_pu: float`,
  `line_loading_max_abs_err_pu: float`, `summary_loss_rel_err: float`; method
  `passes(tolerances: dict[str, float]) -> bool` (Spec §3).
- `compare_snapshot(computed_dir: Path, partner_dir: Path) -> ValidationMetrics` — computes Spec §3
  from the two CSV sets.
- `validate(master_file: Path, partner_dir: Path, output_dir: Path, tolerances: dict[str, float] | None = None) -> dict[str, Any]` — returns `{"metrics": {...}, "passed": bool, "tolerances": {...}}`; writes `validation.json` + `VALIDATION.md` + `manifest.json`.
- `write_fingerprint(metrics: ValidationMetrics, partner_dir: Path, path: Path) -> Path`.
- `check_fingerprint(current: ValidationMetrics, fingerprint_path: Path) -> bool`.

**Test Specs**
- `test_compare_snapshot_perfect_agreement(tmp_path)`: write identical `peak_voltages.csv` (columns
  `Bus,OpenDSS Value (p.u.)`, rows `busA,0.98`/`busB,1.01`) and empty over/under/overload CSVs and a
  `Summary_data.csv` with equal losses into `tmp_path/computed` and `tmp_path/partner` →
  `compare_snapshot(...)` gives `voltage_rmse_pu == 0.0`, `voltage_max_abs_err_pu == 0.0`,
  `violation_jaccard == 1.0` (empty union defined as perfect), `summary_loss_rel_err == 0.0`; and
  `.passes(DEFAULT_TOLERANCES) is True`.
- `test_compare_snapshot_detects_voltage_error(tmp_path)`: partner `busA,0.98` vs computed
  `busA,0.99` → `voltage_max_abs_err_pu == pytest.approx(0.01)` and `.passes(DEFAULT_TOLERANCES) is
  False`.
- `test_validate_writes_artifacts(tmp_path)`: use the mini feeder as both model and its own partner
  by first running `analyze_snapshot` + `write_snapshot_csvs` into `tmp_path/partner`, then
  `validate(MINI, tmp_path/"partner", tmp_path/"out")` → `(tmp_path/"out"/"validation.json").exists()`
  and `(tmp_path/"out"/"VALIDATION.md").exists()` and returned `passed is True` (self-comparison is
  exact).
- `test_fingerprint_round_trip(tmp_path)`: `write_fingerprint(m, tmp_path/"partner", tmp_path/"fp.json")`
  then `check_fingerprint(m, tmp_path/"fp.json") is True`; a metrics object differing by `> 1e-6` in
  any field → `False`.
- `test_udico_fingerprint_regression()`: `skipif` the partner `ref/` tree
  (`REF_ROOT` per `tests/test_phase1_snapshot.py`) OR `tests/fixtures/validation/udico_fingerprint.json`
  is absent; otherwise run `validate` on `REF_ROOT/"475"` and assert `check_fingerprint(metrics,
  fixture) is True` (agreement unchanged since the fingerprint was captured).

**Dependencies**
- PHASE-01 (`write_manifest` used by `validate`).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_validation.py` → all pass (the UDICO
  regression test skips cleanly when `ref/` is absent).
- [ ] `PYTHONPATH= uv run dss-grid validate tests/fixtures/mini/Master.dss <self-partner-dir> --output-dir runs/validate`
  writes `runs/validate/validation.json` with a `passed` field (manual; build the self-partner dir
  as in the test).
- [ ] `git tag` lists `v1.4.0`; ruff + mypy green.

**Phase Risks**
- **RISK-02-01:** Partner CSV schemas may differ subtly from ours (extra columns, ordering).
  Mitigation: read only the exact columns named in TASK-02-02, compare as key→value maps (as the
  existing ref test does), and treat missing optional files (e.g. no over-voltages) as empty sets.
- **RISK-02-02:** The UDICO fingerprint can only be authored where `ref/` exists. Mitigation: the
  regression test self-skips without it; the fingerprint is committed by whoever holds `ref/`, and
  the plan does not block on it.

### PHASE-03 - Real Solar & Load Profiles
**Goal**
Let TEA and QSTS consume real 8760 profiles — a measured/CSV load and an offline-cached PVWatts
solar shape — that conserve energy and drive both grid impact and economics from the same shapes.
Default behavior (no profiles supplied) is byte-for-byte unchanged. Ship v1.5.0.

**Tasks**
- [x] TASK-03-01: Create `src/dss_grid/profiles.py`: `ProfileCacheMissing` exception,
  `load_profile_csv`, `industrial_load_shape_24` (ASM-006/Spec §4), `pvwatts_pv_profile` (ASM-005),
  `resample_8760_to_24` (Spec §4), `shape_daily_load` (Spec §4 energy conservation).
- [x] TASK-03-02: In `studies.py::run_tea_study`, add keyword params
  `load_profile_csv: Path | None = None`, `pv_profile_csv: Path | None = None`. When either is
  supplied, build `load_24`/`pv_24` from them via `profiles.*` (Spec §4) instead of the current
  flat/bell literals; when both are `None`, keep the existing literals exactly (back-compat —
  CON-001/CON-003). Record which profiles were used in the existing `write_run_meta` `extra` dict
  (`"load_profile","pv_profile"`).
- [x] TASK-03-03: In `solver.py::solve_timeseries`, add an optional
  `load_shape: list[float] | None = None`, `pv_shape: list[float] | None = None`; when supplied use
  them in place of `_synthetic_load_shape(n_steps)`/`_synthetic_pv_shape(n_steps)` (validate length
  == `n_steps`, else `ValueError`). Default `None` preserves current behavior.
- [x] TASK-03-04: Add public `synthetic_load_shape(n_steps)` / `synthetic_pv_shape(n_steps)`
  wrappers in `solver.py` delegating to the existing private functions (so `profiles.py`/tests can
  import stable shapes without touching privates).
- [x] TASK-03-05: Add CLI options to the existing `tea` command: `--load-profile PATH`,
  `--pv-profile PATH` (both default `None`), threaded into `run_tea_study`.
- [x] TASK-03-06: Commit a tiny hermetic fixture `tests/fixtures/profiles/pv_8760_sample.json`
  (a JSON list of 8760 floats in `[0,1]`, e.g. a repeated diurnal bell) and
  `tests/fixtures/profiles/load_8760_sample.csv` (column `kw`, 8760 rows) for tests.
- [x] TASK-03-07: Create `tests/test_profiles.py` per Test Specs; register no new marker.
- [x] TASK-03-08: Bump version `1.5.0` (both files), `CHANGELOG.md` `## [1.5.0]` (Added: profile
  ingestion for TEA + QSTS, PVWatts offline cache, industrial load archetype), commit, tag `v1.5.0`.

**File Changes**
- `src/dss_grid/profiles.py` (create).
- `src/dss_grid/studies.py` (modify): `run_tea_study` profile params + branch; nothing else.
- `src/dss_grid/solver.py` (modify): `solve_timeseries` optional shapes + two public wrappers.
- `src/dss_grid/cli.py` (modify): two options on `tea`.
- `tests/fixtures/profiles/pv_8760_sample.json` (create), `tests/fixtures/profiles/load_8760_sample.csv` (create).
- `tests/test_profiles.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): release bookkeeping.

**Function Signatures**
- `load_profile_csv(path: Path, column: str = "kw") -> list[float]` — the named column as floats.
- `industrial_load_shape_24() -> list[float]` — the 24 ASM-006 values (per-unit of peak).
- `pvwatts_pv_profile(lat: float, lon: float, *, cache_dir: Path, year: int = 2020, api_key: str | None = None) -> list[float]` — 8760 per-unit AC values; reads `cache_dir/pvwatts_<lat>_<lon>_<year>.json`, else fetches when `api_key`/`PVWATTS_API_KEY` set (and caches), else raises `ProfileCacheMissing` (ASM-005).
- `resample_8760_to_24(profile_8760: Sequence[float]) -> list[float]` — clock-hour mean (Spec §4).
- `shape_daily_load(load_kw: float, shape_24: Sequence[float]) -> list[float]` — energy-conserving 24-h kW (Spec §4).

**Test Specs**
- `test_industrial_shape_length_and_range()`: `len(industrial_load_shape_24()) == 24` and every
  value in `[0.5, 1.0]`.
- `test_shape_daily_load_conserves_energy()`:
  `sum(shape_daily_load(100.0, industrial_load_shape_24())) == pytest.approx(2400.0)` (24 × 100 kW).
- `test_resample_8760_to_24()`: `resample_8760_to_24([0.0,1.0]*4380)` → 24 values each
  `pytest.approx(0.5)`.
- `test_pvwatts_offline_raises(tmp_path, monkeypatch)`: `monkeypatch.delenv("PVWATTS_API_KEY",
  raising=False)`; `pvwatts_pv_profile(10.72, 106.95, cache_dir=tmp_path)` with no cache file →
  raises `ProfileCacheMissing`.
- `test_pvwatts_reads_cache(tmp_path)`: write `tmp_path/"pvwatts_10.72_106.95_2020.json"` = a JSON
  list of 8760 `0.5`s → `pvwatts_pv_profile(10.72,106.95,cache_dir=tmp_path)` returns a list of
  length 8760 all `== 0.5`, no network.
- `test_solve_timeseries_rejects_wrong_length()`: `solve_timeseries(MINI, n_steps=24,
  load_shape=[1.0]*23)` → raises `ValueError`.
- `test_run_tea_study_default_unchanged(...)`: with no profile args, the `load_24`/`pv_24` handed to
  `build_8760_profiles` equal the current literals (assert by monkeypatching
  `dss_grid.tea.build_8760_profiles` to record its args; scenario `"baseline"`, REopt fixture-
  replayed).

**Dependencies**
- PHASE-01 (release train / manifest available; no code dependency on PHASE-02).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_profiles.py` → all pass, no network.
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py` passes unmodified.
- [ ] `git tag` lists `v1.5.0`; ruff + mypy green.

**Phase Risks**
- **RISK-03-01:** Adding `httpx`/PVWatts fetch could pull a network call into a test path.
  Mitigation: fetch lives behind the `api_key` gate only; every test uses the cache path or asserts
  the raise; `httpx` is guarded with `pytest.importorskip("httpx")` where a fetch code path is
  exercised (it is an existing `[tea]` extra).
- **RISK-03-02:** Back-compat drift in `run_tea_study`. Mitigation: the default-args test
  (`test_run_tea_study_default_unchanged`) pins the exact literals passed to `build_8760_profiles`.

### PHASE-04 - Protection as a Real Binding Criterion
**Goal**
Replace the protection stub (which flags every bus when ratings are unknown and computes the fault
study on the PV-free base circuit) with a ratings-aware, PV-contribution-aware, default-OFF criterion
per Spec §5, and expose a `dss-grid protection` report. Intentionally re-capture the mini-feeder
golden. Ship v1.6.0.

**Tasks**
- [x] TASK-04-01: In `checks.py`, add keyword `flag_unknown: bool = False` to
  `check_fault_current_violations`; when `ratings is None and not flag_unknown` return `{}`. Preserve
  the legacy `-1.0` behavior only when `flag_unknown=True`. Update the existing
  `tests/test_phase2_protection.py::test_no_ratings_flags_unknown` to call with `flag_unknown=True`
  (its intent is the legacy path) — leave the other protection unit tests unchanged.
- [x] TASK-04-02: Create `src/dss_grid/protection.py`: `parse_interrupting_ratings`,
  `fault_study_in_place`, `fault_current_contribution`, `check_protection_impact` (Spec §5).
- [x] TASK-04-03: In `solver.py`, add `fault_study_in_place(dss) -> dict[str, float]` that runs the
  fault study on the **already-loaded** circuit (`Set Mode=Faultstudy`; `Solve`; collect `Bus.Isc()`;
  restore `Set Mode=SnapShot`) **without** `Clear`/`Redirect`, so it reflects the current PV-scaled
  state. Keep the existing `fault_study(master_file, dss=None)` for callers that want a fresh solve.
- [x] TASK-04-04: In `hosting_capacity.py::sweep`, add params
  `interrupting_ratings: dict[str, float] | None = None`, `protection_margin_pct: float | None = None`.
  Compute a per-scenario `faults_base` once at the minimum penetration via `fault_study_in_place`,
  and `faults_pen` per level via `fault_study_in_place` (replacing the current
  `fault_study(master_file, dss=dss)` call that rebuilds the circuit). Set
  `n_protection_violations = check_protection_impact(faults_base, faults_pen, ratings, margin_pct)`
  (Spec §5). With `ratings` empty/None ⇒ 0 (ASM-007).
- [x] TASK-04-05: Thread config: in `studies.py::run_study`, pass
  `interrupting_ratings=<from cfg>` and `protection_margin_pct=<from cfg>` into `sweep`. Add
  `protection_margin_pct: float | None = None` to `HostingCapacityConfig` and `StudyConfig`
  (`interrupting_ratings` already exists on `HostingCapacityConfig`; add it to `StudyConfig` too).
- [x] TASK-04-06: Add a `protection` CLI command:
  `dss-grid protection <master_file> --sweep 0,50,100 --output-dir runs/protection` that runs the
  sweep with an in-place fault study, writes `protection.csv` (per bus: baseline kA, at-max-pen kA,
  delta kA, rating if known, flagged bool) via a new `write_protection_csv(run_dir, rows) -> Path`
  in `reporting/csv.py`, and prints a rich table.
- [x] TASK-04-07: **Re-capture the golden** (CON-001): run
  `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py -x` to observe the new
  `hosting_capacity_sg`/`_of` values on the mini feeder (protection no longer spuriously binds),
  then update the two asserted literals in
  `tests/test_golden_mini_feeder.py::test_golden_hosting_capacity_sweep` and add a docstring line:
  "HC literals updated 2026-07-15: protection criterion fixed (was flagging every bus); mini feeder
  now binds on <criterion> at <level>%." Do not change the snapshot-scalar test.
- [x] TASK-04-08: Create `tests/test_protection_criterion.py` per Test Specs.
- [x] TASK-04-09: Bump version `1.6.0` (both files), `CHANGELOG.md` `## [1.6.0]` (Fixed: protection
  criterion no longer flags every bus / now PV-aware; Added: `dss-grid protection`, protection config
  threading), commit, tag `v1.6.0`.

**File Changes**
- `src/dss_grid/checks.py` (modify): `flag_unknown` keyword only; existing logic otherwise intact.
- `src/dss_grid/protection.py` (create).
- `src/dss_grid/solver.py` (modify): add `fault_study_in_place`; leave `fault_study` as-is.
- `src/dss_grid/hosting_capacity.py` (modify): `sweep` params + baseline/per-level in-place fault
  study + Spec §5 protection count; leave `exact_hosting_capacity`/`locational_hosting_capacity`
  untouched.
- `src/dss_grid/config.py` (modify): add `protection_margin_pct` to `HostingCapacityConfig` and
  `StudyConfig`; add `interrupting_ratings` to `StudyConfig`.
- `src/dss_grid/studies.py` (modify): thread the two protection params into `sweep`.
- `src/dss_grid/reporting/csv.py` (modify): `write_protection_csv`.
- `src/dss_grid/cli.py` (modify): add the `protection` command.
- `tests/test_phase2_protection.py` (modify): one call gains `flag_unknown=True`.
- `tests/test_golden_mini_feeder.py` (modify): re-captured HC literals + docstring note.
- `tests/test_protection_criterion.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): release bookkeeping.

**Function Signatures**
- `check_fault_current_violations(fault_currents: dict[str, float], ratings: dict[str, float] | None = None, *, flag_unknown: bool = False) -> dict[str, float]` — unchanged return shape; `flag_unknown` restores the legacy `-1.0` behavior.
- `fault_study_in_place(dss: Any) -> dict[str, float]` — `{bus: Isc_kA}` on the currently-loaded circuit, no re-`Redirect`.
- `parse_interrupting_ratings(master_file: Path) -> dict[str, float]` — reads a sidecar `<master_dir>/interrupting_ratings.yaml` (`{bus_or_device: kA}`) if present, else `{}`.
- `fault_current_contribution(faults_base: dict[str, float], faults_pen: dict[str, float]) -> dict[str, float]` — per-bus `faults_pen[b] - faults_base.get(b, 0.0)`.
- `check_protection_impact(faults_base: dict[str, float], faults_pen: dict[str, float], ratings: dict[str, float] | None, *, margin_pct: float | None = None) -> int` — the Spec §5 violation count.
- `sweep(..., interrupting_ratings: dict[str, float] | None = None, protection_margin_pct: float | None = None)` — new trailing keywords; all existing params/return unchanged.
- `write_protection_csv(run_dir: Path, rows: list[dict[str, Any]]) -> Path`.

**Test Specs**
- `test_no_ratings_no_violations()`: `check_fault_current_violations({"a":5.0,"b":12.0})` (default
  `flag_unknown=False`, `ratings=None`) → `{}`.
- `test_legacy_flag_unknown()`: `check_fault_current_violations({"a":5.0,"b":0.0}, flag_unknown=True)`
  → `{"a": -1.0}`.
- `test_check_protection_impact_rating_exceed()`:
  `check_protection_impact({"a":1.0}, {"a":5.0}, {"a":4.0})` → `1` (5 > 4); with ratings `{"a":6.0}`
  → `0`.
- `test_check_protection_impact_margin()`:
  `check_protection_impact({"a":2.0}, {"a":3.5}, {"a":4.0}, margin_pct=50.0)` → `0` (3.5 ≤ 4.0 and
  3.5 not > 4.0·0.5); `check_protection_impact({"a":2.0}, {"a":3.1}, {"a":3.0}, margin_pct=0.0)` → `1`
  (3.1 > 3.0).
- `test_sweep_no_ratings_protection_zero()`:
  `sweep(MINI, [0.0, 100.0])` → every sample has `n_protection_violations == 0` (ASM-007 default).
- `test_fault_study_in_place_matches_fresh()`: after `Clear`+`Redirect(MINI)`+`Solve` on a loaded
  `dss`, `fault_study_in_place(dss)` keys equal `fault_study(MINI)` keys (same buses).
- Golden: `tests/test_golden_mini_feeder.py::test_golden_hosting_capacity_sweep` passes with the
  updated literals.

**Dependencies**
- PHASE-01 (release train; no code dependency on PHASE-02/03).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_protection_criterion.py tests/test_phase2_protection.py tests/test_golden_mini_feeder.py` → all pass.
- [ ] `grep -n "flag_unknown" src/dss_grid/checks.py` returns the new keyword; `sweep` no longer
  calls `fault_study(master_file, dss=dss)` (verify: `grep -n "fault_study(" src/dss_grid/hosting_capacity.py`
  shows the in-place variant).
- [ ] `PYTHONPATH= uv run dss-grid protection tests/fixtures/mini/Master.dss --output-dir runs/protection`
  writes `runs/protection/protection.csv` (manual).
- [ ] `git tag` lists `v1.6.0`; ruff + mypy green; full suite green.

**Phase Risks**
- **RISK-04-01:** The golden re-capture could mask an unrelated regression. Mitigation: change ONLY
  the two HC literals; the snapshot-scalar test and per-level min-voltage literals must stay
  unchanged (they are independent of protection). If any non-HC literal shifts, stop and investigate.
- **RISK-04-02:** `fault_study_in_place` toggling `Mode` mid-sweep could leave the solution in
  fault-study mode. Mitigation: always restore `Set Mode=SnapShot` in a `finally`; the next sweep
  iteration re-`Clear`/`Redirect`s regardless.

### PHASE-05 - Stochastic Hosting Capacity + Solve Cache
**Goal**
Quantify HC uncertainty with Monte-Carlo siting (P10/P50/P90) over a content-addressed solve cache
that skips identical re-solves, and expose `dss-grid stochastic`. Ship v1.7.0.

**Tasks**
- [x] TASK-05-01: Create `src/dss_grid/solve_cache.py`: a `SolveCache` keyed on
  `sha256(model_input_hashes + sorted(params_json))` → cached `{min_pu, max_pu, losses_kw,
  n_*_violations, converged}` stored as JSON under a cache dir; `get`/`put`/`key` methods; a
  `disabled` flag (default off in tests via a fresh `tmp_path`).
- [x] TASK-05-02: Add `stochastic_hosting_capacity(master_file, penetration_pct, *, n_trials=50,
  seed=0, scenarios=None, cache=None, **sweep_bounds) -> StochasticHCResult` to
  `hosting_capacity.py` implementing ASM-008: per trial, synthesize PV totaling `penetration_pct`
  across a random load-bus subset, solve, record whether the trial is violation-free; return the
  distribution + P10/P50/P90 of the largest violation-free penetration across a provided
  `penetrations_pct` ladder.
- [x] TASK-05-03: Add `StochasticHCResult` dataclass: `penetrations_pct: list[float]`,
  `n_trials: int`, `seed: int`, `p10_pct: float`, `p50_pct: float`, `p90_pct: float`,
  `trial_hc_pct: list[float]`.
- [x] TASK-05-04: Add a `stochastic` CLI command:
  `dss-grid stochastic <master_file> --sweep 0,25,50,100 --n-trials 50 --seed 0 --output-dir
  runs/stochastic` → writes `stochastic_hca.csv` (one row per trial) + `stochastic.json`
  (`StochasticHCResult` via `dump_result_json`) + `manifest.json`, and prints P10/P50/P90.
- [x] TASK-05-05: Add a percentile-band figure `_fig_stochastic_hc(df)` to `reporting/figures.py`
  and a `write_stochastic_csv(run_dir, result) -> Path` to `reporting/csv.py`.
- [x] TASK-05-06: Mark the new stochastic test module `slow` (many solves) via
  `pytestmark = pytest.mark.slow`; keep a fast, low-`n_trials` determinism test un-marked.
- [x] TASK-05-07: Create `tests/test_stochastic_hc.py` and `tests/test_solve_cache.py` per Test Specs.
- [x] TASK-05-08: Bump version `1.7.0` (both files), `CHANGELOG.md` `## [1.7.0]` (Added: stochastic
  HC with P10/P50/P90, content-addressed solve cache, `dss-grid stochastic`), commit, tag `v1.7.0`.

**File Changes**
- `src/dss_grid/solve_cache.py` (create).
- `src/dss_grid/hosting_capacity.py` (modify): `StochasticHCResult` + `stochastic_hosting_capacity`;
  optional `cache` param on the internal solve path (keep `sweep`'s public signature unless cache is
  opt-in via a new trailing keyword `cache: SolveCache | None = None`).
- `src/dss_grid/reporting/figures.py` (modify): `_fig_stochastic_hc`.
- `src/dss_grid/reporting/csv.py` (modify): `write_stochastic_csv`.
- `src/dss_grid/cli.py` (modify): add the `stochastic` command.
- `tests/test_stochastic_hc.py` (create), `tests/test_solve_cache.py` (create).
- `pyproject.toml`, `src/dss_grid/__init__.py`, `CHANGELOG.md` (modify): release bookkeeping.

**Function Signatures**
- `SolveCache(cache_dir: Path, *, disabled: bool = False)`; `key(input_hashes: list[str], params: dict[str, Any]) -> str`; `get(key: str) -> dict[str, Any] | None`; `put(key: str, value: dict[str, Any]) -> None`.
- `stochastic_hosting_capacity(master_file: Path, penetrations_pct: list[float], *, n_trials: int = 50, seed: int = 0, scenarios: list[dict[str, Any]] | None = None, cache: "SolveCache | None" = None, upper_pu: float = 1.05, lower_pu: float = 0.95, transformer_max_pu: float = 1.0, line_max_pu: float = 1.0) -> StochasticHCResult` — the P10/P50/P90 HC distribution (ASM-008).
- `write_stochastic_csv(run_dir: Path, result: StochasticHCResult) -> Path`.

**Test Specs**
- `test_solve_cache_round_trip(tmp_path)`: `c = SolveCache(tmp_path)`;
  `k = c.key(["deadbeef"], {"p": 50.0})`; `c.get(k) is None`; `c.put(k, {"min_pu": 0.98})`;
  `c.get(k) == {"min_pu": 0.98}`; a second `SolveCache(tmp_path)` also returns it (persisted).
- `test_solve_cache_key_stable()`: `c.key(["h1"], {"a":1,"b":2}) == c.key(["h1"], {"b":2,"a":1})`
  (param order independent) and differs from `c.key(["h2"], {"a":1,"b":2})`.
- `test_stochastic_determinism()` (fast, un-marked): `stochastic_hosting_capacity(MINI, [0.0, 50.0],
  n_trials=4, seed=0)` called twice → identical `trial_hc_pct` and identical `p50_pct` (seeded RNG).
- `test_stochastic_percentiles_ordered()` (marked `slow`): with `n_trials=20`, result satisfies
  `p10_pct <= p50_pct <= p90_pct` and every `trial_hc_pct` value is drawn from
  `{0.0, 25.0, 50.0, 100.0}` when swept over that ladder.
- `test_stochastic_writes_json(tmp_path)`: the `stochastic` code path writes `stochastic.json` whose
  `["result"]["p50_pct"]` is a float and `manifest.json` alongside.

**Dependencies**
- PHASE-01 (`dump_result_json`/`write_manifest` used by the command).

**Exit Criteria**
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_solve_cache.py tests/test_stochastic_hc.py -m "not slow"` → fast tests pass.
- [ ] `PYTHONPATH= uv run python -m pytest -q tests/test_stochastic_hc.py` → all (incl. slow) pass.
- [ ] `PYTHONPATH= uv run dss-grid stochastic tests/fixtures/mini/Master.dss --sweep 0,50 --n-trials 5 --output-dir runs/stochastic`
  prints P10/P50/P90 and writes `stochastic.json` (manual).
- [ ] `git tag` lists `v1.7.0`; ruff + mypy green; full suite green.

**Phase Risks**
- **RISK-05-01:** Monte-Carlo over real solves is slow. Mitigation: default `n_trials=50` but keep
  the CLI arg; mark heavy tests `slow`; the solve cache collapses duplicate (subset, penetration)
  draws.
- **RISK-05-02:** RNG non-determinism across platforms. Mitigation: use `random.Random(seed)`
  explicitly (not the global module RNG or numpy default) and assert determinism in a fast test.

## Gotchas
- **The mini-feeder golden HC binds at 0% *because of the protection stub*, not physics.** Verified:
  `sweep()` calls `check_fault_current_violations(fault_currents)` with `ratings=None`, which flags
  every energized bus as `-1.0`, so `n_protection_violations` is large at every level and
  `hosting_capacity_sg/of == 0.0`. PHASE-01..03 MUST keep the golden unchanged (do not touch
  protection); PHASE-04 fixes protection and MUST re-capture the two HC literals in the same commit.
- **`sweep()`'s fault study currently runs on the PV-free base circuit.** `fault_study(master_file,
  dss=dss)` does `Clear`+`Redirect(master)`, discarding the PV scaling — so protection is inert to
  PV. PHASE-04 replaces it with `fault_study_in_place(dss)` to reflect DER fault contribution.
- **Units:** hosting-capacity CSV carries BOTH `"PV penetration (%)"` and `"PV (kW)"` — they are not
  interchangeable; `read_run_inputs` prefers the kW column. TEA currency is USD; VND tariffs convert
  at `fx_vnd_per_usd` (default 25,000). Fault currents are kA (converted from A in `fault_study`).
  PVWatts profiles are unitless per-unit of system capacity; load profiles are kW.
- **Energy conservation:** any new load shaping MUST renormalize so the shaped day equals the flat
  day's energy (Spec §4) — otherwise NPV changes reflect magnitude, not shape, and the economics
  become non-comparable across scenarios.
- **Version in two places:** every release phase edits BOTH `pyproject.toml` and
  `src/dss_grid/__init__.py`; a mismatch makes `manifest.json`'s `dss_grid_version` wrong.
- **No network in tests (CON-002):** PVWatts and REopt are cache/fixture-only; guard any
  fetch-exercising test with the API-key env var and `pytest.importorskip("httpx")`.
- **Lazy imports:** every `cli.py` command and the `studies.py` functions import their deps *inside*
  the function body (so importing the package stays cheap and OpenDSS-free) — follow that pattern for
  all new commands and study functions; monkeypatch tests rely on it.
- **`from __future__ import annotations`** heads every module; new third-party imports without type
  stubs need a `[[tool.mypy.overrides]]` entry in `pyproject.toml` (mypy runs `ignore_missing_imports=false`).

## Verification Strategy
- **TEST-001 (full suite):** `PYTHONPATH= uv run python -m pytest -q` → `0 failed` (adds the new
  test modules to the prior ~185; slow tier included).
- **TEST-002 (fast tier):** `PYTHONPATH= uv run python -m pytest -q -m "not slow"` → `0 failed`,
  wall time < 30 s.
- **TEST-003 (golden unchanged through P03):** `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py`
  passes on `main` after PHASE-01, PHASE-02, PHASE-03 with no edits to that file.
- **TEST-004 (golden re-captured in P04):** after PHASE-04,
  `PYTHONPATH= uv run python -m pytest -q tests/test_golden_mini_feeder.py` passes with exactly two
  HC literals changed and the docstring note present (`git diff tests/test_golden_mini_feeder.py`
  shows only those lines).
- **TEST-005 (lint/type):** `PYTHONPATH= uv run ruff check src tests` → clean;
  `PYTHONPATH= uv run mypy` → `Success`.
- **MANUAL-001 (provenance):** `PYTHONPATH= uv run dss-grid study examples/study-4160.yaml` then
  inspect `runs/study-4160/manifest.json` — `input_files[*].sha256` are 64-hex, `git_commit` is set,
  `hosting_capacity.json` exists.
- **MANUAL-002 (validation self-test):** build a self-partner dir (run `analyze_snapshot` +
  `write_snapshot_csvs` on the mini feeder), then
  `PYTHONPATH= uv run dss-grid validate tests/fixtures/mini/Master.dss <self-partner-dir> --output-dir runs/validate`
  → `runs/validate/validation.json` shows `"passed": true` (exact self-comparison).
- **MANUAL-003 (protection):** `PYTHONPATH= uv run dss-grid protection tests/fixtures/mini/Master.dss --sweep 0,50,100 --output-dir runs/protection`
  → `protection.csv` present; with no ratings, `flagged` is `false` for all rows.
- **MANUAL-004 (stochastic):** `PYTHONPATH= uv run dss-grid stochastic tests/fixtures/mini/Master.dss --sweep 0,50 --n-trials 5 --seed 0 --output-dir runs/stochastic`
  → prints ordered P10 ≤ P50 ≤ P90; re-running with the same seed prints identical values.
- **OBS-001 (tags):** `git tag` lists `v1.4.0`, `v1.5.0`, `v1.6.0`, `v1.7.0` after the respective
  phases; each release commit updates `CHANGELOG.md` and both version files.

## Risks and Alternatives
- **RISK-001:** The most impactful behavior change in the plan is the protection fix, which shifts
  the golden HC. Mitigation: it is isolated to PHASE-04, its intent is documented in CON-001 / the
  golden docstring, and only two literals may move — any other literal shift is treated as a
  regression to investigate before shipping.
- **RISK-002:** F1's UDICO fingerprint can only be authored where the proprietary `ref/` tree
  exists; without it the replication claim stays un-guarded in CI. Mitigation: all machinery
  (`validate`, `write_fingerprint`, self-comparison tests) is exercised hermetically on the mini
  feeder; the UDICO regression self-skips and is committed by whoever holds `ref/`.
- **ALT-001:** Rewrite every result `@dataclass` as a pydantic model rather than adding a JSON
  envelope + manifest. Rejected: high blast radius across many call sites, `TEAResult` is `frozen`,
  and CON-003/CON-004 freeze the CSV/façade surface — the additive envelope achieves the provenance
  and typed-serialization goals with near-zero risk.
- **ALT-002:** Fetch NSRDB PSM3 (full irradiance) instead of PVWatts AC. Rejected for now: PVWatts
  returns a ready AC per-unit shape (no separate PV-system model needed) and has a simpler hourly
  endpoint; PSM3 can be added later behind the same `profiles.py` interface.
- **ALT-003:** Build the interactive web surface (brainstorm F5) now. Rejected: it adds no analytical
  fidelity and depends on the typed-results layer; sequence it after this credibility-first arc.

## Suggested Next Step
Execute **PHASE-01** (typed results & provenance). It has no dependencies, is pure-additive (the
golden and all existing outputs stay byte-for-byte identical), and every later phase writes its
artifacts through `write_manifest`/`dump_result_json`. Verify its Exit Criteria (manifest emitted
with 64-hex hashes; golden unchanged; ruff/mypy green) before starting PHASE-02.
