# dss-grid — Next-Level Brainstorm: Shipping Integrity, Cross-Platform Determinism, and Features Nothing Can Falsify

**Date:** 2026-08-16
**Author:** Claude (unattended architecture review — no questions asked; assumptions in §8)
**Repo state:** `main` @ `6d0d637`, `pyproject` version `1.21.0`, working tree clean. 82 commits, 379 tests.

**Prior art read in full:** all nine briefs in `research/`, the 2026-07-25 engine-safety plan (all five
phases shipped), `README.md`, `activeContext.md`, the top of `CHANGELOG.md`, `docs/`,
`.github/workflows/{ci,release}.yml`, `.github/dependabot.yml`.

**Evidence gathered *this* session (not inherited):**

- Two full local suite runs in the repo's own `.venv` (Windows, CPython 3.12.13, every extra
  installed): **379 passed, 197 s, TOTAL coverage 81%**.
- **The live GitHub Actions history for `main`** — the last **six** CI runs, going back to
  2026-07-25, all failed; the newest is run `31059532857` (2026-08-06, commit `6d0d637`), where
  **5 of 7 jobs fail**.
- **The remote tag list and the GitHub Releases/Actions API** — `git ls-remote --tags`,
  `gh release list`, `gh run list --workflow=Release`, `gh pr list --state all`.
- **Live PyPI metadata** for `mcp`, `pandapower`, `opendssdirect.py`, `typer`, `pydantic`,
  `dss_python_backend`.
- Direct reads of `engine.py`, `criteria.py`, `mcp_server.py`, the QSTS path in `solver.py`,
  `controls_comparison`/`smart_inverter_comparison`/`locational_hosting_capacity` in
  `hosting_capacity.py`, the Anthropic/OpenAI agent loops in `agent.py`, every committed
  `tests/fixtures/*/Master.dss`, `tests/test_engine_session.py`,
  `tests/test_plan3_phase5_controls.py`, `tests/test_cli_*.py`, `docs/cli.md`.

---

## 0. TL;DR — what checking the *outside* of the repo found that reading the inside did not

Every prior brief in `research/` audited the code. This one audited the code **and the delivery
pipeline around it** — CI history, tags, releases, PRs, and what a stranger gets from
`pip install`. That is where the worst of it is.

The 2026-07-25 engine-safety plan shipped what it promised. `DssSession` exists, the BESS
dispatches, the fixture matrix exists, config objects thread end to end. The local suite is green
at 81%. And **none of it has ever reached anyone**, because:

> **CI on `main` has been red for 22 days and counting. The Release workflow added in v1.11.0 has
> never executed once — zero runs, zero GitHub Releases, for six pushed tags. Versions
> v1.18.0–v1.21.0 are described as "shipped" in `CHANGELOG.md` and `activeContext.md` and have no
> tag at all, local or remote. And `pip install 'dss-grid[mcp]'` today installs `mcp` 2.0.0, against
> which `dss-grid mcp` does not work.**

| # | Finding | Sev |
|---|---|---|
| 1.1 | The **Release workflow has never run**. 6 tags on origin (v1.12.0–v1.17.0), 0 workflow runs, 0 GitHub Releases. README documents the opposite. | **high** |
| 1.2 | **CI red on `main` since 2026-07-25** (6 consecutive failures; 5/7 jobs fail on `6d0d637`). `activeContext.md` says "a human must push and confirm" — a human did push; nobody looked. | **high** |
| 1.3 | **`dss-grid[mcp]` is broken against `mcp` 2.0.0** — the current PyPI release. `Server.list_tools`/`call_tool` are gone and `Tool(inputSchema=...)` was renamed. This is the CI mypy failure *and* a live user-facing break. | **high** |
| 1.4 | **v1.18.0–v1.21.0 were never tagged.** Four releases the docs call shipped exist only as CHANGELOG prose. | med |
| 1.5 | **The golden reproducibility fixture does not reproduce.** `test_sweep_results_unchanged_after_session_port` compares native-solver floats with `==` and fails on Linux at the 1e-16/5e-11 level. The repo's flagship determinism claim is machine-specific. | **high** |
| 1.6 | **`dss-grid controls` cannot move on any fixture in the repo** — no `RegControl`, `CapControl`, `Capacitor`, or regulator exists anywhere in `tests/` or `examples/`. It runs two full sweeps to compute a structurally guaranteed 0.0. Its report section is tested only against a hand-written literal dict. | med (systemic) |
| 1.7 | **QSTS is a sixth independent criteria implementation.** `solve_timeseries` re-evaluates 5 of 8 criteria inline, bypasses `criteria.CRITERIA`, and — unlike the stochastic path fixed in v1.19.0 — records no `criteria_evaluated`. | med |
| 1.8 | **`DssSession` owns 4 of 23 engine entry points.** 19 call sites still call `_load_dss()` directly and 85 `_command()` calls live outside `engine.py`. A partial lock provides *no* mutual exclusion — and reads as an enforced invariant. | med |
| 1.9 | **Dependabot has never opened a pip PR** in three weeks of weekly runs, because every dependency is an unbounded `>=` floor and the lock is `uv.lock`, which its pip ecosystem does not read. 4 GH-Actions PRs sit open since 2026-07-25. | med |
| 1.10 | **The coverage gate has 1.0 pp of headroom** (measured 81% vs `--cov-fail-under=80`), and `cli.py` — the surface users actually touch — is at **40%** with exactly **two** CLI tests for 22 commands. | low/latent |
| 1.11 | Smaller notes: unbounded `requires-python`, stale `REPORT.md`, no `CLAUDE.md`, no `lessons.md`, uncached agent tool loop, unhandled `refusal`/turn-cap in the LLM loop, `STOCHASTIC_CRITERIA` living outside the registry module, local-only `v1.5.0` tag, `docs/` covers no CLI options. | low |

**The structural thesis (§2):** the previous brief found a rigorous *epistemic* layer on top of an
unfalsifiable *physical* layer. That plan fixed the criteria. What it did not fix — and could not,
because the matrix test is keyed on `CRITERIA` — is that **feature efficacy** is still
unfalsifiable, and a whole layer *above* the code is unverified: nothing in this repo checks that
the thing it describes as released was released. The repo has become extremely good at proving
statements about its own source and has no mechanism at all for proving statements about its
artifacts.

**Sequencing (§7):** v1.21.1 is a red-CI + broken-install hotfix, today, out of band — §1.3 (pin
`mcp<2`, port to the 2.x API, or both), §1.5 (tolerance-based golden), and the platform-conditional
smart-inverter guard. Then v1.22.0 makes shipping real: tag the four missing versions one at a
time, get one Release workflow run to succeed, add a CI job that asserts
`pyproject.version == latest tag`. Then the substance: a controls fixture and a *feature*-efficacy
matrix (§4.1), QSTS through the registry (§1.7), finishing `DssSession` (§1.8), and only then the
frontier — QSTS-based hosting capacity, the `Experiment` abstraction, unbalanced analysis (§4.2).

---

## 1. Verified findings, with reproductions

Everything below was executed against `main` @ `6d0d637` this session.

### 1.1 The Release workflow has never run — *severity: high*

`README.md` says:

> Pushing a `v*` tag triggers `.github/workflows/release.yml`, which builds the sdist + wheel and
> attaches them to a GitHub Release.

It never has.

```
$ git ls-remote --tags origin | grep -v '\^{}' | awk -F/ '{print $NF}' | sort -V
v0.1.0 v1.0.0 v1.1.0 v1.4.0 v1.6.0 v1.7.0 v1.8.0 v1.9.0 v1.10.0 v1.11.0
v1.12.0 v1.13.0 v1.14.0 v1.15.0 v1.16.0 v1.17.0

$ gh run list --limit 40 --json workflowName -q '.[].workflowName' | sort | uniq -c
     30 CI
     10 Dependabot Updates          # ← no "Release", ever

$ gh api repos/tah-allotrope/dss-grid/releases --jq 'length'
0
```

`release.yml` was added in v1.11.0 with a correct `on: push: tags: ["v*"]` trigger. Six tags have
been pushed to origin since. Zero events fired.

The likely cause is GitHub's documented behavior that **a single push containing more than three
tags creates no events** — consistent with a bulk `git push origin --tags` after a batch of
version bumps. The fix is mechanical (push tags one at a time) but the *lesson* is architectural:
this repo has no check that a release happened. It has a `runs diff` command that detects "same
inputs, different results" for analysis runs, and nothing at all that detects "CHANGELOG says
released, registry says otherwise."

**Recommendation:** add `workflow_dispatch` to `release.yml` so a release can be re-driven without
re-tagging, and add a CI step asserting `pyproject.version` equals the newest tag reachable from
`HEAD` (or is a documented pre-release). That single assertion would have caught §1.4 on the first
push.

### 1.2 CI has been red on `main` for 22 days — *severity: high*

```
$ gh run list --workflow=CI --limit 6 --json conclusion,createdAt,databaseId,headSha
2026-08-06 failure 31059532857 6d0d637
2026-08-02 failure 30731554476 dd41e6d
2026-08-01 failure 30721194386 3b614da
2026-08-01 failure 30693996947 8368f6f
2026-07-25 failure 30154147894 249bbbf
2026-07-25 failure 30154144225 7621cca
```

On `6d0d637`, **5 of 7 jobs fail**:

```
success  security
success  docs
failure  test-locked
failure  test (ubuntu-latest, 3.11)
failure  test (ubuntu-latest, 3.12)
failure  test (windows-latest, 3.11)
failure  test (windows-latest, 3.12)
```

`activeContext.md` (2026-08-06) is careful and honest about this in the abstract —

> **CI status:** not yet re-verified by a live GitHub Actions run — a human must push this branch
> and confirm the seven jobs. Do not assert green without naming the run.

— and the commit that wrote that sentence *is* the pushed commit whose run failed. The discipline
("do not assert green without naming the run") is exactly right; what is missing is the other half:
**nothing names the run when it fails, either.** The previous brief (§1 preamble, 2026-07-25) opened
with the same observation about a different red run. This is the second consecutive review whose
first finding is "CI is red and no document mentions it."

**Recommendation:** this is a process fix, not a code fix. The `/report` skill's checklist should
require quoting a run id and conclusion; `activeContext.md` should carry a `**CI:** <run id>
<conclusion> <date>` line that is meaningless unless updated. Both are cheap, and the alternative
is a third brief opening this way.

### 1.3 `dss-grid[mcp]` is broken against the current `mcp` release — *severity: high*

The mypy failure on all four `test` matrix jobs:

```
src/dss_grid/mcp_server.py:135: error: "Server[Any]" has no attribute "list_tools"  [attr-defined]
src/dss_grid/mcp_server.py:138: error: Unexpected keyword argument "inputSchema" for "Tool";
                                       did you mean "input_schema"?  [call-arg]
src/dss_grid/mcp_server.py:142: error: "Server[Any]" has no attribute "call_tool"  [attr-defined]
Found 3 errors in 1 file (checked 31 source files)
```

The cause, confirmed against live PyPI:

```
mcp latest: 2.0.0          # pyproject: "mcp>=1.2" — unbounded
uv.lock:    1.28.1         # what test-locked and the local .venv install
```

The `test` matrix job runs `pip install -e ".[dev,report,mcp,deck,tea]"` with no lock, so it
resolves `mcp` 2.0.0; `test-locked` runs `uv sync --frozen` and gets 1.28.1, which is why *it*
passes mypy and fails for entirely different reasons (§1.5).

**This is not merely a type error.** `Tool(inputSchema=...)` is a `TypeError` at call time, and
`@server.list_tools()` / `@server.call_tool()` are `AttributeError` at import of `build_server`.
Anyone following the README's `pip install 'dss-grid[mcp]'` today gets a server that cannot start.
The repo's own MCP tests are `pytest.importorskip`-gated, so they would skip rather than fail on a
missing symbol — but here mypy fires first and masks that; on a machine where mypy is not run, the
break is silent until `dss-grid mcp` is invoked.

**Recommendation:** two changes, both wanted. (a) Bound the specifier — `mcp>=1.2,<2` — so today's
install works. (b) Port `mcp_server.py` to the 2.x API in a follow-up and widen the bound, because
pinning below a major forever is how the *next* one of these happens. The broader lever is §1.9.

### 1.4 v1.18.0–v1.21.0 were never tagged — *severity: medium*

`pyproject.toml` says `version = "1.21.0"`. `CHANGELOG.md` opens with a detailed
`## [1.21.0] - 2026-08-06` entry. `activeContext.md` describes five phases shipped "one release
each," v1.17.1 through v1.21.0.

```
$ git tag --sort=-creatordate | head -3
v1.17.0
v1.16.0
v1.15.0
```

No `v1.17.1`, `v1.18.0`, `v1.19.0`, `v1.20.0`, or `v1.21.0` — not locally, not on origin. The
per-phase release cadence that held for fourteen versions stopped at exactly the commit where CI
went red, and the documents did not notice, because nothing reads the tag list.

This is the same failure shape as the criteria-integrity plan's PHASE-01 (a validation that could
PASS having compared zero buses): **an assertion whose subject was never actually checked.** The
fix is the same shape too — make the check structural. A CI assertion that
`pyproject.version` matches a reachable tag turns "we released" from prose into a gate.

(Also: `v1.5.0` exists locally and not on origin — a seventh unpushed tag, harmless, but the same
smell.)

### 1.5 The golden reproducibility fixture does not reproduce — *severity: high*

`test-locked` (Ubuntu, locked deps) fails on the fixture that exists specifically to prove the
v1.21.0 `DssSession` port changed nothing:

```
tests/test_engine_session.py:41: AssertionError
At index 0 diff:
  min_pu_voltage: 0.9832488660500962   vs   0.9832488660500963      # 1 ulp
  losses_kw:      2.1054196389592543   vs   2.105419638851803       # ~5e-11 relative
```

Every discrete field matches. The two continuous fields differ at native-solver float noise —
platform/BLAS-level, not semantic. The test uses `assert samples == golden` on
`dataclasses.asdict` output, i.e. **exact float equality on the output of a native solver**, and so
it can only ever pass on the machine that generated the fixture.

This matters more than a flaky test, because byte-identical reproducibility is one of the repo's
load-bearing marketing claims — `manifest.json` hashing, `runs diff`'s "same inputs, different
results ⇒ exit 2" signal, the seeded-RNG stochastic guarantee. The golden test is the one place
that claim is *mechanically* checked, and what it actually pins is "this Windows box."

(`runs diff` itself is safe **today**: its three `result_deltas` — `hc_sg_pct`, `hc_of_pct`,
`stochastic_p50_pct` — are all ladder-quantized `penetration_pct` literals, so exact `!=`
comparison is correct for them. The exposure is latent: the moment a continuous result reaches
`result_deltas` — a bisected `exact_hosting_capacity` kW, a sized BESS kW — the same design error
produces a false regression alarm.)

**Recommendation:** split the comparison. Discrete fields (`n_*`, `reverse_flow`, `converged`,
`scenario`, `penetration_pct`) stay exact; continuous fields (`min_pu_voltage`, `max_pu_voltage`,
`losses_kw`, `pv_kw`) compare with `pytest.approx(rel=1e-9)`. Write the rule down once — the same
design error will recur every time a golden literal pins engine output, and `runs diff` should
apply the same tolerance to its "identical inputs, different result" test rather than treating
1e-16 as a regression.

The second `test-locked` failure is the same disease:
`test_smart_inverter_uplift_is_nonzero_on_weak_feeder` wraps the call in
`pytest.raises(Exception, match="Max Control Iterations")` to pin a documented non-convergence.
On Linux it does **not** raise — `Failed: DID NOT RAISE Exception`. A convergence outcome of an
iterative native solver was pinned as a platform invariant. It is not one.

### 1.6 `dss-grid controls` cannot move on any fixture in the repo — *severity: medium, systemic*

`controls_comparison()` runs **two complete sweeps** (`control_mode="default"` and `"off"`),
reports `delta_sg`/`delta_of`, and calls `checks.controls_present()` to report
`regulator_present` / `capacitor_present`.

```
$ grep -rli 'regcontrol|capcontrol|new capacitor|new regulator' tests/ examples/
(no matches)
```

There is no voltage-regulating device of any kind in this repository. Every committed feeder is:

```
Circuit(src) --Line.l1--> mid --Transformer.t1--> lv --Load
```

three buses, one line, one two-winding transformer, one or two balanced loads, optionally one
PVSystem. `mini`, `weak`, `constrained`, `lossy`, and `examples/feeder-4160` are all this topology
with different R/X, `normamps`, and source strength. `ControlMode=OFF` therefore switches off
nothing, and `delta_sg`/`delta_of` are **structurally guaranteed to be 0.0** on every input the
project owns — at the cost of a doubled sweep.

The tests confirm this rather than catch it:

```python
def test_controls_comparison_no_controls_delta_zero():
    assert result["regulator_present"] is False
    assert result["capacitor_present"] is False
```

…and the report-rendering test feeds `write_study_report` a **hand-written literal**
`{"regulator_present": True, "delta_sg": 5.0, ...}` that no engine run has ever produced. The
client-facing "Voltage-Control Comparison" section of `STUDY_REPORT.md` has never been rendered
from a real measurement.

This is the *third* recurrence of the pattern the criteria-integrity brief named (a number that
cannot move; a section verified against fabricated inputs), and it survived the v1.18.0 fixture
work for a structural reason worth naming: **the matrix test is parameterized over
`[c.key for c in CRITERIA]`.** Controls, smart-inverter uplift, and BESS sizing are not criteria —
they are *features whose output is a delta between two criteria evaluations* — so the matrix has no
opinion about them. §4.1 proposes the fix.

### 1.7 QSTS is a sixth independent criteria implementation — *severity: medium*

`criteria.py`'s docstring enumerates the four consumers it consolidated. v1.19.0 routed the
stochastic path (the fifth) through `STOCHASTIC_CRITERIA` and made it record `criteria_evaluated`.
`solver.solve_timeseries` is the sixth, and it was not touched:

```python
# solver.py — inside the per-step QSTS loop
under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
xfmr, _     = checks.check_transformer_overloads(dss, transformer_max_pu)
line, _     = checks.check_line_overloads(dss, line_max_pu)
rev_flow    = checks.check_reverse_power_flow(dss)
```

Five of eight criteria, hardcoded, with `TimeseriesResult` carrying exactly those fields.
Protection, flicker, and losses are absent — defensibly (each needs an extra solve or a per-scenario
baseline), but **nothing records that**. `grep -rn 'criteria_evaluated' src/` returns only the
stochastic path. So `timeseries.csv` and the QSTS report section present a per-step
violation count that a reader will reasonably assume covers the same criteria as everything else
in the study, with no marker saying otherwise — the precise failure mode PHASE-03 of the
criteria-integrity plan fixed for the protection wording.

QSTS is exposed as a CLI command (`dss-grid timeseries`), an agent tool (`run_timeseries`), and
therefore an MCP tool. It also bypasses `DssSession` entirely (§1.8).

**Recommendation:** promote the subset declaration into `criteria.py` next to `CRITERIA` —
`STOCHASTIC_CRITERIA` belongs there too, not in `hosting_capacity.py`; `criteria.py` is deliberately
import-safe without the engine, which is exactly what a subset constant wants — add
`QSTS_CRITERIA`, derive the QSTS evaluation from it, and record `criteria_evaluated` in
`timeseries.json`/the report the way the stochastic path already does.

### 1.8 `DssSession` owns 4 of 23 engine entry points — *severity: medium*

v1.21.0's headline, per `CHANGELOG.md` and `activeContext.md`:

> `dss_grid.engine.DssSession` is the one explicit owner of the engine singleton (exclusivity
> enforced by a process-wide re-entrant lock, not a docstring).

Measured:

```
$ grep -rn 'DssSession(' src/dss_grid/ | grep -v engine.py
hosting_capacity.py:309   (sweep)
hosting_capacity.py:1032  (stochastic trial)
private_wire.py:269       (_build_and_check)
mcp_server.py:101         (child dispatch)

$ grep -rn '_load_dss()' src/dss_grid/ | grep -v engine.py | wc -l
16

$ grep -rc '_command(' src/dss_grid/*.py
engine.py 9 | hosting_capacity.py 45 | private_wire.py 10 | solver.py 23 | studies.py 7
```

Four ported call sites; nineteen unported ones — `exact_hosting_capacity`, `_evaluate_bus_pv`,
`candidate_buses`, `_locational_hc_one`, `load_sweep`, `load_hosting_capacity`,
`controls_comparison`, `smart_inverter_comparison`, `protection_report`, `crosscheck`,
`solve_timeseries`, `solve_snapshot`, `analyze_snapshot`, `fault_study`, `studies.py:240`,
`private_wire.py:345` — plus 85 raw `_command()` calls outside `engine.py`.

**A lock held by 17% of the entry points provides no mutual exclusion.** If `sweep()` holds
`_ENGINE_LOCK` while `crosscheck()` enters via `_load_dss()` on another thread, they collide
exactly as before v1.21.0. The refactor is real and correct as far as it goes; the *claim* around it
("the one explicit owner", "enforced by a lock, not a docstring") is currently aspirational, and
the danger of a partial invariant is that readers stop checking.

This is not a criticism of the plan's scope — a staged port is the right call — but the status
documents should say "4 of 23 ported" and the module docstring should say the lock is advisory
until the port completes. Then finish it: the remaining ports are mechanical, `SolveCache`
generalizes further as they land, and the `hosting_capacity.py` split (2026-07-20 PHASE-04, still
unbuilt at 1,447 lines) falls out naturally once every engine touch goes through one door.

### 1.9 Dependabot has never opened a pip PR — *severity: medium*

```
$ gh pr list --state all --limit 30
4  2026-07-25  build(deps): bump actions/checkout from 4 to 7
3  2026-07-25  build(deps): bump actions/setup-python from 5 to 7
2  2026-07-25  build(deps): bump astral-sh/setup-uv from 5 to 7
1  2026-07-25  build(deps): bump softprops/action-gh-release from 2 to 3
```

Four PRs in the repository's entire history. All GitHub Actions. All open for three weeks. **Zero
pip PRs**, despite `dependabot.yml` configuring `package-ecosystem: "pip"` on `/` weekly since
v1.17.0.

The causal chain is exact:

1. Every dependency in `pyproject.toml` is an unbounded floor (`opendssdirect.py>=0.9.4`,
   `pandapower>=2.14`, `mcp>=1.2`, …).
2. Dependabot's pip ecosystem updates *manifest constraints*; with unbounded floors there is
   nothing to raise, so it opens nothing.
3. It does not read `uv.lock` (that needs the `uv` ecosystem, or `pip` pointed at a requirements
   file it understands).
4. So the only place a dependency bump is ever observed is the unlocked CI `test` matrix — the
   canary that has been dead for three weeks (§1.3).

Meanwhile the real drift is substantial: `pandapower` 3.5.4 available vs 3.3.3 locked, `mcp` 2.0.0
vs 1.28.1, `typer` 0.27.1 vs 0.26.8. The locked environment is a safe island; the *documented*
install path (`pip install -e ".[dev,report]"`, `pip install dss-grid[mcp]`) is not on it.

**Recommendation:** switch the pip ecosystem entry to `uv` so the lock actually gets bumped, and
add upper bounds on the two dependencies that have already broken (`mcp`, and `pandapower` given
the 2.x→3.x major already passed under an unbounded `>=2.14`). Leave the rest unbounded — the point
is a canary that opens a PR, not a pin wall.

### 1.10 The coverage gate has 1 pp of headroom, and it is not guarding the risky surface — *severity: low/latent*

Measured this session, all extras installed, Windows/py3.12:

```
379 passed in 197.39s
TOTAL                              4018    746    81%
src/dss_grid/cli.py                 500    299    40%
src/dss_grid/hosting_capacity.py    549    133    76%
src/dss_grid/agent.py               279     71    75%
src/dss_grid/reporting/figures.py   252     52    79%
src/dss_grid/mcp_server.py           69     23    67%
```

Against `--cov-fail-under=80`, that is **1.0 pp of headroom** — one lightly-tested module away from
a red gate for a reason unrelated to correctness. (And it is measured on Windows; the Linux run's
skip set may differ.)

`cli.py` at 40% is the striking number, because the CLI is the entire user interface and it has
exactly **two** tests:

```
tests/test_cli_surface.py::test_readme_command_count_matches_registered_commands
tests/test_cli_errors.py::test_hca_invalid_sweep_exits_cleanly_instead_of_traceback
```

22 registered commands; one of them is invoked in anger by the suite. The bodies are thin
(≈23 statements each: parse options → call library → write provenance → print), so `CliRunner`
happy-path smoke tests against `tests/fixtures/mini` would be cheap, would exercise the
`write_run_provenance` choke point per command, and would move both the number and the actual risk.
That is the highest-value coverage work available and it also buys the gate its headroom back.

### 1.11 Smaller notes, recorded without ceremony

- **`requires-python = ">=3.11"` is unbounded** while README says "install on Python 3.11–3.12; the
  OpenDSS backend wheels do not yet cover 3.14" and CI tests only 3.11/3.12. Either bound the
  metadata or extend the matrix — as it stands, `pip install dss-grid` succeeds on 3.13/3.14 and
  the support statement is unenforced. (For what it is worth, `dss_python_backend` 0.14.5 ships
  `cp37` stable-ABI wheels, so 3.13 may already work — the README claim looks stale, and *testing*
  3.13 is probably the better resolution than bounding.)
- **The agent's Anthropic tool loop re-sends an uncached prefix up to 16 times.** `SYSTEM_PROMPT`
  plus 15 tool schemas render on every turn of `_run_anthropic`, with no `cache_control`
  breakpoint. Tools and system are the stable prefix by construction here (the registry is
  deterministic, the system prompt is a constant), so a single `cache_control: {"type":
  "ephemeral"}` on the last system block would serve that prefix at ~0.1× on turns 2–16. This is
  the single cheapest cost win in the repo.
- **The same loop mishandles two stop conditions.** It breaks on `resp.stop_reason != "tool_use"`
  and extracts text — so a `stop_reason: "refusal"` writes an empty `REPORT.md` with no signal;
  and exhausting the 16-turn cap falls out of the loop with `final_text = ""` and writes an empty
  report as if it had succeeded. Both want an explicit branch. (The SDK's `tool_runner` would
  subsume the loop entirely, at the cost of a beta dependency — worth considering, not urgent.)
- **`STOCHASTIC_CRITERIA` lives in `hosting_capacity.py`**, not in the registry module that exists
  to hold exactly this. Moving it (with the new `QSTS_CRITERIA` from §1.7) keeps every statement
  about "which criteria" in one import-safe place.
- **`REPORT.md` at repo root still dates from 2026-05-25** — the first commit — and describes a much
  smaller tool. Named in the previous brief; unchanged. It is the only root-level document a visitor
  is likely to open after `README.md`.
- **No `CLAUDE.md` and no `lessons.md` at the project root.** The global convention calls for both,
  and this repo is developed almost entirely by agents (9 briefs, 15 plans, 30 reports, 82 commits).
  Every session re-derives the project laws from `README.md` + `activeContext.md`. And the recurring
  patterns are now unmistakable across briefs — *calibrated in one environment, enforced in
  another* has now produced the v1.17.0 coverage gate, the v1.21.0 golden fixture, and the v1.18.0
  smart-inverter guard; *asserting a status nothing checks* has produced the vacuous validation
  PASS, the report's stale protection wording, the "full suite green" claim, and now the release
  claim. That is what `lessons.md` is for, and its absence is why finding #2 of this brief is the
  same as finding #1 of the last one.
- **`docs/` documents commands but no options.** `docs/cli.md` is a 66-line table of one-line
  descriptions for a 22-command CLI with substantial per-command flags. `mkdocs build --strict`
  passes, so CI is satisfied by a docs site that cannot answer "what does `--bess-dispatch` do."
- **A benign faulthandler dump precedes every local run** — `Windows fatal exception: code
  0xe0465043` at `dss_python_backend` import (a caught Delphi-runtime exception). Harmless, but it
  prints a full stack on every invocation and would camouflage a *real* crash dump. Worth a
  one-line note in the README or a `faulthandler` suppression in `conftest.py`.

---

## 2. The structural thesis

The previous brief's thesis was: **a rigorous epistemic layer on top of a physical layer nothing can
falsify.** That was right, and the remediation plan addressed it at the criterion level — three
adversarial fixtures and a matrix test asserting every criterion binds somewhere.

Two things generalize from what this review found.

**First, the falsifiability gap moved up one level rather than closing.** The matrix is
parameterized over `CRITERIA`, so it proves each *criterion* can fire. But the repo's client-facing
value is mostly in *features that compute a delta between two criteria evaluations*: smart-inverter
uplift (ΔHC with volt-var), controls comparison (ΔHC with regulators), BESS sizing (kW to eliminate
back-feed), locational HC (per-bus bisection), sensitivity (Δ per threshold). A criterion can bind
perfectly while every one of those deltas is structurally zero — which is exactly the state
`controls` is in (§1.6), and was the state `smart-inverter` and BESS were in before v1.18.0/v1.19.0.
**The unit of falsifiability has to be the feature's output, not the criterion's count.**

**Second — and this is the new one — there is a layer above the code that nothing checks at all.**
This repo is unusually disciplined about the truth of statements *about its source*: a criteria
registry so four consumers cannot disagree; `write_run_provenance` as a choke point with an
introspection test; license-safe fingerprints regression-guarding replication agreement;
`test_config_field_consumption` making a dropped config field structurally impossible;
`test_readme_command_count_matches_registered_commands` tying prose to code. That is a genuinely
strong tradition.

None of it extends past the repository boundary. **Statements about artifacts — released, tagged,
installable, CI-verified — have no enforcement whatsoever**, and every single one of them is
currently false (§1.1–§1.4). The tool that exists to detect "the manifest says X but the result is
Y" for analysis runs has no equivalent for itself.

The unifying move is the same one the repo has made twice already: take an assertion that lives in
prose and give it a checker. `pyproject.version == newest reachable tag`. `latest CI run on main ==
success`. `pip install of the published extras imports`. Three assertions, all cheap, all currently
failing.

---

## 3. Consolidations worth doing

### 3.1 Finish the engine port, then split `hosting_capacity.py`

§1.8 is the work: port the remaining 19 `_load_dss()` call sites to `DssSession`, in dependency
order (`solver.py`'s snapshot/fault/QSTS helpers first, since everything else calls them; then the
locational family; then `crosscheck`/`studies`). Two properties fall out of a complete port that a
partial one cannot give:

- **The lock becomes real.** Right now it is an advisory convention with four adherents.
- **`SolveCache` generalizes again.** v1.21.0 extended it from the stochastic path to `sweep()`;
  `exact_hosting_capacity` still runs ~13 solves per bus and `locational_hosting_capacity` fans
  those out across a `ProcessPoolExecutor`. Every one of those is a cache-key-able
  (model, bus, level, bounds) tuple, and the locational path is by far the most expensive thing
  the tool does.

Then the 2026-07-20 PHASE-04 split of `hosting_capacity.py` (1,447 lines, 76% covered, ~20 public
functions spanning sweeps, locational bisection, stochastic, load HC, controls, smart inverter, and
sensitivity) is a mechanical move rather than a risky one, because there is exactly one door into
the engine and the golden fixtures (fixed per §1.5) can detect a behavior change.

### 3.2 One place that says "which criteria"

`criteria.py` holds `CRITERIA` and `sg_criteria()`. `hosting_capacity.py` holds
`STOCHASTIC_CRITERIA`. `solver.solve_timeseries` holds an unnamed inline subset. The locational path
has its own related-but-distinct vocabulary (`no_convergence`, `baseline_infeasible`), correctly
documented as deliberate.

Collapse the first three: `CRITERIA`, `SG_CRITERIA`, `STOCHASTIC_CRITERIA`, `QSTS_CRITERIA` all in
`criteria.py`, each a tuple of keys into the registry, each recorded as `criteria_evaluated` in the
output of the path that uses it, each rendered in the report section for that path. `criteria.py`
is already engine-free by design, so nothing about this creates an import cycle. Then a reader of
any output can always answer "measured against what?" — which is the question this repo has spent
three plans learning to answer.

---

## 4. Making features — not just criteria — falsifiable

### 4.1 A feature-efficacy matrix, and the fixtures it needs

The criteria matrix asserts "criterion K binds on some fixture." Add its sibling:

```python
@pytest.mark.parametrize("feature", FEATURE_EFFICACY_CASES)
def test_every_feature_moves_its_own_number(feature):
    """A feature whose headline delta cannot be nonzero is a feature no test can regress."""
```

with one case per delta-producing feature and the fixture that makes it move:

| Feature | Number that must move | Fixture needed |
|---|---|---|
| `controls_comparison` | `delta_sg` or `delta_of` ≠ 0 | **`regulated/`** — `weak` plus a `RegControl` on a step regulator (and/or a switched `Capacitor` with a `CapControl`). Does not exist today. |
| `smart_inverter_comparison` | `delta_sg` ≠ 0 | An X/R-dominated feeder where volt-var Q *can* arrest the rise — `weak` is R-dominated (16.5 Ω series), which is why v1.18.0 had to pin non-convergence instead. A high-X variant closes this properly. |
| `size_bess_for_constraints` | sized kW within a bracket of the analytic answer | Exists post-v1.19.0 (`bess_dispatch=charging`); add the bracket assertion. |
| `exact_hosting_capacity` / locational | at least two buses with *different* HC | Any fixture with a branch. Every current fixture is a single radial chain, so the per-bus map is trivially uniform. |
| `sensitivity_sweep` | at least one threshold that changes the binding criterion | `constrained` probably already suffices; assert it. |

The `regulated/` fixture is the important one — it is ~6 lines of DSS and it converts a
double-cost, structurally-zero command into a tested feature. The branched fixture is the second
most important, because it is the first input on which locational HC, `binding_criterion`
tie-breaking, and the `hca-map` aggregation do anything non-degenerate.

**And delete or rewrite the fabricated-literal report tests.** `test_write_controls_comparison_csv`
and `test_study_report_with_controls_csv` currently prove that a dict with `regulator_present: True`
renders; once `regulated/` exists they should be fed a real `controls_comparison()` result.

### 4.2 Physics and scale gaps, in order of client consequence

1. **QSTS-based hosting capacity.** Unchanged in standing from the previous brief and still the
   most defensible methodological upgrade available. HC is evaluated at two snapshots (peak,
   min-load); modern ICA (CA Rule 21, EPRI DRIVE) is time-series. `solve_timeseries` and real 8760
   ingestion (`profiles.py`) both exist. Doing this *after* §1.7 routes QSTS through the registry
   means the time-series HC is measured against a declared criteria set from day one.
2. **Nothing here has been run at scale.** Every committed feeder is 3 buses. The real UDICO
   network (`ref/`, gitignored) is a two-feeder 22 kV industrial park; a production feeder is
   hundreds of buses. `locational_hosting_capacity` fans ~13 solves per bus across a
   `ProcessPoolExecutor(max_workers=None)`, each child loading its own engine — behavior nobody has
   observed above ~2 candidate buses. Before promising a client an `hca-map` of their network,
   there should be one committed medium fixture (IEEE 13-bus, published and small, as the previous
   brief proposed) with a `@pytest.mark.slow` runtime assertion. That fixture also supplies the
   branch topology §4.1 needs and the external ground truth `crosscheck`/`validate` currently lack.
3. **Everything is balanced positive-sequence.** Real 22 kV distribution has single-phase laterals
   where unbalance drives the binding constraint. Largest remaining fidelity gap, largest piece of
   work; scope it as its own plan, not a phase.
4. **No regulators, capacitors, or switches anywhere** (§1.6) — worth stating as a physics gap and
   not only a test gap: the tool models a feeder without voltage-control equipment, which is not
   what a 22 kV distribution feeder is.

### 4.3 The `Experiment` abstraction (unchanged from the previous brief)

`stochastic_hosting_capacity` (MC over siting), `sensitivity_sweep` (OAT over thresholds),
`tornado_sensitivity` (OAT over economics), and the proposed Monte-Carlo TEA are four
implementations of *vary parameters over a space, run the pipeline, aggregate*. Still worth doing
**before** the fourth ships. Its standing improves after §3.1, because a completed engine port plus
a generalized `SolveCache` is most of the machinery an `Experiment` runner needs.

---

## 5. Standing of previously-identified, still-unbuilt scope

| Item | Source | Standing after this review |
|---|---|---|
| QSTS validation → QSTS-based HC | 2026-07-20 P01, reframed 2026-07-25 §4.2.2 | **Keep, sequence after §1.7.** Route QSTS through the registry first so the headline number declares its criteria. |
| Monte-Carlo TEA | 2026-07-20 P02 | **Still hold** — now behind §4.3 (`Experiment`) as well as the config/BESS fixes that have since landed. |
| Split `hosting_capacity.py` | 2026-07-20 P04 | **Keep, now blocked on §3.1** (complete engine port) and §1.5 (goldens that survive a platform change). |
| Static run-site export | 2026-07-20 P05 | **Keep, unchanged.** Independent, low risk, good filler. |
| IEEE 13-bus benchmark | 2026-07-20 P06 → 2026-07-25 §4.1 | **Promote again.** Now wanted for three reasons, not one: external ground truth, branch topology for §4.1, and the first scale datapoint (§4.2.2). |
| Unbalanced/multi-phase | 2026-07-25 §4.2.3 | **Unchanged** — named, scoped, deferred to its own plan. |
| `cli.py` coverage | 2026-07-25 §6 | **Sharpened**: measured 40% with 2 tests for 22 commands; also the cheapest way to restore coverage-gate headroom (§1.10). |
| `mypy` on `tests/` | 2026-07-25 §6 | **Unchanged, cheap.** |
| Committed real-site PVWatts cache | v1.11.0 pending item | **Unchanged** — still blocked on a `PVWATTS_API_KEY` unavailable in this environment. |
| `REPORT.md` staleness, `lessons.md` absence | 2026-07-25 §6 | **Unchanged, and both now have more evidence behind them** (§1.11). |

---

## 6. Smaller opportunities worth listing

- **`gh` is available and authenticated in this environment.** Every fact in §1.1–§1.4 and §1.9 came
  from it in seconds. A tiny `scripts/ci-status.py` (or a `/report` skill step) that prints the
  latest run id + conclusion, the newest tag vs `pyproject.version`, and the open-PR count would
  make the whole class of §1 findings self-reporting.
- **`docs/` could be generated.** `typer`'s docs generation or `mkdocs-click`-style introspection
  would produce per-command option reference from the source, and would stay correct by
  construction — matching the pattern `test_readme_command_count_matches_registered_commands`
  already establishes for the command *count*.
- **The four open Dependabot PRs are all safe major bumps of first-party GitHub Actions**
  (`checkout` 4→7, `setup-python` 5→7, `setup-uv` 5→7, `action-gh-release` 2→3). Merging them is a
  five-minute task blocked only on CI being red — another downstream cost of §1.2.
- **`runs diff` should gain a tolerance helper defensively** — not because it is wrong today (its
  three compared fields are ladder-quantized, see §1.5) but because the next continuous field added
  to `result_deltas` would inherit §1.5's exact-equality bug in the one code path whose entire job
  is declaring regressions.
- **`agent.py`'s OpenAI-compatible default is `gpt-4o-mini`** — fine as a local-model placeholder,
  but the README frames that provider as "any OpenAI-compatible local model (ollama/vLLM)", where a
  hosted default model name is a slightly odd default. Cosmetic.
- **`conftest.py` could suppress the `dss_python_backend` faulthandler dump** so a real native crash
  is visible when it happens.

---

## 7. Recommended sequencing

**v1.21.1 — hotfix, out of band, today. Red CI and a broken published install.**
Exactly four things, no scope creep:

1. §1.3 — bound `mcp>=1.2,<2` so `pip install 'dss-grid[mcp]'` works today; open a follow-up issue
   for the 2.x port.
2. §1.5 — tolerance-based golden comparison (exact on discrete fields, `pytest.approx(rel=1e-9)` on
   continuous ones), and the same treatment for `runs diff`.
3. §1.5b — make the smart-inverter non-convergence guard platform-conditional, or replace it with an
   assertion that holds on both platforms.
4. Push, and **name the resulting run id** in the commit message and `activeContext.md`.

**v1.22.0 — make shipping real.** §1.1, §1.2, §1.4, §1.9. Tag v1.18.0–v1.21.0 **one at a time**
(the >3-tags-per-push rule is the likely reason the workflow never fired); add `workflow_dispatch`
to `release.yml`; add the CI assertion that `pyproject.version` matches the newest reachable tag;
switch Dependabot's pip ecosystem to `uv`; merge the four open Actions PRs. Confirm one Release
workflow run succeeds and one GitHub Release exists. **No feature work in this release** — its
entire purpose is to make the next four releases observable.

**v1.23.0 — feature falsifiability.** §4.1: the `regulated/` fixture, a high-X smart-inverter
fixture, a branched fixture (or IEEE 13-bus, which supplies both branch topology and external
ground truth), the feature-efficacy matrix test, and the replacement of the fabricated-literal
controls report tests with real results. Also §1.6's corollary — decide whether `controls_comparison`
should short-circuit (skip the second sweep and report "no control devices present") when
`controls_present()` is all-False, instead of paying 2× for a guaranteed zero.

**v1.24.0 — criteria consolidation, round three.** §1.7 and §3.2: `QSTS_CRITERIA` and
`STOCHASTIC_CRITERIA` into `criteria.py`, QSTS derived from the registry, `criteria_evaluated`
recorded and rendered for both. Plus §1.10's `CliRunner` smoke tests for all 22 commands, which
restores coverage-gate headroom and exercises the provenance choke point per command.

**v1.25.0 — finish the engine port.** §3.1: the remaining 19 call sites, `SolveCache` extended to
the locational path, and then the `hosting_capacity.py` split. Pure refactor; the (now
platform-portable) goldens are the safety net.

**v1.26.0+ — the frontier.** QSTS-based hosting capacity (§4.2.1), the medium-scale fixture and its
runtime characterization (§4.2.2), the `Experiment` abstraction (§4.3) and Monte-Carlo TEA on top of
it, static run-site export. Unbalanced analysis (§4.2.3) scoped as its own plan.

**Continuous, not a release:** create `CLAUDE.md` and `lessons.md` (§1.11). `lessons.md` should open
with the two patterns this brief and the last one both hit — *thresholds and outcomes calibrated in
one environment, enforced in another*, and *status asserted by a document that nothing checks* —
because each has now produced three or more distinct defects across four plans.

---

## 8. Assumptions adopted (unattended run — no questions asked)

1. **Bounding `mcp<2` now and porting to 2.x later beats porting immediately.** The install is
   broken today; a bound fixes it in one line with zero behavioral risk, and the 2.x port deserves
   its own change with its own tests rather than being smuggled into a hotfix.
2. **The golden fixture should gain a tolerance rather than be regenerated per platform.** Exact
   float equality on native-solver output is not a property this tool has or should claim; the
   properties it *does* have (identical violation counts, identical binding criterion, identical HC)
   are all discrete and stay exact.
3. **The tags were never pushed one-at-a-time, and that is the cause of the missing releases.** I
   cannot see the push history, so this is inference from the observable facts (tags present on
   origin, zero workflow events, a documented GitHub limit on >3 tags per push). The recommended fix
   — `workflow_dispatch` plus one-at-a-time tagging — is correct regardless of which explanation
   holds, which is why I adopted it rather than blocking on the question.
4. **A structurally-zero feature is a defect, not a documentation gap.** `controls` could be
   "documented as untestable" the way the v1.18.0 smart-inverter guard was; I am recommending a
   6-line fixture instead, because the fixture is cheaper than the caveat and the caveat has already
   been used once.
5. **Feature-efficacy belongs in a second matrix test, not folded into the criteria matrix.** The
   two ask different questions (can this criterion fire / can this feature's delta be nonzero) and
   have different parameter sets; merging them would obscure both.
6. **Extending CI to Python 3.13 is preferable to bounding `requires-python`.** The backend ships
   stable-ABI wheels, so the README's 3.14 caveat looks stale; testing is the way to find out, and
   an unenforced support statement is the current state either way.
7. **Shipping integrity is sequenced ahead of all feature work.** An unattended review could
   reasonably have filed §1.1/§1.4 as bookkeeping. They are v1.22.0 instead, because the repo has
   now completed four releases that nobody outside this working copy can obtain, and every further
   release compounds that.
8. **This brief does not re-litigate the 2026-07-25 engine-safety plan's five shipped phases.** I
   verified they landed (`DssSession` present with its exclusivity tests; three adversarial fixtures
   and the criteria matrix present; `bess_dispatch` present and defaulting to `charging`;
   `test_config_field_consumption` present; `SolveCache` schema at 3). Where a fix stopped short —
   §1.8 (4 of 23 call sites ported), §1.6 (the matrix does not reach features), §1.5 (the golden
   that proves the port is machine-specific) — that is recorded as a continuation, not a
   contradiction.
