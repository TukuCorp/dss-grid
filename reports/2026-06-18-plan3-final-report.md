# dss-grid Study Report — plan3-final

**Generated:** 2026-06-18T17:00:51
**Model:** tests\fixtures\mini\Master.dss
**dss-grid version:** 0.1.0

---

## 1. Executive Summary

The feeder is electrically healthy from a voltage and thermal standpoint, but reverse power flow binds the ICA-OF hosting capacity at 0%. The ICA-SG hosting capacity is 0%.

---

## 2. Methodology

This study applies NREL's hosting-capacity analysis (HCA) framework for industrial
park energy assessments. The analytical approach mirrors EPRI DRIVE and CA-IOU
Integration Capacity Analysis (Rule 21) at the *screening* level, positioned as
an open EMeRGE/DISCO-equivalent implemented via OpenDSS + OpenDSSDirect.py.

**Tool stack:**
- Power-flow engine: OpenDSS via OpenDSSDirect.py (v0.9.4)
- Independent cross-check: pandapower Newton-Raphson
- Analysis framework: `dss-grid` v0.1.0 (open-source)

**DER addition methods:**
- Generation HC: scale existing PV or synthesize PVSystem per load bus
- Locational HC: single-bus placement with binary-search exact threshold
- Load HC: incremental load (EV proxy) at each load bus

---

## 3. Data Provenance

| Item | Value |
|---|---|
| Master file | `tests\fixtures\mini\Master.dss` |
| Master file hash (SHA-256, first 16) | `5d6c69b029dda28d` |
| Scenarios evaluated | peak (load_mult=1.0) |

---

## 4. Assumptions

- Minimum-load multiplier: 1.0
- Voltage bounds: 0.95 – 1.05 p.u.
- Voltage fluctuation (flicker) threshold: 0.03 p.u. step
- Transformer loading limit: 1.0 p.u.
- Line loading limit: 1.0 p.u.
- Interrupting ratings: not available — 'rating unknown' flagged
- QSTS profiles: synthetic 24-step illustrative shapes

---

## 5. Criteria & Thresholds

| Criterion | Threshold | Source |
|---|---|---|
| Steady-state overvoltage | > 1.05 p.u. | IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A |
| Steady-state undervoltage | < 0.95 p.u. | IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A |
| Thermal loading (transformer) | > 1.0 p.u. | EPRI DRIVE; CA Rule 21 Screen B |
| Thermal loading (line) | > 1.0 p.u. | EPRI DRIVE; CA Rule 21 Screen B |
| Voltage fluctuation (flicker) | > 0.03 p.u. step | IEEE 1547-2018 §6.4.1.2; IEC 61000-3-7 |
| Reverse power flow (ICA-OF) | Net export at feeder head | CA ICA OF screen; NREL §1.5 back-feed constraint |
| Protection / fault current | Exceeds interrupting rating | IEEE 1547-2018 §6.4.2; EPRI DRIVE protection screen |
| Power losses | Reported (informational) | EPRI DRIVE; NREL §1.1.1 |

---

## 6. Per-Criterion Results


### 6.1. Overvoltage

Buses exceeding upper voltage limit.

| Metric | Value |
|---|---|
| Violations (peak) | 0 |
| Violations (min-load) | 0 |
| Binding? | False |


### 6.2. Undervoltage

Buses below lower voltage limit.

| Metric | Value |
|---|---|
| Violations (peak) | 0 |
| Violations (min-load) | 0 |
| Binding? | False |


### 6.3. Transformer Overload

Transformers exceeding loading limit.

| Metric | Value |
|---|---|
| Violations (peak) | 0 |
| Violations (min-load) | 1 |
| Binding? | False |


### 6.4. Line Overload

Lines exceeding loading limit.

| Metric | Value |
|---|---|
| Violations (peak) | 0 |
| Violations (min-load) | 0 |
| Binding? | False |


### 6.5. Voltage Fluctuation (Flicker)

DER switching voltage step exceeds threshold.

| Metric | Value |
|---|---|
| Violations (peak) | 0 |
| Violations (min-load) | 0 |
| Binding? | False |


### 6.6. Reverse Power Flow (ICA-OF)

Net export at feeder head.

| Metric | Value |
|---|---|
| Violations (peak) | 3 |
| Violations (min-load) | 2 |
| Binding? | True |



---

## 7. Hosting Capacity

### 7.1 Feeder-level HC

| Scenario | ICA-SG HC (%) | ICA-OF HC (%) | Binding criterion |
|---|---|---|---|
| Peak | 0.0 | 0.0 | reverse_flow |
| Min-load | 0.0 | 0.0 | reverse_flow |

### 7.2 Locational HC


*Locational HC not computed for this run.*


---

## 8. Validation

*Pandapower cross-check not run for this study.*

---

## 9. Sensitivity Analysis

A coarse sensitivity sweep around the base case (ICA-SG HC peak = 0%) varied voltage bounds, flicker threshold, and thermal limits. The table below shows how each assumption shifts the peak-load HC.


| Parameter | Label | Δ | Value | ICA-SG HC peak (%) | ICA-SG HC min-load (%) | Binding |
|---|---|---|---|---|---|---|

| base | base | 0.0 | base | 0.0 | 0.0 | reverse_flow |

| lower_pu | voltage lower bound | -0.01 | 0.94 | 0.0 | 0.0 | reverse_flow |

| lower_pu | voltage lower bound | 0.01 | 0.96 | 0.0 | 0.0 | reverse_flow |

| upper_pu | voltage upper bound | -0.01 | 1.04 | 0.0 | 0.0 | reverse_flow |

| upper_pu | voltage upper bound | 0.01 | 1.06 | 0.0 | 0.0 | reverse_flow |

| voltage_step_pct | flicker threshold | -0.01 | 0.019999999999999997 | 0.0 | 0.0 | reverse_flow |

| voltage_step_pct | flicker threshold | 0.01 | 0.04 | 0.0 | 0.0 | reverse_flow |

| transformer_max_pu | transformer loading limit | -0.05 | 0.95 | 0.0 | 0.0 | reverse_flow |

| transformer_max_pu | transformer loading limit | 0.05 | 1.05 | 0.0 | 0.0 | reverse_flow |

| line_max_pu | line loading limit | -0.05 | 0.95 | 0.0 | 0.0 | reverse_flow |

| line_max_pu | line loading limit | 0.05 | 1.05 | 0.0 | 0.0 | reverse_flow |



---

## 10. Time-Series Analysis (QSTS)

A 24-hour quasi-static time-series (QSTS) run was performed using synthetic illustrative load and PV shapes. 0 of 24 steps recorded at least one violation.


| Step | Hour | Min p.u. | Max p.u. | Losses (%) | Violations |
|---|---|---|---|---|---|

| 0 | 0.5 | 0.995120676161599 | 0.9999999752544434 | 0.205133749266291 | 0 |

| 1 | 1.5 | 0.99512067147352 | 0.99999997525442 | 0.2051339428896807 | 0 |

| 2 | 2.5 | 0.9951206714730586 | 0.99999997525442 | 0.2051339428703986 | 0 |

| 3 | 3.5 | 0.9951206714730584 | 0.99999997525442 | 0.205133942870439 | 0 |

| 4 | 4.5 | 0.9942957120383444 | 0.9999999710547176 | 0.239634403105856 | 0 |

| 5 | 5.5 | 0.9938106424114064 | 0.9999999701934964 | 0.2456179287962294 | 0 |

| 6 | 6.5 | 0.9928391971471368 | 0.9999999684682018 | 0.260878628395755 | 0 |

| 7 | 7.5 | 0.9922064711117852 | 0.9999999700746436 | 0.2612042473992642 | 0 |

| 8 | 8.5 | 0.9919044782906012 | 0.9999999749720976 | 0.2968779275826326 | 0 |

| 9 | 9.5 | 0.992405355570396 | 0.9999999839550048 | 2.800734290327725 | 0 |

| 10 | 10.5 | 0.9925618784055956 | 0.9999999895845636 | 0.5150210668900534 | 0 |

| 11 | 11.5 | 0.9923909284354874 | 0.9999999919394283 | 0.4184967683784207 | 0 |

| 12 | 12.5 | 0.991900904624433 | 0.9999999910597004 | 0.4538307271156836 | 0 |

| 13 | 13.5 | 0.992390564327256 | 0.9999999919384742 | 0.4185292940925472 | 0 |

| 14 | 14.5 | 0.9925612275044796 | 0.9999999895826732 | 0.5151351461769842 | 0 |

| 15 | 15.5 | 0.992404636306876 | 0.9999999839525714 | 2.7971854261378177 | 0 |

| 16 | 16.5 | 0.9919041224571956 | 0.9999999749706902 | 0.2968861655968402 | 0 |

| 17 | 17.5 | 0.9913780280762704 | 0.999999965870112 | 0.2924563970713558 | 0 |

| 18 | 18.5 | 0.9911753089768456 | 0.9999999600246042 | 0.3293093239912973 | 0 |

| 19 | 19.5 | 0.9913129392252996 | 0.9999999575126184 | 0.3496500759502909 | 0 |

| 20 | 20.5 | 0.9917994504223712 | 0.999999958374828 | 0.343716997162405 | 0 |

| 21 | 21.5 | 0.9926347925888588 | 0.9999999626134752 | 0.30893722960863 | 0 |

| 22 | 22.5 | 0.9934668468108924 | 0.9999999668399876 | 0.2742441001792126 | 0 |

| 23 | 23.5 | 0.9942954383445438 | 0.9999999710534764 | 0.2396444449268397 | 0 |



---

## 11. Voltage-Control Comparison

No regulator or capacitor controls were detected in the model; the with-controls and without-controls HC values are identical.


| Metric | Value |
|---|---|
| HC with controls (ICA-SG %) | 0.0 |
| HC without controls (ICA-SG %) | 0.0 |
| Δ ICA-SG (percentage points) | 0.0 |
| Regulator / LTC present | False |
| Capacitor control present | False |


---

## 12. Limitations

- This study provides *analytical parity* with EPRI DRIVE / CA ICA screening methods;
  it is not a Rule 21 / IEEE 1547 certification.
- The UDICO network is a Vietnamese 22 kV industrial park; regulatory thresholds
  are applied as engineering reference, not legal compliance.
- QSTS uses synthetic illustrative load/PV shapes (no UDICO-specific time-series data).
- Protection criterion flags "rating unknown" when interrupting ratings are absent.
- Cross-reference: Plan 4 (Private Wire / DPPA) and Plan 5 (Capacity Expansion / TEA)
  extend this document to NREL's full two-task + TEA scope.

---

## 13. Recommendations

The feeder-level ICA-SG hosting capacity is 0% at peak load and 0% at minimum load. The binding criterion is 'reverse_flow'. Refer to the per-criterion sections and locational HC table for siting guidance.

---

## 14. References

1. IEEE Standard 1547-2018, *Standard for Interconnection and Interoperability of Distributed Energy Resources with Associated Electric Power Systems Interfaces*.
2. CPUC Rule 21, *Interconnection of Distributed Generation*.
3. EPRI, *DRIVE (Distribution Resource Integration and Value Estimation)* tool.
4. Nagarajan & Zakai, 2022, NREL/TP-6A40-82450, *Hosting Capacity Analysis Validation*.
5. Ross, H. & Williams, S., NREL for U.S. Dept. of State, *Vietnam Industrial Park Energy Assessments* (Draft — For Review).
6. IEC 61000-3-7, *Electromagnetic compatibility (EMC) — Limits — Assessment of emission limits for fluctuating loads*.