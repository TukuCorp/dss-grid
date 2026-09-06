# Study Config

`dss-grid study <config.yaml>` runs a unified study (HCA + optional private-wire + optional TEA)
from one YAML file, validated as a `StudyConfig` (`src/dss_grid/config.py`). See
[`examples/study.yaml`](https://github.com/tah-allotrope/dss-grid/blob/main/examples/study.yaml)
and
[`examples/study-4160.yaml`](https://github.com/tah-allotrope/dss-grid/blob/main/examples/study-4160.yaml)
for complete working examples.

## `StudyConfig` fields

| Field | Type | Default | Meaning |
|---|---|---|---|
| `project_name` | `str` | `"dss-grid study"` | Human-readable study label used in reports. |
| `master_file` | `Path` | *(required)* | Path to the feeder's `Master.dss`. |
| `output_dir` | `Path` | `runs/study` | Where every artifact (CSVs, `manifest.json`, report) is written. |
| `voltage` | [`VoltageBounds`](#voltagebounds) | defaults below | Voltage-violation thresholds. |
| `loading` | [`LoadingBounds`](#loadingbounds) | defaults below | Transformer/line loading thresholds. |
| `scenarios` | [`ScenarioConfig`](#scenarioconfig) | peak + min_load | Load-multiplier scenarios to sweep. |
| `hca_penetrations_pct` | `list[float]` | `[0, 25, 50, 100, 150, 200]` | PV penetration ladder (percent) for the hosting-capacity sweep. |
| `private_wire` | [`PrivateWireConfig`](#privatewireconfig) or `null` | `null` | Optional private-wire (DPPA) sub-study; omit to skip it. |
| `tea` | [`TEAConfig`](#teaconfig) or `null` | `null` | Optional techno-economic sub-study; omit to skip it. |
| `interrupting_ratings` | `dict[str, float]` | `{}` | Bus/device name → kA. Enables the protection criterion; empty ⇒ criterion off. |
| `protection_margin_pct` | `float` or `null` | `null` | Coordination-margin erosion threshold (percent) for the protection criterion; `null` disables margin checking (outright-exceedance checking still applies when ratings are set). |
| `losses_max_increase_pct` | `float` or `null` | `null` | Losses-increase threshold (percent) above a scenario's minimum-penetration baseline; `null` disables the losses criterion. |
| `run_locational` | `bool` | `false` | Also run the per-bus locational HC map into the study output directory (`locational_hca.csv`). |
| `run_controls` | `bool` | `false` | Also run the controls on/off comparison (`controls_comparison.csv`). |
| `run_smart_inverter` | `bool` | `false` | Also run the volt-var smart-inverter comparison (`smart_inverter.csv`). `STUDY_REPORT.md` gains a `## Smart-inverter hosting-capacity uplift` section (plain-vs-smart ICA-SG/ICA-OF table) and the HTML/PNG charts gain a grouped plain-vs-smart bar. |
| `run_stochastic` | `bool` | `false` | Also run the Monte-Carlo HC distribution (`stochastic_hca.csv` + `stochastic.json`). |
| `stochastic_trials` | `int` | `50` | Trial count for the stochastic analysis. |
| `stochastic_seed` | `int` | `0` | RNG seed for the stochastic analysis. |

Every composed analysis uses this study's own voltage/loading bounds, scenarios,
and criterion thresholds.

## Sweep commands and `--config`

The sweep-running CLI commands (`hca`, `hca-map`, `controls`, `smart-inverter`,
`sensitivity`, `stochastic`, `timeseries`) accept `--config <study.yaml>`.
Precedence: an **explicit command-line option beats the config file, which
beats the built-in default**. From the config they take `voltage`, `loading`,
`scenarios`, `hca_penetrations_pct`, `interrupting_ratings`,
`protection_margin_pct`, and `losses_max_increase_pct`. `hca-map` additionally
records its evaluated criteria set (`criteria.LOCATIONAL_CRITERIA`), resolved
scenarios, and bounds in the run provenance `config` block, and accepts
`--cache-dir`/`--no-cache`.

`dss-grid hca --hourly` additionally writes `hourly_hca.csv` (one row per
hour: `Hour`, `Load multiplier`, `PV multiplier`, `ICA-SG (%)`, `ICA-OF (%)`)
beside the usual `hosting_capacity.csv`; the study report gains a
`## Hourly hosting capacity` section naming the binding hour, and the
HTML/PNG charts gain an hourly HC-vs-hour figure with the binding hour
marked. Run provenance records `hourly: true`, `n_steps`, the profile
sources, and the resolved hourly scenarios.

## `VoltageBounds`

| Field | Type | Default |
|---|---|---|
| `upper_pu` | `float` | `1.05` |
| `lower_pu` | `float` | `0.95` |
| `voltage_step_pct` | `float` | `0.03` |

## `LoadingBounds`

| Field | Type | Default |
|---|---|---|
| `transformer_max_pu` | `float` | `1.0` |
| `line_max_pu` | `float` | `1.0` |

## `ScenarioConfig`

| Field | Type | Default |
|---|---|---|
| `scenarios` | `list[Scenario]` | `[{name: peak, load_mult: 1.0}, {name: min_load, load_mult: 0.3}]` |

Each `Scenario` has `name: str` and `load_mult: float`.

## `PrivateWireConfig`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `master_file` | `Path` or `null` | `null` | Feeder to augment. `null` falls back to the enclosing `StudyConfig.master_file` when run via `dss-grid study`. |
| `output_dir` | `Path` or `null` | `null` | Where private-wire artifacts are written. `null` falls back to `<study output_dir>/private-wire` when run via `dss-grid study`. |
| `point_of_connection` | `str` | *(required)* | Bus name the new wire connects to. |
| `line_length_km` | `float` | `10.0` | Private-wire length. |
| `remote_pv_kw` | `float` | `0.0` | Remote solar capacity. |
| `remote_bess_kw` | `float` | `0.0` | Remote BESS power rating. |
| `remote_bess_kwh` | `float` | `0.0` | Remote BESS energy capacity. |
| `scenario` | `str` | `"near"` | `"near"` or `"far"` source-strength assumption. |
| `bess_dispatch` | `str` | `"charging"` | Snapshot dispatch posture for the BESS: `"charging"` (default — what an export-limiting battery does during a PV peak), `"idling"`, or `"discharging"`. Recorded in the run manifest. |
| `substation_sc_mva` | `float` | `350.0` | Assumed upstream short-circuit MVA (far case). |
| `substation_xr_ratio` | `float` | `9.0` | Assumed upstream X/R ratio (far case). |
| `far_assumption_note` | `str` | *(documented default)* | Free-text caveat surfaced in reports for the far case. |
| `allow_export` | `bool` | `false` | Whether reverse flow at the POC is permitted. |
| `voltage` | [`VoltageBounds`](#voltagebounds) | defaults above | Voltage thresholds for the private-wire study. |
| `loading` | [`LoadingBounds`](#loadingbounds) | defaults above | Loading thresholds for the private-wire study. |
| `voltage_bases_kv` | `list[float]` | `[22.0, 0.4]` | OpenDSS `Set Voltagebases` list. |

## `TEAConfig`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `analysis_years` | `int` | `25` | TEA horizon. |
| `discount_rate` | `float` | `0.10` | Real discount rate. |
| `tariff_escalation` | `float` | `0.03` | Annual EVN tariff escalation. |
| `fx_vnd_per_usd` | `float` | `25000.0` | VND-per-USD exchange rate. |
| `tariff_vnd_per_kwh` | `dict[str, float]` | `{off_peak: 1190.0, standard: 1833.0, peak: 3398.0}` | EVN time-of-use tariff (VND/kWh). |
| `pv_capex_usd_per_kw` | `float` | `700.0` | PV capital cost. |
| `pv_om_usd_per_kw_year` | `float` | `12.0` | PV annual O&M cost. |
| `pv_degradation` | `float` | `0.005` | Annual PV output degradation. **Not currently honored** — fixture-replay PV profiles are fixed annual shapes and REopt optimizes from them, so the rate is carried but unused (see `_DELIBERATELY_UNUSED` in `tests/test_config_field_consumption.py`). |
| `bess_capex_usd_per_kwh` | `float` | `300.0` | BESS energy capital cost. |
| `bess_capex_usd_per_kw` | `float` | `200.0` | BESS power capital cost. |
| `bess_om_usd_per_kw_year` | `float` | `8.0` | BESS annual O&M cost. |
| `bess_replacement_year` | `int` | `12` | Year BESS replacement capex is applied. |
| `bess_replacement_fraction` | `float` | `0.55` | Fraction of original BESS capex spent on replacement. |
| `cit_standard_rate` | `float` | `0.20` | Standard corporate income tax rate. |
| `cit_holiday_years` | `int` | `4` | CIT holiday (0%) duration. |
| `cit_reduction_years` | `int` | `9` | Years of reduced CIT following the holiday. |
| `wire_usd_per_km` | `float` | `100000.0` | Private-wire construction cost per km. |
| `wire_termination_usd` | `float` | `75000.0` | Fixed wire termination cost. |
| `substation_bay_usd` | `float` | `500000.0` | Substation bay adder cost. |
| `sweep_distances_km` | `list[float]` | `[1, 2, 5, 10, 15, 20, 30, 40, 50]` | Distances swept for the breakeven-distance analysis. |
| `sensitivity_fraction` | `float` | `0.20` | ± fraction used for the tornado-sensitivity sweep. |
| `scenario` | `str` | `"all"` | Which TEA scenario(s) to run. |
| `latitude` | `float` | `10.72` | Site latitude (for PVWatts / solar resource lookups). |
| `longitude` | `float` | `106.95` | Site longitude. |

`TEAConfig`'s packaged, cited defaults (with source URLs) live in
[`src/dss_grid/data/tea_defaults.yaml`](https://github.com/tah-allotrope/dss-grid/blob/main/src/dss_grid/data/tea_defaults.yaml)
and are loaded via `load_tea_config()`.
