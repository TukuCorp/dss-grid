# activeContext — dss-grid

**Last updated:** 2026-05-25

## Current scope (this session)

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

(Filled in once the GitHub push completes.)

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
