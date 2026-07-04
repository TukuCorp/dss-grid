from dss_grid.config import load_tea_config


def test_sensitivity_default_is_twenty_percent() -> None:
    assert load_tea_config().sensitivity_fraction == 0.2
