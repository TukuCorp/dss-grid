"""PHASE-04 introspection guard: no config field may be silently dropped.

The engine-safety plan's PHASE-04 exists because ``run_tea_study`` forwarded
exactly 1 of ``TEAConfig``'s 24 fields to the economics (the other 23 were
re-defaulted), and no fixture revealed the drop because the example config set
values that coincided with the defaults. This test makes the class of bug
structurally impossible: for each config model, every declared field must
appear in the source of its consumer function(s) — or be listed in
``_DELIBERATELY_UNUSED`` with a real justification. A newly added config field
that nothing reads fails with a message naming the field.
"""

from __future__ import annotations

import inspect

import pytest

import dss_grid.tea as tea_mod
from dss_grid import hosting_capacity as hc_mod
from dss_grid import studies as studies_mod
from dss_grid.config import (
    HostingCapacityConfig,
    PrivateWireConfig,
    StudyConfig,
    TEAConfig,
)
from dss_grid.criteria import Screen

# Fields that are legitimately not consumed by the orchestrators below. Every
# entry needs a real reason; the test names any field that is neither consumed
# nor documented here.
_DELIBERATELY_UNUSED: dict[str, dict[str, str]] = {
    "TEAConfig": {
        "pv_degradation": (
            "documented annual PV degradation; fixture-replay PV profiles are fixed annual "
            "shapes and REopt optimizes from them, so the rate is not honored"
        ),
    },
    "PrivateWireConfig": {
        "far_assumption_note": (
            "documented caveat surfaced in the far-case report/CLI text; not a computation input"
        ),
    },
    "HostingCapacityConfig": {
        "output_dir": (
            "sweep()/stochastic_hosting_capacity() are pure solver functions; the caller "
            "(CLI/study) owns output writing"
        ),
        "voltage": (
            "nested VoltageBounds; its subfields (upper_pu/lower_pu/voltage_step_pct) "
            "are consumed by sweep()"
        ),
        "loading": (
            "nested LoadingBounds; its subfields (transformer_max_pu/line_max_pu) "
            "are consumed by sweep()"
        ),
    },
    "StudyConfig": {
        "project_name": "display-only label printed by cli.study",
    },
}

# Screen.from_config is a real consumer: since v3.1.0 the criterion
# thresholds reach every sweep inside one Screen built there, so the field
# names appear in its source rather than in the orchestrator's.
_CONSUMERS: dict[type, list] = {
    TEAConfig: [studies_mod.run_tea_study, tea_mod],
    PrivateWireConfig: [studies_mod.run_private_wire_study, studies_mod.run_study],
    HostingCapacityConfig: [
        hc_mod.sweep,
        hc_mod.stochastic_hosting_capacity,
        Screen.from_config,
    ],
    StudyConfig: [studies_mod.run_study, Screen.from_config],
}

_ALL_MODELS = [TEAConfig, PrivateWireConfig, HostingCapacityConfig, StudyConfig]


@pytest.mark.parametrize("model", _ALL_MODELS)
def test_every_config_field_is_consumed(model: type) -> None:
    source = "\n".join(inspect.getsource(consumer) for consumer in _CONSUMERS[model])
    unused = _DELIBERATELY_UNUSED.get(model.__name__, {})
    consumers = ", ".join(getattr(c, "__name__", str(c)) for c in _CONSUMERS[model])
    missing = [
        name for name in model.model_fields if name not in source and name not in unused
    ]
    assert not missing, (
        f"{model.__name__} field(s) {missing} are not read by any consumer "
        f"({consumers}) and not documented in _DELIBERATELY_UNUSED — thread the "
        "field through the orchestrator or document why it is unused"
    )
