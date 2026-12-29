# Scientific diagram grammar

## Evidence and data

- Separate design generation, structure assessment, energy evaluation and functional measurement. A high prediction confidence score is not measured affinity, activity or efficacy.
- Trace numerical labels, thresholds, candidate counts and uncertainty to the user's source. Omit unsupported numbers. Do not transfer values or model names from the visual reference.
- Keep scores with different meanings or units distinct. Do not present MM/GBSA and a force-field score as one calibrated free-energy scale without evidence.
- Label illustrative dose-response curves, energy terrains and hypothetical conformations as schematic. Use real plotting tools and supplied data for quantitative plots; show units and uncertainty appropriate to the measurements.
- Avoid equating absence of activation with antagonism. A figure assigning antagonism needs appropriate supporting testing or must retain the source's unresolved grouping.

## Molecular objects

- Draw a GPCR with seven transmembrane helices when using a GPCR cartoon. Show extracellular and intracellular orientation consistently. Do not infer an active TM6 displacement from a high complex confidence score alone.
- Show a VHH or VNAR as a single immunoglobulin-like domain with a recognizable beta-rich fold and binding loop, not a full Y-shaped antibody. Use supplied coordinates for structural accuracy when available.
- Show Gs as Gαs, Gβ and Gγ with appropriate labels and a plausible cytoplasmic location. Distinguish a predicted assembly from demonstrated coupling.
- Draw membranes as restrained phospholipid head groups with paired tails and consistent scale. Avoid a fluorescent strip or an opaque band obscuring the receptor.
- Show antigen–antibody interfaces with molecular surface or backbone context, side-chain/atom sticks and dashed interaction indicators when that view is requested. Derive residue names, salt bridges, distances and hydrogen bonds from actual evidence; do not invent them to make the interface look detailed.
- Label generic cartoons as schematic and keep real structural models visually distinct from explanatory cartoons.

## Pipelines and model names

- Use model name plus short purpose as the default. Keep all names readable without a custom icon.
- Do not invent internal architectures to differentiate neighboring algorithms. Show specific inputs, constrained generation, template selection or iteration only when supported by the supplied description.
- Draw optional analyses as optional. Do not turn exploratory ablation into a mandatory rejection gate. Preserve a stated one-sided interpretation, such as a negative result being inconclusive.
- Place knowledge/data sources next to the modules they actually train or inform, and connect to each supported recipient. Do not route training knowledge as an unexplained processing step.
- Label feedback with its actual destination and purpose. Experimental feedback should recalibrate the appropriate decision/model step, not imply that an experiment retrospectively proves every upstream prediction.

## Energy scenes

Use one complete multi-basin landscape when a generic energy-refinement illustration is helpful. Show axes or a concise coordinate label, a clearly marked illustrative descent path if useful, and the word “schematic.” Place related software names together under the terrain rather than duplicating tiny wells.

Use a computed surface, structural relaxation trajectory or energy distribution only when the corresponding data are supplied. A smooth illustrative terrain does not establish physical free-energy barriers, thermodynamic stability or calibrated binding affinity.

## Reusable biomedical primitives (`scripts/bio_primitives.py`)

When authoring editable vector schematics with `scripts/nature_svg.py`, prefer the zero-dependency procedural components in `scripts/bio_primitives.py` (accessed via `fig.bio.<component>(...)` or `python -B scripts/bio_primitives.py --list`) so molecular topology stays consistent with the rules above:
- **Membranes & cells**: `lipid_bilayer` (supports transmembrane `gap` cutouts & polarity labels), `cell`, `vesicle`.
- **Proteins & immunoglobulins**: `gpcr_7tm` (always 7 TM helices + ECL/ICL loops + optional `highlight_tm`), `nanobody` (single Ig-like VHH/VNAR domain + CDR3 loop, never Y-shaped), `antibody_igg` (full Y-shaped IgG with heavy/light Fab arms), `g_protein_trimer` (`Gα`, `Gβ` 7-blade rosette, `Gγ` ribbon), `receptor_rtk` (monomer/dimer + optional `P` badges), `protein_complex` (edge-to-edge dashed schematic contacts).
- **Nucleic acids & loci**: `dna_helix`, `rna_strand`, `gene_locus`.
- **Assays & workflow**: `multiwell_plate`, `funnel_counts`, `checklist`, `schematic_curve_box` (enforces non-empty `schematic_note`).
- **Connectors (`nature_svg.Figure`)**: `arrow`, `curved_arrow`, `orthogonal_arrow`, `inhibitory_arrow` (all emit `data-tip`, `data-qa-arrow="1"` and optional `data-target` for `qa_svg.py` verification), plus `badge`, `callout`, `multiline_text`.

