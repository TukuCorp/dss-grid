# dss-grid — Next-Frontier Brainstorm

**Date:** 2026-07-15
**Author:** Claude (unattended architecture review)
**Repo state:** `main` @ `6721638` (v1.1.0 — phase-01/02 of the 2026-07-11 post-v1 plan shipped)
**Prior art:** `research/2026-07-09-*-brainstorm.md` (Themes A–D executed) and
`research/2026-07-11-dss-grid-post-v1-brainstorm.md` (integrity findings 1–20; phases 3–6 of the
derived plan are **not yet executed**).

---

## 0. TL;DR

The 2026-07-11 plan already specifies the correct **near-term** roadmap (agent parity → MCP →
smart-inverter/losses/QSTS-TEA physics → distribution polish). Phases 01–02 shipped as v1.1.0;
**phases 03–06 remain and should simply be executed** — I do not re-derive them here beyond a
checklist (§2).

This brainstorm is about the **frontier beyond that backlog** — the moves that turn dss-grid from
"a faithful, well-engineered replication CLI" into "the defensible, explorable, client-grade DER
study platform for the UDICO / Vietnam DPPA program." The five highest-leverage frontier themes,
in recommended order:

1. **Measured validation as a first-class artifact** (F1) — the replication's core claim is
   currently proven only on a synthetic mini feeder in CI; the real partner-agreement test is
   dev-only and un-published. Make agreement a *measured, reported number*.
2. **Real resource + load profiles** (F2) — TEA/QSTS run on synthetic day shapes; the DPPA
   economics can't be defended without the site's actual solar resource and the IP's real load.
3. **A typed results/provenance layer** (F3) — results round-trip through stringly-typed CSVs
   (CON-004 in the last plan calls these "load-bearing"); a persisted, versioned, hash-stamped
   result schema de-risks everything downstream and is the deepest architectural win.
4. **Protection & fault-current depth** (F4) — NREL criterion #4 is the shallowest of the five.
5. **An interactive delivery surface** (F5) — everything is batch → static HTML/PPTX; a thin web
   app is the "product" leap.

Then a second tier: uncertainty/stochastic HC (F6), a solve cache (F7), true network-level DER
siting toward the unfulfilled CADET/Task-3 vision (F8), and a data-driven DPPA policy engine (F9).

---

## 1. Where the project stands (grounded, 2026-07-15)

- **Version 1.1.0.** `src/` ≈ 6,000 LOC across 19 modules; no god-modules (largest is
  `hosting_capacity.py` @ 883). 16 Typer commands. Tags `v0.1.0`/`v1.0.0`/`v1.1.0` exist.
- **v1.1.0 (phase-01/02) is real:** `HCSample.pct_losses` → `losses_kw` fixed and `pv_kw` added
  (`hosting_capacity.py:30-31`), study-driver config threading + HCA→TEA chaining landed, REopt
  poll timeout added, a second (4.16 kV, 60 Hz) example feeder + `examples/study-4160.yaml` ship,
  and a fast/slow test tier exists.
- **Still open from the 2026-07-11 plan (phases 03–06):**
  - Agent registry is still **4 tools** (`_tool_discover_feeders`, `_tool_solve_snapshot`,
    `_tool_sweep_hosting_capacity`, `_tool_write_report` — `agent.py:73-133`); the library exposes
    ~11 capabilities. **Parity not done.**
  - **No `src/dss_grid/mcp_server.py`** — MCP surface not built.
  - **No `InvControl`/volt-var/volt-watt anywhere** (`grep` → none); losses tracked per sample but
    still excluded from `total_violations`; TEA still on flat/bell synthetic shapes. **Physics
    fidelity phase not done.**
  - **No `docs/`, no `mkdocs.yml`, no `scripts/`, no release workflow, no `study --deck`.**
    Distribution polish not done. Seven `.report_*.py` / `.probe.py` / `.xc.py` droppings still
    sit in repo root.
- **Result types are `@dataclass`, persisted as CSV.** `SolveResult`, `TimeseriesResult`,
  `LocationalHCResult`, `PrivateWireResult`, `BESSizingResult`, `TEAResult`, `CrossCheckResult` —
  none serialize to JSON; downstream re-reads them by CSV column-name string (`read_run_inputs`,
  the figure builders). `config.py` uses pydantic; the *result* side does not.
- **Validation:** a ref-gated partner regression (`tests/test_phase1_snapshot.py:119`) asserts
  per-bus voltage/loading match to `rel=1e-4` against the partner's own CSVs for feeders 475/477 —
  but it `skipif not REF_ROOT.exists()`, so it **never runs in CI** and produces **no published
  artifact**. The only always-on numeric guard is the synthetic `mini` golden.
- **Profiles:** `solver._synthetic_load_shape` / `_synthetic_pv_shape` (24-step) and a hard-coded
  PV bell in `studies.py` are the only time shapes. No NSRDB/PVWatts/measured ingestion; no real
  8760.
- **`ditto` is advertised in the README but is neither a dependency nor imported** anywhere in
  `src/` — model ingestion is OpenDSS-only in practice.

The architecture is clean and the near-term backlog is well-specified. The question this doc
answers is: **once phases 03–06 land, what is the next frontier?**

---

## 2. The queued backlog (execute, don't re-plan)

For completeness — these are already specified in `plans/2026-07-11-...md` phases 03–06 and are the
correct next executions:

- [ ] **PHASE-03** Agent registry parity (4 → 11 tools; sg/of envelope in agent reports). → v1.2.0
- [ ] **PHASE-04** `dss-grid mcp` stdio server bridging the registry. → v1.2.0
- [ ] **PHASE-05** Smart-inverter (IEEE 1547-2018 volt-var/volt-watt) HC uplift; losses as the 5th
      binding criterion; diurnal-shaped TEA profiles. → v1.3.0
- [ ] **PHASE-06** `study --deck`, release workflow, mkdocs site, repo hygiene. → v1.3.x

**Recommendation:** ship these as-planned. The frontier themes below assume they exist (esp. the
MCP surface and the losses criterion). Frontier theme **F3 (typed results)** should ideally land
*before or interleaved with* PHASE-03, because parity tools that return typed objects are far
cleaner than tools that re-parse CSVs — see §4.

---

## 3. Frontier themes (beyond the backlog)

### F1 — Measured validation as a first-class, published artifact 🔴 highest credibility ROI

**Evidence.** The entire value proposition is "an open replication of the partner's UDICO study."
The proof of that claim lives in `test_snapshot_matches_partner` (per-bus p.u. to `rel=1e-4` vs the
partner CSVs) — but it is `skipif not REF_ROOT.exists()`, runs only on the author's machine, and
emits nothing a client can read. CI proves only the synthetic `mini` feeder. The README's headline
"agrees with OpenDSS to <0.5%" is about the *pandapower* cross-check, not about agreement with the
*partner's own results* — two different claims.

**The move.** Turn replication-agreement into a computed, reported deliverable:
- A `dss-grid validate <ref-root>` command that, given the partner tree, computes agreement
  **metrics** rather than a boolean: per-bus voltage RMSE / max abs error, violation-set Jaccard
  (do we flag the same buses?), transformer/line loading error, and summary-loss delta — then
  writes `validation.json` + a `VALIDATION.md` / HTML card with a pass/fail against stated
  tolerances.
- A **committed, sanitized fingerprint** of the partner results (hashes + the scalar agreement
  numbers, not the proprietary CSVs) so CI can assert "agreement unchanged" without redistributing
  `ref/`. This makes the replication claim regression-guarded and auditable without violating the
  `ref/` license boundary.
- Fold the agreement headline into the study report and the deck.

**Why first.** For an NREL/DOS/Allotrope audience, "we measured 0.03% mean bus-voltage error vs the
partner across 475/477" is worth more than any new feature. It's mostly assembly of machinery that
already exists (the assertion test → a metric writer).

### F2 — Real resource & load profiles (make the economics defensible) 🔴

**Evidence.** `run_tea_study` builds 8760s from a flat `[load_kw]*24` and a hard-coded PV bell;
QSTS uses `_synthetic_*_shape(24)`. The EVN peak/standard/off-peak tariff is modeled in
`TEAConfig`, so **bill savings are entirely driven by peak-coincidence of PV vs load** — which the
synthetic shapes do not credibly represent for Nhon Trach.

**The move.** A `profiles/` ingestion layer:
- **Solar resource:** pull an 8760 for the site from NREL NSRDB / PVWatts (lat/lon of KCN Nhon
  Trach) — offline-cached like the REopt fixtures so CI stays hermetic.
- **Load:** ingest the IP's measured SCADA/interval load if available, else a documented archetype
  (industrial-park flat-with-shift-peaks) rather than a flat day.
- Feed both into QSTS **and** TEA so the same shapes drive grid impact and economics — closing the
  "TEA runs on a different, flatter world than QSTS" gap the last brainstorm flagged (finding 14),
  but with *real* data instead of just coupling the two synthetic layers.

This is a strict superset of PHASE-05's "diurnal-shaped TEA profiles" and should probably subsume
it: do the shape-coupling with real data, not synthetic.

### F3 — Typed results + provenance layer (deepest architectural win) 🟠

**Evidence.** Results are `@dataclass` written to CSV and re-read by column-name strings. The last
plan's CON-004 explicitly freezes CSV headers as "load-bearing" and CON-002 freezes ~15 re-exported
functions because tests import them off the façade. `read_run_inputs` harvests numbers by string
column. This stringly-typed round-trip is the single biggest source of latent unit bugs (it's
exactly where the percent-as-kW and `pct_losses` defects lived).

**The move.** Introduce a pydantic **results schema** (`results.py`) mirroring the dataclasses, with:
- `.to_json()` / `.model_validate_json()` persisted as `result.json` alongside (not replacing) the
  CSVs, carrying a `schema_version`.
- A **run manifest**: input file SHA-256s, resolved config, dss-grid version, git commit, timestamp
  — a `manifest.json` per run for audit/reproducibility (the client is a government program; audit
  trails matter).
- Agent/MCP tools return these typed objects (serialized) instead of re-parsing CSVs — which makes
  PHASE-03 parity dramatically cleaner. **This is why F3 should interleave with PHASE-03.**

Keep the CSVs (they feed figures and are human-friendly); add JSON as the machine-truth. Low
behavioral risk, high structural payoff.

### F4 — Protection & fault-current depth (NREL criterion #4) 🟡

**Evidence.** `check_fault_current_violations` flags *every* non-zero-fault bus when ratings are
unknown (`checks.py:191-204`) — a placeholder, not a study. `fault_study` computes bus fault
currents but there's no device coordination, no PV/BESS fault-current contribution as penetration
grows, no fuse-recloser/TOC analysis. Of NREL's five criteria this is the least developed, and PV
impact on protection (reduced reach, fuse-recloser miscoordination, sympathetic tripping) is a
headline distribution-planning concern.

**The move.** A `protection.py`: parse device interrupting/TOC ratings from the DSS model (or a
sidecar YAML), compute fault-current contribution deltas across the HC sweep, and flag coordination
loss as a *bindable* criterion. Pairs naturally with the losses criterion from PHASE-05 to make all
five NREL criteria genuinely binding, not four-plus-a-stub.

### F5 — Interactive delivery surface (the product leap) 🟡

**Evidence.** Every deliverable is batch-generated: static Plotly HTML (`write_html_report`), PNGs,
PPTX. A reviewer who wants "what if upper_pu were 1.03, or PV sat at bus X" must re-run the CLI.

**The move.** A thin `dss-grid serve` (FastAPI + the existing Plotly figures, or Streamlit): pick a
discovered feeder, tweak thresholds/scenarios, trigger a run, inspect results interactively. All
the compute already exists as library functions; this is a presentation shell over `studies.py`.
Turns "a repo you clone and run" into "a tool a stakeholder explores." Gate behind an extra so the
core stays lean.

### F6 — Uncertainty / stochastic hosting capacity 🟢

Deferred in both prior brainstorms. HC today is deterministic placement (scale-existing or
pro-rata synthesize). A Monte-Carlo siting mode → P10/P50/P90 HC bands (EPRI-DRIVE style) is the
standard credibility rung and is **embarrassingly parallel over the existing `sweep`** (the
locational map already uses `ProcessPoolExecutor`). Output: an HC distribution chart with
confidence bands instead of a single number. Pairs with F3 (needs a place to put the distribution)
and benefits enormously from F7.

### F7 — Content-addressed solve cache (performance) 🟢

The test suite is ~110 s because real OpenDSS solves dominate; real 8760 QSTS (F2) and Monte-Carlo
HC (F6) multiply that. A cache keyed on `hash(model_files + solve_params)` → cached bus voltages /
losses would let sweeps, sensitivity, locational maps, and stochastic runs skip identical re-solves.
Prerequisite-ish for F2/F6 to be pleasant. Fits under the F3 manifest (the input hash is already
being computed there).

### F8 — Network-level DER siting (toward the unfulfilled CADET / Task-3 vision) 🟢 (largest)

The NREL provenance memo notes Task 3's real ambition is **network capacity-expansion** (CADET),
not single-site optimization. Today's TEA is single-site REopt *constrained by* HCA
(`activeContext.md`: "single-site approximation constrained by HCA, not CADET network
optimization"). `discover.py` already builds the feeder graph. The frontier version co-optimizes
DER siting/sizing across the feeder graph subject to the HC envelope — a genuine open-source CADET
analogue. Big, multi-release; the right *long-term* north star but explicitly not near-term.

### F9 — Data-driven DPPA policy engine 🟢

The Vietnam DPPA rules (22 kV loads ≥220 MWh/month, no back-feed unless EVN permits) and the EVN
tariff schedule are partly encoded in code/config. Externalizing them as versioned **policy data**
(YAML) — tariff tables, DPPA thresholds, FX assumptions with effective dates — would let the client
run policy-sensitivity ("if the export rule changes," "if the tariff is revised") without code
edits. Cheap, and it directly serves the advisory-firm use case.

---

## 4. Recommended sequencing

1. **Finish the queued backlog** (plan 2026-07-11 phases 03–06): agent parity → MCP → physics
   (smart-inverter/losses/shaped-TEA) → distribution. **Interleave F3 (typed results) into
   PHASE-03** so parity/MCP tools return typed objects, not re-parsed CSVs.
2. **F1 — measured validation artifact.** Highest credibility-per-effort; mostly assembly of
   existing assertion machinery into a reported metric + CI fingerprint. Ship as a minor release.
3. **F2 — real profiles**, subsuming PHASE-05's synthetic shape-coupling. Makes the DPPA economics
   defensible; the single biggest *substance* upgrade for the actual client.
4. **F4 — protection depth** and **F6 — stochastic HC**, each independently shippable, each
   completing a credibility dimension (all-five-criteria; uncertainty bands).
5. **F7 — solve cache** as an enabler once F2/F6 make solve volume painful.
6. **F5 — interactive surface** whenever "product feel" is prioritized over analytical depth.
7. **F8 — network-level siting** as the long-horizon north star (the real Task-3/CADET fulfillment).
8. **F9 — policy engine** as a cheap opportunistic add whenever touching `config.py`/tariffs.

**Guiding principle (unchanged from the last two brainstorms): integrity/credibility before new
surface.** F1 (prove the replication) and F3 (kill stringly-typed round-trips) protect the honesty
of every number the tool emits; do them before chasing breadth.

---

## 5. Assumptions adopted (unattended run — no questions asked)

- **ASM-1:** The 2026-07-11 plan's phases 03–06 remain the authoritative near-term roadmap and
  should be executed rather than re-designed; this doc scopes only the frontier beyond them. (Chosen
  because those phases are freshly specified, test-backed, and partially shipped.)
- **ASM-2:** For F1, the partner `ref/` CSVs stay un-redistributed; agreement is proven in CI via a
  committed **fingerprint** (hashes + scalar metrics), preserving the `ref/` license boundary the
  README already respects.
- **ASM-3:** For F2, real resource data is pulled once and **offline-cached** exactly like the REopt
  fixtures, so CI stays hermetic and network-free (CON-003 in the prior plan).
- **ASM-4:** F3 **adds** `result.json` + `manifest.json` beside the existing CSVs rather than
  replacing them — CSVs remain the human/figure interface; JSON becomes machine-truth. Zero
  behavior change for existing consumers.
- **ASM-5:** F5's web surface ships behind an optional extra (`[serve]`) so the core analyzer stays
  dependency-lean; it is presentation-only over `studies.py`, adding no new analytics.
- **ASM-6:** F8 (network-level CADET analogue) is explicitly **long-horizon** and out of scope for
  the next 2–3 releases; named here as the north star, not a next sprint.

---

## 6. Suite health note

Not re-run in this review (research-only pass). Last verified green at v1.1.0 per
`activeContext.md` / the 2026-07-11 plan context (176→~185 tests). Any frontier work should land
with a test that would have caught its absence, per the repo's standing convention.
