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
