---
title: "dss-grid Findings: Slide Map & Deck Assembly (GAP-02)"
date: "2026-06-06"
status: "complete — deck shipped: present/slide-map.md + dss-grid-hosting-capacity.pptx + present/render/*.pdf/png, phase reports 2026-06-08-phase-01..04, commits 28e060e..6412232."
request: "Build the colleague-shareable dss-grid findings presentation — plan 2 of 2, covering GAP-02 (findings-to-slides map) and deck assembly via the present skill on the Allotrope template, folding in GAP-03 narrative, GAP-04 branding, and GAP-05 scope."
plan_type: "multi-phase"
status_note: "scope-locked 2026-06-07 — Grill Me Q-001/Q-002/Q-003 resolved"
research_inputs:
  - "reports/2026-06-06-findings-presentation-gap-analysis.md"
---

# Plan: dss-grid Findings — Slide Map & Deck Assembly (GAP-02)

## Objective
Turn dss-grid's validated hosting-capacity findings into a colleague-shareable PowerPoint deck, built on the existing Allotrope template so it inherits the brand, masters, and layouts. This plan resolves the storyline (the template tells a DPPA-pricing story, not a grid-engineering one), writes the colleague-facing narrative, and assembles the `.pptx` via the `present` skill using the PNG charts from `plans/2026-06-06-findings-chart-png-rendering-plan.md`. It is the second of two critical-path plans and depends on that plan's PNG output.

## Decisions Locked (2026-06-07)
Grill Me Q-001/Q-002/Q-003 are resolved (user, remote session) — these were the only blockers, so PHASE-01 is cleared to start:
- **Q-001 — audience/length:** Technical-but-not-author colleagues, ~8–12 slides, results-first (confirms ASM-001/ASM-002).
- **Q-002 — DPPA framing:** Keep as a single-slide motivation hook bridging to the same Nhon Trach network (confirms ASM-003).
- **Q-003 — delivery:** Commit the deck + `slide-map.md` under `present/` after a `ref/` provenance check; push to `main` is in scope (resolves TASK-04-03).

## Context Snapshot
- **Current state:** Template `present/Allotrope DPPA insights (original template).pptx` has 15 slides, 24 layouts, 29 media assets — a polished, branded **DPPA pricing/finance** deck (slide flow: title → off-site DPPA models → physical/synthetic DPPA → pros/cons → risks → CFMP-vs-FMP market price → diurnal profile → QKHhc settlement math → feasibility scenario → recap). dss-grid's findings have **zero slide-level overlap** with this content. Findings live in `runs/p4_475/REPORT.md`, `runs/phase3_477/REPORT.md`, and `reports/2026-05-30-final-dss-grid-replication.html`. The `present` skill (edits a template in place, preserving masters, swapping content + dropping in PNGs) is the build mechanism.
- **Desired state:** A new `.pptx` (a copy of the template, brand preserved) of ~8–12 slides communicating: the 22 kV Tuy Ha / KCN Nhon Trach network, the baseline violations, the PV hosting-capacity result, and the independent pandapower validation — each finding paired with a chart PNG and a one-line takeaway, framed for a non-author audience.
- **Key repo surfaces:** `present/Allotrope DPPA insights (original template).pptx` (template), `present/assets/charts/*.png` (chart PNGs from plan 1), `reports/2026-05-30-final-dss-grid-replication.html` (storyline skeleton), `runs/p4_475/REPORT.md` (quotable numbers + interpretation), the `present` skill.
- **Out of scope:** Chart PNG generation (plan 1), new analysis/re-solving, feeder-477 re-run for parity (GAP-08, optional), and any live-data or web export.

## Research Inputs
- `reports/2026-06-06-findings-presentation-gap-analysis.md` — supplies the storyline gap (GAP-02 CRITICAL: template is DPPA-pricing, not engineering), the thematic bridge ("can the grid host the solar that DPPA contracts procure?", same Nhon Trach network), the quotable headline numbers (GAP-03), the branding mismatch (GAP-04), the unresolved audience/scope decision (GAP-05), and the risk that `/present` could clobber masters. This plan's phases map directly onto resolve-scope → write-narrative → assemble → QA.

## Assumptions and Constraints
- **ASM-001:** Audience is **technical-but-not-author colleagues** (engineers/analysts who didn't write the code) — results-first, light on implementation detail. Revisited in Grill Me Q-001.
- **ASM-002:** Target length ~8–12 content slides; reuse the template's title, section-divider, and two-column finding+visual layouts; drop DPPA-specific slides (settlement math, feasibility scenario) that have no dss-grid analogue.
- **ASM-003:** The deck keeps Allotrope branding (logos, masters, footers) and is retitled for the hosting-capacity study; the DPPA framing is referenced only as the *motivation* (grid capacity for DPPA-procured PV), not reproduced.
- **CON-001:** Work on a **copy** of the template, never the original `(original template).pptx`, so the source stays pristine.
- **CON-002:** Present only dss-grid-derived results; `ref/` partner materials stay gitignored and out of the deck (credit per README provenance).
- **DEC-001:** Headline numbers are fixed by the canonical run (plan 1): ~17.9 MW load, 9.45% real losses, 31 undervoltage buses / 15 transformer + 4 line overloads at baseline, 0.820–1.000 p.u. range, hosting capacity 100% on feeder 475, pandapower agreement 0.017% (477) / 0.427% (475) under the 0.5% gate.

## Phase Summary
| Phase | Goal | Dependencies | Primary outputs |
|---|---|---|---|
| PHASE-01 | Lock scope/audience + write findings-to-slides map | None (parallel to plan 1) | `present/slide-map.md` outline |
| PHASE-02 | Write condensed colleague-facing narrative | PHASE-01 | Per-slide takeaway lines + method statement |
| PHASE-03 | Assemble deck via present skill on template copy | PHASE-02, plan-1 PNGs | Built `.pptx` with charts + retitled branding |
| PHASE-04 | Review, QA, and share | PHASE-03 | Verified deck, optional PDF export, committed |

## Detailed Phases

### PHASE-01 - Scope lock + findings-to-slides map
**Goal**
Settle audience/length/framing and produce a slide-by-slide content map so the build has an unambiguous blueprint.

**Tasks**
- [x] TASK-01-01: Resolve Grill Me Q-001/Q-002 (audience, length, keep-vs-drop the DPPA bridge). Record the answers at the top of the slide map.
- [x] TASK-01-02: Inventory reusable template layouts by index (title; section divider; two-column finding+visual; recap) from the 15-slide / 24-layout set; mark which to reuse, retitle, or drop.
- [x] TASK-01-03: Draft the narrative arc: motivation (Vietnam clean-energy / DPPA push) → network (Tuy Ha 475/477) → method (OpenDSS snapshot + HC sweep, pandapower cross-check) → baseline violations → hosting-capacity result → validation → implication/next steps.
- [x] TASK-01-04: Write `present/slide-map.md` — one row per slide: slide #, reused layout, finding, chart PNG filename (from `present/assets/charts/`), and the one-line takeaway.

**Files / Surfaces**
- `present/slide-map.md` — new blueprint (the key artifact of this plan).
- `reports/2026-05-30-final-dss-grid-replication.html` — section order = storyline skeleton.

**Dependencies**
- None (can proceed in parallel with the chart-rendering plan; only needs the PNG *filenames*, which are fixed in that plan).

**Exit Criteria**
- [ ] `present/slide-map.md` exists with a complete per-slide row set and resolved scope notes.
- [ ] Every planned slide references an existing-or-planned chart PNG or is explicitly text-only.

**Phase Risks**
- **RISK-01-01:** Mixing the finance template with engineering content yields a Frankenstein deck. Mitigation: commit to one framing in TASK-01-01 and drop non-analogous DPPA slides outright.

### PHASE-02 - Colleague-facing narrative
**Goal**
Reframe the dev/phase-structured reports into results-first prose a non-author can trust.

**Tasks**
- [x] TASK-02-01: For each slide in `slide-map.md`, write a one-line takeaway pairing a number with its "so what" (e.g. "Today the feeder sags to 0.82 p.u.; adding PV up to 100% actually raises the minimum and stays violation-free").
- [x] TASK-02-02: Write a one-sentence method statement a non-modeler will trust ("two independent power-flow engines agree to <0.5%").
- [x] TASK-02-03: Write title-slide text and section-divider titles (GAP-04) — retitle away from "DPPA Pricing Concerns" to the hosting-capacity study while keeping Allotrope identity.
- [x] TASK-02-04: Sanity-check every quoted figure against the canonical run CSVs / `runs/p4_475/REPORT.md` so the deck and data agree.

**Files / Surfaces**
- `present/slide-map.md` — extend each row with final copy.
- `runs/p4_475/REPORT.md`, `reports/2026-05-30-final-dss-grid-replication.html` — source numbers/interpretation to condense.

**Dependencies**
- PHASE-01.

**Exit Criteria**
- [ ] Every content slide has final title + takeaway copy.
- [ ] All quoted numbers verified against canonical CSVs (no figure unsourced).

**Phase Risks**
- **RISK-02-01:** Deck numbers drift from a stale run dir. Mitigation: source every figure from the single canonical run pinned in plan 1 (GAP-07).

### PHASE-03 - Deck assembly via present skill
**Goal**
Build the `.pptx` on a copy of the template, placing charts and copy at existing shape positions while preserving masters/brand.

**Tasks**
- [x] TASK-03-01: Copy the template to a working file, e.g. `present/dss-grid-hosting-capacity.pptx` (never edit the `(original template)` file — CON-001).
- [x] TASK-03-02: Invoke the `present` skill against the working copy, driven by `present/slide-map.md`: reuse the inventoried layouts, replace text at existing placeholders, and drop in `present/assets/charts/*.png`.
- [x] TASK-03-03: Remove/repurpose the dropped DPPA-only slides (settlement math, feasibility scenario) per the slide map.
- [x] TASK-03-04: Apply the retitled title slide and section dividers from PHASE-02.

**Files / Surfaces**
- `present/dss-grid-hosting-capacity.pptx` — new working deck (copy of template).
- `present/assets/charts/*.png` — chart inputs (plan 1 output).
- `present/slide-map.md` — build blueprint.

**Dependencies**
- PHASE-02 (copy + narrative) and plan 1 (PNGs on disk).

**Exit Criteria**
- [ ] `present/dss-grid-hosting-capacity.pptx` opens cleanly and renders all planned slides.
- [ ] Charts and takeaways appear on the correct slides per `slide-map.md`.

**Phase Risks**
- **RISK-03-01:** `present` clobbers the template's real masters/logos, making it look generated-from-scratch. Mitigation: work on a copy, and after the first edited slide verify masters/logos survive before continuing the build.

### PHASE-04 - Review, QA, and share
**Goal**
Prove the deck is correct, on-brand, and ready to send.

**Tasks**
- [x] TASK-04-01: Slide-by-slide QA against `slide-map.md` — brand preserved, no leftover DPPA placeholder text, charts legible, numbers consistent with the canonical run.
- [x] TASK-04-02: Optionally export a PDF for easy sharing/preview.
- [x] TASK-04-03: Decide whether to commit the deck (+ `slide-map.md`) to the repo or share it out-of-band; if committing, confirm no `ref/`-derived content is embedded, then `git add present/ && commit && push` (per repo convention, on `main` only when the user asks).

**Files / Surfaces**
- `present/dss-grid-hosting-capacity.pptx`, optional `present/dss-grid-hosting-capacity.pdf`.
- `present/slide-map.md`.

**Dependencies**
- PHASE-03.

**Exit Criteria**
- [ ] Deck passes slide-by-slide QA; a reviewer unfamiliar with the repo can follow the findings.
- [ ] (If chosen) deck committed/pushed, or delivered to colleagues.

**Phase Risks**
- **RISK-04-01:** Inadvertently embedding partner `ref/` specifics. Mitigation: TASK-04-03 provenance check before any commit/share.

## Verification Strategy
- **MANUAL-001:** Open the built `.pptx`; confirm masters, Allotrope logos, and footers match the template (no off-brand "from-scratch" look).
- **MANUAL-002:** Cross-check every quoted number on each slide against `runs/p4_475/REPORT.md` / canonical CSVs.
- **MANUAL-003:** Hand the deck (or PDF) to one colleague-proxy reviewer; confirm the storyline lands without the author explaining it.
- **TEST-001:** If `python-pptx` is added for any scripted post-edit, run a load-and-assert (slide count, no empty title placeholders); otherwise N/A.

## Risks and Alternatives
- **RISK-001:** Topical mismatch produces an incoherent deck. Mitigation: PHASE-01 commits to one framing and drops non-analogous slides before any assembly.
- **RISK-002:** Plan-1 PNGs slip, blocking PHASE-03. Mitigation: PHASE-01/02 (scope + narrative) run fully in parallel and only need PNG *filenames*, so this plan stays productive until charts land.
- **ALT-001:** Build a fresh-themed deck from scratch (e.g. via the `pptx` skill) instead of reusing the template. Rejected — discards the Allotrope brand/masters the user explicitly wants and the `present` skill is built to preserve.
- **ALT-002:** Ship the existing HTML synthesis report instead of a deck. Rejected — the user asked specifically for a PowerPoint on the template for colleagues.

## Grill Me
> **Resolved 2026-06-07** (see "Decisions Locked" above): Q-001 → technical colleagues, ~8–12 slides, results-first; Q-002 → keep DPPA as a 1-slide motivation hook; Q-003 → commit under `present/`.

1. **Q-001:** Who is the audience and how long should it run — technical engineers (deeper, ~12 slides) or a mixed business/policy group (lighter, ~6–8 slides)?
   - **Recommended default:** Technical-but-not-author colleagues, ~8–12 slides, results-first.
   - **Why this matters:** Sets slide count, depth, and which charts/takeaways make the cut (PHASE-01/02).
   - **If answered differently:** A business/policy audience trims engineering charts, leans on the DPPA bridge, and shortens to ~6 slides.
2. **Q-002:** Keep the DPPA framing as the deck's motivation (grid capacity for DPPA-procured PV), or present a pure grid-engineering story with no DPPA reference?
   - **Recommended default:** Keep it as a one-slide motivation hook — it bridges naturally to the same Nhon Trach network and reuses the template's context.
   - **Why this matters:** Determines whether the intro slides reuse DPPA content or are fully replaced (PHASE-01/03).
   - **If answered differently:** A pure-engineering story drops all DPPA slides and opens directly on the network/problem.
3. **Q-003:** Should the finished deck be committed to the repo under `present/`, or kept out-of-band and shared directly?
   - **Recommended default:** Commit it under `present/` alongside `slide-map.md` for reproducibility (after the provenance check).
   - **Why this matters:** Decides PHASE-04 TASK-04-03 and whether a push to `main` is in scope.
   - **If answered differently:** If kept out-of-band, skip the commit and deliver the file directly.

## Suggested Next Step
Answer the three Grill Me questions (audience + DPPA framing are the high-leverage ones), then start PHASE-01 (`present/slide-map.md`) — it runs in parallel with the chart-rendering plan and gates everything downstream.
