"""Slide-deck (.pptx) builder for a completed study run.

Guarded by ``pytest.importorskip("pptx")`` — the ``[deck]`` extra is optional
and these tests skip cleanly (rather than fail) when it is not installed.
"""

from __future__ import annotations

import json

import pytest

pytest.importorskip("pptx")


def _make_run_with_charts(tmp_path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    charts_dir = tmp_path / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    for name in ("a_first_chart", "b_second_chart"):
        fig = plt.figure()
        plt.plot([1, 2, 3])
        fig.savefig(charts_dir / f"{name}.png")
        plt.close(fig)
    (tmp_path / "run_meta.json").write_text(
        json.dumps({"master_file": "x.dss"}), encoding="utf-8"
    )
    return tmp_path


def test_build_deck_from_pngs(tmp_path) -> None:
    from pptx import Presentation

    from dss_grid.deck import build_study_deck

    run_dir = _make_run_with_charts(tmp_path)
    path = build_study_deck(run_dir)

    assert path == run_dir / "study_deck.pptx"
    assert path.exists()

    prs = Presentation(str(path))
    assert len(prs.slides) == 3


def test_build_deck_custom_output_path(tmp_path) -> None:
    from dss_grid.deck import build_study_deck

    run_dir = _make_run_with_charts(tmp_path)
    output = tmp_path / "custom" / "deck.pptx"
    path = build_study_deck(run_dir, output=output)

    assert path == output
    assert output.exists()


def test_build_deck_title_only_when_no_charts(tmp_path) -> None:
    from pptx import Presentation

    from dss_grid.deck import build_study_deck

    (tmp_path / "run_meta.json").write_text(
        json.dumps({"master_file": "x.dss"}), encoding="utf-8"
    )
    path = build_study_deck(tmp_path)

    prs = Presentation(str(path))
    assert len(prs.slides) == 1


def test_build_deck_project_name_from_run_meta(tmp_path) -> None:
    from pptx import Presentation

    from dss_grid.deck import build_study_deck

    (tmp_path / "run_meta.json").write_text(
        json.dumps({"project_name": "My Study"}), encoding="utf-8"
    )
    path = build_study_deck(tmp_path)

    prs = Presentation(str(path))
    assert prs.slides[0].shapes.title.text == "My Study"


def test_study_cli_deck_flag_requires_extra(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    import builtins

    from typer.testing import CliRunner

    from dss_grid import cli

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "dss_grid.deck" or name.startswith("dss_grid.deck"):
            raise ImportError("simulated missing pptx")
        return real_import(name, *args, **kwargs)

    config = tmp_path / "study.yaml"
    config.write_text(
        "master_file: tests/fixtures/mini/Master.dss\n"
        f"output_dir: {tmp_path / 'runs'}\n",
        encoding="utf-8",
    )

    runner = CliRunner()
    monkeypatch.setattr(builtins, "__import__", fake_import)
    result = runner.invoke(cli.app, ["study", str(config), "--deck"])
    assert result.exit_code != 0
