# Multi-panel figures (`scripts/compose_svg.py`)

Compose existing editable panels instead of redrawing them: `python scripts/compose_svg.py --panels a.svg b.svg --labels a b --width-mm 180 --out OUT --name M1`. Each panel keeps its own viewBox and aspect ratio, is embedded as a nested `<svg>` at a computed millimetre position, and has every id and every `url(#id)`, `href` and CSS `#id` reference rewritten with its label as prefix, so two panels that both define `clip`, `plot` and `tag` no longer collide. Inputs are never modified.

## Layout

- Fix the physical width first (`--width-mm`, or `--journal nature|science|cell|pnas --column full`); margins and gutter are in millimetres. `--equal-height` gives every panel the same height and derives widths from the aspect ratios (use for a schematic beside a data plot); otherwise `--relative-widths` splits the available width and heights follow the aspect ratios.
- **Regular 2D grids (`--grid ROWS COLS`)**: arrange `--panels` left-to-right, top-to-bottom across `ROWS × COLS` with aligned column widths (optional `--relative-widths` supplies `COLS` column weights and `--row-gutter-mm` controls vertical spacing).
- **Asymmetric spanning layouts (`--layout layout.json`)**: declare a 2D key matrix `grid` (e.g. `[["a","b"],["a","c"],["d","d"]]`) plus `panels`, optional `col_weights` / `row_weights`, and optional `journal` / `column`. Non-rectangular or disjoint spans (such as L-shapes) are refused with exit 2.
- **Raster microscopy / blot panels inside `--layout`**: set `"type": "image"` (PNG/JPEG/TIFF/WEBP) to embed a local raster image as base64 `<image>` inside a nested `<svg>` with editable **vector** overlays: `scale_bar` (`{"fraction": 0.2, "label": "50 µm", "color": "#FFFFFF"}`), `channels` (`[{"text": "DAPI", "color": "#56B4E9"}, ...]`), and `kda_markers` (`[{"y_frac": 0.3, "label": "70 kDa"}, ...]`). When raster panels are intentionally included, pass `--allow-raster` to `qa_svg.py`.
- Panel letters are Arial Bold, top-left of each panel (case follows `--journal`: `a, b` for Nature, `A, B` for Science/Cell/PNAS); optional `--titles` add a muted title next to the letter. A panel that already carries a large internal title should be regenerated without it, or the composed figure shows the title twice.
- Design a schematic panel at its final printed size. A 1000-unit canvas squeezed into 80 mm turns 20-unit labels into 5 pt type; reduce the canvas (fewer, larger elements) rather than accepting unreadable labels.

## Safety and editability

Panels are accepted only as static SVG with local references (plus explicitly declared local `type: "image"` panels in `--layout`): `<script>`, event handler attributes, `<foreignObject>`, CSS `@import`, non-local `url(...)`, animation elements and external/data-non-image `href` are refused before any renderer runs. Inputs (SVG, raster images, layout JSON) are hashed at read time, protected against output-path collisions, and verified byte-identical after writing. PDF is exported through Inkscape (`nature_svg.Figure.export`) and the PNG preview is rendered at the requested pixel width.

## Verify before delivery

`NAME_compose.json` records the layout (including `grid_span`, `col_widths_mm`, `row_heights_mm`, `raster_panels` for 2D modes) and a verification block: duplicate ids and unresolved references (must be empty), the PDF page size in mm (compare with the requested width), whether panel texts and labels are extractable, the embedded font list, the number of raster images (0 for pure vector panels) and colour presence in the PNG. Run `qa_svg.py` on the composite as well (`--allow-raster` when raster image panels are intentionally embedded); its `duplicate_id` and `unresolved_url_ref` codes catch what composition most often breaks.

Local edits stay local: change one panel with `edit_svg.py`, recompose, and confirm the other panel's subtree is canonically unchanged. What has been verified for composites: SVG grouping and panel nesting, 2D grid / spanning geometry, vector overlays on raster panels, PDF text extractability, zero unintended raster objects and colour presence. How nested `<svg>` panels behave when imported into Illustrator is **not verified** — treat editor compatibility as untested until checked on a real installation; fonts referenced by the panels must be installed on the editing machine.
