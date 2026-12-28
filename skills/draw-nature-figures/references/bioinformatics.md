# Bioinformatics visualization · R5

Use this module for **already computed** results. For raw counts or raw single-cell objects, establish a separate analysis plan first. Never invent coordinates, significance, independent replicates, pooled effects, sample sizes or units. Preserve the comparison direction, experimental unit (donor, not cell, when appropriate), dataset, contrast, correction family and analysis version in the figure or caption. Related subsets of a study are not independent replications.

## Run offline

Use Python 3.10+ with Matplotlib 3.6+, fonttools and preferably Inkscape. From the skill directory run:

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
| evidence | gene,study,effect,q | Signs, never magnitude across incomparable scales. Grey arrows retain direction. Zero = exact zero. Blank numeric fields, NA or N/A = missing. ND = undetected. Absent combinations are blank. Optional columns named set:Primary etc. must contain consistent 1/0 per gene in every row. |
| volcano | gene,log2fc,q | Horizontal threshold uses adjusted q. Color requires q below alpha and absolute log2fc strictly above fc_cutoff (default 0). Reported q=0 uses triangles one log unit above the highest finite point or threshold. Never substitute a new q. |
| umap | id,x,y,group | Supplied coordinates with equal axis scale. One unique cell ID per row. Qualify IDs by sample. No embedding or clustering. |
| spatial | id,x,y,value | One registered section per panel. Equal aspect. Set invert_y to true for top-left pixel origins. State coordinate system in title or caption and signal in unit. No interpolation or histology overlay. |
| dot | gene,group,pct,mean | Single-cell summaries. Percent expressed 0–100 controls area. Mean controls color, describe normalization in unit. A plus alone denotes 0%, blank means absent. |
| rank | label,score | Stable descending order of supplied scores including zero and ties. Use plot_data.py instead for clone counts and hit flags. |

All q columns are adjusted probabilities in [0,1], never raw P. Strict q < alpha (default 0.05). Supply the correction method and family. Label and group order follows first appearance except rank. Limit categorical color keys to eight groups. Match group order explicitly across panels. Colorbars are panel-specific. Do not infer comparable magnitudes from different colorbars.

## Review

Inspect figure.svg, figure.pdf and figure.png. SVG text is editable. Coordinate clouds above 2,000 rows rasterize only the points in vector outputs. The summary records this choice, full normalized rows, source lines (last line for multiline CSV), file hashes, actual parameters, unobserved combinations, warnings and a replay command. Keep summary.json private with the input. Review qa.json and the final-size render for clipping, collisions, color, unit, signs and thresholds. If dense, split panels or shorten labels. Exit 0 means automatic checks passed, 1 means draft, 2 indicates invalid input or execution failure. Never silently overwrite an output directory or present a draft as final.
