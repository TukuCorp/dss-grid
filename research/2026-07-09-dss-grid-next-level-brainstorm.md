# dss-grid — "Next Level" Brainstorm

**Date:** 2026-07-09
**Author:** Claude (architecture review)
**Repo state:** `main` @ `41b8f3b` (Plan 4 TEA / REopt bridge)

---

## 1. What this project is (grounded)

`dss-grid` is an open-source replication of an NREL/UDICO hosting-capacity study of
the 22 kV `TuyHaStation3T` feeder (KCN Nhon Trach, Vietnam). It has grown organically
across **five "plans"** — replication → locational exact HC → study-grade timeseries/report
→ private-wire/DPPA/BESS → techno-economic analysis (TEA via REopt) — and is now a
substantial codebase:

| Layer | Module | LOC | Role |
|---|---|---:|---|
| CLI | `cli.py` | 683 | 13 Typer commands |
| Reporting | `reporter.py` | **1,598** | CSV + Plotly + PNG + markdown + study report |
| HC engine | `hosting_capacity.py` | 877 | sweep / exact / locational / load / controls / sensitivity |
| TEA | `tea.py` | 441 | REopt scenario builders + cashflow recompute |
| Agent | `agent.py` | 434 | provider-agnostic tool loop |
| Private wire | `private_wire.py` | 353 | near/far line + BESS sizing |
| Checks | `checks.py` | 283 | voltage / thermal / reverse-flow / fault / fuses |
| Solver | `solver.py` | 425 | OpenDSS wrapper + QSTS |
| Crosscheck | `crosscheck.py` | 173 | pandapower second opinion |

~8,300 LOC src+tests, 165 tests, CI on 3.11/3.12 (ruff + mypy + pytest), a Plotly/PNG
chart toolchain, and a PowerPoint deck builder under `present/`. This is **not** a toy —
it is a genuine, well-tested analysis platform. The question is how to take a mature,
plan-driven artifact and turn it into a **product-grade, reusable, releasable tool.**

---

## 2. Findings (evidence-based)

### 🔴 Health / correctness

1. **The test suite is RED on `main`.** `tests/test_plan4_phase2_private_wire.py::test_build_private_wire_far_raises_not_implemented`
   asserts the far case raises `NotImplementedError` (line 78-88), but the far case was
   *implemented* in commit `b3a6455` — `build_private_wire(..., scenario="far")` now
   dispatches to `_build_far_private_wire` (`private_wire.py:166`). The test was never
   updated. **Local run: 164 passed, 1 failed.** CI on `main` is almost certainly red too.
   This is the single most important thing to fix first — a red suite erodes trust in every
   other green check.

2. **No dependency lock / fragile reproducibility.** No `uv.lock`, despite the repo being
   uv-managed (`.venv/pyvenv.cfg` → uv runtime). The working env only runs via
   `PYTHONPATH= uv run --no-sync pytest` because a host `PYTHONPATH` shadows `pydantic_core`.
   `activeContext.md` already records env breakage. A committed lock + a documented
   `uv run` entry point would make the study **exactly reproducible** — which matters a lot
   for a report that goes to a client (Allotrope → DOS/NREL).

3. **No end-to-end / golden-master regression.** Tests are per-phase unit tests (many spin
   a real OpenDSS solve — the suite takes ~170 s). There is no single test that runs the
   full CLI → CSV → report chain and pins numeric outputs. For a tool whose deliverable is
   *numbers in a study*, a golden-file regression on the mini feeder would catch silent
   drift.

### 🟠 Architecture / maintainability

4. **`reporter.py` is a 1,598-line god-module.** It mixes CSV writers, ~20 Plotly figure
   builders (`_fig_*`), PNG export, markdown narrative, the full study report, and the
   executive-summary prose. This is the clearest structural smell. Splitting into a
   `reporting/` subpackage (`csv.py`, `figures.py`, `narrative.py`, `study.py`) would make
   it navigable and testable without touching solver code.

5. **The CLI is thick where it should be thin.** `cli.py`'s `tea` command (lines 16-104) and
   `private_wire` command (330-458) embed *orchestration* logic — building 8760 profiles,
   loading DSS, issuing raw `_command(dss, "Solve")`, assembling rows. Commands should be
   thin adapters over library functions (e.g. a `run_tea_study(cfg, ...)` and
   `run_private_wire_study(cfg)` in the library). Today the library and CLI responsibilities
   are blurred.

6. **The agent is behind the library.** `agent.py`'s registry exposes only **4 tools**
   (`discover_feeders`, `solve_snapshot`, `sweep_hosting_capacity`, `write_report`) even
   though the library gained locational HC, private-wire, TEA, controls, sensitivity, QSTS,
   and crosscheck. Worse, `_tool_sweep_hosting_capacity` calls the legacy single-number
   `hosting_capacity(samples)` rather than the operating-envelope `hosting_capacity_sg/of`.
   The agent literally cannot drive most of the platform.

7. **Config models are half-connected.** Rich Pydantic models exist
   (`ProjectConfig`, `SnapshotConfig`, `HostingCapacityConfig`, `PrivateWireConfig`,
   `TEAConfig`) but the CLI mostly ignores them: `hca` hard-codes the `peak`/`min_load`
   scenarios (`cli.py:234-237`), voltage bounds 1.05/0.95 are never surfaced as flags, and
   `Set Voltagebases=[22, 0.4]` is hard-coded in three places. There is **no
   `dss-grid study study.yaml`** that drives a whole configured study from one file — even
   though the config layer to support it already exists.

### 🟡 Product / reach

8. **UDICO-specific hard-codes block reuse.** `Set Voltagebases=[22, 0.4]`, the assumed far
   source (350 MVA, X/R 9), the Vietnam tariff/FX — all baked in. The stated ambition is
   "an open EMeRGE/DISCO"; to be reusable on *any* feeder these must move to config.

9. **README + packaging lag the code.** README still says "feature-complete v1 — all seven
   plan phases," but there are now 4 more plans + TEA; Quick Start omits `tea`,
   `private-wire`, `controls`, `sensitivity`, `timeseries`, `hca-map`. Version is `0.1.0` /
   "Pre-Alpha" for a feature-rich tool. No `CHANGELOG`, `CONTRIBUTING`, docs site, or
   tagged release.

10. **Stale model IDs.** `agent.py` defaults to `claude-sonnet-4-6` and `gpt-4o-mini`
    (`agent.py:309, 350, 398`). Current flagship is the Claude 5 / Opus 4.8 generation —
    a config refresh (and centralizing the default in one place) is overdue.

11. **No single "study manifest."** A full deliverable today = run several CLI commands +
    hand-run `present/build_deck.py` and root-level `.report_phase*.py` one-off scripts.
    There is no one command that produces the coherent multi-section study (HCA +
    private-wire + TEA) the client actually receives.

---

## 3. Improvement themes (candidate roadmaps)

**Theme A — Foundation hardening.** Fix the red far-case test; commit `uv.lock` + document
`uv run`; add a golden end-to-end regression on the mini feeder; refresh model IDs; refresh
README/Quick Start. *Low risk, high trust dividend.*

**Theme B — Architecture refactor.** Split `reporter.py` into a `reporting/` subpackage;
thin the CLI by moving `tea`/`private_wire` orchestration into library `run_*_study`
functions; refresh the agent tool registry to expose the full platform. *Medium risk,
pays down the biggest debt.*

**Theme C — Unified config-driven study driver (flagship).** One `dss-grid study study.yaml`
that runs HCA + private-wire + TEA from a single validated config and emits one coherent
report/deck. Uses the *already-built* Pydantic config models. *This is the true "next
level" leap — turns a bag of commands into a product.*

**Theme D — Generalization for reuse.** Move UDICO hard-codes (voltage bases, far source,
tariff/FX) into config; ship a second example feeder; package + tag `v1.0`; docs site.
*Turns a bespoke study into a reusable tool.*

**Theme E — Agentic depth.** Full tool registry, modern models, real multi-step study
planning, optionally an MCP server surface so the analyzer is drivable from any agent host.

---

## 4. Recommended sequencing

Foundation before flash. A defensible plan:

1. **Phase 1 — Health & reproducibility** (Theme A): fix the stale far-case test → green
   suite; commit `uv.lock` + `uv run` docs; add a golden end-to-end regression; refresh
   model IDs to the current generation; refresh README Quick Start to list every command.
2. **Phase 2 — Reporting refactor** (Theme B): decompose `reporter.py` into a `reporting/`
   subpackage behind a stable public API (no behavior change; golden test from Phase 1
   guards it).
3. **Phase 3 — Thin CLI + library study functions** (Theme B): extract `run_tea_study` /
   `run_private_wire_study`; commands become adapters.
4. **Phase 4 — Unified `study.yaml` driver** (Theme C): single-command full study from
   config, one coherent report.
5. **Phase 5 — Generalization + packaging** (Theme D): de-hard-code, second example feeder,
   `v1.0` tag, docs.
6. **(Optional) Phase 6 — Agent registry + MCP** (Theme E).

Phases 1-2 are deliberately the safe, foundational ones — they make the suite green and pay
down the worst module before any feature work builds on top.

---

## 5. Open question for direction

See the multiple-choice prompt accompanying this brief. The recommended path is
**Foundation-first (A → B → C)**: get the suite green and the architecture sound, then
build the unified study driver on solid ground.
