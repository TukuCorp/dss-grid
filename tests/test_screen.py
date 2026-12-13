"""The ``Screen`` module: one interface carrying every criterion threshold.

Before ``Screen``, eight thresholds were threaded individually through five
call frames (``upper_pu`` alone appeared 44 times in ``hosting_capacity.py``)
and every caller re-derived its own defaults — ``cli.py`` seventeen times via
``_pick()``, and ``agent.py`` not at all. These tests pin the interface that
replaces that threading: construction, the flag > config > default precedence,
and the cache-key parameter block.
"""

from __future__ import annotations

import dataclasses

import pytest

from dss_grid.criteria import Screen


def test_defaults_match_the_documented_thresholds() -> None:
    s = Screen.defaults()
    assert s.upper_pu == 1.05
    assert s.lower_pu == 0.95
    assert s.transformer_max_pu == 1.0
    assert s.line_max_pu == 1.0
    assert s.voltage_step_pct == 0.03
    assert s.interrupting_ratings == {}
    assert s.protection_margin_pct is None
    assert s.losses_max_increase_pct is None


def test_screen_is_frozen() -> None:
    s = Screen.defaults()
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.upper_pu = 1.1  # type: ignore[misc]


def test_from_config_none_is_defaults() -> None:
    assert Screen.from_config(None) == Screen.defaults()


def test_from_config_reads_every_threshold_off_a_study_config() -> None:
    from dss_grid.config import StudyConfig

    cfg = StudyConfig.model_validate(
        {
            "master_file": "Master.dss",
            "voltage": {"upper_pu": 1.06, "lower_pu": 0.94, "voltage_step_pct": 0.05},
            "loading": {"transformer_max_pu": 1.2, "line_max_pu": 1.1},
            "interrupting_ratings": {"busa": 12.5},
            "protection_margin_pct": 20.0,
            "losses_max_increase_pct": 7.5,
        }
    )
    s = Screen.from_config(cfg)
    assert s.upper_pu == 1.06
    assert s.lower_pu == 0.94
    assert s.voltage_step_pct == 0.05
    assert s.transformer_max_pu == 1.2
    assert s.line_max_pu == 1.1
    assert s.interrupting_ratings == {"busa": 12.5}
    assert s.protection_margin_pct == 20.0
    assert s.losses_max_increase_pct == 7.5


def test_merged_applies_flag_over_config_and_ignores_none() -> None:
    """``None`` means 'not supplied on the command line', so config wins."""
    base = Screen.defaults().merged(upper_pu=1.06, lower_pu=None)
    assert base.upper_pu == 1.06
    assert base.lower_pu == 0.95  # untouched by the None override


def test_merged_rejects_an_unknown_threshold() -> None:
    with pytest.raises(TypeError):
        Screen.defaults().merged(bogus_pu=1.0)


def test_cache_params_carry_every_threshold() -> None:
    """The solve cache keys on the screen, so every field must be in the block."""
    s = Screen.defaults().merged(upper_pu=1.06, interrupting_ratings={"b": 1.0})
    params = s.as_cache_params()
    assert params["upper_pu"] == 1.06
    assert params["interrupting_ratings"] == {"b": 1.0}
    for field in (
        "lower_pu",
        "transformer_max_pu",
        "line_max_pu",
        "voltage_step_pct",
        "protection_margin_pct",
        "losses_max_increase_pct",
    ):
        assert field in params


def test_two_screens_with_equal_thresholds_are_equal() -> None:
    """Equality is what lets a run driver assert two paths ran the same screen."""
    assert Screen.defaults().merged(upper_pu=1.06) == Screen.defaults().merged(upper_pu=1.06)
    assert Screen.defaults().merged(upper_pu=1.06) != Screen.defaults()
