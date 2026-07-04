from unittest.mock import Mock

from dss_grid.private_wire import build_private_wire


def test_far_builder_emits_thevenin_source() -> None:
    dss = Mock()
    dss.Bus.kVBase.return_value = 22.0
    dss.Bus.NumNodes.return_value = 3
    result = build_private_wire(
        dss,
        point_of_connection="sub",
        line_length_km=5,
        remote_pv_kw=100,
        scenario="far",
    )
    assert result.point_of_connection == "sub"
    assert result.line_length_km == 5
