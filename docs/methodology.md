# Methodology

How `dss-grid` turns an OpenDSS feeder model into a hosting-capacity number:
the criteria registry, the two ICA envelopes, the S1 aggregation rule, why
the overall value is the minimum across scenarios, and what the hourly path
adds. All names below are importable from `dss_grid.criteria`.

## The criteria registry

`CRITERIA` holds all 8 binding criteria. Each entry names the `HCSample`
field it counts, the CSV column it renders as, and the standard it cites:

| Key | Label | Definition | Default threshold | Citation |
|---|---|---|---|---|
| `overvoltage` | Overvoltage | Buses exceeding the upper voltage limit | `upper_pu = 1.05` | IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A |
| `undervoltage` | Undervoltage | Buses below the lower voltage limit | `lower_pu = 0.95` | IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A |
| `xfmr_overload` | Transformer Overload | Transformers exceeding their loading limit | `transformer_max_pu = 1.0` | EPRI DRIVE; CA Rule 21 Screen B |
| `line_overload` | Line Overload | Lines exceeding their loading limit | `line_max_pu = 1.0` | EPRI DRIVE; CA Rule 21 Screen B |
| `reverse_flow` | Reverse Power Flow (ICA-OF) | Net export at the feeder head | always on (boolean) | CA ICA OF screen; no-back-feed (zero-export) constraint |
| `protection` | Protection / Fault Current | Buses whose fault current exceeds their interrupting rating | opt-in via `interrupting_ratings` (empty ⇒ off) | IEEE 1547-2018 §6.4.2; EPRI DRIVE protection screen |
| `flicker` | Voltage Fluctuation (Flicker) | DER switching voltage step exceeds the threshold | `voltage_step_pct = 0.03` (a fraction: 0.03 = 3%) | IEEE 1547-2018 §6.4.1.2; IEC 61000-3-7 |
| `losses` | Network Losses | Losses exceed the scenario baseline by more than the configured percentage | opt-in via `losses_max_increase_pct` (`null` ⇒ off) | EPRI DRIVE hosting-capacity method |

Every threshold lives on the frozen `Screen` dataclass (`Screen.defaults()`
gives the column above); CLI flags beat `--config`, which beats these
defaults. Analysis subsets derive from the same registry and are validated
at import: `LOCATIONAL_CRITERIA` (6 — all but protection and losses),
`STOCHASTIC_CRITERIA` (5) and `QSTS_CRITERIA` (5 — both end at reverse flow).

## ICA-SG vs ICA-OF

Two envelopes are evaluated from every sweep sample. ICA-SG (the headline
hosting capacity) counts all criteria *except* reverse flow
(`in_sg_envelope=True`); ICA-OF (the operational-flexibility envelope) counts
reverse flow as well. The two numbers therefore answer different questions —
how much PV the wires can carry vs how much the operating picture tolerates —
and the report states both, with the binding criterion of each.

## The S1 aggregation rule

`hosting_capacity_by_scenario` walks the ladder ascending and stops at the
first violating level: per scenario, the capacity is the largest evaluated
penetration such that that level **and every lower evaluated level** is
converged and violation-free. A clean level above a violating level is never
promoted. `binding_scenario` is the scenario whose per-scenario ICA-SG equals
the overall value, ties broken by sorted scenario name.

## Why the overall value is the minimum across scenarios

`hosting_capacity_overall` takes the minimum across scenarios — the binding
scenario decides. This is the conservative ICA convention from CA Rule 21 and
EPRI DRIVE: the feeder must survive its worst credible operating point, so
quoting any higher scenario's number would advertise capacity that the
binding scenario cannot carry. The default envelope is `peak (load_mult=1.0)`
+ `min_load (load_mult=0.3)` with the ladder `0/25/50/100/150/200`, all
single-sourced in `dss_grid.criteria`.

## The hourly path

`dss-grid hca --hourly` replaces the two-scenario envelope with 24 hourly
scenarios (`profiles.hourly_scenarios`): each hour pairs a load multiplier
with a PV multiplier. The PV multiplier scales the *placed rating* for that
hour — a sample at nominal penetration `p` percent places
`p/100 × pv_mult × load_kVA` — never the ladder label, so `penetration_pct`
keeps meaning nameplate percent of connected load. An hour with `pv_mult =
0` places no PV and can never bind worse than the base case.

Aggregation is unchanged: the overall hourly capacity is the minimum across
hours, and the binding hour is the lowest ICA-SG hour (ties broken by hour
order, so `h09` beats `h10` deterministically). On the bundled `mini`
feeder the overall hourly ICA-SG is 200% (binding hour `h00`) with ICA-OF
50%; on the IEEE 13 feeder under its `study.yaml` bounds both envelopes read
25.0% with binding hour `h10`.
