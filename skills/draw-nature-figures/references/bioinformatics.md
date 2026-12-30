# Bioinformatics visualization · R6

Use this module for **already computed** results. For raw counts or raw single-cell objects, establish a separate analysis plan first. Never invent coordinates, significance, independent replicates, pooled effects, sample sizes or units. Preserve the comparison direction, experimental unit (donor, not cell, when appropriate), dataset, contrast, correction family and analysis version in the figure or caption. Related subsets of a study are not independent replications.

## Run offline

Use Python 3.10+ with Matplotlib 3.6+, fonttools and preferably Inkscape. Hierarchical clustering also requires SciPy (tested with 1.17.0). From the skill directory run:

```sh
python -B scripts/bio_plot.py /path/layout.json --source "Study A, donors, case minus control" --out /path/fresh
```

For examples replace the source option with `--synthetic`. Provide one to eight panels. Paths are relative to the JSON. Use one or two columns (default two for multiple panels). An example layout:

```json
{"columns":1,"panels":[
  {"kind":"forest","file":"effects.csv","title":"Case minus control","unit":"Difference (95% CI)"},
  {"kind":"enrichment","file":"pathways.tsv","title":"Gene sets","alpha":0.05}
]}
```

Normalize copies to the **exact headers** below. Keep the original and a row mapping when subsetting or relabelling. Use UTF-8 CSV or tab-delimited TSV, one result per row. Strip surrounding spaces. Text IDs such as 001 and NA remain strings. Use concise unique labels. Missing required values, duplicate keys, extra columns, nonfinite numbers and invalid ranges block drawing. No automatic exclusions, aggregation or inference. Reuse one study order across panels. Unit defaults to unspecified when applicable.

| kind | Required columns | Meaning and options |
| --- | --- | --- |
| forest | label,effect,low,high | One estimate with supplied interval per label. Optional series column for multiple estimates. Indicate interval type and scale in unit. Linear axis. reference defaults to 0, set to 1 for untransformed ratios. |
| enrichment | label,nes,q | Signed normalized enrichment score, optional series column. Filled markers indicate q below alpha. Only use NES from a ranked analysis. Never relabel an over-representation ratio as NES. |
| evidence | gene,study,effect,q | Signs, never magnitude across incomparable scales. Grey arrows retain direction. Zero = exact zero. Blank numeric fields, NA or N/A = missing; ND = undetected. Both `effect` and `q` must be numeric or both missing/ND (one-sided missing rows are rejected with exit 2 so valid direction or significance is never hidden). Absent combinations are blank. Optional columns named set:Primary etc. must contain consistent 1/0 per gene in every row. |
| volcano | gene,log2fc,q | Horizontal threshold uses adjusted q. Color requires q below alpha and absolute log2fc strictly above fc_cutoff (default 0). Includes Up/Down/NS counts legend. Optional `label_genes` list and/or `top_n` (0–10 per side) draw deterministic non-overlapping gene labels with leader lines. Reported q=0 uses triangles one log unit above the highest finite point or threshold. Never substitute a new q. |
| umap | id,x,y,group | Supplied coordinates with equal axis scale. One unique cell ID per row. Supports up to 20 clusters via extended colorblind-aware categorical palettes. Optional `label_clusters: true` draws editable centroid labels. Qualify IDs by sample. No embedding or clustering. |
| umap_feature | id,x,y,value | Continuous feature expression overlaid on supplied UMAP coordinates (equal aspect). Optional `cmap` (`nature_seq` default, `nature_warm`, or standard Matplotlib colormap). State normalization in unit. |
| spatial | id,x,y,value | One registered section per panel. Equal aspect. Set `invert_y: true` for top-left pixel origins. Optional `cmap` and physical `scale_bar: {"length": 100, "unit": "µm"}` in data coordinates. State coordinate system in title or caption and signal in unit. No interpolation or histology overlay. |
| dot | gene,group,pct,mean | Single-cell summaries. Percent expressed 0–100 controls area. Mean controls color (`cmap` optional, default `viridis`), describe normalization in unit. A plus alone denotes 0%, blank means absent. |
| rank | label,score | Stable descending order of supplied scores including zero and ties. Use plot_data.py instead for clone counts and hit flags. |
| heatmap | feature,sample,value | Numeric rectangle, exactly one value per pair, all present. `cluster` = both (default), rows, columns or none. Average linkage of Euclidean distances on supplied values, no scaling. Use `center: 0` for signed effects. Optional `annotate: true` prints three significant digits. Optional `col_annotations` (relative CSV/TSV with `sample` + 1–3 tracks) adds ComplexHeatmap-style top sample annotation strips aligned with column clustering. |
| pca | id,group,pc1,pc2 | One row per unique sample. Optional variance = [48.2,23.7] gives percent variance explained, descending, sum ≤100. Omit if unknown. Axes preserve geometry. Legend counts rows per group. |
| gsea | rank,running_es,hit | Full upstream trace, ranks 1 to N in order and hit = 0/1. Optional fourth column `metric` adds the ranked-metric track below hit ticks. Optional upstream `nes` and `q` display summary text without recomputing. Mark first maximum absolute running ES. Never reconstruct from NES, q or leading edge. |
| upset | id,set:A,set:B | One row per member of the specified universe with two or more set: columns (replace A/B with set names). Require 0 or 1 for each. Optional `show_set_sizes: true` adds leftward horizontal set-size bars. Bars show **exact** combinations, totals include shared members. All-zero rows count outside. Missing membership is unknown, never 0. |
| network | source,target,r,q | Supply `layers: ["RNA","Protein"]` where `source` belongs to `layers[0]` and `target` belongs to `layers[1]`. Optional `layout: "circular"` (default `"bipartite"`). Undirected association, correlation in [-1,1], width increases with magnitude (quantitative legend included). By default, each unordered pair appears at most once (reversed `A→B` / `B→A` rejected) and node IDs must be disjoint between `source` and `target` (prefix same-name molecules across layers, e.g. `RNA:TP53` / `Prot:TP53`; only set `"shared_feature_ids": true` when paired cross-omics tables intentionally share bare feature symbols across both layers). No causal arrows. Include method, matched units and selection rule in caption. |
| communication | sender,receiver,ligand,receptor,score,q | A unique directed population pair and ligand/receptor per row. Nonnegative score controls area (with quantitative bubble-area size legend above panel). Filled below alpha, or set `color_by: "q"` for continuous `-log10 q` coloring with dark significant outline. Zero is a plus, absent is blank. State method and unit. Display inferred communication only. |

All q columns are adjusted probabilities in [0,1], never raw P. Strict q < alpha (default 0.05). Supply the correction method and family. Label and group order follows first appearance except rank. Limit categorical color keys to eight groups (UMAP supports up to 20). Match group order explicitly across panels. Colorbars are panel-specific. Do not infer comparable magnitudes from different colorbars.

## Review

Inspect figure.svg, figure.pdf and figure.png. SVG text is editable. Coordinate clouds above 2,000 rows rasterize only the points in vector outputs. The summary records this choice, full normalized rows, source lines (last line for multiline CSV), file hashes, actual parameters, unobserved combinations, warnings and a replay command. Keep summary.json private with the input. Review qa.json and the final-size render for clipping, collisions, color, unit, signs and thresholds. If dense, split panels or shorten labels. Exit 0 means automatic checks passed, 1 means draft, 2 indicates invalid input or execution failure. Never silently overwrite an output directory or present a draft as final.

## R6 examples and review

```json
{"columns":1,"panels":[
  {"kind":"heatmap","title":"Paired contrasts","file":"effects.tsv","unit":"log2 fold change","center":0,"cluster":"rows","annotate":true},
  {"kind":"upset","title":"Exclusive intersections","file":"sets.csv"}
]}
```

Do not cluster across incompatible units. Preserve ordered conditions by choosing rows only. Identical profiles can tie. Reproduce via the recorded orders and linkage matrices. Before reordering or filtering an upstream matrix, record the cohort and exclusions. Split dense panels, annotate only when legible. Verify intersections against the original universe. For directed communication keep reversed and autocrine pairs separate. A displayed network contains just the supplied edges. Do not read an absent edge as evidence of zero association. The threshold uses adjusted q, never raw p. Keep all unrequested analysis steps separate from visualization.
