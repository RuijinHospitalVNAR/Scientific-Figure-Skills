# Data plots that respect the experimental design

Use `scripts/plot_data.py` for measured tables. It profiles the table, names the roles (independent experiment, technical replicate, dose, response, subject, count, hit flag), recommends a chart with reasons and a *do-not* list, writes the derived plotting table and a processing log, then draws. Run `--suggest` when only the recommendation is wanted. Roles can be overridden with `--independent`, `--technical`, `--x`, `--y`, `--group`, `--subject`, `--count`, `--flag` whenever the column names are ambiguous; say so in the processing record.

## Decide from the design, not from the column types

1. State what the figure must let the reader check. The same table supports different figures depending on the claim.
2. Identify the unit of independence. Technical replicates (wells, repeated reads of one sample) are merged within each independent experiment before anything is drawn; independent experiments (runs, donors, animals) stay visible as separate lines or points. If the structure is unclear, ask instead of averaging everything.
3. Keep zeros, missing values and non-detects distinct: a zero dose is a control, a blank is missing, a zero count in a sequencing run is "not detected". Each gets its own treatment, never a silent drop or imputation.
4. Do not fit unless the task asks for a model. Dose-response lines connect observed points; they are not curves and yield no EC50 or Kd. Abundance never implies affinity or function.

## Executable methods in this version

**Dose–response with independent runs.** One line per experiment; colour and marker encode the sample, line style and opacity encode the run (styles cycle, so any number of runs works). Points and lines sit at the true log10(dose) — nothing is dodged. Technical wells are averaged per run and single-well points are ringed. The 0 control sits in its own slot left of the log-scaled doses, separated by a dashed axis-break line, never connected to the log part; with several groups its points are offset only inside that slot. A missing dose level breaks the line (no connection across the gap). The x label states the dose unit from the column name (`--dose-unit` overrides) and "log scale"; the y unit is shown only when given (`--unit`) or parsed from the column — never invented. No fit.

**Paired before/after.** Slope chart: one line per subject with both values, including the unchanged subject as a flat line. A subject with one missing value is a single open point at the measured side with no connecting line; a subject missing both is omitted and listed. The unit is shown only when defined (`--unit`, e.g. `a.u.` only for arbitrary units); otherwise the axis says "unit not specified". Pre/post unit mismatches require confirmation. State that nothing was imputed.

**Ranked counts with ties and hits.** Horizontal bars sorted by count; equal counts share a rank label ("rank 3="). Hit flags are parsed explicitly: true/yes/1 highlight the bar orange with "†", false/no/negative show as not-hit, unknown values are never highlighted and are listed in the log. Without a flag column there is no hit legend. A zero count is "not detected": a hatched placeholder with an x at 0, no rank, never given a bar. Long lists split into side-by-side panels of at most 24 entries.

**Clinical & wet-lab statistical charts (`scripts/plot_clinical.py`, routed via `plot_data.py --task <kind>`).** All five chart types inherit the same design-aware provenance, input-file overwrite protection, `_plot_table.csv` / `_summary.json` outputs, `--journal` presets and `qa_svg.py` self-check:
- `group-comparison`: `--style box|violin|bar` with mandatory individual independent observations overlaid (deterministic symmetric spread, no RNG). When `--technical` is supplied, technical replicates are averaged within each `--independent` unit before plotting. No unsolicited p-values: pass upstream `--bracket A:B:LABEL` or explicit `--stat mann-whitney|welch` (two-sided, Holm-Bonferroni adjusted when comparing >2 pairs).
- `survival`: exact Kaplan–Meier curves, censoring ticks (`|`), optional Greenwood log-log 95% CI bands (`--no-ci` disables), aligned `Number at risk` table, and optional explicit `--logrank` (exact Mantel–Cox test) or upstream `--stat-note`. Rejects negative times or unrecognised event codes with exit 2.
- `time-course`: longitudinal mean ± SD/SEM or median/IQR (`--error sd|sem|iqr`) with faint individual subject trajectories (`--hide-individuals` disables), explicit gap breaks for missing time points, and per-time sample counts.
- `correlation`: bivariate scatter of observed `(x, y)` pairs with no unsolicited fit; pass explicit `--trend pearson|spearman|linear` when a correlation/OLS line is requested.
- `roc`: ROC curves with exact trapezoidal AUC from raw `--label`/`--score` (or precomputed `fpr`/`tpr`), equal aspect ratio and diagonal chance reference; rejects single-class inputs with exit 2.

**Provenance.** The data source is stated only from explicit input: `--synthetic` prints "Synthetic data", `--source TEXT` prints "Data source: TEXT"; otherwise the figure says "Data source: not specified." — nothing is invented. The summary JSON records the input SHA-256, row count, exclusions with source-row numbers, the exact arguments and a runnable `reproduce` command. Every figure is also checked with `qa_svg.py`; a failed self-check keeps the outputs as a draft marked `draft_qa_failed` and the process exits 1 (exit 2 when the data itself cannot be processed).

## Sizing, type and export

Decide the final width in millimetres first (`--width-mm`, or `--journal nature|science|cell|pnas --column single|one-and-half|full`, default 90 mm) and let the height follow. Base type is 8 pt, axis labels 8.5 pt, notes 7 pt at that width; if a figure needs more categories, split it rather than shrink. Text is written as real text (`svg.fonttype = none`) and the PDF embeds TrueType subsets (`pdf.fonttype = 42`), so labels stay editable and extractable. Palette defaults to personal blue `#527FA2`, purple `#7C6BA3`, teal `#58948D`, orange `#C99455` (overridable via `--palette` / `--journal`). `--lang zh` adds a CJK fallback family for Chinese labels; check the rendered glyphs.

Outputs per run: `NAME.svg`, `NAME.pdf`, `NAME.png`, `NAME_plot_table.csv` (exactly what was drawn, with source-row indices per point) and `NAME_summary.json` (profile, suggestion, log, exclusions, verification numbers, self-check). Keep the summary with the figure; it is the provenance record.
