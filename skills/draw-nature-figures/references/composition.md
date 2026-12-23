# Multi-panel figures (`scripts/compose_svg.py`)

Compose existing editable panels instead of redrawing them: `python scripts/compose_svg.py --panels a.svg b.svg --labels a b --width-mm 180 --out OUT --name M1`. Each panel keeps its own viewBox and aspect ratio, is embedded as a nested `<svg>` at a computed millimetre position, and has every id and every `url(#id)`, `href` and CSS `#id` reference rewritten with its label as prefix, so two panels that both define `clip`, `plot` and `tag` no longer collide. Inputs are never modified.

## Layout

- Fix the physical width first (`--width-mm`); margins and gutter are in millimetres. `--equal-height` gives every panel the same height and derives widths from the aspect ratios (use for a schematic beside a data plot); otherwise `--relative-widths` splits the available width and heights follow the aspect ratios.
- Panel letters are Arial Bold, top-left of each panel; optional `--titles` add a muted title next to the letter. A panel that already carries a large internal title should be regenerated without it, or the composed figure shows the title twice.
- Design a schematic panel at its final printed size. A 1000-unit canvas squeezed into 80 mm turns 20-unit labels into 5 pt type; reduce the canvas (fewer, larger elements) rather than accepting unreadable labels.

## Safety and editability

Panels are accepted only as static SVG with local references: `<script>`, event handler attributes, `<foreignObject>`, CSS `@import`, non-local `url(...)`, animation elements and external/data-non-image `href` are refused before any renderer runs. The composite is pure vector with real text; PDF is exported through Inkscape (`nature_svg.Figure.export`) and the PNG preview is rendered at the requested pixel width.

## Verify before delivery

`NAME_compose.json` records the layout and a verification block: duplicate ids and unresolved references (must be empty), the PDF page size in mm (compare with the requested width), whether panel texts and labels are extractable, the embedded font list, the number of raster images (0 for vector panels) and colour presence in the PNG. Run `qa_svg.py` on the composite as well; its `duplicate_id` and `unresolved_url_ref` codes catch what composition most often breaks.

Local edits stay local: change one panel with `edit_svg.py`, recompose, and confirm the other panel's subtree is canonically unchanged. What has been verified for composites: SVG grouping and panel nesting, PDF text extractability, zero raster objects and colour presence. How nested `<svg>` panels behave when imported into Illustrator is **not verified** — treat editor compatibility as untested until checked on a real installation; fonts referenced by the panels must be installed on the editing machine.
