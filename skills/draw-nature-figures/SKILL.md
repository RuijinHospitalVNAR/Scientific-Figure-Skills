---
name: draw-nature-figures
description: Draw Nature/Science/Cell-inspired Schemes, mechanisms, graphical abstracts, workflows and biomedical figures, editable SVG/PDF, and statistical plots (dose-response, paired data, ranked counts, group comparison box/violin/bar, Kaplan-Meier survival with risk table, longitudinal time-course, correlation scatter, ROC curves). Plot precomputed bioinformatics results (生信可视化, forest plots, GSEA NES, evidence matrices, annotated volcano plots, 20-cluster UMAP & FeaturePlot, single-cell dot plots, spatial maps with scale bar, candidate rankings, sample-annotated clustered heatmaps, PCA scores, GSEA running ES + metric track, UpSet with set sizes, bipartite/circular multi-omics networks and cell communication). Compose multi-panel 1D/2D/asymmetric figures including optional raster microscopy/blot panels with vector scale bars. Use when the user asks for Nature/Science/Cell 风格科研绘图, 科研示意图, Scheme 图, 机制图, graphic abstract, 多面板组图, or this user's established low-saturation vector style, or asks to draw/plot/select a figure from a CSV table with an explicit figure goal. Use dedicated tools for upstream analyses. Do not trigger for pure translation, plain statistics without a figure, label-only edits to non-figure files, or questions that only mention data in passing.
---

# Nature-inspired scientific figures

Reproduce the user's approved visual language: white space, muted blue/purple/teal, restrained warm-orange accents, delicate outlines, pale fills and prominent typography. Treat “Nature-inspired” as an aesthetic direction; do not imply publisher endorsement or compliance with journal specifications that have not been checked.

Read [visual-spec.md](references/visual-spec.md) before authoring. Use [scientific-grammar.md](references/scientific-grammar.md) when drawing molecular mechanisms, interfaces, screening stages or energy diagrams. Inspect `assets/style-reference.png` for the approved appearance; consult the matching SVG for editable shapes. Reuse appearance only, never its project-specific names, thresholds, counts or conclusions.

## Route the request

| The user provides | Do this | Read |
| --- | --- | --- |
| A mechanism, pipeline or story to explain | Draw with `scripts/nature_svg.py` (`Figure.from_journal(...)` for journal width); text-first model boxes; one schematic landscape at most | visual-spec, scientific-grammar |
| Precomputed bioinformatics results, gene sets or supplied single-cell/spatial coordinates | Use `scripts/bio_plot.py` (15 panel kinds incl. `umap_feature`, volcano labels, heatmap `col_annotations`, circular network). Verify the contrast, independent unit, q family and coordinate conventions. Never infer an analysis from a plot. | [bioinformatics.md](references/bioinformatics.md) |
| A measured table (CSV) and an explicit figure goal (dose-response, paired, ranked counts, or wet-lab/clinical `group-comparison`, `survival`, `time-course`, `correlation`, `roc`) | `scripts/plot_data.py` (`--suggest` first when only advice is wanted; `--task <kind>` for clinical/wet-lab plots via `scripts/plot_clinical.py`) | [data-plotting.md](references/data-plotting.md) |
| An existing figure plus a local instruction | `scripts/edit_svg.py` for the change, then QA; lock untouched groups | [qa.md](references/qa.md) |
| Several panels to combine (single-row, 2D `--grid ROWS COLS`, asymmetric spanning `--layout JSON`, or microscopy/blot raster panels with vector scale bars) | `scripts/compose_svg.py` at a fixed physical width | [composition.md](references/composition.md) |
| Translation only, statistics without a figure, editing labels in a non-figure file, or data mentioned in passing | Answer without drawing; no figure is produced | — |

Routine layout, spacing, font and colour choices are resolved autonomously; ask only when missing information would change the scientific meaning.

## Establish content before drawing

1. Read the user's current source and current editable figure when provided. Reuse visible conversation context; retrieve missing prior context only if it changes the figure.
2. Reduce the story to inputs, transformations, outputs, evidence and feedback. Keep a small internal content map linking each label, arrow and quantitative claim to its source.
3. Separate computational hypotheses from measured biology. Preserve the user's stated uncertainty and the status of optional analyses. Do not promote a confidence score or attractive structure into evidence of activity.
4. Choose a reading direction and a practical final size. Use a compact horizontal flow for a short pipeline, a central scene for a mechanism, or a few distinct panels for a graphical abstract. Do not force every task into the five-column reference layout.
5. For data, identify the unit of independence before choosing the chart: technical replicates are merged within an experiment, independent experiments stay visible, and missing values or non-detects are never imputed or hidden.

## Apply the approved visual language

- Use a white canvas by default. Use transparency when requested; avoid tinted page backgrounds and unnecessary panel fills.
- Keep muted blue, purple and teal as the main palette. Reserve warm orange for a selected feature, a distinct comparison, an active path or emphasis. Give colors stable meanings within each figure and across its panels.
- Use thin, consistent outlines and pale fills to suggest depth. Prefer modest overlap and contour detail over gradients, heavy shadows, glow or photorealistic rendering.
- Use large, bold or semibold sans-serif titles and clear labels. Keep text editable. Check the intended reduction size; shorten labels or simplify the layout before shrinking type.
- Draw meaningful scientific objects. Match labels to visible geometry, keep related components consistent, and use a sparse set of clearly routed arrows. Declare each connector's target (`Figure.arrow(..., target=...)`) so the checker can verify it.
- Make algorithm/model boxes **text-first by default**: model name plus one short purpose. Omit decorative molecular icons, card stacks, neural networks or repeated generic model illustrations. Add a model-process drawing only when the user requests it and its operations are supported by the source.
- Use one complete, clearly labeled schematic energy landscape when it explains the energy-refinement stage, drawn as an optional branch. Avoid repeated miniature U-shaped wells for adjacent tool names. Distinguish illustrative terrain from a computed energy surface.
- Preserve accepted styling during edits and change the requested region. Do not redesign other panels or replace approved scientific drawings merely to introduce variety.

## Author editable artwork

Prefer native SVG primitives, paths, groups and real `<text>` elements for precise diagrams. Use the bundled `scripts/nature_svg.py` (with `Figure.from_journal(...)`, `curved_arrow`, `orthogonal_arrow`, `inhibitory_arrow`, `badge`, `callout`, `multiline_text`, `card`, `energy_landscape`) together with the 16 reusable biomedical primitives in `scripts/bio_primitives.py` (accessed via `fig.bio.<component>(...)` — run `python -B scripts/bio_primitives.py --list` to inspect `lipid_bilayer`, `gpcr_7tm`, `nanobody`, `antibody_igg`, `g_protein_trimer`, `receptor_rtk`, `cell`, `vesicle`, `protein_complex`, `dna_helix`, `rna_strand`, `gene_locus`, `multiwell_plate`, `funnel_counts`, `checklist`, `schematic_curve_box`). Extend the geometry to suit the scientific story; do not treat any helper as a fixed template.

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(SKILL_DIR) / "scripts"))
from nature_svg import Figure, COLORS

fig = Figure.from_journal("Research scheme", journal="nature", column="full", aspect=0.56)
fig.text(60, 80, "Research scheme", size=44, weight=700)
fig.card(60, 160, 440, 580, "1", "Generate", "Supported inputs", color="blue")   # group id "panel-1"
fig.text(80, 320, "Output: candidate sequences", size=22)
fig.card(590, 160, 440, 580, "2", "Assess", "Complex prediction", color="teal")  # group id "panel-2"
gpcr = fig.bio.gpcr_7tm(700, 420, width=210, height=144, highlight_tm=6)         # 7TM schematic + anchors
fig.bio.nanobody(gpcr["pocket"][0], gpcr["pocket"][1] - 42, orientation="down")  # single Ig domain
fig.arrow(500, 270, 590, 270, target="panel-2", name="arrow-1-2")                # tip verified against panel-2
# Add source-grounded steps, scientific objects and connectors.
svg_path = fig.save(Path(OUTPUT_DIR) / "research_scheme.svg")
fig.export(svg_path, formats=("pdf", "png"), png_width=2400)
```

Set `SKILL_DIR` to this installed skill's actual directory and `OUTPUT_DIR` to the current task's output directory; do not retain paths from another task. Read the helper's module docstring for the complete small API. It requires only Python's standard library for SVG generation and Inkscape for PDF/PNG export; the helper probes PATH and common install locations for Inkscape. Explain an unavailable export rather than substituting a raster PDF for editable vectors.

For a measured table:

```python
# CLI: python scripts/plot_data.py binding.csv --suggest
#      python scripts/plot_data.py binding.csv --out OUT --name D1 --width-mm 90
```

Review the recommendation and the processing log before accepting the figure; the log is the provenance record (what was merged, what was missing, what was not detected).

Use image generation for requested illustrative raster assets where appropriate, not for exact molecular topology, labels, numeric plots or an entire editable diagram. Keep labels and arrows as vector overlays. Use measured molecular coordinates and scientific visualization software when actual structures are supplied.

## Check and deliver

1. Run `python scripts/qa_svg.py OUTPUT.svg --json` on every SVG, including plots and composites. When targeting a specific venue, pass `--journal nature|science|cell|pnas` (and optionally `--check-palette --audit-accessibility`) to check minimum physical font sizes, canvas width/height snapshots and WCAG/grayscale contrast; use `scripts/journal_presets.py --list` to inspect available journal and palette presets. Fix `duplicate_id`, `no_text`, unintended `raster_image`, and the geometry codes `text_overlap`, `outside_canvas`, `overflow`, `arrow_gap`. Use `--fix` for the deterministic spacing and connector cases, then re-run. Mark intentional overlaps with `data-qa-ignore` rather than ignoring a finding. `check_svg.py` remains the quick structural check. See [qa.md](references/qa.md).
2. Render the final SVG and inspect the full composition and dense regions. Inspect the actual PDF rendering too when delivering PDF: confirm text remains selectable, fonts display correctly, the page size matches the requested width, and no image has replaced the vector artwork.
3. Check scientific reading order, arrow directions, complex topology, visible interface relationships, correct units, and labels at the intended scale. Label all hypothetical curves and landscapes as schematic. For data figures, re-read the processing log against the table.
4. Deliver editable SVG, vector PDF and a high-resolution PNG preview unless the user requests another set. Do not claim editability for rasterized text or unverified Illustrator import. Keep source-generating code only when useful to the task.
5. Save user-facing artifacts through the Library workflow and replace existing Library identities when editing. Keep internal previews and QA scratch files transient. Do not save this installed skill separately as an ordinary Library artifact.
6. State the completed change briefly, show the preview, and link the requested files. Do not expose internal rendering commands or unrelated implementation details.
