"""Append Plan 3 rigor slides to the existing dss-grid findings deck.

Reads the existing ``present/dss-grid-hosting-capacity.pptx`` and appends
slides for sensitivity analysis, 24-hour QSTS, and voltage-control comparison.
Writes the refreshed deck back to the same path (makes a ``.bak`` copy first).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

DECK = Path("present/dss-grid-hosting-capacity.pptx")
CHARTS_DIR = Path("present/assets/charts/plan3")
BACKUP = DECK.with_suffix(".pptx.bak")


def _add_title_slide(prs: Any, title: str, subtitle: str) -> None:
    """Add a title-only slide."""
    blank = prs.slide_layouts[10]  # BLANK
    slide = prs.slides.add_slide(blank)
    title_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(9), Inches(1.5))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = title
    run.font.size = Pt(36)
    run.font.bold = True
    run.font.name = "Calibri"

    sub_box = slide.shapes.add_textbox(Inches(0.5), Inches(3.2), Inches(9), Inches(1))
    tf2 = sub_box.text_frame
    tf2.word_wrap = True
    p2 = tf2.paragraphs[0]
    p2.alignment = PP_ALIGN.CENTER
    run2 = p2.add_run()
    run2.text = subtitle
    run2.font.size = Pt(20)
    run2.font.name = "Calibri"


def _add_chart_slide(prs: Any, title: str, png_path: Path) -> None:
    """Add a slide with a title and a full-width chart image."""
    blank = prs.slide_layouts[10]  # BLANK
    slide = prs.slides.add_slide(blank)
    title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.8))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = title
    run.font.size = Pt(28)
    run.font.bold = True
    run.font.name = "Calibri"

    slide.shapes.add_picture(
        str(png_path),
        Inches(0.5),
        Inches(1.2),
        width=Inches(9),
    )


def main() -> None:
    if BACKUP.exists():
        BACKUP.unlink()
    shutil.copy(DECK, BACKUP)

    prs = Presentation(str(DECK))

    _add_title_slide(
        prs,
        "Plan 3 Addendum: Sensitivity & Time-Series Rigor",
        "Threshold sweeps, 24-hour QSTS, and voltage-control interaction",
    )
    _add_chart_slide(
        prs,
        "Sensitivity: ICA-SG HC moves with threshold assumptions",
        CHARTS_DIR / "sensitivity.png",
    )
    _add_chart_slide(
        prs,
        "QSTS: voltage envelope and violations over 24 illustrative hours",
        CHARTS_DIR / "timeseries.png",
    )
    _add_chart_slide(
        prs,
        "Voltage controls: hosting capacity with vs without controls",
        CHARTS_DIR / "controls.png",
    )

    prs.save(str(DECK))
    print(f"Appended 4 Plan 3 slides to {DECK} (backup: {BACKUP})")


if __name__ == "__main__":
    main()
