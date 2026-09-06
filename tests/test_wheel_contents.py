"""The published wheel can run its own documented quickstart.

``dss-grid tea --scenario all`` replays committed REopt fixtures offline. Those
fixtures live inside the shipped package (``src/dss_grid/data/reopt/``), so an
installed wheel finds them without a source checkout. This test asserts the
packaged directory exists via ``importlib.resources`` (no new dependency) and
that the seed-dir resolution prefers it with a source-tree fallback.
"""

from __future__ import annotations

from pathlib import Path


def test_packaged_reopt_dir_has_jsons() -> None:
    from importlib import resources

    seed = resources.files("dss_grid").joinpath("data/reopt")
    assert seed.is_dir(), "dss_grid/data/reopt missing from the installed package"
    jsons = [p for p in seed.iterdir() if p.name.endswith(".json")]
    assert jsons, "dss_grid/data/reopt contains no fixtures"


def test_default_seed_dir_prefers_packaged() -> None:
    from dss_grid.reopt_client import _default_seed_dir

    seed = _default_seed_dir()
    assert seed.is_dir()
    assert (seed / "private-wire.json").exists()
    packaged = Path(__file__).resolve().parent.parent / "src" / "dss_grid" / "data" / "reopt"
    if packaged.is_dir():
        assert seed == packaged


def test_default_seed_dir_falls_back_to_checkout(monkeypatch) -> None:
    import dss_grid.reopt_client as reopt_client_mod

    monkeypatch.setattr(reopt_client_mod, "__file__", str(Path("nowhere/pkg/mod.py")))
    seed = reopt_client_mod._default_seed_dir()
    assert seed.parts[-3:] == ("tests", "fixtures", "reopt")
