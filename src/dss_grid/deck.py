"""Slide-deck (.pptx) builder for a completed study run.

Turns a run directory's chart PNGs into a client-ready PowerPoint deck. The
``python-pptx`` dependency (the ``[deck]`` extra) is imported lazily so the
core package stays importable without it.
"""

from __future__ import annotations

from pathlib import Path


def build_study_deck(
    run_dir: Path, output: Path | None = None, template: Path | None = None
) -> Path:
    """Build a 16:9 PowerPoint deck from ``run_dir``'s chart PNGs.

    Renders PNGs via :func:`dss_grid.reporting.figures.write_chart_pngs` into
    ``run_dir/charts`` when the ``[report]`` extra (plotly/kaleido) is
    importable; either way, every ``*.png`` already present in
    ``run_dir/charts`` is included (``write_chart_pngs`` is additive, so this
    also covers the extra-missing case without a separate code path).

    Slide 1 is a title slide (project name from ``run_meta.json``, else the
    run directory's name, plus today's ISO date). Every chart PNG becomes one
    slide, sorted by filename, titled from the filename stem
    (underscores -> spaces, title-cased), image full-width. Zero PNGs yields
    a title-only deck and a printed warning — never an error.

    ``output=None`` writes to ``run_dir/"study_deck.pptx"``. ``template``, if
    given, is opened as the base presentation (preserving its masters/theme)
    instead of a blank 16:9 presentation.

    Returns the path written.
    """
    import json
    from datetime import date

    from pptx import Presentation
    from pptx.util import Inches

    run_dir = Path(run_dir)
    output = Path(output) if output is not None else run_dir / "study_deck.pptx"

    charts_dir = run_dir / "charts"
    try:
        from dss_grid.reporting.figures import write_chart_pngs

        write_chart_pngs(run_dir, charts_dir)
    except ImportError:
        pass
    png_paths = sorted(charts_dir.glob("*.png")) if charts_dir.exists() else []

    project_name = run_dir.name
    meta_path = run_dir / "run_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        project_name = meta.get("project_name") or meta.get("master_file") or run_dir.name

    if template is not None:
        prs = Presentation(str(template))
    else:
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)

    title_layout = prs.slide_layouts[0]
    title_slide = prs.slides.add_slide(title_layout)
    if title_slide.shapes.title is not None:
        title_slide.shapes.title.text = str(project_name)
    if len(title_slide.placeholders) > 1:
        title_slide.placeholders[1].text = date.today().isoformat()

    if not png_paths:
        print(f"[dss-grid] warning: no chart PNGs found for {run_dir}; writing title-only deck")

    blank_layout = prs.slide_layouts[6]
    for png in png_paths:
        slide = prs.slides.add_slide(blank_layout)
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.2), Inches(12.3), Inches(0.8))
        title_box.text_frame.text = png.stem.replace("_", " ").title()
        slide.shapes.add_picture(str(png), Inches(0), Inches(1.1), width=prs.slide_width)

    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output))
    return output
