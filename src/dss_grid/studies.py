"""Library-level study orchestration functions.

This module contains the orchestration logic for running complete studies
(TEA, private-wire) that was previously embedded in CLI commands. The CLI
commands are now thin adapters that call these functions and handle display.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from dss_grid.config import PrivateWireConfig, TEAConfig


def run_tea_study(
    master_file: Path,
    cfg: TEAConfig,
    *,
    from_run: Path | None = None,
    output_dir: Path = Path("runs/tea"),
    sweep_distance: bool = False,
    tornado: bool = False,
    load_profile_csv: Path | None = None,
    pv_profile_csv: Path | None = None,
) -> list[dict[str, Any]]:
    """Run fixture-replayed REopt techno-economic scenarios.

    ``cfg`` is the caller's resolved :class:`dss_grid.config.TEAConfig` — the
    caller owns config resolution (the CLI via ``load_tea_config``, ``run_study``
    via ``StudyConfig.tea``), so every field the caller set actually reaches the
    economics instead of being discarded and re-defaulted. ``tornado=True``
    writes the analytic one-at-a-time sensitivity to ``tea_tornado.csv``.

    ``load_profile_csv`` (a CSV with a ``kw`` column) and ``pv_profile_csv``
    (a JSON file containing a list of per-unit AC values, matching the
    PVWatts cache format) let the economics run on a real measured load
    and/or a real solar resource shape instead of the synthetic flat-load /
    PV-bell defaults. Either or both may be a 24-value day shape or a longer
    series (e.g. 8760 hourly values), which is resampled to a representative
    24-h day. When neither is supplied, behavior is unchanged.

    Returns a list of per-scenario metric rows.
    """
    import json as _json

    from dss_grid.reopt_client import REoptClient
    from dss_grid.run_context import write_run_provenance
    from dss_grid.tea import (
        breakeven_distance_sweep,
        build_8760_profiles,
        build_baseline_scenario,
        build_far_scenario,
        build_private_wire_scenario,
        build_rooftop_scenario,
        extract_metrics,
        read_run_inputs,
        recompute_cashflow,
        tornado_sensitivity,
        write_tea_outputs,
    )

    scenario = cfg.scenario
    if scenario not in {"baseline", "rooftop", "private-wire", "far", "all"}:
        raise ValueError("expected baseline, rooftop, private-wire, far, or all")
    inputs = read_run_inputs(from_run)

    if load_profile_csv is not None:
        from dss_grid.profiles import load_profile_csv as _read_load_profile_csv
        from dss_grid.profiles import resample_8760_to_24

        raw_load = _read_load_profile_csv(load_profile_csv)
        load_24 = raw_load if len(raw_load) == 24 else resample_8760_to_24(raw_load)
    else:
        load_24 = [max(inputs.get("load_kw", 1000.0), 0.0)] * 24

    if pv_profile_csv is not None:
        from dss_grid.profiles import resample_8760_to_24

        raw_pv = _json.loads(Path(pv_profile_csv).read_text(encoding="utf-8"))
        pv_24 = raw_pv if len(raw_pv) == 24 else resample_8760_to_24(raw_pv)
    else:
        pv_24 = (
            [0.0] * 6
            + [0.08, 0.25, 0.5, 0.72, 0.88, 0.98, 1.0, 0.95, 0.78, 0.5, 0.2, 0.05]
            + [0.0] * 6
        )

    profiles = build_8760_profiles(load_24, pv_24)
    payloads = []
    names = []
    if scenario in {"baseline", "all"}:
        payloads.append(build_baseline_scenario(cfg, profiles))
        names.append("baseline")
    if scenario in {"rooftop", "all"}:
        payloads.append(build_rooftop_scenario(cfg, profiles, inputs.get("hca_cap_kw", 1000.0)))
        names.append("rooftop")
    if scenario in {"private-wire", "all"}:
        payloads.append(build_private_wire_scenario(cfg, profiles, inputs))
        names.append("private-wire")
    if scenario in {"far", "all"}:
        payloads.append(build_far_scenario(cfg, profiles, inputs))
        names.append("far")
    client = REoptClient(output_dir / "reopt_cache")
    responses = client.solve_many(payloads)
    results = [
        extract_metrics(response, name) for response, name in zip(responses, names, strict=True)
    ]
    cashflows: list[dict] = []
    for result in results:
        cashflows.extend(
            {"scenario": result.scenario, **row}
            for row in recompute_cashflow(
                cfg,
                capital_cost_usd=result.capital_cost_usd,
                year1_bill_savings_usd=result.year1_bill_savings_usd,
                pv_kw=result.pv_kw,
                storage_kw=result.storage_kw,
                storage_kwh=result.storage_kwh,
            )
        )
    write_tea_outputs(output_dir, results, cashflows)
    if sweep_distance:
        sweep = breakeven_distance_sweep(cfg, profiles, inputs, client, far=scenario == "far")
        pd.DataFrame(sweep).to_csv(output_dir / "tea_sweep.csv", index=False)
    if tornado:
        base = next((r for r in results if r.scenario == "private-wire"), results[0])
        pd.DataFrame(tornado_sensitivity(cfg, base)).to_csv(
            output_dir / "tea_tornado.csv", index=False
        )
    extra_inputs = [p for p in (load_profile_csv, pv_profile_csv) if p is not None]
    write_run_provenance(
        output_dir,
        command="tea",
        master_file=master_file,
        config={
            **cfg.model_dump(mode="json"),
            "sweep_distance": sweep_distance,
            "tornado": tornado,
        },
        extra={
            "command": "tea",
            "scenario": scenario,
            "fixture_replay": not bool(client.api_key),
            "cache_hits": client.cache_hits,
            "fx_vnd_per_usd": cfg.fx_vnd_per_usd,
            "source_run": str(from_run) if from_run else None,
            "load_profile": str(load_profile_csv) if load_profile_csv else None,
            "pv_profile": str(pv_profile_csv) if pv_profile_csv else None,
        },
        extra_inputs=extra_inputs,
    )
    return [result.__dict__ for result in results]


def run_private_wire_study(
    master_file: Path,
    cfg: PrivateWireConfig,
    *,
    size_bess: bool = False,
    output_dir: Path = Path("runs/private-wire"),
) -> dict[str, Any]:
    """Run a private-wire study with grid-impact checks.

    ``cfg`` is the caller's resolved :class:`dss_grid.config.PrivateWireConfig`.
    Returns a dict with baseline and augmented net-kW values.
    """
    from dss_grid.private_wire import build_private_wire, size_bess_for_constraints
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solver import _command

    poc = cfg.point_of_connection
    distance_km = cfg.line_length_km
    remote_pv_kw = cfg.remote_pv_kw
    remote_bess_kw = cfg.remote_bess_kw
    remote_bess_kwh = cfg.remote_bess_kwh
    allow_export = cfg.allow_export
    scenario = cfg.scenario
    bess_dispatch = cfg.bess_dispatch
    substation_sc_mva = cfg.substation_sc_mva
    substation_xr_ratio = cfg.substation_xr_ratio
    voltage_bases_kv = list(cfg.voltage_bases_kv)
    upper_pu = cfg.voltage.upper_pu
    lower_pu = cfg.voltage.lower_pu
    transformer_max_pu = cfg.loading.transformer_max_pu
    line_max_pu = cfg.loading.line_max_pu

    if scenario not in {"near", "far"}:
        raise ValueError("--scenario must be near or far")
    if bess_dispatch not in {"charging", "idling", "discharging"}:
        raise ValueError("--bess-dispatch must be charging, idling, or discharging")

    output_dir.mkdir(parents=True, exist_ok=True)

    if size_bess:
        result = size_bess_for_constraints(
            master_file,
            point_of_connection=poc,
            line_length_km=distance_km,
            remote_pv_kw=remote_pv_kw,
            allow_export=allow_export,
            upper_pu=upper_pu,
            lower_pu=lower_pu,
            transformer_max_pu=transformer_max_pu,
            line_max_pu=line_max_pu,
            scenario=scenario,
            bess_dispatch=bess_dispatch,
            substation_sc_mva=substation_sc_mva,
            substation_xr_ratio=substation_xr_ratio,
        )
        remote_bess_kw = result.bess_kw
        remote_bess_kwh = result.bess_kwh

    write_run_provenance(
        output_dir,
        command="private-wire",
        master_file=master_file,
        config={
            **cfg.model_dump(mode="json"),
        },
        extra={
            "command": "private-wire",
            "poc": poc,
            "distance_km": distance_km,
            "remote_pv_kw": remote_pv_kw,
            "remote_bess_kw": remote_bess_kw,
            "remote_bess_kwh": remote_bess_kwh,
            "allow_export": allow_export,
            "scenario": scenario,
            "bess_dispatch": bess_dispatch,
            "substation_sc_mva": substation_sc_mva,
            "substation_xr_ratio": substation_xr_ratio,
            "far_source_parameters_assumed": scenario == "far",
            "voltage_bases_kv": voltage_bases_kv,
        },
    )

    from dss_grid.engine import DssSession

    with DssSession() as session:
        dss = session.raw()
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        bases_str = ", ".join(str(v) for v in voltage_bases_kv)
        _command(dss, f"Set Voltagebases=[{bases_str}]")
        _command(dss, "Calcvoltagebases")
        _command(dss, "Solve")
        baseline_kw = dss.Circuit.TotalPower()[0] * -1

        build_private_wire(
            dss,
            point_of_connection=poc,
            line_length_km=distance_km,
            remote_pv_kw=remote_pv_kw,
            remote_bess_kw=remote_bess_kw,
            remote_bess_kwh=remote_bess_kwh,
            scenario=scenario,
            bess_dispatch=bess_dispatch,
            substation_sc_mva=substation_sc_mva,
            substation_xr_ratio=substation_xr_ratio,
        )
        # Re-calc voltage bases so the private-wire remote bus (created above)
        # gets a proper base instead of the kVBase=0 that makes its p.u. voltages
        # read as false overvoltages.
        _command(dss, "Calcvoltagebases")
        _command(dss, "Solve")
        augmented_kw = dss.Circuit.TotalPower()[0] * -1

    rows = [
        {
            "Scenario": "baseline",
            "Net feeder power (kW)": baseline_kw,
            "POC bus": poc,
            "Remote PV (kW)": 0.0,
            "Remote BESS (kW)": 0.0,
            "Remote BESS (kWh)": 0.0,
        },
        {
            "Scenario": "with_private_wire",
            "Net feeder power (kW)": augmented_kw,
            "POC bus": poc,
            "Remote PV (kW)": remote_pv_kw,
            "Remote BESS (kW)": remote_bess_kw,
            "Remote BESS (kWh)": remote_bess_kwh,
        },
    ]
    csv_path = output_dir / "private_wire.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    return {
        "baseline_kw": baseline_kw,
        "augmented_kw": augmented_kw,
        "csv_path": str(csv_path),
    }


def run_study(cfg: Any, config_path: Path | None = None, cache: Any | None = None) -> Path:
    """Run a unified study composing HCA, private-wire, and TEA.

    ``config_path`` (the study YAML the caller loaded ``cfg`` from, when
    known) is folded into the manifest's hashed input-file set, so an edit
    to the YAML shows up as an input change in ``dss-grid runs diff``.
    ``cache`` (a :class:`dss_grid.solve_cache.SolveCache`, optional) is
    forwarded into the hosting-capacity sweep; when ``None`` and the config
    sets ``cfg.cache_dir``, a cache is constructed on that directory.
    Returns the path to the combined study report.
    """
    from dataclasses import asdict

    from dss_grid.hosting_capacity import hosting_capacity_of, hosting_capacity_sg, sweep
    from dss_grid.reporter import (
        write_hca_csv,
        write_snapshot_csvs,
        write_study_report,
    )
    from dss_grid.results import dump_result_json
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solver import analyze_snapshot

    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    if cache is None and getattr(cfg, "cache_dir", None) is not None:
        from dss_grid.solve_cache import SolveCache

        cache = SolveCache(cfg.cache_dir)

    analysis = analyze_snapshot(
        cfg.master_file,
        upper_pu=cfg.voltage.upper_pu,
        lower_pu=cfg.voltage.lower_pu,
        transformer_max_pu=cfg.loading.transformer_max_pu,
        line_max_pu=cfg.loading.line_max_pu,
    )
    write_snapshot_csvs(cfg.output_dir, analysis)

    scenarios = [{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]
    samples = sweep(
        cfg.master_file,
        cfg.hca_penetrations_pct,
        upper_pu=cfg.voltage.upper_pu,
        lower_pu=cfg.voltage.lower_pu,
        transformer_max_pu=cfg.loading.transformer_max_pu,
        line_max_pu=cfg.loading.line_max_pu,
        scenarios=scenarios,
        voltage_step_pct=cfg.voltage.voltage_step_pct,
        interrupting_ratings=cfg.interrupting_ratings or None,
        protection_margin_pct=cfg.protection_margin_pct,
        losses_max_increase_pct=cfg.losses_max_increase_pct,
        cache=cache,
    )
    write_hca_csv(cfg.output_dir, samples)
    hc_sg = hosting_capacity_sg(samples)
    hc_of = hosting_capacity_of(samples)

    # Opt-in composed analyses (v2.2.0): each runs with the study's own bounds,
    # scenarios, and criterion thresholds, into the study output directory.
    if cfg.run_locational:
        from dss_grid.hosting_capacity import locational_hosting_capacity
        from dss_grid.reporter import write_locational_hca_csv

        locational = locational_hosting_capacity(
            cfg.master_file,
            feeder_label=cfg.project_name,
            scenarios=scenarios,
            upper_pu=cfg.voltage.upper_pu,
            lower_pu=cfg.voltage.lower_pu,
            transformer_max_pu=cfg.loading.transformer_max_pu,
            line_max_pu=cfg.loading.line_max_pu,
            voltage_step_pct=cfg.voltage.voltage_step_pct,
        )
        write_locational_hca_csv(cfg.output_dir, locational)

    if cfg.run_controls:
        from dss_grid.hosting_capacity import controls_comparison
        from dss_grid.reporter import write_controls_comparison_csv

        controls_result = controls_comparison(
            cfg.master_file,
            penetrations_pct=list(cfg.hca_penetrations_pct),
            scenarios=scenarios,
            interrupting_ratings=cfg.interrupting_ratings or None,
            protection_margin_pct=cfg.protection_margin_pct,
            losses_max_increase_pct=cfg.losses_max_increase_pct,
        )
        write_controls_comparison_csv(cfg.output_dir, controls_result)

    if cfg.run_smart_inverter:
        from dss_grid.hosting_capacity import smart_inverter_comparison
        from dss_grid.reporter import write_smart_inverter_csv

        si_result = smart_inverter_comparison(
            cfg.master_file,
            list(cfg.hca_penetrations_pct),
            scenarios=scenarios,
            interrupting_ratings=cfg.interrupting_ratings or None,
            protection_margin_pct=cfg.protection_margin_pct,
            losses_max_increase_pct=cfg.losses_max_increase_pct,
        )
        write_smart_inverter_csv(cfg.output_dir, si_result)

    if cfg.run_stochastic:
        from dataclasses import asdict as _asdict

        from dss_grid.hosting_capacity import stochastic_hosting_capacity
        from dss_grid.reporter import write_stochastic_csv
        from dss_grid.results import dump_result_json

        stoch = stochastic_hosting_capacity(
            cfg.master_file,
            list(cfg.hca_penetrations_pct),
            n_trials=cfg.stochastic_trials,
            seed=cfg.stochastic_seed,
            upper_pu=cfg.voltage.upper_pu,
            lower_pu=cfg.voltage.lower_pu,
            transformer_max_pu=cfg.loading.transformer_max_pu,
            line_max_pu=cfg.loading.line_max_pu,
        )
        write_stochastic_csv(cfg.output_dir, stoch)
        dump_result_json(cfg.output_dir, "stochastic", _asdict(stoch))

    write_run_provenance(
        cfg.output_dir,
        command="study",
        master_file=cfg.master_file,
        config=cfg.model_dump(mode="json"),
        extra={"command": "study", "hc_sg_pct": hc_sg, "hc_of_pct": hc_of},
        extra_inputs=[config_path] if config_path is not None else None,
    )
    dump_result_json(cfg.output_dir, "hosting_capacity", [asdict(s) for s in samples])
    dump_result_json(cfg.output_dir, "snapshot", {"hc_sg_pct": hc_sg, "hc_of_pct": hc_of})

    if cfg.private_wire is not None:
        pw = cfg.private_wire
        run_private_wire_study(
            pw.master_file or cfg.master_file,
            pw,
            output_dir=pw.output_dir or cfg.output_dir / "private-wire",
        )

    if cfg.tea is not None:
        run_tea_study(
            cfg.master_file,
            cfg.tea,
            from_run=cfg.output_dir,
            output_dir=cfg.output_dir / "tea",
        )

    report = write_study_report(cfg.output_dir)
    return report
