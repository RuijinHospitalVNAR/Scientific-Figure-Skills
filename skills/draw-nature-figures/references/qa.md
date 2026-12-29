# Geometry QA and local repair (`scripts/qa_svg.py`)

Run `python scripts/qa_svg.py FIGURE.svg --json` after every SVG is written or edited. stdout carries the report only; logs go to stderr. Exit 0 means no definite error (warnings and info are allowed), 1 means a definite error, 2 means the check could not run — with `--json` even exit 2 prints a structured JSON error (`qa_unavailable`). `--fix` refuses an output path equal to the input (exit 2, input untouched). The structural checker `check_svg.py` stays available for quick structural checks and its result is repeated under `legacy`.

## What is measured

- Text bounds come from real font metrics (FontTools with the installed fonts; per-glyph fallback for CJK and Greek). `--engine inkscape` measures rendered ink boxes with Inkscape after calibrating the full page mapping (non-zero viewBox origin, letterboxing and `preserveAspectRatio` included) against a translated rectangle; rendered boxes are mapped back through the exact inverse matrix. Slow, about 10 s per file.
- Missing glyphs are reported honestly: when resolved fonts lack glyphs (`font_missing_glyphs` warning with a count), the checker re-measures affected `<text>` elements with Inkscape rendered boxes (`engine.rendered_fallback_texts`) instead of trusting advance-width estimates; if Inkscape is unavailable the engine is marked `complete: false` and dependent geometry errors are downgraded to warnings. `--engine approximate` never fixes and always reports `measurement_incomplete`.
- Path and arc bounding boxes are exact (vendored `svgelements`; `S/s`/`T/t` smooth commands are expanded to explicit curves first because of an upstream reflection bug). Every object is placed in final canvas units through the accumulated transform chain. Nested `<svg>` viewports establish their clip rectangle in the parent user space before the inner viewBox mapping; unsupported `preserveAspectRatio` values or `clipPathUnits` are reported as `unsupported_structure` and disable related auto-fixes instead of silently passing.
- `outside_canvas` uses the unclipped text box (a clip path cannot hide text that spills off the page). Text partially or fully hidden by an ancestor clip/viewport is reported separately as `clipped_text` (warning). Tolerance defaults to 0.6 mm and is recorded in the report.
- `data-container` is verified against an independent frame: an explicit `data-panel-frame` rect, a rect whose id contains "frame", or the container's shape bbox — the tested text never grows the container. Arrows check the tip against the target's real outline (circle/ellipse boundary, not the bounding-box corner); a tip deeply inside the target is a warning (`arrow_inside_target`).
- The report lists every exemption: `qa_ignores_active` names the objects, the codes skipped, whether the `data-qa-ignore` is local or inherited and from which ancestor. `unsupported_structure` lists what could not be modelled. `typography` reports the effective physical size of every text in points, split into body vs auxiliary, plus the vendored journal-minimum cross-check (`typography.journal_minimum_check`). Pass `--journal nature|science|cell|pnas|personal` to screen physical canvas width/height against dated publisher snapshots (`journal_check`) and emit `font_below_journal_min` / `journal_width_exceeded` / `journal_height_exceeded` findings (`--strict-journal` elevates font-size findings to errors). Pass `--check-palette` (with optional `--palette NAME`, default `personal`) to audit colours against the unified palette allow-list (`palette` block), and `--audit-accessibility` to run the vendored K-Dense WCAG 2.2 contrast + CIE L* grayscale separation screen (`accessibility` block).
- Findings carry `code`, `ids`, `severity`, `message`, positions in mm and a suggestion. Geometry codes: `text_overlap`, `outside_canvas`, `overflow`, `arrow_gap`, `shape_text_overlap`, `clipped_text`. Structure codes: `duplicate_id`, `no_text`, `invalid_viewbox`, `raster_image`, `script_element`, `external_link`, `unresolved_url_ref`. Review codes: `arrow_no_target`, `arrow_unresolved`, `arrow_unmeasured`, `arrow_inside_target`, `missing_container`, `missing_target`, `font_unresolved`, `font_missing_glyphs`, `measurement_incomplete`, `unsupported_structure`, `qa_ignores_active`, `off_palette`, `font_below_journal_min`, `journal_width_exceeded`, `journal_height_exceeded`, `low_contrast_color`.

## Authoring contract

Add these attributes while drawing so the checker can verify intent rather than guess:

| Attribute | On | Meaning |
| --- | --- | --- |
| `data-container="box"` | `<text>` | the label must stay inside object `box` (an independent frame, not the text itself) |
| `data-target="target"` | arrow group | the connector points at object `target` |
| `data-tip="x,y"` | arrow group | arrow tip in the group's own user space |
| `data-qa-arrow="1"` | arrow group | marks a connector even without `data-target` |
| `data-qa-ignore="text_overlap"` | any element | skip the listed codes for it and its children (intentional overlap; reported in `qa_ignores_active`) |
| `data-qa-lock="1"` | any object | automatic fixes must not move text into this region |

`Figure.arrow(...)` always writes `data-tip` and `data-qa-arrow` (plus `data-target` when you pass `target=`), so even a target-less arrow is listed for review (`arrow_no_target`, info). Raw `<line marker-end>` arrows written by hand without any of these attributes cannot be identified as arrows by the checker — either use `nature_svg.Figure.arrow` or add `data-tip`/`data-qa-arrow` yourself. The checker never snaps a connector to a nearby object.

## Repair loop

1. Read the findings. Confirm each one visually; an intentional overlap gets an explicit `data-qa-ignore`, never a silent pass.
2. Apply `--fix FIXED.svg` (a separate copy; the input is never modified). Fixes are transactional and conservative: a later plain `<text>` is moved by its own `x`/`y` only — ancestor transforms are never rewritten, so siblings and scaled groups keep their exact positions; each candidate move is re-checked against the full finding set (no new errors, no overlap with `data-qa-lock` regions, stays inside the canvas) and rolled back otherwise. A connector is extended along its own direction until the tip meets the target's exact boundary, with the arrowhead translated rigidly; multi-segment connectors, polylines/paths, child transforms or singular matrices are reported as "edit manually". When measurement is incomplete (`approximate` engine, missing glyphs without a renderer, unsupported text layout) no text-dependent fix is applied at all.
3. Never remove labels, hide data, shrink all text or change what an arrow means to silence a finding. Prefer spacing, wrapping and connector routing.
4. Re-run the checker on the fixed file (`report.after_fix` is already computed by `--fix` and the exit code reflects it), then render it (PNG and the actual PDF) and inspect dense regions. The checker does not judge scientific meaning or beauty.

## Limitations to state when relevant

Kerning is ignored (widths are slightly generous); `textLength`, `textPath`, vertical writing and `<use>` instancing are not measured (reported under `unsupported_structure` where detected). `<text>` with multiple `x`/`y` values or unsupported children is laid out approximately and flagged `measured_incomplete` (its geometry findings are downgraded). A `<tspan>` chain continues the parent anchor; only an explicit `x` on a tspan starts a new anchored chunk. Fonts present in the measurement environment may be substituted at export (for example DejaVu Sans is not installed on most Windows machines, so Inkscape renders Verdana); compare the PDF font list with the SVG font families before delivery.
