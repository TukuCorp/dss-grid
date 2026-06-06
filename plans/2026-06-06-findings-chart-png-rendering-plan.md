---
title: "dss-grid Findings: Static Chart PNG Rendering (GAP-01)"
date: "2026-06-06"
status: "complete"
request: "Build the colleague-shareable dss-grid findings presentation — plan 1 of 2, covering GAP-01 (render slide-ready chart PNGs from dss-grid results) plus the GAP-06 export toolchain and GAP-07 canonical run directory."
plan_type: "multi-phase"
research_inputs:
  - "reports/2026-06-06-findings-presentation-gap-analysis.md"
---

# Plan: dss-grid Findings — Static Chart PNG Rendering (GAP-01)

## Objective
Produce slide-ready PNG charts of dss-grid's headline findings so a PowerPoint deck can embed them. Today every figure is an interactive Plotly chart written *into HTML*; PowerPoint needs static images. This plan delivers a reusable `write_chart_pngs` path (reusing the exact figures already built in `reporter.py`) plus the export toolchain and a pinned canonical data source. It is the first of two critical-path plans; the deck-assembly plan (`plans/2026-06-06-findings-deck-assembly-plan.md`) consumes its PNG output.

## Context Snapshot
- **Current state:** `reporter.write_html_report` (`src/dss_grid/reporter.py:184`) builds four Plotly `go.Figure`s inline — bus voltage histogram (`:204`), voltage percentile bar (`:215`), distance-vs-voltage scatter (`:226`), HC violations-vs-penetration curve (`:246`) — and serializes them with `plotly.io.to_html`. No static-image export exists. `kaleido` (Plotly's PNG backend) is **not** installed in `.venv`; `matplotlib>=3.8` **is** (a core dependency, `pyproject.toml:27`); `plotly` lives in the `report` optional extra (`pyproject.toml:41-44`).
- **Desired state:** A function `reporter.write_chart_pngs(run_dir, out_dir)` emits the same headline figures as standalone PNGs (~1600×900) into a deck assets folder, exposed via the CLI, with tests and clean ruff/mypy. PNGs for the canonical run exist on disk ready to drop into slides.
- **Key repo surfaces:** `src/dss_grid/reporter.py` (figure construction + `_read_run_csvs:159`, `_voltage_df:29`), `src/dss_grid/cli.py` (`report` command at `:217`; command registration pattern `@app.command()`), `pyproject.toml` (`report` extra + mypy overrides `:83-93`), `runs/p4_475/` (most complete run: snapshot + HC + CSVs), `tests/`.
- **Out of scope:** New analysis or re-solving feeders (only re-render existing CSVs); the slide narrative, branding, and `.pptx` assembly (covered by the deck-assembly plan); feeder-477 backfill (GAP-08, deferred).

## Research Inputs
- `reports/2026-06-06-findings-presentation-gap-analysis.md` — establishes GAP-01 as CRITICAL (deck has no figures without PNGs), names `reporter.py` figure builders as the reuse target, flags `kaleido` absence (GAP-06), and recommends pinning a canonical run dir (GAP-07, `runs/p4_475` is the most complete). Drives this plan's phase split: toolchain/data → render function → CLI + actual PNGs.

## Assumptions and Constraints
- **ASM-001:** The six headline charts are: (1) bus p.u.-voltage histogram, (2) voltage percentile curve, (3) distance-vs-voltage scatter, (4) HC violations-vs-PV% curve, (5) a baseline-violation summary bar (over/under-V, xfmr, line counts), (6) OpenDSS-vs-pandapower agreement scatter. #1–4 already exist as Plotly figures; #5 and #6 are small new figures (from `Summary_data.csv`/violation CSVs and `runs/p6_475/crosscheck.csv` respectively).
- **ASM-002:** `runs/p4_475/` is the canonical 475 run (snapshot + HC sweep + all CSVs present). The crosscheck chart, if wanted, sources `runs/p6_475/crosscheck.csv`.
- **CON-001:** Charts must render headless on Windows / Python 3.12 in `.venv` (no display). Both candidate backends (kaleido, matplotlib-Agg) satisfy this.
- **CON-002:** Repo standards are non-negotiable: ruff (`E,F,I,B,UP,RUF`, line-length 100) and mypy clean; any new untyped dep gets a `tool.mypy.overrides` entry (`pyproject.toml:83`).
- **DEC-001:** Figures are reused, not redesigned — the deck inherits the existing color/styling choices (`plotly_white`, the established marker colors) so HTML and PNG stay visually consistent.
- **DEC-002:** Export backend is **kaleido** (`fig.write_image()` on the existing `go.Figure`s); matplotlib remains the fallback only if kaleido fails to install/run headless. *(Resolved 2026-06-06.)*
- **DEC-003:** The OpenDSS-vs-pandapower agreement is rendered as chart #6 (not just quoted as text). *(Resolved 2026-06-06.)*

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Establish export toolchain + pin canonical data | None | Chosen backend installed/declared; `runs/p4_475` confirmed/regenerated as canonical |
| PHASE-02 | Refactor figures into shared builders + `write_chart_pngs` | PHASE-01 | `reporter.py` figure helpers + PNG export function |
| PHASE-03 | CLI wiring, tests, and generate the actual PNGs | PHASE-02 | `dss-grid charts` command, tests green, PNGs in `present/assets/` |

## Detailed Phases

### PHASE-01 - Export toolchain + canonical data
**Goal**
Decide and install the static-export backend, and pin the run directory the PNGs are rendered from.

**Tasks**
- [ ] TASK-01-01: Install the decided backend **kaleido** (DEC-002) — add `kaleido>=0.2` to the `report` extra in `pyproject.toml:41-44`; `pip install -e ".[report]"` into `.venv` and verify `import kaleido` + a smoke `fig.write_image()` succeeds headless.
- [ ] TASK-01-02: If kaleido fails to install/run on this Windows/3.12 env, fall back to matplotlib (already a core dep) — record the decision inline and proceed; the PHASE-02 builders then render via matplotlib instead.
- [ ] TASK-01-03: Confirm `runs/p4_475/` has every CSV the figures need (`peak_voltages.csv`, `bus_voltages.csv` with `Distance (km)`, `hosting_capacity.csv`, `Summary_data.csv`); if any are stale/missing, regenerate via `dss-grid solve` + `dss-grid hca` into a fresh canonical dir and record its path.
- [ ] TASK-01-04: Create the output location `present/assets/charts/` (deck-local, not gitignored) for rendered PNGs.

**Files / Surfaces**
- `pyproject.toml:41` — add the export backend to the `report` extra (and a mypy override at `:83` if kaleido ships no stubs).
- `runs/p4_475/` — canonical CSV source; inspect for completeness.
- `present/assets/charts/` — new PNG output dir.

**Dependencies**
- None.

**Exit Criteria**
- [ ] `python -c "import plotly.graph_objects as go; go.Figure().write_image('t.png')"` (or the matplotlib fallback) succeeds in `.venv`.
- [ ] Canonical run dir confirmed with all required CSVs present.

**Phase Risks**
- **RISK-01-01:** kaleido has a history of Windows install/runtime friction. Mitigation: matplotlib fallback (TASK-01-02) keeps the plan unblocked since it is already installed.

### PHASE-02 - Shared figure builders + PNG export
**Goal**
Extract the inline figure construction into reusable builders and add `write_chart_pngs` so HTML and PNG share one source of truth.

**Tasks**
- [ ] TASK-02-01: Refactor the four inline blocks in `write_html_report` (`reporter.py:204-269`) into pure helpers returning `go.Figure` — e.g. `_fig_voltage_hist(pv)`, `_fig_voltage_percentiles(pv)`, `_fig_distance_scatter(bv)`, `_fig_hca_curve(hca)` — and have `write_html_report` call them (behavior-preserving; HTML output must be unchanged).
- [ ] TASK-02-02: Add `_fig_violation_summary(data)` building the new baseline-violation bar chart from `Summary_data.csv` / violation CSVs (ASM-001 #5), and `_fig_crosscheck(df)` building the OpenDSS-vs-pandapower agreement scatter from `runs/p6_475/crosscheck.csv` (ASM-001 #6, DEC-003). Add `crosscheck` to the `_read_run_csvs` map (`reporter.py:165`) so it loads when present.
- [ ] TASK-02-03: Implement `write_chart_pngs(run_dir, out_dir, *, scale=2, width=1600, height=900) -> list[Path]` — call `_read_run_csvs`, build each available figure, export to PNG via kaleido `fig.write_image(...)`, skip figures whose CSV is absent, return written paths. Use stable filenames (`voltage_histogram.png`, `voltage_percentiles.png`, `distance_scatter.png`, `hosting_capacity.png`, `violation_summary.png`, `crosscheck.png`).
- [ ] TASK-02-04: Keep `plotly`/`kaleido` imports lazy/inside the function (matches the existing lazy-import style at `reporter.py:192`) so the core engine still imports without the `report` extra.

**Files / Surfaces**
- `src/dss_grid/reporter.py` — refactor `:184-289`, add `write_chart_pngs` + `_fig_*` helpers.

**Dependencies**
- PHASE-01 (backend available).

**Exit Criteria**
- [ ] `write_html_report` output is byte-unchanged for `runs/p4_475` after the refactor (diff the regenerated `report.html`).
- [ ] `write_chart_pngs("runs/p4_475", "present/assets/charts")` writes ≥4 non-empty PNGs.

**Phase Risks**
- **RISK-02-01:** Refactor accidentally alters HTML output. Mitigation: snapshot `report.html` before/after and diff (exit criterion).

### PHASE-03 - CLI, tests, and generated PNGs
**Goal**
Expose PNG export on the CLI, cover it with tests, and produce the actual deck assets.

**Tasks**
- [ ] TASK-03-01: Add a CLI surface following the `@app.command()` pattern (`cli.py:217` `report`) — either a new `charts(run_dir: Path, out_dir: Path = Path("present/assets/charts"))` command or a `--png/--png-dir` option on `report`. Prefer a dedicated `charts` command for discoverability.
- [ ] TASK-03-02: Add `tests/test_reporter_charts.py` — run `write_chart_pngs` against a fixture run dir (reuse `tests/fixtures/mini` or a tmp dir seeded with minimal CSVs), assert expected PNG files exist and are non-empty (>1 KB). Mark with a skip if the export backend is unavailable, consistent with existing optional-dep test gating.
- [ ] TASK-03-03: Update `pyproject.toml` mypy overrides if needed; run `ruff check`, `mypy`, `pytest -q` until clean/green.
- [ ] TASK-03-04: Generate the canonical PNGs into `present/assets/charts/` — charts #1–5 from `runs/p4_475/` and the crosscheck (#6) from `runs/p6_475/` — and eyeball each for legibility at slide scale (titles, axis labels, no clipping).

**Files / Surfaces**
- `src/dss_grid/cli.py` — new `charts` command.
- `tests/test_reporter_charts.py` — new test.
- `pyproject.toml` — mypy override / extra adjustments.
- `present/assets/charts/*.png` — generated deck assets.

**Dependencies**
- PHASE-02.

**Exit Criteria**
- [ ] `dss-grid charts runs/p4_475` writes the PNG set and exits 0.
- [ ] `pytest -q` green; `ruff check` and `mypy` clean.
- [ ] `present/assets/charts/` contains the 6 headline PNGs, visually legible.

**Phase Risks**
- **RISK-03-01:** PNGs are legible on screen but cramped at slide scale. Mitigation: render at `width=1600,height=900,scale=2` and review before handing to the deck-assembly plan.

## Verification Strategy
- **TEST-001:** `pytest -q tests/test_reporter_charts.py` — asserts PNG files written and non-empty.
- **TEST-002:** `ruff check .` and `mypy` — repo lint/type gates stay clean.
- **MANUAL-001:** Diff regenerated `runs/p4_475/report.html` before vs. after the PHASE-02 refactor to prove HTML output is unchanged.
- **MANUAL-002:** Open each PNG in `present/assets/charts/` and confirm titles/axes are readable at ~25 cm slide width.
- **OBS-001:** N/A (offline batch rendering; no runtime service).

## Risks and Alternatives
- **RISK-001:** kaleido install/runtime instability on Windows blocks export. Mitigation: matplotlib fallback (already a core dependency) renders the same five charts.
- **ALT-001:** Screenshot the existing Plotly HTML instead of programmatic export. Rejected — brittle, manual, non-reproducible, and resolution-limited versus `write_image`.
- **ALT-002:** Build charts only in matplotlib from scratch. Rejected as default — discards the already-correct Plotly figures and risks visual drift from the HTML reports; kept only as the fallback path.

## Grill Me
Both open questions were resolved on 2026-06-06 (see DEC-002, DEC-003):
1. **Q-001 (resolved → kaleido):** Export backend is kaleido — reuses the existing Plotly figures verbatim for guaranteed visual parity; matplotlib kept only as the headless fallback.
2. **Q-002 (resolved → render it):** The OpenDSS-vs-pandapower agreement is rendered as chart #6 from `runs/p6_475/crosscheck.csv`, not merely quoted as text.

No open clarification questions remain — the plan is execution-ready.

## Suggested Next Step
Begin PHASE-01 (install kaleido into the `report` extra, confirm canonical run dirs). On completion, the six PNGs in `present/assets/charts/` feed directly into `plans/2026-06-06-findings-deck-assembly-plan.md`.
