# Geometry QA and local repair (`scripts/qa_svg.py`)

Run `python scripts/qa_svg.py FIGURE.svg --json` after every SVG is written or edited. stdout carries the report only; logs go to stderr. Exit 0 means no definite error (warnings and info are allowed), 1 means a definite error, 2 means the check could not run. The structural checker `check_svg.py` stays available for quick structural checks and its result is repeated under `legacy`.

## What is measured

- Text bounds come from real font metrics (FontTools with the installed fonts; per-glyph fallback for CJK and Greek). `--engine inkscape` measures rendered ink boxes with Inkscape after calibrating its px convention against a translated rectangle (slow, about 10 s per file). Without any engine the bounds are estimated and reported as `complete: false`, with geometry errors downgraded to warnings.
- Every object is placed in final canvas units through the accumulated transform chain (groups, nested `svg`, translate/scale/rotate/skew/matrix). Rect-based `clipPath`s clip the canvas check. Tolerance defaults to 0.6 mm and is recorded in the report.
- Findings carry `code`, `ids`, `severity` (error/warning/info), `message`, positions in mm and a suggestion. Geometry codes: `text_overlap`, `outside_canvas`, `overflow`, `arrow_gap`. Structure codes: `duplicate_id`, `no_text`, `invalid_viewbox`, `raster_image`, `script_element`, `external_link`, `unresolved_url_ref`. Review codes: `arrow_no_target`, `arrow_unresolved`, `arrow_inside_target`, `missing_container`, `missing_target`, `font_unresolved`, `measurement_incomplete`.

## Authoring contract

Add these attributes while drawing so the checker can verify intent rather than guess:

| Attribute | On | Meaning |
| --- | --- | --- |
| `data-container="box"` | `<text>` | the label must stay inside object `box` |
| `data-target="target"` | arrow group | the connector points at object `target` |
| `data-tip="x,y"` | arrow group | arrow tip in the group's own user space |
| `data-qa-ignore="text_overlap"` | any element | skip the listed codes for it and its children (intentional overlap) |

`Figure.arrow(..., target="panel-2", name="arrow-1-2")` and `Figure.text(..., data_container="box")` in `nature_svg.py` write these for you. Without a target the arrow is listed for review (`arrow_no_target`); the checker never snaps a connector to a nearby object.

## Repair loop

1. Read the findings. Confirm each one visually; an intentional overlap gets an explicit `data-qa-ignore`, never a silent pass.
2. Apply `--fix FIXED.svg` for the deterministic cases: a later label is moved clear of the earlier one, a label or its translate-only group is moved inside the canvas or container, and a connector is extended along its own direction until the tip touches the target edge. Rotated or tspan layouts are reported as "edit manually".
3. Never remove labels, hide data, shrink all text or change what an arrow means to silence a finding. Prefer spacing, wrapping and connector routing.
4. Re-run the checker on the fixed file, then render it (PNG and the actual PDF) and inspect dense regions. The checker does not judge scientific meaning or beauty.

## Limitations to state when relevant

Kerning is ignored (widths are slightly generous); `textLength`, `textPath`, vertical writing and `<use>` instancing are not measured; `dy` inside tspans is ignored; rotated text is checked as its axis-aligned box. Fonts present in the measurement environment may be substituted at export (for example DejaVu Sans is not installed on most Windows machines, so Inkscape renders Verdana); compare the PDF font list with the SVG font families before delivery.
