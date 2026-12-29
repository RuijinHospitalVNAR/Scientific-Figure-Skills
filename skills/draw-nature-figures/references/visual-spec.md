# Approved visual specification

## Palette

Use these as defaults, not as a reason to overcolor the diagram. Select two or three main colors and one accent as needed.

| Role | Stroke/text | Pale fill |
| --- | --- | --- |
| Main text | `#223245` | white |
| Secondary text | `#657487` | white |
| Blue | `#527FA2` | `#DCE7EF` |
| Purple | `#7C6BA3` | `#E8E2F0` |
| Teal | `#58948D` | `#D9EBE6` |
| Warm orange | `#C99455` | `#F2E5D6` |
| Divider/border | `#D8DFE7` | white |
| Neutral | `#A4AFBB` | `#F7F9FB` |
| Membrane lipid | `#A7BAC8` | white |

Keep dark text readable on a white canvas. Do not use pale fills for small text. Use label, position, shape or line pattern in addition to color when distinguishing classes matters.

## Geometry and texture

- Use generous outer margins and equal gutters. Align headings, objects and text baselines to a small set of guides.
- Use lightly rounded outline cards only when grouping improves the story. Keep molecular scenes free of an unnecessary box grid.
- At a 1600-unit-wide canvas, start with 1.5–2-unit object outlines, 2–2.5-unit connectors and modest corner radii. Scale strokes proportionally when changing the logical canvas size.
- Build subtle texture from ribbon contour lines, restrained mesh, pale colored lobes and overlapping biological components. Avoid 3D bevels, specular highlights, strong blur and neon glow.
- Give a new diagram enough room for its labels; do not reserve giant spaces for arbitrary icons.
- Use solid arrows for actual workflow or established relationships. Use dashed arrows for optional exploration, feedback or hypotheses only when their meaning is explicit in nearby labels.
- Route arrows around labels and scientific objects. Keep arrowheads small but visible, end them at their intended target, and avoid lines that accidentally imply additional interactions.

## Typography and scale

- Prefer Arial/Helvetica or a metrically compatible installed sans-serif. Choose an installed CJK sans-serif when Chinese labels are requested and verify the rendered glyphs.
- Start with a title around 40–48 units, panel titles 26–31 units and labels 22–26 units on a 1600-unit-wide canvas. Adapt to final physical size instead of blindly copying these values.
- Set titles and primary labels to 600–700 weight. Keep secondary details concise and visibly subordinate.
- Plan readable type at the intended publication/display width. Use roughly 8–10 pt or larger as a practical body-label target, not a claimed publisher requirement. If a figure cannot retain readable labels, simplify or split it.
- Inspect the exported preview at its expected displayed width and about 50% of authoring size. Fix weak hierarchy and crowding before increasing export resolution; resolution cannot repair tiny typography.
- Preserve scientific symbols, Greek letters and subscripts. Use real editable Unicode text or text spans, then verify PDF font coverage.

## Approved layout behavior

Use the reference asset for stroke softness, colors, spacing and restrained molecular cartoons. Its five-stage pipeline, MC4R case study, numbers and molecule arrangement are project-specific.

For a new workflow, usually show three to six main transformations. Combine supporting checks when they do not need equal visual weight. Keep optional analyses on a side branch. Label count funnels as a particular batch or campaign when counts do not describe the full program.

For a mechanism, prioritize one coherent scene with correct topology and a small number of callouts. For a graphical abstract, compress the main scientific claim into input, mechanism and outcome; omit implementation details that do not change interpretation.

For algorithm names, use a clear name and one short description by default. Do not equate a protein cartoon with an algorithm, use invented logos, or fill space with unspecified neural-network nodes. If a method-specific process is requested, show its supported inputs and transformations and explain any necessary symbols.

## Edit behavior

Treat user-approved style as a constraint. Apply narrow edits to colors, labels, topology or a selected panel. Retain source IDs and real text when practical. Keep the current source of truth and preserve the existing deliverable identity when updating a file.

## Journal planning presets (`scripts/journal_presets.py`)

When preparing figures for a specific venue, use `--journal` on `bio_plot.py`, `plot_data.py`, `compose_svg.py`, `qa_svg.py` or `Figure.from_journal(...)` in `nature_svg.py`. Widths and typography targets come from dated planning snapshots (vendored K-Dense `publisher_profiles.json` + Research Skills `validate_fonts.py`) and do **not** certify submission compliance — verify the target journal's current instructions before final upload.

| Preset | Single / 1.5 / Full width (mm) | Panel labels | Min font check | Default palette |
| --- | --- | --- | --- | --- |
| `personal` (default) | 90 / 135 / 180.34 | `a, b, c` (lower bold) | 5 pt | `personal` |
| `nature` | 89 / 120–136 / 183 (max H 247) | `a, b, c` (8 pt lower bold) | 5 pt | `personal` |
| `science` | 57 / 121 / 184 | `A, B, C` (upper bold) | 6 pt | `okabe_ito_on_white` |
| `cell` | 85 / 114 / 174 (rec max H 200) | `A, B, C` (upper bold) | 6 pt | `tol_muted` |
| `pnas` | 87 / 114 / 178 (max H 228.6) | `a, b, c` (lower bold) | 6 pt | `okabe_ito_on_white` |

Run `python scripts/journal_presets.py --audit-palette <name>` or `qa_svg.py --audit-accessibility` to inspect WCAG 2.2 background contrast and CIE L* grayscale separation; always pair color with markers, line styles or direct labels.
