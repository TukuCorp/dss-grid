# activeContext — dss-grid

**Last updated:** 2026-06-16

## Full grid-analytic report — research → gap → plan (2026-06-16) 📋 planned

The prior hosting-capacity deliverable (Plans 1–2) was a **preliminary** study. Ran
research → gap → plan to scope a **full, study-grade** report, then **reconciled it
against the actual NREL framework** once located.

**NREL report provenance (key context):** the real NREL deliverable is
`C:\Users\tukum\Downloads\Vietnam_TEA Framework_UDICO.pdf` — *"Vietnam Industrial Park
Energy Assessments,"* Haley Ross & Sally Williams, NREL for the U.S. Dept. of State,
17 pp., **"Draft — For Review Purposes Only."** It is a **framework/roadmap**, not a
completed study. It confirms: NREL is the "partner" whose OpenDSS work `dss-grid`
replicated (`hross2` = Haley Ross in `ip_feeder.py`); **Allotrope Partners** is the IP's
advisory firm; the framework scopes **three** things — (1) rooftop solar+storage HCA,
(2) a **Private Wire / DPPA** grid-impact analysis, (3) a **capacity-expansion / TEA**
lens (NREL's unreleased **CADET**). NREL's stack = OpenDSS + OpenDSSDirect.py + SHIFT +
EMeRGE/DISCO (so `dss-grid` ≈ an open EMeRGE/DISCO). The report is *outside* the repo
(in `Downloads/`); a REopt/PySAM checkout sits at `Downloads/reopt-pysam/`.

Artifacts (committed, not yet implemented; all reconciled to the NREL framework):
- **Research:** [research/2026-06-16_full-grid-report-scope.md](research/2026-06-16_full-grid-report-scope.md)
  — six-criteria benchmark + a "Reconciliation with the NREL Framework" section
  (NREL's 5 criteria incl. **power losses**; named scenarios; iterative/fixed-location).
- **Gap analysis:** [reports/2026-06-16-full-grid-report-gap-analysis.md](reports/2026-06-16-full-grid-report-gap-analysis.md)
  — **18 gaps** (GAP-14..18 added in the NREL reconciliation: private wire, BESS,
  capacity-expansion/TEA, data validation, power losses). GAP-05 re-rated MEDIUM.
- **Five multi-phase plans** (sequenced; Plan 1 first):
  1. [operating-envelope-criteria](plans/2026-06-16-operating-envelope-criteria-plan.md)
     — NREL scenarios + criteria completeness incl. power losses (4 phases).
  2. [locational-exact-hosting-capacity](plans/2026-06-16-locational-exact-hosting-capacity-plan.md)
     — iterative/single-point exact HC (NREL-recommended) + per-bus map value-add (4 phases).
  3. [study-grade-report-timeseries](plans/2026-06-16-study-grade-report-timeseries-plan.md)
     — NREL-shaped report doc + data validation + QSTS + regulator modeling (5 phases).
  4. **NEW** [private-wire-dppa-bess](plans/2026-06-16-private-wire-dppa-bess-plan.md)
     — NREL Task 2: private 22 kV line + BESS sizing + back-feed constraint (4 phases).
  5. **NEW** [capacity-expansion-tea](plans/2026-06-16-capacity-expansion-tea-plan.md)
     — NREL Task 3: REopt-based least-cost / private-wire breakeven (4 phases).

**Open (Grill Me across plans):** NREL named-scenario set vs single min-load multiplier;
breaker interrupting ratings availability; whether install location is pre-fixed (drives
iterative-vs-map); remote solar facility distance/size + EVN back-feed policy; REopt API
vs local; Vietnam financial inputs; primary deliverable (HTML/md doc vs deck).

---

## Plan 2 — deck assembly (2026-06-08) ✅ complete

Implementing `plans/2026-06-06-findings-deck-assembly-plan.md` (GAP-02).
One commit + HTML report per phase, pushed to `main`.

- [x] **PHASE-01 — scope lock + slide map.** Created `present/slide-map.md` with
      10-slide narrative arc, template layout inventory, chart PNG mapping, and
      scope decisions (locked 2026-06-07). Audience: technical-but-not-author
      colleagues. Framing: DPPA as 1-slide motivation hook. Delivery: commit under
      `present/`. All 4 chart PNGs mapped to slides; 2 available but unused.
- [x] **PHASE-02 — colleague-facing narrative.** Final copy for all 10 slides:
      titles, body text, one-line takeaways, method statement. 11 figures verified
      against canonical run CSVs. Number verification log appended to slide-map.md.
- [x] **PHASE-03 — deck assembly.** Built `present/dss-grid-hosting-capacity.pptx`
      (10 slides) via `present/build_deck.py` — a direct `python-pptx` edit of a
      template **copy** (not the `present` skill; deviation noted), preserving masters,
      Allotrope+CEBA logos, and brand. Fixed a prior index-drift bug that left the
      DPPA "Average of Deviation" chart in place; gave Hosting Capacity its own slide
      (template 12); reordered to the slide-map narrative arc; stripped leftover DPPA
      illustration/wire-diagram. As-built map appended to `present/slide-map.md`.
- [x] **PHASE-04 — review, QA, and share.** Slide-by-slide QA of all 10 rendered
      slides: brand (Allotrope+CEBA logos, dark sidebar, teal accent) preserved on
      every slide; no leftover DPPA placeholder charts/diagrams; charts legible and
      on the correct slides; numbers consistent with the canonical run. PDF exported
      (`present/render/dss-grid-hosting-capacity.pdf`). Provenance: deck embeds only
      the template + dss-grid-derived chart PNGs; no `ref/` partner content.

## Review / results — Plan 2 (2026-06-08)

Plan 2 (deck assembly, GAP-02) complete — all 4 phases implemented, QA'd, committed,
and pushed to `main`.

- **Deliverable:** `present/dss-grid-hosting-capacity.pptx` — a 10-slide, on-brand
  colleague-facing deck (Title → DPPA hook → Network → Method → Violations → Voltage
  Profile → Hosting Capacity → Validation → Key Findings → Recommendation).
- **Reproducible build:** `present/build_deck.py` edits a template copy via python-pptx;
  re-runnable. PDF + per-slide PNGs in `present/render/`.
- **Fidelity:** every quoted figure traces to the canonical run (slide-map verification
  log); 5 of 6 chart PNGs placed.
- **Deviation:** built with python-pptx instead of the `present` skill (shape-level
  control needed to strip embedded DPPA diagram shapes); brand preserved regardless.
- **Open / next:** spot-check in actual PowerPoint (LibreOffice was the QA renderer);
  optional feeder-477 parity re-run (GAP-08).

---

## Plan 1 — presentation chart PNGs (2026-06-06) ✅ complete

Implemented `plans/2026-06-06-findings-chart-png-rendering-plan.md` (GAP-01) to
unblock the colleague-facing PowerPoint deck. One commit + HTML report per phase,
all pushed to `main`.

- [x] **Phase 1 — toolchain** (`442b5ad`). Added `kaleido` to the `report` extra;
      verified headless `write_image` on the 3.12 venv (plotly 6.7.0); pinned
      canonical run dirs (`p4_475`, `p6_475`); created `present/assets/charts/`.
- [x] **Phase 2 — figure builders** (`75d173d`). Refactored the 4 inline Plotly
      figures in `write_html_report` into shared `_fig_*` builders; added
      `_fig_violation_summary` (#5) + `_fig_crosscheck` (#6); added
      `write_chart_pngs`. HTML output verified identical modulo Plotly div UUIDs.
- [x] **Phase 3 — charts CLI** (`2a62337`). Added `dss-grid charts` command +
      `tests/test_phase8_charts.py` (3 cases); rendered the 6 slide-ready PNGs into
      `present/assets/charts/`. ruff + mypy clean, 40 tests pass.

Next: deck assembly is `plans/2026-06-06-findings-deck-assembly-plan.md` (GAP-02).
Scope locked 2026-06-07 (Grill Me Q-001/Q-002/Q-003 resolved): technical-but-not-author
audience, ~8–12 slides, DPPA kept as a 1-slide motivation hook, deck committed under
`present/`. PHASE-01 (`present/slide-map.md`) is cleared to start.

---

## Current scope (this session)

Implementing the full 7-phase plan (`plans/2026-05-25_dss-grid-replication.md`).
Per phase: implement → test → `/report <phase>` HTML artifact → git commit + push.
Built on a Python 3.12 venv (`.venv/`, git-ignored) — 3.14 lacks OpenDSS backend wheels.

## Phase progress

- [x] **Phase 1 — snapshot analysis** (commit pending). `checks.py`, `solver.py`,
      `reporter.write_snapshot_csvs`, `dss-grid solve` CLI. Reproduces partner 475/477
      CSVs to ≤1e-4. 9 tests pass, ruff clean. Report: `reports/2026-05-30-phase-1-snapshot.html`.
- [x] **Phase 2 — discovery + multi-feeder orchestration** (commit pending).
      `discover.find_feeders` (leaf-vs-station heuristic), `solver.solve_all` via
      `ProcessPoolExecutor`, CLI `discover` + `batch` with Rich progress. 13 tests
      pass, ruff clean. Report: `reports/2026-05-30-phase-2-discovery.html`.
- [x] **Phase 3 — PV hosting-capacity sweep** (commit pending). `hosting_capacity.sweep`
      (scale existing PV or synthesize per load bus), `hosting_capacity()`, `write_hca_csv`,
      `dss-grid hca` CLI. 475 → HC 0% (already violating); 477 → HC 100% (PV offloads xfmr
      then reverse-flow onset). 19 tests pass, ruff clean.
      Report: `reports/2026-05-30-phase-3-hosting-capacity.html`.
- [x] **Phase 4 — reporter** (commit pending). `write_html_report` (Plotly: voltage
      histogram, percentiles, NEW distance-vs-voltage scatter, HC curve),
      `write_markdown_report` (Jinja2 + deterministic narrative), `dss-grid report` CLI,
      new `bus_voltages.csv` (distance-annotated). 23 tests pass, ruff clean.
      Report: `reports/2026-05-30-phase-4-reporter.html`.
- [x] **Phase 5 — agent layer** (commit pending). `ToolRegistry` + 4 JSON-schema'd
      tools, `Agent` with `none`/`anthropic`/`openai-compatible` providers (deterministic
      plan needs no API key), `narrate_run`, `dss-grid agent` CLI. Worked example ranks
      477 (HC 150%) over 475 (HC 0%). 29 tests pass, ruff clean.
      Report: `reports/2026-05-30-phase-5-agent.html`.
- [x] **Phase 6 — pandapower cross-check** (commit pending). `crosscheck.solve_pandapower`
      builds a positive-sequence pandapower net from the OpenDSS circuit and diffs per-bus
      p.u. voltages; `dss-grid crosscheck` CLI. Agreement: 477 → 0.017%, 475 → 0.427% (both
      < 0.5% gate). 33 tests pass, ruff clean.
      Report: `reports/2026-05-30-phase-6-crosscheck.html`.
- [x] **Phase 7 — polish** (commit pending). LICENSE (MIT), GitHub Actions CI
      (ruff + mypy + pytest on 3.11/3.12), mypy clean, bundled synthetic feeder
      (`tests/fixtures/mini`) for ref-free engine coverage, README updated to
      feature-complete. 37 tests pass, ruff + mypy clean.
      Report: `reports/2026-05-30-phase-7-polish.html`.

## Review / results (2026-05-30)

All 7 phases implemented, tested, and pushed — one commit + HTML report per phase.

- **Fidelity:** feeders 475 & 477 reproduce the partner CSVs to ≤1e-4 (losses, voltages,
  transformer/line overloads). 475 @ 100% PV exactly re-derives the Phase 1 snapshot.
- **New capability:** PV hosting-capacity sweep (475 → 0%, 477 → 100–150%) that the
  partner code could not do; provider-agnostic agent; Plotly + markdown reports.
- **Validation:** independent pandapower NR power flow agrees with OpenDSS to 0.017% (477)
  and 0.427% (475), both under the 0.5% gate.
- **Quality:** 37 tests pass, ruff + mypy clean, GitHub Actions CI on 3.11/3.12, MIT LICENSE.
- **Out of scope (tracked, not built):** SMART-DS timeseries ingestion, ditto importers,
  web UI, DER-siting optimization, 3-phase unbalanced cross-check.

## Phase 0 scope (prior session)

Scaffold + plan only. No analyzer code implemented.

## Checklist

- [x] Review `ref/UDICO Hosting Capacity Analysis/` (PDF SLD, TEA framework, OpenDSS models for TuyHaStation3T feeders 475 + 477, two driver scripts, partner output CSVs/PNGs)
- [x] Confirm scope with user (public repo, ref/ gitignored, scaffold+plan only)
- [x] `.gitignore` excludes `ref/`
- [x] `pyproject.toml` with open-source deps only
- [x] `README.md`
- [x] Multi-phase plan at `plans/2026-05-25_dss-grid-replication.md`
- [x] Scaffolded `src/dss_grid/` modules (config functional; rest stubs with port targets cited)
- [x] `tests/test_smoke.py` covering imports + CLI wiring + Pydantic construction
- [x] `REPORT.md` for the user
- [x] git init, initial commit
- [x] `gh repo create tah-allotrope/dss-grid --public`
- [x] push

## Review / results

- Pushed initial commit `5450c91` to https://github.com/tah-allotrope/dss-grid (public, main).
- 17 files / 899 insertions. `ref/` correctly excluded (verified `git status` before commit).
- Next session: see "Next session — start here" below.

## Next session — start here

1. **Phase 1: reproduce partner snapshot analysis.**
   - Port `ref/.../opendss/ip_feeder.py:8-107` into `src/dss_grid/checks.py` as four pure functions.
   - Port the bus-voltage stats block (`ip_feeder.py:192-243`) into `solver.py` + `reporter.write_snapshot_csvs`.
   - Decide on the volts-vs-per-unit anomaly noted in `REPORT.md` §7.1 before treating partner CSVs as ground truth.
2. **Run smoke tests:** `pip install -e ".[dev]" && pytest -q`.

## Lessons (from this session — fold into `lessons.md` later if recurring)

- The partner's `peak_voltages.csv` has a label-vs-unit mismatch (header says p.u., values look like volts). Always verify units when treating a partner CSV as a regression target.
- OpenDSS is not threadsafe; multi-feeder parallelism must use processes, not threads.
- Partner used `multiprocessing.Pool` + `matplotlib` `agg` backend — both have known Windows fragility. Plan uses `concurrent.futures.ProcessPoolExecutor` instead.
