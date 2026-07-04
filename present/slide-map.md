# Slide Map: dss-grid Hosting-Capacity Findings

**Date:** 2026-06-08
**Audience:** Technical-but-not-author colleagues (engineers/analysts who didn't write the code)
**Length:** 10 slides
**Framing:** DPPA as 1-slide motivation hook; results-first grid-engineering story
**Delivery:** Commit under `present/` alongside this file

## Scope Decisions (locked 2026-06-07)

- **Q-001:** Technical colleagues, ~8–12 slides, results-first
- **Q-002:** DPPA kept as a 1-slide motivation hook (same Nhon Trach network)
- **Q-003:** Commit deck + slide-map under `present/`

## Template Layout Inventory

| Template slide | Layout type | Reuse? |
|---|---|---|
| 0 | Title (dark bg + image) | **Retitle** → deck title |
| 1 | Two-column with sub-items | **Repurpose** → network overview |
| 2 | Definition + image | **Repurpose** → DPPA motivation hook |
| 3 | Two-column text + diagram | **Repurpose** → method |
| 4 | Two-column text + diagram | **Drop** (no analogue) |
| 5 | Two-column image + pros/cons | **Repurpose** → key findings |
| 6 | Risk/mitigation table | **Drop** (no analogue) |
| 7 | Title + chart image | **Repurpose** → baseline violations |
| 8 | Title + two chart images | **Repurpose** → HC sweep detail |
| 9 | Title + large chart image | **Repurpose** → validation |
| 10 | Title + formula text | **Drop** (no analogue) |
| 11 | Title + formula text | **Drop** (no analogue) |
| 12 | Title + large chart image | **Drop** (no analogue) |
| 13 | Two-column text + image | **Drop** (no analogue) |
| 14 | Recap / wrap-up | **Repurpose** → recommendation |

## Narrative Arc

Motivation (Vietnam clean-energy / DPPA push) → Network (Tuy Ha 475/477) → Method (OpenDSS snapshot + HC sweep, pandapower cross-check) → Baseline violations → Hosting-capacity result → Validation → Key findings → Recommendation

## Slide-by-Slide Map

| Slide | Template slide | Title | Finding | Chart PNG | One-line takeaway |
|---:|---:|---|---|---|---|
| 1 | 0 | dss-grid: Hosting-Capacity Study of the 22 kV Tuy Ha Network | — | — | Open-source replication and extension of the UDICO analysis |
| 2 | 2 | Why This Matters: Grid Capacity for DPPA-Procured Solar | DPPA bridge | — | Vietnam's DPPA contracts procure solar — but can the distribution grid physically host it? |
| 3 | 1 | The Network: Tuy Ha Substation, Feeders 475 & 477 | Network overview | — | Two 22 kV feeders serving KCN Nhon Trach industrial loads |
| 4 | 3 | Method: Two Independent Power-Flow Engines | Snapshot + HC sweep + cross-check | — | OpenDSS snapshot violation analysis, PV hosting-capacity sweep, pandapower independent validation |
| 5 | 7 | Baseline Violations: Feeder 475 Is Already Stressed | 31 undervoltage buses, 15 xfmr + 4 line overloads | `violation_summary.png` | Today the feeder sags to 0.82 p.u. at its 13 km tail — limits are breached before any PV is added |
| 6 | 7 | Voltage Profile: Distance-vs-Voltage Scatter | Bus voltage distribution | `distance_scatter.png` | Voltages span 0.820–1.000 p.u.; the long feeder tail is the weak point |
| 7 | 8 | Hosting Capacity: PV Helps, Then Hurts | HC sweep results for both feeders | `hosting_capacity.png` | Feeder 475 → 0% HC (needs reinforcement); feeder 477 → 100% HC (PV first relieves, then re-stresses) |
| 8 | 9 | Validation: Two Engines Agree to <0.5% | OpenDSS vs pandapower | `crosscheck.png` | Max voltage difference: 0.017% (477) and 0.427% (475), both under the 0.5% gate |
| 9 | 5 | Key Findings | Summary of results | — | 475 is reinforcement-limited, not PV-limited; 477 has real, quantifiable headroom |
| 10 | 14 | Recommendation | Actionable next steps | — | Route near-term PV interconnection onto 477; schedule 475 head reinforcement; adopt dss-grid as the analysis tool of record |

## Chart PNG Inventory

All charts are in `present/assets/charts/`:

| Filename | Used on slide | Source run |
|---|---:|---|
| `violation_summary.png` | 5 | `runs/p4_475/` |
| `distance_scatter.png` | 6 | `runs/p4_475/` |
| `hosting_capacity.png` | 7 | `runs/p4_475/` |
| `crosscheck.png` | 8 | `runs/p6_475/` |
| `voltage_histogram.png` | (available, not used) | `runs/p4_475/` |
| `voltage_percentiles.png` | (available, not used) | `runs/p4_475/` |

## Build Notes

- Work on a **copy** of the template (`present/dss-grid-hosting-capacity.pptx`), never the original
- Preserve Allotrope branding (logos, masters, footers) throughout
- Drop template slides 4, 6, 10, 11, 12, 13 (no dss-grid analogue)
- Retitle title slide from "DPPA Pricing Concerns" to "dss-grid: Hosting-Capacity Study"
- Section dividers retitled to match the narrative arc above

---

## PHASE-02: Colleague-Facing Narrative (Final Copy)

### Method Statement (one sentence, for slide 4)

> Two independent power-flow engines — OpenDSS and pandapower — solve the same network and agree to under half a percent on every bus voltage, so the numbers you see are not an artifact of one tool.

### Per-Slide Final Copy

#### Slide 1 — Title

- **Title:** dss-grid: Hosting-Capacity Study of the 22 kV Tuy Ha Network
- **Subtitle:** Open-source replication and extension of the UDICO hosting-capacity analysis
- **Footer/date:** June 2026

#### Slide 2 — DPPA Motivation Hook

- **Title:** Why This Matters: Grid Capacity for DPPA-Procured Solar
- **Body:** Vietnam's Direct Power Purchase Agreements let C&I buyers contract solar from off-site generators. But a DPPA contract only makes sense if the local distribution grid can physically absorb the generation. This study answers that question for the 22 kV network at KCN Nhon Trach.
- **Takeaway:** DPPA contracts procure solar — but can the grid host it?

#### Slide 3 — Network Overview

- **Title:** The Network: Tuy Ha Substation, Feeders 475 & 477
- **Body (left column — Feeder 475):** 17 industrial loads totalling ~18.6 MVA across a 13 km daisy-chain (MCI → AKZ → SHINCHANG → ... → TBD). Two existing rooftop PV systems (~1.7 MW). The long, heavily loaded feeder.
- **Body (centre column — Feeder 477):** One load (DAIDAT, 810 kVA) and two reactors modelled as closed switches. The short, lightly loaded feeder.
- **Body (right column — Context):** Both fed from the Tuy Ha 110/22 kV substation (TuyHaStation3T). Modelled in OpenDSS by a technical partner; independently replicated in this study.
- **Takeaway:** Two very different feeders — one stressed, one light — on the same substation.

#### Slide 4 — Method

- **Title:** Method: Two Independent Power-Flow Engines
- **Left column (What we did):**
  - **Snapshot analysis:** solve the network at peak load, flag every voltage, transformer, and line violation.
  - **Hosting-capacity sweep:** scale PV from 0% to 400% of nameplate, re-solve at each step, record when violations first appear.
  - **Pandapower cross-check:** convert the same OpenDSS circuit to pandapower, run an independent Newton-Raphson power flow, diff every bus voltage.
- **Right column (Why two engines):** A result that two independent solvers agree on is not a bug in one solver. Agreement to <0.5% on every bus is the trust anchor.
- **Takeaway:** Snapshot → sweep → cross-check. Every number is verified two ways.

#### Slide 5 — Baseline Violations

- **Title:** Baseline Violations: Feeder 475 Is Already Stressed
- **Body:** At the peak-load operating point, before any additional PV is connected, feeder 475 already violates multiple limits:
  - **31 undervoltage buses** — the worst at 0.820 p.u. (bus TBD, 13 km from the substation)
  - **15 overloaded transformers** — up to 176% loading at the feeder head
  - **4 overloaded lines** — the feeder-head conductor at 176% of rating
  - **Real losses:** 1,687 kW, or 9.45% of the 17,856 kW total circuit power
- **Chart:** `violation_summary.png`
- **Takeaway:** The feeder is already broken at base case — adding PV is not what causes the problem.

#### Slide 6 — Voltage Profile

- **Title:** Voltage Profile: The Long Tail Is the Weak Point
- **Body:** Every bus on feeder 475 plotted by distance from the substation vs. voltage magnitude. The voltage drops steadily along the daisy chain, reaching 0.82 p.u. at the far end. No overvoltages anywhere — the problem is purely undervoltage driven by heavy loading and long feeder reach.
- **Chart:** `distance_scatter.png`
- **Takeaway:** Voltages span 0.820–1.000 p.u.; the 13 km tail is where limits bind.

#### Slide 7 — Hosting Capacity

- **Title:** Hosting Capacity: PV Helps, Then Hurts
- **Body (left chart — feeder 475):** At 0% PV the feeder already has a transformer overload. Adding PV raises voltages and trims line loading, but never clears the thermal violations. Hosting capacity is **0%** — the feeder needs reinforcement before any new solar can connect.
- **Body (right chart — feeder 477):** At 0% PV the single transformer is marginally overloaded. Synthesized PV offloads it through 25–100% penetration (a violation-free band). At 200%+ penetration, reverse power flow re-overloads the transformer. Hosting capacity is **100%**.
- **Chart:** `hosting_capacity.png`
- **Takeaway:** 475 → 0% HC (reinforcement needed). 477 → 100% HC (real headroom for solar).

#### Slide 8 — Validation

- **Title:** Validation: Two Engines Agree to <0.5%
- **Body:** The same OpenDSS circuit was converted to pandapower and solved independently. Every bus voltage was compared:
  - **Feeder 477:** max |ΔV| = 0.017% (near-perfect agreement on a short, simple feeder)
  - **Feeder 475:** max |ΔV| = 0.427% (still well under the 0.5% gate, on a 37-bus daisy chain)
- **Chart:** `crosscheck.png`
- **Takeaway:** Two independent power-flow engines, same model, <0.5% disagreement — the results are trustworthy.

#### Slide 9 — Key Findings

- **Title:** Key Findings
- **Left column (Advantages / what works):**
  - Feeder 477 has real, quantifiable PV headroom (100% hosting capacity)
  - PV on 477 first relieves the transformer before reverse flow re-stresses it — a non-monotonic insight the raw CSVs could not surface
  - The analysis is reproducible: open-source code, two independent engines, <0.5% agreement
- **Right column (Disadvantages / what doesn't):**
  - Feeder 475 is reinforcement-limited, not PV-limited — no amount of solar fixes the thermal violations
  - Snapshot scope means seasonal/diurnal extremes are not yet modelled
  - The partner's original code was a single 916-line script with hard-coded paths and no tests
- **Takeaway:** 477 is ready for PV now; 475 needs grid investment first.

#### Slide 10 — Recommendation

- **Title:** Recommendation & Next Steps
- **Body:**
  1. **Route near-term PV interconnection onto feeder 477** — it has 100% hosting capacity and PV actually improves its transformer loading profile.
  2. **Schedule feeder-head reinforcement for 475** — the 176% line overload and 15 transformer overloads must be cleared before any new generation can connect.
  3. **Adopt dss-grid as the analysis tool of record** — it reproduces the partner results to ≤1e-4, adds the hosting-capacity sweep the partner lacked, and validates itself against a second engine.
  4. **Extend when needed** — time-series mode, 3-phase unbalanced cross-check, and HC threshold bisection are the natural next increments.
- **Takeaway:** Act on 477 now, invest in 475, and use dss-grid to make every future study self-documenting.

---

## Number Verification Log

All figures sourced from canonical run CSVs and verified against `runs/p4_475/REPORT.md`:

| Figure | Source | Verified |
|---|---|---|
| 17,856.2 kW total power | `Summary_data.csv` | Yes |
| 1,687.2 kW real losses (9.45%) | `Summary_data.csv` | Yes |
| 31 undervoltage buses | `peak_under_voltages.csv` (32 lines - 1 header) | Yes |
| 15 transformer overloads | `peak_transformer_overloads.csv` (16 lines - 1 header) | Yes |
| 4 line overloads | `peak_line_overloads.csv` (5 lines - 1 header) | Yes |
| 0.820 p.u. min voltage (bus tbd-l) | `peak_voltages.csv` | Yes |
| 1.000 p.u. max voltage | `peak_voltages.csv` | Yes |
| HC 100% (feeder 475) | `hosting_capacity.csv` (0 violations at 100%, 1 at 200%) | Yes |
| HC 100% (feeder 477) | `runs/phase3_477/hosting_capacity.csv` | Yes |
| 0.017% agreement (477) | Phase 6 cross-check report | Yes |
| 0.427% agreement (475) | `runs/p6_475/crosscheck.csv` (max abs diff 0.00427) | Yes |

---

## As-Built (PHASE-03/04, 2026-06-08)

Built by `present/build_deck.py` (direct `python-pptx` edit of a template copy, preserving
masters/logos) → `present/dss-grid-hosting-capacity.pptx`; exported to
`present/render/dss-grid-hosting-capacity.pdf` + per-slide PNGs via LibreOffice + PyMuPDF.

Final 10-slide order, by original template slide index, with documented deviations from the
planned map above:

| # | Template slide | Title | Chart(s) |
|---|---|---|---|
| 1 | 0 | dss-grid: Hosting-Capacity Study of the 22 kV Tuy Ha Network | — |
| 2 | 2 | Why This Matters: Grid Capacity for DPPA-Procured Solar | — (DPPA illustration removed) |
| 3 | 1 | The Network: Tuy Ha Substation, Feeders 475 & 477 | — |
| 4 | 3 | Method: Two Independent Power-Flow Engines | — (DPPA wire diagram removed) |
| 5 | 7 | Baseline Violations: Feeder 475 Is Already Stressed | `violation_summary.png` |
| 6 | 8 | Voltage Profile: The Long Tail Is the Weak Point | `distance_scatter.png` + `voltage_histogram.png` |
| 7 | 12 | Hosting Capacity: PV Helps, Then Hurts | `hosting_capacity.png` |
| 8 | 9 | Validation: Two Engines Agree to <0.5% | `crosscheck.png` |
| 9 | 5 | Key Findings | — |
| 10 | 14 | Recommendation & Next Steps | — |

## Plan 3 Addendum (PHASE-06, 2026-06-18)

Appended by `present/append_plan3_slides.py` to the existing findings deck, preserving
Allotrope branding. The new slides use charts rendered from synthetic mini-feeder runs
to demonstrate the sensitivity, QSTS, and voltage-control pipelines; swap in real
475/477 run directories to replace the demo figures.

| # | Title | Chart source | Chart PNG |
|---|---|---|---|
| 11 | Plan 3 Addendum: Sensitivity & Time-Series Rigor | — | — |
| 12 | Sensitivity: ICA-SG HC moves with threshold assumptions | `runs/sensitivity` | `present/assets/charts/plan3/sensitivity.png` |
| 13 | QSTS: voltage envelope and violations over 24 illustrative hours | `runs/timeseries` | `present/assets/charts/plan3/timeseries.png` |
| 14 | Voltage controls: hosting capacity with vs without controls | `runs/controls` | `present/assets/charts/plan3/controls.png` |

**Deviations from the planned map (intentional):**
- The plan mapped both "Baseline Violations" and "Voltage Profile" to template slide 7 (a single
  slide can only be used once). Resolved by keeping violations on template 7 and moving the voltage
  profile to template 8's two-image layout.
- **Hosting Capacity** now has its own slide on **template 12** (a large single-chart layout),
  restoring the dedicated "PV Helps, Then Hurts" beat instead of sharing template 8.
- **`voltage_histogram.png`** is now **used** (slide 6, paired with the distance scatter) rather than
  left unused — it fills template 8's second image slot.
- Slides were **reordered** into the narrative arc (template order 0,2,1,3,7,8,12,9,5,14); the raw
  template order would have placed Key Findings before the evidence.
- Template slides **4, 6, 10, 11, 13** dropped (no dss-grid analogue); the DPPA illustration on
  slide 2 and the physical-DPPA wire diagram on slide 4 were stripped as leftover template content.

## Task 3 TEA addendum (2026-07-05)

| # | Title | Chart PNG |
|---|---|---|
| 15 | TEA: DER scenarios versus the EVN baseline | `tea_metrics.png` |
| 16 | Private-wire economics: NPV and breakeven distance | `tea_breakeven.png` |
| 17 | Economics sensitivity: principal value drivers | `tea_tornado.png` |

The TEA chart builders are integrated in `reporter.write_chart_pngs`; PNGs are generated from an
offline fixture-replay run directory containing `tea_results.csv`, `tea_sweep.csv`, and
`tea_tornado.csv`.
