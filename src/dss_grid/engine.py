"""The OpenDSS engine session — one explicit owner for the process-global singleton.

``opendssdirect`` is a process-global singleton (see ``solver.py``'s module
docstring): only one circuit can be active at a time, and the engine must never
be entered from more than one thread. Before this module existed that invariant
was enforced only by a docstring; ``DssSession`` is the enforcement point — a
context manager that holds a process-wide re-entrant lock for the duration of
one engine operation sequence (load -> place PV / trial -> solve -> evaluate).

As of v1.25.0 every engine entry in ``src/dss_grid/`` goes through ``DssSession``
(no module calls ``_load_dss()`` directly except this one); the lock is no
longer advisory. This is enforced by ``tests/test_engine_ownership.py``, which
fails on any ``_load_dss(...)`` call outside ``engine.py``.

Layering (v2.4.0): the session exposes *engine primitives only* — ``load``,
``place_pv``, ``solve``, ``trial``, and the ``raw()`` escape hatch. Criteria
evaluation lives in :mod:`dss_grid.evaluation`, which takes a session; the
engine module imports nothing from the criteria/hosting-capacity layer.
The PV-placement primitives ``place_pv`` needs live in
:mod:`dss_grid.pv_placement` (v3.1.0) for exactly that reason; before
that they sat in ``hosting_capacity`` and this module reached up into it.
``tests/test_session_ownership_shape.py`` enforces the layering.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

from dss_grid.solver import _command, _load_dss

# Process-wide engine lock: exclusivity is a property of the engine, not of a
# single session object, so the lock lives at module scope and is re-entrant
# (a session may call ``sample`` after ``solve`` without deadlocking).
_ENGINE_LOCK = threading.RLock()


class TrialHandle:
    """One reusable trial PVSystem on the loaded circuit (S4 protocol).

    The handle creates the PVSystem on first use and then only re-enables,
    re-sizes, or disables it — the circuit is never re-parsed between trials.
    A trial at ``kva <= 0`` disables the element instead of creating one
    (OpenDSS rejects ``kVA=0``), which makes such a trial exactly the base
    case. :meth:`solve` returns the converged flag.
    """

    def __init__(self, dss: Any, session: DssSession, *, bus: str, kv: float, phases: int,
                 name: str = "dssgrid_trial") -> None:
        self._dss = dss
        self._session = session
        self._bus = bus
        self._kv = kv
        self._phases = phases
        self._name = name.replace(".", "_").replace(" ", "_")
        self._created = False
        self._enabled = False

    @property
    def name(self) -> str:
        return self._name

    def set_kva(self, kva: float) -> None:
        """Create / re-enable / re-size the trial PVSystem at the trial size."""
        if kva <= 0:
            # OpenDSS rejects kVA=0; a zero-kVA trial IS the base case.
            self.disable()
            return
        from dss_grid.pv_placement import resolve_bus_nodes

        bus1 = resolve_bus_nodes(self._dss, self._bus, phases=self._phases)
        if not self._created:
            # A previous trial (earlier call, same engine) may have left an
            # element of this name on the circuit — reuse it instead of
            # re-issuing New (OpenDSS raises on duplicate definitions).
            names = self._dss.PVsystems.AllNames()
            existing = bool(names) and names != ["NONE"] and self._name in [
                str(n) for n in names
            ]
            if not existing:
                _command(
                    self._dss,
                    f"New PVSystem.{self._name} bus1={bus1} phases={self._phases} "
                    f"kV={self._kv} kVA={kva} Pmpp={kva} pf=1.0 irradiance=1 Model=1 "
                    f"%Cutin=0.1 %Cutout=0.1",
                )
                self._created = True
                self._enabled = True
                return
            self._created = True
        _command(
            self._dss,
            f"Edit PVSystem.{self._name} enabled=yes bus1={bus1} "
            f"phases={self._phases} kV={self._kv} kVA={kva} Pmpp={kva}",
        )
        self._enabled = True

    def disable(self) -> None:
        """Disable the trial PVSystem without removing it."""
        if self._created and self._enabled:
            _command(self._dss, f"Edit PVSystem.{self._name} enabled=no")
        self._enabled = False

    def solve(self, *, load_mult: float = 1.0) -> bool:
        """Solve with the trial element in its current state; return converged."""
        result = self._session.solve(load_mult=load_mult)
        return bool(result.converged)


class _TrialContext(AbstractContextManager[TrialHandle]):
    """Context manager yielding a :class:`TrialHandle`; disables on exit."""

    def __init__(self, dss: Any, session: DssSession, *, bus: str, kv: float, phases: int,
                 name: str) -> None:
        self._handle = TrialHandle(dss, session, bus=bus, kv=kv, phases=phases, name=name)

    def __enter__(self) -> TrialHandle:
        return self._handle

    def __exit__(self, exc_type, exc, tb) -> None:
        # Guarantee the trial element never survives the trial.
        try:
            self._handle.disable()
        except Exception:
            pass


class MultiTrialHandle:
    """Reusable trial PVSystems on the loaded circuit, one per declared site.

    Generalises :class:`TrialHandle` to a whole siting subset: one PVSystem
    element is created per site on first use and thereafter only ``Edit``-ed,
    so a Monte-Carlo trial over many buses never re-parses the circuit.
    ``set_kva`` with ``kva <= 0`` disables that site's element instead of
    resizing it (OpenDSS rejects ``kVA=0``); :meth:`disable_all` disables
    every site without removing it; the owning context manager guarantees
    every element is disabled on exit. :meth:`solve` returns the converged
    flag.
    """

    def __init__(
        self,
        dss: Any,
        session: DssSession,
        *,
        sites: Sequence[tuple[str, str, float, int]],
        name_prefix: str = "dssgrid_mtrial",
    ) -> None:
        self._dss = dss
        self._session = session
        self._prefix = name_prefix.replace(".", "_").replace(" ", "_")
        self._sites: dict[str, tuple[str, float, int]] = {}
        self._created: dict[str, bool] = {}
        self._enabled: dict[str, bool] = {}
        for site_name, bus, kv, phases in sites:
            site = site_name.replace(".", "_").replace(" ", "_")
            self._sites[site] = (bus, kv, phases)
            self._created[site] = False
            self._enabled[site] = False

    @property
    def site_names(self) -> list[str]:
        """Declared site names (sanitized) in declaration order."""
        return list(self._sites)

    def element_name(self, site_name: str) -> str:
        """Return the PVSystem element name owned for ``site_name``."""
        site = site_name.replace(".", "_").replace(" ", "_")
        return f"{self._prefix}_{site}"

    def set_kva(self, site_name: str, kva: float) -> None:
        """Create / re-enable / re-size one site's PVSystem at ``kva``."""
        site = site_name.replace(".", "_").replace(" ", "_")
        if site not in self._sites:
            raise KeyError(f"unknown trial site: {site_name!r}")
        name = f"{self._prefix}_{site}"
        bus, kv, phases = self._sites[site]
        if kva <= 0:
            # OpenDSS rejects kVA=0; a zero-kVA site IS the base case.
            self.disable(site)
            return
        from dss_grid.pv_placement import resolve_bus_nodes

        bus1 = resolve_bus_nodes(self._dss, bus, phases=phases)
        if not self._created[site]:
            # A previous trial (earlier call, same engine) may have left an
            # element of this name on the circuit — reuse it instead of
            # re-issuing New (OpenDSS raises on duplicate definitions).
            names = self._dss.PVsystems.AllNames()
            existing = bool(names) and names != ["NONE"] and name in [
                str(n) for n in names
            ]
            if not existing:
                _command(
                    self._dss,
                    f"New PVSystem.{name} bus1={bus1} phases={phases} "
                    f"kV={kv} kVA={kva} Pmpp={kva} pf=1.0 irradiance=1 Model=1 "
                    f"%Cutin=0.1 %Cutout=0.1",
                )
                self._created[site] = True
                self._enabled[site] = True
                return
            self._created[site] = True
        _command(
            self._dss,
            f"Edit PVSystem.{name} enabled=yes bus1={bus1} "
            f"phases={phases} kV={kv} kVA={kva} Pmpp={kva}",
        )
        self._enabled[site] = True

    def disable(self, site_name: str) -> None:
        """Disable one site's PVSystem without removing it."""
        site = site_name.replace(".", "_").replace(" ", "_")
        if site not in self._sites:
            raise KeyError(f"unknown trial site: {site_name!r}")
        if self._created[site] and self._enabled[site]:
            _command(self._dss, f"Edit PVSystem.{self._prefix}_{site} enabled=no")
        self._enabled[site] = False

    def disable_all(self) -> None:
        """Disable every site's PVSystem without removing it."""
        for site in self._sites:
            self.disable(site)

    def solve(self, *, load_mult: float = 1.0) -> bool:
        """Solve with the trial elements in their current state; return converged."""
        result = self._session.solve(load_mult=load_mult)
        return bool(result.converged)


class _MultiTrialContext(AbstractContextManager[MultiTrialHandle]):
    """Context manager yielding a :class:`MultiTrialHandle`; disables all on exit."""

    def __init__(
        self,
        dss: Any,
        session: DssSession,
        *,
        sites: Sequence[tuple[str, str, float, int]],
        name_prefix: str,
    ) -> None:
        self._handle = MultiTrialHandle(
            dss, session, sites=sites, name_prefix=name_prefix
        )

    def __enter__(self) -> MultiTrialHandle:
        return self._handle

    def __exit__(self, exc_type, exc, tb) -> None:
        # Guarantee no trial element survives the trial session.
        try:
            self._handle.disable_all()
        except Exception:
            pass



class DssSession:
    """Context manager holding exclusive access to the process-global engine.

    Usage::

        with DssSession() as session:
            session.load(master_file)
            session.place_pv(0.5)
            result = session.solve()
            sample = evaluate_sample(session, ...)

    ``raw()`` exposes the underlying ``opendssdirect`` module for code not yet
    ported; it must only be used inside the ``with`` block.
    """

    def __init__(self) -> None:
        self._dss: Any = None

    def __enter__(self) -> DssSession:
        _ENGINE_LOCK.acquire()
        self._dss = _load_dss()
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
        deltaq_factor: float = 0.1,
        var_change_tolerance: float = 0.005,
        voltage_change_tolerance: float = 0.0005,
        max_control_iter: int = 500,
    ) -> None:
        """Scale existing PVSystems or synthesize new ones at ``factor`` per load bus.

        When ``inverter_control`` is not ``"none"``, issues the damped IEEE
        1547-2018 ``InvControl`` command set (see
        :func:`dss_grid.pv_placement._issue_inverter_control_commands` for
        the damping parameters' meaning and ASM-004 resolution).
        """
        from dss_grid.pv_placement import (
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
            _issue_inverter_control_commands(
                self._dss,
                inverter_control,
                deltaq_factor=deltaq_factor,
                var_change_tolerance=var_change_tolerance,
                voltage_change_tolerance=voltage_change_tolerance,
                max_control_iter=max_control_iter,
            )

    def trial(
        self, *, bus: str, kv: float, phases: int, name: str = "dssgrid_trial"
    ) -> AbstractContextManager[TrialHandle]:
        """Own one reusable trial PVSystem on the loaded circuit (S4 protocol).

        Yields a :class:`TrialHandle` that places, re-sizes, solves, and
        disables a single trial PVSystem *without reloading the circuit* —
        replacing the per-trial ``Clear`` + ``Redirect`` that cost ~8x the
        in-place solve time on large feeders. The element is guaranteed
        disabled on exit. Use inside an active session after ``load``::

            with session.trial(bus=bus, kv=kv, phases=phases) as pv:
                for kva in trials:
                    pv.set_kva(kva)
                    if not pv.solve(load_mult=lm):
                        ...
                    pv.disable()   # e.g. for the flicker DER-off re-solve
        """
        return _TrialContext(self._dss, self, bus=bus, kv=kv, phases=phases, name=name)

    def trials(
        self,
        *,
        sites: Sequence[tuple[str, str, float, int]],
        name_prefix: str = "dssgrid_mtrial",
    ) -> AbstractContextManager[MultiTrialHandle]:
        """Own one reusable trial PVSystem per site on the loaded circuit.

        Yields a :class:`MultiTrialHandle` that places, re-sizes, solves, and
        disables one trial PVSystem per declared site *without reloading the
        circuit*. Each ``sites`` entry is ``(site_name, bus, kv, phases)``.
        Every element is guaranteed disabled on exit. Use inside an active
        session after ``load``::

            sites = [(name, bus, kv, phases) for name, bus, kv, phases, _ in loads]
            with session.trials(sites=sites) as mtrial:
                for subset in trials:
                    mtrial.disable_all()
                    for site in subset:
                        mtrial.set_kva(site, kva)
                    if not mtrial.solve(load_mult=lm):
                        ...
        """
        return _MultiTrialContext(
            self._dss, self, sites=sites, name_prefix=name_prefix
        )


    def solve(self, *, load_mult: float = 1.0) -> Any:
        """Set ``Mode=SnapShot`` and ``LoadMult``, solve, and return ``SolveResult``.

        ``Mode=SnapShot`` and ``LoadMult`` are set even when at defaults:
        OpenDSS options persist across solves on the same engine, so resetting
        only on non-default values lets a prior non-snapshot mode (such as
        ``Daily`` or ``Faultstudy``) or another scenario's multiplier leak into
        subsequent solves (v2.2.0 fix). OpenDSS error ``#485`` (``Max Control
        Iterations Exceeded``) is treated as a non-converged solve rather than
        crashing; every other engine error propagates.
        """
        from dss_grid.solver import SolveResult

        if self._dss.Solution.Mode() != 0:
            _command(self._dss, "Set Mode=SnapShot")
        _command(self._dss, f"Set LoadMult={load_mult}")
        try:
            _command(self._dss, "Solve")
        except Exception as exc:
            if not (type(exc).__name__ == "DSSException" and exc.args and exc.args[0] == 485):
                raise
            converged = False
        else:
            converged = bool(self._dss.Solution.Converged()) and bool(
                self._dss.Solution.ControlActionsDone()
            )
        losses_kw = self._dss.Circuit.Losses()[0] / 1000.0
        total_power_kw = self._dss.Circuit.TotalPower()[0] * -1
        pct_losses = 100 * losses_kw / total_power_kw if total_power_kw != 0 else 0.0
        if total_power_kw < 0:
            pct_losses = -pct_losses
        return SolveResult(converged, total_power_kw, losses_kw, pct_losses)
