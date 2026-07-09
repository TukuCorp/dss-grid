"""Append Task 3 TEA slides to the existing dss-grid findings deck.

Reads the existing ``present/dss-grid-hosting-capacity.pptx`` and appends
slides for TEA metrics comparison, breakeven distance, and tornado sensitivity.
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
CHARTS_DIR = Path("present/assets/charts")
BACKUP = DECK.with_suffix(".pptx.bak")


def _add_title_slide(prs: Any, title: str, subtitle: str) -> None:
    blank = prs.slide_layouts[10]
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
    blank = prs.slide_layouts[10]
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
        "Task 3 Addendum: Techno-Economic Analysis",
        "REopt API bridge: NPV, LCOE, breakeven distance, and sensitivity",
    )
    _add_chart_slide(
        prs,
        "TEA: DER scenarios versus the EVN baseline",
        CHARTS_DIR / "tea_metrics.png",
    )
    _add_chart_slide(
        prs,
        "Private-wire economics: NPV and breakeven distance",
        CHARTS_DIR / "tea_breakeven.png",
    )
    _add_chart_slide(
        prs,
        "Economics sensitivity: principal value drivers",
        CHARTS_DIR / "tea_tornado.png",
    )

    prs.save(str(DECK))
    print(f"Appended 4 TEA slides to {DECK} (backup: {BACKUP})")


if __name__ == "__main__":
    main()
