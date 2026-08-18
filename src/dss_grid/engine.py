"""The OpenDSS engine session — one explicit owner for the process-global singleton.

``opendssdirect`` is a process-global singleton (see ``solver.py``'s module
docstring): only one circuit can be active at a time, and the engine must never
be entered from more than one thread. Before this module existed that invariant
was enforced only by a docstring; ``DssSession`` is the enforcement point — a
context manager that holds a process-wide re-entrant lock for the duration of
one engine operation sequence (load -> place PV -> solve -> sample).

As of v1.25.0 every engine entry in ``src/dss_grid/`` goes through ``DssSession``
(no module calls ``_load_dss()`` directly except this one); the lock is no
longer advisory. This is enforced by ``tests/test_engine_ownership.py``, which
fails on any ``_load_dss(...)`` call outside ``engine.py``.

The module stays importable without the OpenDSS engine: ``opendssdirect`` is
imported lazily via ``solver._load_dss``, and every engine-consuming helper from
``hosting_capacity`` is imported lazily inside the methods that use it (that
module imports ``DssSession``, so a top-level import here would be circular).
"""

from __future__ import annotations

import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

from dss_grid.solver import _command, _load_dss, bus_pu_voltages, fault_study_in_place

# Process-wide engine lock: exclusivity is a property of the engine, not of a
# single session object, so the lock lives at module scope and is re-entrant
# (a session may call ``sample`` after ``solve`` without deadlocking).
_ENGINE_LOCK = threading.RLock()


class DssSession:
    """Context manager holding exclusive access to the process-global engine.

    Usage::

        with DssSession() as session:
            session.load(master_file)
            session.place_pv(0.5)
            result = session.solve()
            sample = session.sample(...)

    ``raw()`` exposes the underlying ``opendssdirect`` module for code not yet
    ported; it must only be used inside the ``with`` block.
    """

    def __init__(self) -> None:
        self._dss: Any = None
        # Baselines captured at the minimum penetration level, consumed by the
        # losses and protection criteria on subsequent levels.
        self._last_losses_kw: float | None = None
        self._last_faults: dict[str, float] | None = None

    def __enter__(self) -> DssSession:
        _ENGINE_LOCK.acquire()
        self._dss = _load_dss()
        self._last_losses_kw = None
        self._last_faults = None
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        _ENGINE_LOCK.release()

    def raw(self) -> Any:
        """Escape hatch returning the underlying ``opendssdirect`` module."""
        return self._dss

    def load(
        self,
        master_file: Path,
        *,
        voltage_bases_kv: list[float] | None = None,
        control_mode: str = "default",
    ) -> None:
        """``Clear`` + ``Redirect`` the master file (plus optional bases/control)."""
        _command(self._dss, "Clear")
        _command(self._dss, f'Redirect "{Path(master_file)}"')
        if voltage_bases_kv:
            bases_str = ", ".join(str(v) for v in voltage_bases_kv)
            _command(self._dss, f"Set Voltagebases=[{bases_str}]")
            _command(self._dss, "Calcvoltagebases")
        if control_mode.lower() == "off":
            _command(self._dss, "Set ControlMode=OFF")

    def place_pv(
        self,
        factor: float,
        *,
        synthesize_if_missing: bool = True,
        inverter_control: str = "none",
    ) -> None:
        """Scale existing PVSystems or synthesize new ones at ``factor`` per load bus."""
        from dss_grid.hosting_capacity import (
            _existing_pv_names,
            _issue_inverter_control_commands,
            _scale_existing_pv,
            _synthesize_pv,
        )

        if _existing_pv_names(self._dss):
            _scale_existing_pv(self._dss, factor)
        elif synthesize_if_missing:
            _synthesize_pv(self._dss, factor)
        if inverter_control != "none":
            _issue_inverter_control_commands(self._dss, inverter_control)

    def solve(self, *, load_mult: float = 1.0) -> Any:
        """Set ``LoadMult`` when not 1.0, solve, and return a ``SolveResult``."""
        from dss_grid.solver import SolveResult

        if load_mult != 1.0:
            _command(self._dss, f"Set LoadMult={load_mult}")
        _command(self._dss, "Solve")
        converged = bool(self._dss.Solution.Converged())
        losses_kw = self._dss.Circuit.Losses()[0] / 1000.0
        total_power_kw = self._dss.Circuit.TotalPower()[0] * -1
        pct_losses = 100 * losses_kw / total_power_kw if total_power_kw != 0 else 0.0
        if total_power_kw < 0:
            pct_losses = -pct_losses
        return SolveResult(converged, total_power_kw, losses_kw, pct_losses)

    def sample(
        self,
        *,
        upper_pu: float,
        lower_pu: float,
        transformer_max_pu: float,
        line_max_pu: float,
        voltage_step_pct: float,
        penetration_pct: float,
        scenario: str,
        interrupting_ratings: dict[str, float] | None,
        protection_margin_pct: float | None,
        losses_base_kw: float | None,
        losses_max_increase_pct: float | None,
        faults_base: dict[str, float] | None,
    ) -> Any:
        """Solve the loaded circuit and evaluate **every** criterion once.

        Replicates the per-level body of :func:`dss_grid.hosting_capacity.sweep`
        so the session produces identical ``HCSample`` values. The losses and
        protection baselines (captured at the minimum penetration level) are
        passed in; the fault study runs in-place (PV scaling intact) *before*
        the flicker comparison zeroes PV irradiance, preserving protection's
        view of DER fault contribution. The flicker DER-off re-solve happens
        here, and the current level's losses/faults are stored on the session
        for the caller to feed the next level.
        """
        from dss_grid import checks
        from dss_grid.hosting_capacity import HCSample, _existing_pv_names
        from dss_grid.protection import check_protection_impact

        converged = bool(self._dss.Solution.Converged())
        under, over = checks.check_voltage_violations(self._dss, upper_pu, lower_pu)
        xfmr, _ = checks.check_transformer_overloads(self._dss, transformer_max_pu)
        line, _ = checks.check_line_overloads(self._dss, line_max_pu)
        rev_flow = checks.check_reverse_power_flow(self._dss)
        bus_v, _, _ = bus_pu_voltages(self._dss)
        min_v = bus_v[0][0] if bus_v else 0.0
        max_v = bus_v[-1][0] if bus_v else 0.0
        losses_kw = self._dss.Circuit.Losses()[0] / 1000.0
        pv_kw = 0.0
        for name in _existing_pv_names(self._dss):
            self._dss.PVsystems.Name(name)
            pv_kw += self._dss.PVsystems.Pmpp()

        if losses_base_kw is None:
            losses_base_kw = losses_kw
        n_losses_violations = 0
        if losses_max_increase_pct is not None:
            if losses_base_kw > 0 and losses_kw > losses_base_kw * (
                1 + losses_max_increase_pct / 100
            ):
                n_losses_violations = 1

        der_on_v: dict[str, float] = {name: v for v, name in bus_v}

        # Fault study runs in-place (PV scaling intact) before the flicker block
        # below zeroes PV irradiance — otherwise protection would be blind to
        # DER fault contribution.
        faults_pen = fault_study_in_place(self._dss)
        if faults_base is None:
            faults_base = faults_pen
        n_prot_violations = check_protection_impact(
            faults_base,
            faults_pen,
            interrupting_ratings,
            margin_pct=protection_margin_pct,
        )

        for name in _existing_pv_names(self._dss):
            _command(self._dss, f"Edit PVSystem.{name} irradiance=0")
        _command(self._dss, "Solve")
        der_off_bus_v, _, _ = bus_pu_voltages(self._dss)
        der_off_v: dict[str, float] = {name: v for v, name in der_off_bus_v}
        n_flicker = len(
            checks.check_voltage_fluctuation(
                der_on_v,
                der_off_v,
                max_step=voltage_step_pct,
            )
        )

        self._last_losses_kw = losses_kw
        self._last_faults = faults_pen

        return HCSample(
            penetration_pct=penetration_pct,
            scenario=scenario,
            n_overvoltages=len(over),
            n_undervoltages=len(under),
            n_xfmr_overloads=len(xfmr),
            n_line_overloads=len(line),
            reverse_flow=bool(rev_flow),
            min_pu_voltage=min_v,
            max_pu_voltage=max_v,
            converged=converged,
            n_protection_violations=n_prot_violations,
            n_flicker_violations=n_flicker,
            n_losses_violations=n_losses_violations,
            losses_kw=losses_kw,
            pv_kw=pv_kw,
        )

    def sample_to_dict(self, **kwargs: Any) -> dict[str, Any]:
        """Run :meth:`sample` and return ``dataclasses.asdict`` of the HCSample.

        Cache-friendly form for :func:`dss_grid.hosting_capacity.sweep`'s
        content-addressed cache (JSON-serializable).
        """
        return asdict(self.sample(**kwargs))
