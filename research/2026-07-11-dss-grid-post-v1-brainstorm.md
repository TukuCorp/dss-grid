# dss-grid — Post-v1.0.0 Brainstorm ("Next-Next Level")

**Date:** 2026-07-11
**Author:** Claude (unattended architecture review)
**Repo state:** `main` @ `c56379c` (v1.0.0 — phases 3–5 of the foundation-first plan complete)
**Prior art:** `research/2026-07-09-dss-grid-next-level-brainstorm.md` (Themes A–D executed;
Theme E — agentic depth — deliberately deferred and still open)

---

## 1. Where the project stands (grounded)

v1.0.0 delivered everything the 2026-07-09 plan promised on paper: green suite (176 tests
claimed), `uv.lock`, golden regression, `reporting/` subpackage (reporter.py is now a
91-line façade), thin CLI with `studies.py`, a unified `dss-grid study study.yaml` driver,
`CHANGELOG.md`, and a version bump to 1.0.0 "Production/Stable."

Module sizes today (src = ~5,900 LOC): `hosting_capacity.py` 877, `reporting/figures.py`
613, `cli.py` 558, `agent.py` 468, `reporting/study.py` 450, `tea.py` 441, `solver.py` 425.
No god-modules remain. The architecture question is no longer "pay down debt" — it is
**"is the flagship actually coherent, and what capability tier comes next?"**

This review found that **the v1.0.0 `study` driver is structurally complete but
semantically shallow** — several config fields are dead, the sub-studies don't feed each
other, and at least two unit bugs sit in the HCA→TEA hand-off. Fixing the flagship's
integrity is the highest-trust next move, followed by the never-executed agent/MCP theme
and then genuinely new physics.

---

## 2. Findings (evidence-based, verified in code today)

### 🔴 Integrity of the flagship `study` driver

1. **`StudyConfig.voltage / loading / scenarios` are dead config.** `examples/study.yaml`
   prominently documents voltage bounds, loading bounds, and operating scenarios, and
   `StudyConfig` validates them — but `run_study` (`src/dss_grid/studies.py:216-266`) never
   passes them anywhere. `analyze_snapshot(cfg.master_file)` is called with default bounds
   (`solver.py:141-149` accepts `upper_pu/lower_pu/...`), and `sweep(cfg.master_file,
   cfg.hca_penetrations_pct)` is called without `scenarios=`, `upper_pu=`, etc.
   (`hosting_capacity.py:153-165` accepts all of them). A user who tightens
   `voltage.upper_pu` to 1.03 in study.yaml gets a report silently computed at 1.05.
   **This is the single most important fix**: the product's one-command promise is
   currently a false promise for any non-default config.

2. **The unified study doesn't chain HCA → TEA.** `run_tea_study` has a `from_run`
   parameter, and `read_run_inputs` (`tea.py:257-283`) is built to harvest
   `hosting_capacity.csv` and `private_wire.csv` from a prior run — but `run_study` calls
   `run_tea_study(cfg.master_file, scenario=..., output_dir=...)` **without
   `from_run=cfg.output_dir`** (`studies.py:259-263`). So the "unified" study runs TEA
   against hard-coded defaults (1,000 kW load, 1,000 kW HCA cap) instead of the HCA and
   private-wire results it just computed in the same run directory. One-line fix, huge
   coherence win.

3. **Percent-as-kW unit bug in the HCA→TEA hand-off.** `read_run_inputs` sets
   `values["hca_cap_kw"] = float(feasible["PV penetration (%)"].max())` (`tea.py:274`) —
   a *percentage* — and `build_rooftop_scenario` feeds it straight into REopt's
   `PV.max_kw` (`tea.py:111`). A feeder whose HC is 150% of load gets a 150 kW rooftop cap
   regardless of actual load. The hand-off needs `penetration_pct/100 × total_load_kva`
   (both available at sweep time; cleanest fix is to also write an absolute-kW column into
   `hosting_capacity.csv`).

4. **`run_study` uses the legacy single-number HC and then discards it.**
   `hosting_capacity(samples)` at `studies.py:239` — return value unused, and it's the
   legacy metric rather than the operating-envelope pair `hosting_capacity_sg/of`
   (`hosting_capacity.py:567/586`) that the rest of the platform (and the NREL criteria
   framing) standardized on.

5. **PHASE-05 "configurable voltage bases" is only half-wired.**
   `PrivateWireConfig.voltage_bases_kv` exists (`config.py:88`) and
   `build_private_wire(...)` accepts `voltage_bases_kv` (`private_wire.py:217`), but
   `run_private_wire_study` hard-codes `voltage_bases_kv = [22.0, 0.4]`
   (`studies.py:167`) and neither accepts nor threads the config value. The PHASE-05 exit
   criterion was met by the letter (`grep "Voltagebases=\[22, 0.4\]"` finds nothing — the
   literal is now built from a local list) but not in spirit.

6. **PHASE-05's second example feeder was never delivered.** `examples/` contains only
   `study.yaml`; `tests/fixtures/` only `mini/` and `reopt/`. The generalization claim
   ("works beyond UDICO") has no in-repo demonstration. A public-domain IEEE 13-bus DSS
   model (ships with OpenDSS) driven by a second `examples/study-ieee13.yaml` would prove
   it — including a non-[22, 0.4] voltage base, which would also force fix #5.

7. **`pct_losses` holds kW, not percent.** `HCSample.pct_losses` is assigned
   `losses_kw` at `hosting_capacity.py:245` and `:668`. Downstream consumers (CSV headers,
   figures, narrative) should be audited; either rename the field or compute the actual
   percentage. Silent unit mislabels in a client-facing study are reputation risks.

8. **No git tags exist**, yet `CHANGELOG.md` links to `.../compare/v0.1.0...v1.0.0` and a
   `v0.1.0` release tag. Both links 404. Tag `v0.1.0` (at `2837f46`'s predecessor era
   commit) and `v1.0.0` (at `c56379c`), and add a release workflow.

9. **REopt live path has an unbounded poll loop.** `REoptClient._live_solve` spins
   `while True ... time.sleep(poll_seconds)` (`reopt_client.py:72-85`) with no max-wait.
   Fixture replay hides this today; the first live run against a stuck job hangs forever.

### 🟠 The agent is two plan-generations behind the library (Theme E, still open)

10. **The tool registry still exposes exactly 4 tools** (`agent.py:135-198`):
    `discover_feeders`, `solve_snapshot`, `sweep_hosting_capacity`, `write_report`. The
    library meanwhile has exact HC, locational HC maps, load HC, controls comparison,
    sensitivity sweeps, QSTS timeseries, pandapower crosscheck, private-wire studies, TEA,
    and the unified study driver — none drivable by the agent. And
    `_tool_sweep_hosting_capacity` still returns the legacy `hosting_capacity(samples)`
    (`agent.py:113`) rather than the sg/of envelope pair.

11. **No MCP surface.** The `ToolRegistry` already stores `{name, description,
    input_schema, fn}` — exactly the MCP tool shape. A `dss-grid mcp` stdio server (~100
    lines with the official `mcp` python SDK) would make the whole analyzer drivable from
    Claude Code, Claude Desktop, or any MCP host, replacing the bespoke agent loop as the
    primary agentic surface. This is the cheapest high-leverage feature in the repo.

### 🟡 Physics / fidelity headroom (new capability, client-visible)

12. **Smart-inverter hosting-capacity uplift is greenfield.** No `InvControl`, volt-var, or
    volt-watt anywhere in `src/`. IEEE 1547-2018 smart-inverter functions are *the*
    standard lever to raise PV hosting capacity, OpenDSS models them natively
    (`InvControl` element), and the deliverable writes itself: "HC today vs HC with
    volt-var enabled" — a headline chart for the Allotrope/NREL audience. Builds directly
    on the existing `controls_comparison` pattern (`hosting_capacity.py:765`).

13. **Losses are tracked but never bind.** NREL §1.1.1 lists five criteria — voltage,
    thermal, power quality, protection, **increased losses**. The envelope counts the
    first four (`HCSample.total_violations`, `hosting_capacity.py:28-40`); losses are
    recorded per sample but excluded from the violation sum. Add a configurable
    losses-increase criterion (e.g. flag when losses exceed baseline by X%) so the
    replication covers all five NREL criteria.

14. **TEA runs on a flat synthetic day, not the QSTS layer the repo already has.**
    `run_tea_study` builds 8760 profiles from `[load_kw] * 24` flat load and a hard-coded
    12-point PV bell (`studies.py:47-52`). The QSTS machinery (`timeseries` command,
    synthetic shapes) exists one module over. Coupling QSTS output (or at minimum the
    partner's peak-day shape) into `build_8760_profiles` would make NPV/LCOE materially
    more credible — peak-coincidence is what drives bill savings under the EVN
    peak/standard/off-peak tariff already modeled in `TEAConfig`.

15. **HC is deterministic-placement only.** PV is scaled at existing sites or synthesized
    pro-rata at every load bus. NREL's own method choice for this project was
    fixed-location iterative HC, so this is *defensible* — but a stochastic mode (Monte
    Carlo siting → HC distribution with P10/P50/P90, EPRI-DRIVE style) is the standard
    next rung of credibility and is embarrassingly parallel over the existing `sweep`.

### 🟢 Product / operations

16. **CI never exercises `uv.lock`.** `.github/workflows/ci.yml` does
    `pip install -e ".[dev,report]"` — latest-resolves every run. The reproducibility story
    ("committed lockfile") is untested where it matters. Add a job (or switch) using
    `astral-sh/setup-uv` + `uv sync --frozen --extra dev --extra report`.

17. **Root clutter and unattended-run droppings.** Seven hidden one-off report scripts
    (`.report_phase*.py`, `.report_final.py`, `.probe.py`, `.xc.py`, `.make_report.py`)
    sit in the repo root; untracked `.oc_cmd.sh`, `phase3-5_cmd.txt`, and
    `present/dss-grid-hosting-capacity.pptx.bak` linger from orchestrated runs. Move the
    still-useful report generators to `scripts/`, delete the rest, extend `.gitignore`.

18. **No distribution channel.** Not on PyPI, no GitHub release, no docs site. For a
    1.0.0 "Production/Stable" tool with a README that reads like a product, `uv publish`
    + a tagged release + an mkdocs-material site (Quick Start, study.yaml reference,
    worked UDICO + IEEE-13 examples) is the obvious reach multiplier.

19. **The deck is still a side-channel.** Client deliverable = report + PPTX, but deck
    assembly lives in `present/append_*.py` scripts run by hand. A `--deck` flag on
    `dss-grid study` (charts → PNG → template-based PPTX, all code already exists) would
    complete the "one command → client deliverable" story.

20. **Test suite is one 3-minute tier.** Real OpenDSS solves dominate. Add `pytest.mark
    slow` markers and a `-m "not slow"` fast tier (<20 s) so the inner loop stops paying
    the full toll; CI keeps running everything.

---

## 3. Improvement themes

**Theme 1 — Flagship integrity sprint (fix what v1.0.0 claims).**
Findings 1–9. Wire `StudyConfig` fields through `run_study` (bounds, scenarios, sg/of
envelope); chain `from_run=cfg.output_dir` into TEA; fix the percent→kW hand-off and the
`pct_losses` mislabel; thread `voltage_bases_kv` through `run_private_wire_study`; add the
IEEE-13 second example + `study-ieee13.yaml`; tag `v0.1.0`/`v1.0.0`; bound the REopt poll
loop. Mostly small diffs, each guarded by an existing test pattern; ship as **v1.1.0**.
*Low risk, restores the honesty of the flagship. Do this first.*

**Theme 2 — Agent parity + MCP server (the deferred Theme E).**
Expand the registry to ~12 tools covering the whole library (locational HC map, exact HC,
controls, sensitivity, timeseries, crosscheck, private-wire, TEA, unified study); switch
the sweep tool to the sg/of envelope; then expose the registry as a `dss-grid mcp` stdio
server. *Cheap (registry shape is already MCP-shaped), differentiating, and makes the tool
usable from any agent host without maintaining a bespoke loop.*

**Theme 3 — New physics, chosen for client value.**
Priority order: (a) **smart-inverter volt-var/volt-watt HC uplift** (finding 12 — headline
deliverable, native OpenDSS `InvControl`, reuses `controls_comparison` scaffolding);
(b) **QSTS→TEA profile coupling** (finding 14 — makes the economics defensible);
(c) **losses as a fifth binding criterion** (finding 13 — completes the NREL criteria
replication); (d) stochastic/Monte-Carlo HC distributions (finding 15 — credibility rung,
parallelizable). Each is independently shippable.

**Theme 4 — Distribution & deliverable polish.**
PyPI publish + release workflow, mkdocs docs site, `dss-grid study --deck`, repo
hygiene (finding 17), uv-locked CI job, fast/slow test tiers. *Turns the tool from
"repo you clone" into "tool you install."*

---

## 4. Recommended sequencing

1. **v1.1.0 — Theme 1** (integrity sprint). Nothing else should build on a flagship that
   ignores its own config. Every fix is small and testable; the IEEE-13 example doubles as
   the regression harness for the config-threading fixes.
2. **v1.2.0 — Theme 2** (agent parity → MCP). Do parity first, MCP second; the MCP server
   is a thin transport over the finished registry.
3. **v1.3.0+ — Theme 3, one capability per release**, starting with smart-inverter HC
   uplift (highest client visibility per unit effort).
4. **Theme 4 continuously**, with PyPI/docs gated on v1.1.0 (don't distribute the
   unfixed flagship).

## 5. Assumptions adopted (unattended run — no questions asked)

- **ASM-1:** The `study` driver's dead-config and missing HCA→TEA chaining are treated as
  bugs to fix, not documented limitations to keep — the study.yaml example advertises the
  fields, so user intent is unambiguous.
- **ASM-2:** `hca_cap_kw` should mean kilowatts; the fix converts penetration % via total
  feeder load at sweep time (and writes an absolute-kW column to `hosting_capacity.csv`)
  rather than redefining the REopt payload semantics.
- **ASM-3:** IEEE 13-bus is the second example feeder (public domain, ships with OpenDSS,
  4.16 kV base exercises the voltage-base generalization). If licensing of the bundled
  copy is a concern, generate a synthetic non-22 kV feeder instead.
- **ASM-4:** MCP (not a REST API) is the right second integration surface, given the
  agentic framing of the repo and the existing registry shape.
- **ASM-5:** Sequencing places integrity before new physics; a reviewer (NREL) checking
  the study driver against its YAML would today find silent divergence, which outranks any
  new feature.

## 6. Suite health note

Full suite verified during this review on `main` @ `c56379c`:
`PYTHONPATH= uv run python -m pytest -q` → **176 passed in 108.95 s** (0 failed, 0 errors).
The baseline is green; every Theme 1 fix should land with a test that would have caught it.
