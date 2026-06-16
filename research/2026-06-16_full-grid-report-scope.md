# Research Brief: What a "Full Grid Analytic Report" Requires (vs. the dss-grid Preliminary HCA)

**Date:** 2026-06-16
**Modes run:** domain, codebase, literature
**Depth:** deep
**Invocation context:** Past NREL/UDICO deliverable was preliminary. Define what a *full, professional distribution-grid hosting-capacity / grid-analytic report* must contain — benchmarked against NREL (SMART-DS), EPRI DRIVE, IEEE 1547-2018, and the CA-IOU Integration Capacity Analysis (ICA / Rule 21) framework — so the next step (`/gap`) can measure the current `dss-grid` repo against that target.

---

## Synthesis

A "full grid analytic report" in this domain is not just a violation count at one operating point — it is a **multi-criteria, multi-scenario hosting-capacity study** with a defined methodology, stated assumptions, and a per-criterion limiting analysis. The industry converges on **four-to-six limiting criteria categories**: (1) thermal/loading, (2) steady-state voltage, (3) voltage fluctuation / power quality (flicker, the ~3% step), (4) protection (interrupting-device and fault-current limits, sympathetic/false tripping), (5) operational flexibility / reverse power flow, and (6) safety & reliability. EPRI DRIVE and the CA-IOU ICA both report hosting capacity as the *most-limiting* of these criteria, evaluated across the operating envelope — critically including the **minimum-load / maximum-generation condition**, which is where PV overvoltage and reverse flow actually bind ([SDG&E ICA](https://www.sdge.com/sites/default/files/documents/Navigation%20Tools_ICA_Rev3.pdf); [EPRI DRIVE webinar](https://www.xcelenergy.com/staticfiles/xe-responsive/Working%20With%20Us/How%20to%20Interconnect/June%202%20Webinar%20-%20Electric%20Power%20Research%20Institute%20Presentation.pdf)).

The `dss-grid` codebase today implements **three of the criteria at a single snapshot**: voltage (±5%), transformer loading, line loading, plus blown-fuse detection — ported faithfully from the partner's `ip_feeder.py` — and adds a discrete-step PV penetration sweep with a synthesize-or-scale strategy ([checks.py](src/dss_grid/checks.py), [hosting_capacity.py](src/dss_grid/hosting_capacity.py)). It validates against an independent pandapower NR solve. That is a credible *preliminary* HCA. Measured against the full-report bar, the structural gaps are: **no protection / fault-current / short-circuit analysis**, **no power-quality / voltage-fluctuation (flicker) criterion**, **no explicit reverse-power-flow / operational-flexibility criterion**, **no minimum-load or time-series (QSTS) scenario** (only a single peak snapshot), **no load-criterion (EV/load) hosting capacity**, **no locational/per-node ICA map**, and **no regulator/LTC/cap-bank voltage-control interaction**. The reporting layer also lacks the standard report skeleton (methodology, data provenance, criteria thresholds with citations, sensitivity, limitations).

[NOTE] The benchmark standards (EPRI DRIVE, CA Rule 21 ICA, IEEE 1547-2018) are **US/CA regulatory artifacts**. The UDICO network is a **22 kV Vietnamese industrial feeder**, so the report should *adopt the analytical completeness* of these frameworks (the criteria taxonomy, the scenario envelope, the methodology transparency) without claiming literal Rule-21/1547 compliance. The `Vietnam_TEA Framework` in `ref/` should govern the techno-economic layer; the standards govern the engineering-analysis layer.

The methodology literature gives a clean four-way taxonomy — **stochastic, streamlined, iterative, hybrid** — with **QSTS time-series** as the rigor upgrade over single snapshots ([Griffith AI-HCA review](https://research-repository.griffith.edu.au/server/api/core/bitstreams/538e1b44-03a7-4502-bf35-d4c541bb0292/content); [arXiv 2312.06582](https://arxiv.org/pdf/2312.06582)). `dss-grid` is **iterative** (gradually increasing penetration). The cheapest high-value upgrades toward "full" are therefore: add the minimum-load + reverse-flow scenario, add a protection/fault-current screen, add the flicker/voltage-step criterion, refine the iterative sweep to a binary-search exact HC value, and wrap the output in a standards-shaped report TOC.

---

## Reconciliation with the NREL Framework (added 2026-06-16)

The actual NREL deliverable was located at `C:\Users\tukum\Downloads\Vietnam_TEA Framework_UDICO.pdf` — **"Vietnam Industrial Park Energy Assessments,"** Haley Ross & Sally Williams, NREL for the U.S. Department of State (Contract DE-AC36-08GO28308), 17 pp., marked **"Draft — For Review Purposes Only."** It is a **framework / roadmap**, not a completed study: it scopes *how* Allotrope or NREL should perform the analysis. This makes NREL's framework the authoritative scope; the generic EPRI/ICA/IEEE standards above remain valid as a *depth ceiling*. Reconciliations:

- **Criteria (NREL §1.1.1):** NREL lists five — voltage limits, thermal overloads, power quality, protection (fault current), and **increased power losses**. Voltage + thermal are core; protection and power quality are "worthwhile to consider" since the HCA may feed an interconnection study. → Add **power losses** as a tracked criterion (`dss-grid` already computes `pct_losses` in [solver.py:71](src/dss_grid/solver.py)); fold flicker under **power quality**; treat back-feed/reverse-flow as a **project constraint** (Vietnam/EVN no-back-feed rule), not a formal ICA-OF criterion.
- **Scenarios (NREL §1.1.2):** explicitly names **minimum daytime load, maximum DER output, minimum net load, maximum load** — direct validation of the min-load gap. Snapshot vs dynamic "comes down to data availability."
- **DER addition (NREL §1.1.3):** for THIS project NREL recommends **fixed-location / iterative (centralized)** analysis because the IP has a pre-selected install location — *not* a stochastic/full per-bus sweep. → Locational per-bus mapping is a value-add; the core deliverable is iterative HC at the candidate interconnection point(s).
- **Stack (NREL §1.2.2):** NREL's chosen stack is **OpenDSS via OpenDSSDirect.py**, model-built with **SHIFT**, HCA run with **EMeRGE** or **DISCO** — `dss-grid` is effectively an open re-implementation of EMeRGE/DISCO on the same engine. Strong alignment.
- **Two tasks, not one:** the framework scopes (1) the rooftop-solar+storage HCA *and* (2) a **Private Wire / DPPA** grid-impact analysis (new 22 kV line to a remote solar+BESS farm, BESS sizing, **back-feed prevention** per Vietnam's DPPA decree — 22 kV loads ≥220 MWh/month), plus (3) a **capacity-expansion / techno-economic** lens via NREL's **CADET** (unreleased). The original gap/plan covered only (1).
- **Validation (NREL §1.2.1):** NREL points to Nagarajan & Zakai 2022 (NREL/IREC, "Data Validation for HCA," NREL/TP-6A40-82450) §4.2–4.3 as the model-QC and result-validation standard — feeds the study-document plan.

[NOTE] Project provenance: **DOS-funded**; the IP's advisory firm is **Allotrope Partners** (the user's org); **NREL (Haley Ross) is the "partner"** whose OpenDSS work `dss-grid` replicated (the `hross2` path in `ip_feeder.py`). A **REopt/PySAM** checkout exists at `Downloads/reopt-pysam/` — the natural open-source path for the techno-economic / capacity-expansion task (REopt is NREL's open DER techno-economic optimizer).

---

## Domain

### Discovery
The authoritative frameworks are: **EPRI DRIVE** (Distribution Resource Integration and Value Estimation), the engine behind most US utility HCA and CYME's HC module ([Eaton/EPRI DRIVE](https://www.eaton.com/us/en-us/products/utility-grid-solutions/software-modules/epri-drive-software.html); [DeepWiki CymPy DRIVE](https://deepwiki.com/sandialabs/Python-Automation-with-CymPy/3.3-epri-drive-and-hosting-capacity-analysis)); the **CA-IOU Integration Capacity Analysis (ICA)** under **CPUC Rule 21** ([CPUC Rule 21](https://www.cpuc.ca.gov/rule21/); [SDG&E ICA user guide](https://www.sdge.com/sites/default/files/documents/Navigation%20Tools_ICA_Rev3.pdf)); and **IEEE 1547-2018** for interconnection criteria ([IEEE SA 1547-2018](https://standards.ieee.org/standard/1547-2018.html); [NREL/IREC primer](https://www2.nrel.gov/grid/ieee-standard-1547/irec-primer)).

### Verification
The criteria taxonomy is consistent across independent sources. EPRI DRIVE "determines the maximum DER each feeder can accommodate before unacceptable **reliability, power quality, protection and thermal** issues emerge," considering "topology, equipment nameplate data, device settings, and **peak and minimum loading**" ([EPRI webinar PDF](https://www.xcelenergy.com/staticfiles/xe-responsive/Working%20With%20Us/How%20to%20Interconnect/June%202%20Webinar%20-%20Electric%20Power%20Research%20Institute%20Presentation.pdf)). CA ICA names **four** technical restrictions — **Thermal; Voltage/Power Quality** (steady-state Rule-2 limits + up to **3% voltage fluctuation**); **Protection** (interrupting capability); **Operational Flexibility** (avoid **reverse power flow** into abnormal conditions) — and distinguishes **ICA-SG (Static Grid)** from **ICA-OF (Operational Flexibility)** ([energytoolbase Rule 21](https://www.energytoolbase.com/blog/policyupdate/californias-rule-21/); [SDG&E ICA](https://www.sdge.com/more-information/customer-generation/enhanced-integration-capacity-analysis-ica)). Multiple sources independently confirm the same limiting set, so confidence is high.

### Comparison
- **EPRI DRIVE** reports both **distributed** DER capacity (DER added proportional to load across all locations until a violation) and **centralized/locational** capacity (single-point max at each location) — i.e., HC is *locational*, not one feeder number ([EPRI webinar](https://www.xcelenergy.com/staticfiles/xe-responsive/Working%20With%20Us/How%20to%20Interconnect/June%202%20Webinar%20-%20Electric%20Power%20Research%20Institute%20Presentation.pdf)).
- **CA ICA** is explicitly **per-node / per-line-section** and published as an interactive map, gated into Rule 21 **Screen M (project ≤ 90% of available ICA capacity** to fast-track) ([IREC](https://irecusa.org/blog/regulatory-engagement/california-adopts-first-interconnection-rules-to-utilize-hosting-capacity-results/)).
- **IEEE 1547-2018 / FERC Order 2006** frames a *staged* process: **ten fast-track screens → supplemental review → detailed impact study**, where the detailed study is where power-flow and HC modeling live, for DER up to **10 MVA** ([NREL/IREC primer](https://www2.nrel.gov/grid/ieee-standard-1547/irec-primer)).

### Synthesis
A full report must (a) evaluate **all** limiting criteria and report HC as the binding one, (b) make HC **locational** (per-bus / per-section, not one number per feeder), (c) span the **operating envelope including minimum load**, and (d) be structured as a defensible **study document** (assumptions, data sources, thresholds, per-criterion results, sensitivity, limitations). `dss-grid` covers thermal + steady-state voltage at peak only; the protection, power-quality, reverse-flow, minimum-load, and locational-map dimensions are the headline domain gaps.

### Confidence
High — the four-to-six criteria taxonomy and staged-study structure are corroborated across EPRI, CPUC/IOU, and IEEE/NREL sources.

## Codebase

### Discovery
Current analytic surface: [checks.py](src/dss_grid/checks.py) — `check_voltage_violations` (±5% pu), `check_transformer_overloads` (I/limit from kVA & hi-side kV), `check_line_overloads` (I/`NormalAmps`), `check_blown_fuses`. [hosting_capacity.py](src/dss_grid/hosting_capacity.py) — `sweep()` over discrete penetration levels, `_scale_existing_pv` / `_synthesize_pv` (one PV per load bus at `factor*kVA`), `hosting_capacity()` = max clean penetration. Plus `solver`, `discover` (multi-feeder), `reporter` (Plotly+md), `agent` (provider-agnostic), `crosscheck` (pandapower NR). 37 tests, CI, mypy/ruff clean (per [activeContext.md](activeContext.md)).

### Verification
Confirmed by direct file reads, not inference. `sweep()` does a **single `Solve` per penetration level** (snapshot) — [hosting_capacity.py:108-124](src/dss_grid/hosting_capacity.py) — so there is no time-series, no minimum-load case, and reverse power flow is only implicit (the activeContext notes 477 HC "reverse-flow onset" narratively, but no criterion tracks it). `check_*` cover only thermal + steady-state voltage + fuse state; there is **no fault-current/short-circuit, flicker, harmonic, or protection-coordination check** anywhere in the module set (grep of `checks.py` confirms four functions only).

### Comparison
| Full-report criterion | dss-grid today | Gap |
|---|---|---|
| Thermal (line/xfmr) | ✅ peak snapshot, `NormalAmps`/kVA | emergency & seasonal ratings, min-load |
| Steady-state voltage | ✅ ±5% pu | min-load overvoltage case |
| Voltage fluctuation / flicker | ❌ | add 3%-step criterion |
| Protection / fault current | ❌ | add short-circuit + interrupting screen |
| Reverse power flow / op-flex | ⚠️ implicit only | add explicit criterion (ICA-OF) |
| Locational HC map | ❌ (one number/feeder) | per-bus/per-section sweep |
| Time-series / QSTS | ❌ (snapshot) | optional rigor upgrade |
| Load (EV) HC | ❌ (PV only) | add load-side sweep |
| Regulator/LTC/cap interaction | ❌ | model voltage-control devices |

### Synthesis
The engine, solver-injection design, and pandapower cross-check are **reusable as-is** — new criteria slot in as additional pure functions in `checks.py` and additional scenarios in the sweep loop. The biggest leverage per line of code: (1) a **minimum-load scenario** (reuses the whole stack, just a load-scale + re-solve), (2) an explicit **reverse-power-flow criterion** (read substation/transformer power sign), (3) a **fault-current/protection screen** (`dss.Solution.Mode=Faultstudy`), (4) **binary-search exact HC** instead of discrete grid, and (5) a **report skeleton** in `reporter.py` matching the standards TOC.

### Confidence
High — based on direct reads of the current source and the recorded test/CI state.

## Literature

### Discovery
Method taxonomy and rigor levels: the [Griffith AI-HCA systematic review](https://research-repository.griffith.edu.au/server/api/core/bitstreams/538e1b44-03a7-4502-bf35-d4c541bb0292/content) ([DOI](https://doi.org/10.3390/en16041864)); [arXiv 2312.06582 "Implementing HCA: practical considerations"](https://arxiv.org/pdf/2312.06582); [arXiv 2110.10551 "Hosting Capacity Approach Implications"](https://arxiv.org/pdf/2110.10551); [arXiv 2301.04765 review](https://arxiv.org/abs/2301.04765) (abstract only — PDF didn't parse); EPRI J1 feeder case studies ([arXiv 2311.02793](https://arxiv.org/pdf/2311.02793)).

### Verification
EPRI's own four-method framing — **stochastic, streamlined, iterative, hybrid** — is reported consistently, with the note that "streamlined and iterative methods consider the **time-series effect**" while stochastic methods do not, and **QSTS** is the time-series workhorse ([Griffith review](https://research-repository.griffith.edu.au/server/api/core/bitstreams/538e1b44-03a7-4502-bf35-d4c541bb0292/content)). Limiting criteria in the literature match the domain sources: "voltage change, thermal loading, steady-state voltages, protection, **reverse power flow, and sympathetic tripping**." The arXiv 2301.04765 full text could not be extracted (binary PDF); claims here rest on the other three sources, which agree — flagged so planning doesn't over-rely on the unparsed review.

### Comparison
`dss-grid` = **iterative** (discrete penetration steps). Upgrade paths, cheapest first: **iterative→binary-search** (exact HC, same engine); **snapshot→multi-scenario** (peak + min-load, the single highest-value rigor add); **snapshot→QSTS** (full time-series, heaviest, optional for v-next). Stochastic/Monte-Carlo siting is a later-stage enhancement, not required for a "full" deterministic study.

### Synthesis
The literature endorses exactly the gaps the domain sources imply, and ranks them: the **minimum-load/operating-envelope scenario and the reverse-power-flow + protection criteria** are the consensus "must-haves" that separate a screening snapshot from a study-grade HCA; QSTS and stochastic siting are rigor tiers above that. This gives `/gap` a natural severity ordering.

### Confidence
Medium-High — strong agreement across three reviews; one target review (2301.04765) was inaccessible as full text, and all sources are US/EU-centric (no Vietnam-specific HCA literature surfaced).

## Sources
- [EPRI DRIVE software (Eaton/CYME)](https://www.eaton.com/us/en-us/products/utility-grid-solutions/software-modules/epri-drive-software.html) — vendor doc; DRIVE is the dominant utility HC engine.
- [EPRI DRIVE hosting-capacity webinar (Xcel)](https://www.xcelenergy.com/staticfiles/xe-responsive/Working%20With%20Us/How%20to%20Interconnect/June%202%20Webinar%20-%20Electric%20Power%20Research%20Institute%20Presentation.pdf) — primary; criteria + distributed/centralized HC + peak/min load.
- [DeepWiki: EPRI DRIVE & HCA (sandialabs/CymPy)](https://deepwiki.com/sandialabs/Python-Automation-with-CymPy/3.3-epri-drive-and-hosting-capacity-analysis) — implementation reference.
- [CPUC Electric Rule 21](https://www.cpuc.ca.gov/rule21/) — regulatory anchor for ICA-in-interconnection.
- [SDG&E ICA user guide (PDF)](https://www.sdge.com/sites/default/files/documents/Navigation%20Tools_ICA_Rev3.pdf) — the four ICA criteria + map granularity.
- [SDG&E Enhanced ICA](https://www.sdge.com/more-information/customer-generation/enhanced-integration-capacity-analysis-ica) — ICA-SG vs ICA-OF.
- [energytoolbase: Rule 21 + ICA](https://www.energytoolbase.com/blog/policyupdate/californias-rule-21/) — Screen M 90% rule, criteria summary.
- [IREC: CA first to use HC in interconnection](https://irecusa.org/blog/regulatory-engagement/california-adopts-first-interconnection-rules-to-utilize-hosting-capacity-results/) — locational HC map usage.
- [IEEE SA 1547-2018](https://standards.ieee.org/standard/1547-2018.html) + [NREL/IREC primer](https://www2.nrel.gov/grid/ieee-standard-1547/irec-primer) — staged screening → supplemental → detailed impact study; ≤10 MVA.
- [Griffith AI-HCA systematic review](https://research-repository.griffith.edu.au/server/api/core/bitstreams/538e1b44-03a7-4502-bf35-d4c541bb0292/content) ([DOI 10.3390/en16041864](https://doi.org/10.3390/en16041864)) — stochastic/streamlined/iterative/hybrid taxonomy + QSTS + limiting criteria.
- [arXiv 2312.06582 — Implementing HCA: practical considerations](https://arxiv.org/pdf/2312.06582) — practitioner method comparison.
- [arXiv 2110.10551 — Hosting Capacity Approach Implications](https://arxiv.org/pdf/2110.10551) — approach trade-offs.
- [arXiv 2301.04765 — HC study review (abstract only; PDF unparsed)](https://arxiv.org/abs/2301.04765) — flagged: full text inaccessible.
- Local: [checks.py](src/dss_grid/checks.py), [hosting_capacity.py](src/dss_grid/hosting_capacity.py), [activeContext.md](activeContext.md) — current dss-grid analytic surface.
