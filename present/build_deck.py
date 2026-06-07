"""Build the dss-grid hosting-capacity findings deck from the Allotrope template."""

from __future__ import annotations

import shutil
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

TEMPLATE = Path("present/Allotrope DPPA insights (original template).pptx")
OUTPUT = Path("present/dss-grid-hosting-capacity.pptx")
CHARTS_DIR = Path("present/assets/charts")

# Final presentation order, by ORIGINAL template slide index (slide-map narrative arc).
NARRATIVE_ORDER = [0, 2, 1, 3, 7, 8, 12, 9, 5, 14]
# Template slides with no dss-grid analogue (settlement math, feasibility, risk table, etc.).
SLIDES_TO_DROP = [4, 6, 10, 11, 13]

FONT_NAME = "Calibri"
FONT_COLOR = RGBColor(0x1F, 0x19, 0x12)
FONT_COLOR_WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def set_text(shape, text, size=12, bold=False, color=None, font=None, align=PP_ALIGN.LEFT):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    for attr in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, attr, 0)
    p = tf.paragraphs[0]
    p.alignment = align
    pPr = p._pPr
    if pPr is None:
        pPr = p._p.get_or_add_pPr()
    pPr.set("marL", "0")  # drop any inherited left/hanging indent from the template paragraph
    pPr.set("indent", "0")
    nsmap = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    for old_bu in pPr.findall("a:buNone", nsmap) + pPr.findall("a:buChar", nsmap) + pPr.findall("a:buAutoNum", nsmap):
        pPr.remove(old_bu)
    etree.SubElement(pPr, "{http://schemas.openxmlformats.org/drawingml/2006/main}buNone")
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = font or FONT_NAME
    if color:
        run.font.color.rgb = color


def set_multiline(shape, lines, size=11, bold=False, color=None, font=None, align=PP_ALIGN.LEFT, bullet=False):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    for attr in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, attr, 0)
    for i, line in enumerate(lines):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(4)
        if not bullet:
            pPr = p._p.get_or_add_pPr()
            etree.SubElement(pPr, "{http://schemas.openxmlformats.org/drawingml/2006/main}buNone")
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.name = font or FONT_NAME
        if color:
            run.font.color.rgb = color


def replace_picture(slide, index, png_path):
    """Swap the picture at `index` for `png_path`, preserving its box (left/top/w/h).

    Capture the geometry BEFORE mutating the shape tree — add_picture appends and
    shifts later indices, so reading coords after a prior removal reads the wrong shape.
    """
    pic = slide.shapes[index]
    box = (pic.left, pic.top, pic.width, pic.height)
    pic._element.getparent().remove(pic._element)
    return slide.shapes.add_picture(str(png_path), *box)


def reorder_and_drop(prs, keep_order, drop_indices):
    """Reorder surviving slides into `keep_order` (original indices) and drop the rest."""
    sld_id_lst = prs.slides._sldIdLst
    sld_ids = list(sld_id_lst)  # snapshot in original (template) order
    for idx in drop_indices:
        prs.part.drop_rel(sld_ids[idx].get(qn("r:id")))
    for sld_id in sld_ids:
        sld_id_lst.remove(sld_id)
    for idx in keep_order:
        sld_id_lst.append(sld_ids[idx])


def build():
    shutil.copy2(TEMPLATE, OUTPUT)
    prs = Presentation(str(OUTPUT))

    slide_0 = prs.slides[0]
    set_text(slide_0.shapes[5], "dss-grid:\nHosting-Capacity Study\nof the 22 kV Tuy Ha Network",
             size=28, bold=True, color=FONT_COLOR_WHITE, align=PP_ALIGN.LEFT)

    slide_2 = prs.slides[2]
    set_text(slide_2.shapes[1], "Why This Matters:\nGrid Capacity for DPPA-Procured Solar",
             size=22, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    # shapes[4] is a dark callout card -> use white text for contrast.
    set_text(slide_2.shapes[4],
             "Vietnam's Direct Power Purchase Agreements let C&I buyers contract solar from off-site generators. But a DPPA contract only makes sense if the local distribution grid can physically absorb the generation.\n\nThis study answers that question for the 22 kV network at KCN Nhon Trach — the same network where DPPA-procured solar would interconnect.",
             size=13, color=FONT_COLOR_WHITE, align=PP_ALIGN.LEFT)
    # Drop the template's DPPA illustration (shapes[3]) + its tiny decoration cluster;
    # it renders black and carries no dss-grid meaning. Resolve elements before removing.
    dppa_decoration = [slide_2.shapes[i]._element for i in (3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17)]
    for el in dppa_decoration:
        el.getparent().remove(el)

    slide_1 = prs.slides[1]
    set_text(slide_1.shapes[1], "The Network:\nTuy Ha Substation, Feeders 475 & 477",
             size=22, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_1.shapes[5], "Feeder 475",
             size=14, bold=True, color=FONT_COLOR, align=PP_ALIGN.CENTER)
    set_text(slide_1.shapes[7], "Feeder 477",
             size=14, bold=True, color=FONT_COLOR, align=PP_ALIGN.CENTER)
    set_text(slide_1.shapes[8], "Context",
             size=14, bold=True, color=FONT_COLOR, align=PP_ALIGN.CENTER)
    set_text(slide_1.shapes[17],
             "17 industrial loads, ~18.6 MVA across a 13 km daisy chain. Two existing rooftop PV systems (~1.7 MW).",
             size=10, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_1.shapes[19],
             "One load (DAIDAT, 810 kVA) and two reactors modelled as closed switches. Short, lightly loaded.",
             size=10, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_1.shapes[18],
             "Both fed from Tuy Ha 110/22 kV substation. Modelled in OpenDSS; independently replicated.",
             size=10, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    # Indent captions past the round icon on each green card (set_text zeroes margins).
    for cap in (slide_1.shapes[17], slide_1.shapes[19], slide_1.shapes[18]):
        cap.text_frame.margin_left = Inches(0.38)

    slide_3 = prs.slides[3]
    set_text(slide_3.shapes[2], "Method:\nTwo Independent Power-Flow Engines",
             size=22, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    # shapes[0] is a dark left card -> white text for its sub-header + the method steps.
    set_text(slide_3.shapes[3], "What We Did",
             size=14, bold=True, color=FONT_COLOR_WHITE, align=PP_ALIGN.LEFT)
    slide_3.shapes[3].text_frame.margin_left = Inches(0.18)  # clear the rounded-card corner
    set_text(slide_3.shapes[5],
             "Snapshot analysis: solve at peak load, flag every voltage, transformer, and line violation.\n\nHosting-capacity sweep: scale PV 0–400%, re-solve at each step, record when violations first appear.\n\nPandapower cross-check: convert the same circuit, run an independent Newton-Raphson power flow, diff every bus voltage.",
             size=11, color=FONT_COLOR_WHITE, align=PP_ALIGN.LEFT)
    slide_3.shapes[5].height = Inches(2.8)  # template box is 0.9in; grow it so 3 steps fit the card
    # Move the trust-anchor text out of the card onto the (now cleared) right half -> dark text.
    why = slide_3.shapes[6]
    set_text(why,
             "Why two independent engines?\n\nA result that two solvers agree on is not a bug in one of them. Agreement to <0.5% on every bus voltage is the trust anchor for every number in this deck.",
             size=13, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    why.left, why.top, why.width, why.height = Inches(6.3), Inches(1.9), Inches(3.4), Inches(2.6)
    # Strip the template's physical-DPPA diagram + legend (right side, no method analogue).
    method_decoration = [slide_3.shapes[i]._element for i in (7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19)]
    for el in method_decoration:
        el.getparent().remove(el)

    slide_7 = prs.slides[7]
    set_text(slide_7.shapes[4], "Baseline Violations: Feeder 475 Is Already Stressed",
             size=20, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_7.shapes[2],
             "At peak load, before any additional PV: 31 undervoltage buses (worst 0.82 p.u.), 15 transformer overloads, 4 line overloads. Real losses 9.45%.",
             size=12, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    slide_7.shapes[2].width = Inches(8.85)  # template box runs off the 10in slide; rein it in to wrap
    replace_picture(slide_7, 3, CHARTS_DIR / "violation_summary.png")

    # Template slide 8 is the two-image layout -> Voltage Profile (spatial scatter + distribution).
    slide_8 = prs.slides[8]
    set_text(slide_8.shapes[0], "Voltage Profile: The Long Tail Is the Weak Point",
             size=20, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_8.shapes[3],
             "Every bus on feeder 475 by distance from the substation (left) and the overall voltage distribution (right). Voltages fall steadily to 0.82 p.u. at the 13 km tail; no overvoltages — purely undervoltage from heavy loading.",
             size=12, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    # Capture both boxes before mutating: shapes[4]=left chart, shapes[5]=right chart.
    left_box = slide_8.shapes[4]
    right_box = slide_8.shapes[5]
    lb = (left_box.left, left_box.top, left_box.width, left_box.height)
    rb = (right_box.left, right_box.top, right_box.width, right_box.height)
    left_box._element.getparent().remove(left_box._element)
    right_box._element.getparent().remove(right_box._element)
    slide_8.shapes.add_picture(str(CHARTS_DIR / "distance_scatter.png"), *lb)
    slide_8.shapes.add_picture(str(CHARTS_DIR / "voltage_histogram.png"), *rb)

    # Template slide 12 (large single-chart layout) -> dedicated Hosting Capacity slide.
    slide_12 = prs.slides[12]
    set_text(slide_12.shapes[4], "Hosting Capacity: PV Helps, Then Hurts",
             size=22, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_12.shapes[3],
             "Feeder 475: 0% hosting capacity — a transformer is already overloaded and PV never clears the thermal limit, so reinforcement comes first. Feeder 477: 100% — PV offloads its transformer up to 100% penetration, then reverse flow re-overloads it.",
             size=11, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    slide_12.shapes[3].width = Inches(9.0)
    replace_picture(slide_12, 0, CHARTS_DIR / "hosting_capacity.png")

    slide_9 = prs.slides[9]
    set_text(slide_9.shapes[4], "Validation: Two Engines Agree to <0.5%",
             size=20, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_9.shapes[2],
             "Same circuit solved by OpenDSS and pandapower. Max |ΔV|: 0.017% (477), 0.427% (475) — both under the 0.5% gate.",
             size=12, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    replace_picture(slide_9, 3, CHARTS_DIR / "crosscheck.png")

    slide_5 = prs.slides[5]
    set_text(slide_5.shapes[9], "Key Findings",
             size=22, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_5.shapes[1], " ",
             size=10, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_5.shapes[6], "What Works",
             size=14, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_5.shapes[4],
             "Feeder 477 has 100% hosting capacity — PV actually improves transformer loading\n\nReproducible: open-source, two engines, <0.5% agreement\n\nNon-monotonic insight: PV helps, then hurts",
             size=10, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_5.shapes[7], "What Doesn't",
             size=14, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_5.shapes[5],
             "Feeder 475 is reinforcement-limited — no amount of solar fixes thermal violations\n\nSnapshot scope: seasonal extremes not yet modelled\n\nPartner code was a single 916-line script with no tests",
             size=10, color=FONT_COLOR, align=PP_ALIGN.LEFT)

    slide_14 = prs.slides[14]
    set_text(slide_14.shapes[2], "Recommendation & Next Steps",
             size=22, bold=True, color=FONT_COLOR, align=PP_ALIGN.LEFT)
    set_text(slide_14.shapes[4],
             "1. Route near-term PV interconnection onto feeder 477 — it has 100% hosting capacity and PV improves its transformer loading.\n\n2. Schedule feeder-head reinforcement for 475 — the 176% line overload and 15 transformer overloads must be cleared first.\n\n3. Adopt dss-grid as the analysis tool of record — reproduces partner results to ≤1e-4, adds hosting-capacity sweep, validates against a second engine.\n\n4. Extend when needed — time-series mode, 3-phase unbalanced cross-check, HC threshold bisection.",
             size=12, color=FONT_COLOR, align=PP_ALIGN.LEFT)

    # Reorder survivors into the slide-map narrative arc and drop the non-analogue slides.
    # Original template indices, in final presentation order:
    #   0 Title, 2 DPPA, 1 Network, 3 Method, 7 Violations, 8 Voltage Profile,
    #   12 Hosting Capacity, 9 Validation, 5 Key Findings, 14 Recommendation.
    reorder_and_drop(prs, NARRATIVE_ORDER, SLIDES_TO_DROP)

    prs.save(str(OUTPUT))
    print(f"Deck saved: {OUTPUT} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    build()
