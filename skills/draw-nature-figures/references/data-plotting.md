# Data plots that respect the experimental design

Use `scripts/plot_data.py` for measured tables. It profiles the table, names the roles (independent experiment, technical replicate, dose, response, subject, count, hit flag), recommends a chart with reasons and a *do-not* list, writes the derived plotting table and a processing log, then draws. Run `--suggest` when only the recommendation is wanted. Roles can be overridden with `--independent`, `--technical`, `--x`, `--y`, `--group`, `--subject`, `--count`, `--flag` whenever the column names are ambiguous; say so in the processing record.

## Decide from the design, not from the column types

1. State what the figure must let the reader check. The same table supports different figures depending on the claim.
2. Identify the unit of independence. Technical replicates (wells, repeated reads of one sample) are merged within each independent experiment before anything is drawn; independent experiments (runs, donors, animals) stay visible as separate lines or points. If the structure is unclear, ask instead of averaging everything.
3. Keep zeros, missing values and non-detects distinct: a zero dose is a control, a blank is missing, a zero count in a sequencing run is "not detected". Each gets its own treatment, never a silent drop or imputation.
4. Do not fit unless the task asks for a model. Dose-response lines connect observed points; they are not curves and yield no EC50 or Kd. Abundance never implies affinity or function.

## Executable methods in this version

**Dose–response with independent runs.** One line per experiment; colour and marker encode the sample, opacity encodes the run. Technical wells are averaged per run and single-well points are ringed. The 0 control sits in its own slot left of the log-scaled doses, separated by a dashed axis-break line and never connected to the log part. Axis label states the unit and "log scale; 0 = control". No fit.

**Paired before/after.** Slope chart: one line per subject with both values, including the unchanged subject as a flat line. A subject with one missing value is a single open point with "(post n/a)" in the legend and no connecting line. State that nothing was imputed.

**Ranked counts with ties and hits.** Horizontal bars sorted by count; equal counts share a rank label ("rank 3="). A hit flag colours the bar orange and adds "†" so colour is not the only cue. A zero count flagged as a hit is drawn as a hatched ND entry with "ND (0 reads)" and listed in the log.

Each figure carries a "Synthetic data" note when the table is simulated and a one-line statement of what was merged or omitted. Every figure is also checked with `qa_svg.py`; the result is stored in the summary JSON.

## Sizing, type and export

Decide the final width in millimetres first (`--width-mm`, default 90) and let the height follow. Base type is 8 pt, axis labels 8.5 pt, notes 7 pt at that width; if a figure needs more categories, split it rather than shrink. Text is written as real text (`svg.fonttype = none`) and the PDF embeds TrueType subsets (`pdf.fonttype = 42`), so labels stay editable and extractable. Palette: blue `#527FA2`, purple `#7C6BA3`, teal `#58948D`, orange `#C99455` for emphasis only. `--lang zh` adds a CJK fallback family for Chinese labels; check the rendered glyphs.

Outputs per run: `NAME.svg`, `NAME.pdf`, `NAME.png`, `NAME_plot_table.csv` (exactly what was drawn) and `NAME_summary.json` (profile, suggestion, log, verification numbers, self-check). Keep the summary with the figure; it is the provenance record.
