# Report workflow

Six commands turn one OpenDSS model into a 15-section study report. They all write to the same folder.

```bash
FEEDER=tests/fixtures/branched/Master.dss

dss-grid crosscheck  $FEEDER --output-dir runs/report
dss-grid sensitivity $FEEDER --config examples/study-report.yaml --output-dir runs/report
dss-grid timeseries  $FEEDER --config examples/study-report.yaml --output-dir runs/report
dss-grid protection  $FEEDER --output-dir runs/report
dss-grid study examples/study-report.yaml --deck
dss-grid report runs/report
```

Keep the order. `study` records the scenarios and limits that the report prints, so it must run after the first four commands.

## Which command fills which section

| Report section | Filled by |
|---|---|
| 1 Executive summary | `study` |
| 2 Methodology | template |
| 3 Data provenance | `study` |
| 4 Assumptions | `study` |
| 5 Criteria and thresholds | `study` |
| 6 Per-criterion results | `study` |
| 7 Hosting capacity, feeder and bus | `study` with `run_locational` |
| 8 Validation | `crosscheck` |
| 9 Sensitivity | `sensitivity` |
| 10 Time series | `timeseries` |
| 11 Voltage controls | `study` with `run_controls` |
| 12 Private wire | `study` with a `private_wire` block |
| 13 Limitations | template |
| 14 Recommendations | `study` |
| 15 References | template |
| Extra: protection | `protection` |
| Extra: uncertainty, smart inverter | `study` with `run_stochastic`, `run_smart_inverter` |
| Extra: techno-economics | `study` with a `tea` block and `NREL_API_KEY` |

## Before you send a report

- In section 7.2, leave out one- and two-phase buses that do not start at phase A. Their capacity is overstated ([known issue](https://github.com/TukuCorp/dss-grid#limits)).
- Check that section 3 names your model and both load cases.
- If buses show `baseline_infeasible`, the feeder already breaks a limit with no solar. Fix or explain that first.
- If the binding criterion is `none`, the sweep never hit a limit. Read the result as "at least" the top of the ladder.
- Supply interrupting ratings and `losses_max_increase_pct` if those criteria are in scope.
- Rewrite section 14. The generated text restates the numbers; the judgement is yours.
