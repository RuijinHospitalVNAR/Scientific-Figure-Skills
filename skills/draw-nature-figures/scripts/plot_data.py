"""Choose a chart from the experimental design, then plot the data faithfully.

    python plot_data.py binding.csv --suggest
    python plot_data.py binding.csv --out OUT --name D1 [--width-mm 90] [--synthetic | --source TEXT]
    python plot_data.py paired.csv --task paired --out OUT --name D2 --unit a.u.
    python plot_data.py clones.csv --task ranked-counts --out OUT --name D3

Roles (independent experiment, technical replicate, dose, response, subject, count, hit flag,
group) are inferred from column names with mutual exclusivity and may be overridden with
--independent, --technical, --x, --y, --group, --subject, --count, --flag, --unit. Ambiguous
structures return candidates and a needs_confirmation list instead of a guess.

Data rules: technical replicates are merged within an independent experiment before drawing;
independent experiments stay visible; a 0 dose is a control placed in its own slot off the log
axis and never connected to the log-scaled doses; a missing level breaks the line; missing values
are never imputed; ties share a rank; a zero count is "not detected" (no rank); hit flags are
parsed explicitly; nothing is fitted and no affinity is inferred. The data source is stated only
when given (--synthetic or --source); otherwise the figure says the source is not specified.

Outputs per run: NAME.svg (text kept editable), NAME.pdf, NAME.png, NAME_plot_table.csv (what was
drawn, with source row indices) and NAME_summary.json (profile, design, suggestion, processing log,
exclusions, actual arguments, qa_svg self-check). Exit 1 when the self-check fails (outputs are
kept as a draft and marked so in the summary); exit 2 when the data cannot be processed.
"""
import argparse
import hashlib
import itertools
import json
import math
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
try:
    import journal_presets as jp
    PALETTE = {k: jp.PERSONAL_COLORS[k] for k in ("blue", "purple", "teal", "orange", "ink", "muted", "line")}
except ImportError:  # pragma: no cover
    jp = None
    PALETTE = {"blue": "#527FA2", "purple": "#7C6BA3", "teal": "#58948D", "orange": "#C99455",
               "ink": "#223245", "muted": "#657487", "line": "#D8DFE7"}
SERIES = [("blue", "o"), ("purple", "s"), ("teal", "^"), ("orange", "D")]
RUN_STYLES = ["-", "--", ":", "-.", (0, (3, 1, 1, 1)), (0, (5, 1))]
RUN_ALPHAS = [1.0, 0.85, 0.7, 0.6, 0.5, 0.45]
ROLE_HINTS = {
    "dose": ["concentration", "conc", "dose", "dilution"],
    "count": ["reads", "count", "counts", "abundance", "n_reads", "nreads"],
    "flag": ["screen_hit", "hit", "flag", "positive", "is_hit"],
    "independent": ["run", "experiment", "exp", "batch", "biological_replicate", "bio_rep", "donor", "subject", "animal", "patient", "mouse"],
    "technical": ["well", "technical_replicate", "tech_rep", "replicate_well"],
    "subject": ["donor", "subject", "patient", "animal", "mouse"],
    "group": ["sample", "group", "condition", "treatment", "variant", "clone", "construct", "antibody", "strain", "genotype"],
}
AMBIGUOUS_HINTS = ["replicate", "day", "time", "date", "plate", "column"]
PRE_WORDS = ("pre", "before", "baseline", "t0")
POST_WORDS = ("post", "after", "t1", "treated", "follow")
CONCENTRATION_UNITS = {"M", "mM", "uM", "µM", "nM", "pM", "fM", "mg_ml", "ug_ml", "ng_ml", "mg_L", "g_L"}
UNIT_RE = re.compile(r"^(?:[pnuµmkM]?(?:M|g|L|l|mol|m|s|min|h|Hz|V|W|A|J|Pa)|°C|cells|U|IU|cfu|CFU|dpi|rpm|%|a\.u\.)$")
TRUE_VALUES = {"1", "true", "yes", "y", "hit", "positive", "t"}
FALSE_VALUES = {"0", "false", "no", "n", "miss", "negative", "f"}


def log(*parts):
    print(*parts, file=sys.stderr)


def norm(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


def unit_of(name):
    parts = str(name).rsplit("_", 1)
    return parts[1] if len(parts) == 2 and UNIT_RE.match(parts[1]) else None


def hint_match(column, hints):
    key = norm(column)
    return any(key == h or key.startswith(h + "_") or key.endswith("_" + h) for h in hints)


def flag_candidate(column):
    """R3-02/R4-03: only explicit screening-result names qualify.

    QC columns (qc_*, *_qc), positive-control markers, screen round numbers and generic
    screen_/positive_ prefixes are NOT screening results: 'positive_control' marks a control
    well, 'screen_round' is a step index, 'percent_positive' is a measurement."""
    key = norm(column)
    if key.startswith("qc") or key.endswith("_qc") or "qc_" in key:
        return False
    if key in ("flag", "screen_hit", "hit", "is_hit", "hit_flag", "positive_hit"):
        return True
    return key.startswith(("flag_", "hit_", "screen_hit_"))


# R4-01: names that confirm a column is quantitative (converted to numbers) vs identifier
# text that must be preserved verbatim (clone "00" is not the clone "0").
QUANT_HINTS = ["dose", "concentration", "conc", "dilution", "reads", "count", "counts", "abundance",
               "mfi", "signal", "response", "value", "absorbance", "viability", "luminescence",
               "ratio", "percent_positive", "otu", "intensity", "od", "area"]
ID_NAME_HINTS = ["clone", "sample", "subject", "donor", "patient", "animal", "mouse", "well",
                 "id", "variant", "construct", "antibody", "strain", "genotype", "name", "code",
                 "condition", "plate", "pair", "replicate_id"]
_LEADING_ZERO_RE = re.compile(r"[+-]?0\d+$")  # "00", "01", "007" — but not "0" or "0.5"


def _looks_numeric_text(value):
    try:
        float(str(value).strip())
        return True
    except (TypeError, ValueError):
        return False


# --------------------------------------------------------------------- profile

def profile(df):
    columns = {}
    for col in df.columns:
        series = df[col]
        numeric = series.dropna().map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all() and len(series.dropna()) > 0
        values = series.dropna()
        key = norm(col)
        unit = unit_of(col)
        is_id_name = key == "id" or key.endswith("_id") or key.startswith("id_")
        all_int = numeric and all(float(v).is_integer() for v in values)
        is_dose_like = hint_match(col, ROLE_HINTS["dose"]) or unit in CONCENTRATION_UNITS
        id_like = bool(not is_dose_like and (is_id_name or (numeric and all_int and len(df) >= 8 and values.nunique() == len(df))))
        columns[col] = {"dtype": "numeric" if numeric else "categorical", "missing": int(series.isna().sum()),
                        "n_unique": int(values.nunique()), "unit": unit,
                        "id_like": id_like,
                        "binary": numeric and values.nunique() <= 2 and set(values.astype(float)) <= {0.0, 1.0},
                        "range": [float(values.astype(float).min()), float(values.astype(float).max())] if numeric and len(values) else None}
    return {"rows": int(len(df)), "columns": columns}


def infer_roles(prof):
    """One column -> at most one role. Priority: dose, count, flag, independent, technical, subject, group."""
    roles, assigned = {}, set()
    ambiguous = [c for c in prof["columns"] if hint_match(c, AMBIGUOUS_HINTS)]
    for role in ("dose", "count", "flag", "independent", "technical", "subject", "group"):
        for col, meta in prof["columns"].items():
            if col in assigned:
                continue
            if role == "flag":
                if not flag_candidate(col):
                    continue
            elif not hint_match(col, ROLE_HINTS[role]):
                continue
            if role == "dose" and not (meta["dtype"] == "numeric" and not meta["binary"] and not meta["id_like"]
                                       and 3 <= meta["n_unique"] <= 12 and (hint_match(col, ["concentration", "conc", "dose", "dilution"]) or meta["unit"] in CONCENTRATION_UNITS)):
                continue
            if role == "count" and meta["dtype"] != "numeric":
                continue
            if role == "count" and not (meta["range"] and meta["range"][0] >= 0):
                continue
            roles.setdefault(role, []).append(col)
            assigned.add(col)
    # R2-03: no bare 0/1 fallback for hit flags. A binary column (e.g. qc_pass) is not
    # evidence of a screening result; only explicit hit-named columns or --flag are used.
    # pre/post measurement columns are recognised by name, never as dose
    for role in roles:
        roles[role] = [c for c in roles[role] if not (norm(c) in PRE_WORDS or norm(c) in POST_WORDS)]
    roles = {k: v for k, v in roles.items() if v}
    if ambiguous:
        roles["_ambiguous"] = [c for c in ambiguous if c not in assigned]
    return roles


def resolve_design(prof, roles, args):
    """Apply explicit overrides, make roles mutually exclusive, find the response column."""
    cols = prof["columns"]
    inferred = {k: list(v) for k, v in roles.items() if not k.startswith("_")}
    ambiguous = list(roles.get("_ambiguous", []))
    numeric = [c for c, m in cols.items() if m["dtype"] == "numeric" and not m["id_like"]]
    pre = [c for c in numeric if norm(c) in PRE_WORDS]
    post = [c for c in numeric if norm(c) in POST_WORDS]

    explicit = {}
    for role in ("independent", "technical", "group", "subject", "count", "flag"):
        value = getattr(args, role, None)
        if value:
            explicit[role] = list(value)
    if getattr(args, "x", None):
        explicit["dose"] = [args.x]
    if getattr(args, "y", None):
        explicit["response"] = [args.y]

    desired = {}
    for role in ("dose", "response", "count", "flag", "group", "technical", "subject", "independent"):
        desired[role] = explicit.get(role, inferred.get(role, []))

    design = {role: [] for role in desired}
    needs_confirmation = []
    claim_order = list(explicit) + [r for r in ("dose", "count", "flag", "group", "technical", "subject", "independent", "response") if r not in explicit]
    if pre and post and "subject" not in explicit:
        claim_order.remove("subject")
        claim_order.insert(claim_order.index("independent"), "subject")
    claimed = {}
    for role in claim_order:
        for col in desired[role]:
            if col not in cols:
                needs_confirmation.append(f"role '{role}' names missing column '{col}'")
                continue
            if col in claimed:
                if role in explicit and col in explicit.get(role, []):
                    needs_confirmation.append(f"column '{col}' requested for both '{claimed[col]}' and '{role}'")
                continue
            claimed[col] = role
            design[role].append(col)

    used = set(claimed)
    # R4: conflicts that MUST stop the run live in design["blocking"] (structured, no
    # string-prefix matching in main); advisory notes stay in needs_confirmation.
    design["blocking"] = []
    for message in [m for m in needs_confirmation if m.startswith("role '") or m.startswith("column '")]:
        needs_confirmation.remove(message)
        design["blocking"].append(message)
    # R3-02/R4-03: several hit-flag candidates (e.g. screen_hit AND hit) carry conflicting
    # semantics; without an explicit --flag the figure refuses to choose by column order.
    if len(design["flag"]) > 1 and "flag" not in explicit:
        design["blocking"].append(
            f"multiple hit-flag candidates {design['flag']} with possibly different conclusions; "
            "specify --flag <column> (the screening result, not a control marker or round number)")
        design["flag"] = []
    # R4-04: two count columns (e.g. reads_pre / reads_post) describe different analysis
    # stages; picking one silently changes the ranking.
    if len(design["count"]) > 1 and "count" not in explicit:
        design["blocking"].append(
            f"multiple count column candidates {design['count']}; specify --count <column> "
            "(which assay stage the ranked counts come from)")
        design["count"] = []
    free = [c for c in numeric if c not in used and c not in ambiguous
            and not (norm(c) in PRE_WORDS or norm(c) in POST_WORDS)]
    design["response_candidates"] = free
    if getattr(args, "y", None):
        design["response"] = [args.y] if args.y in cols else []
    elif len(free) == 1:
        design["response"] = free
    else:
        design["response"] = []
        if (design["dose"] or getattr(args, "x", None)) and not (pre and post):
            needs_confirmation.append(f"response column candidates {free}; specify --y")
    if ambiguous:
        design["_ambiguous"] = ambiguous
        needs_confirmation.append(f"ambiguous columns not auto-assigned ({ambiguous}); use --independent/--group/--x if intended")
    u_pre = [cols[c]["unit"] for c in pre[:1]]
    u_post = [cols[c]["unit"] for c in post[:1]]
    if u_pre and u_post and u_pre[0] and u_post[0] and u_pre[0] != u_post[0] and not getattr(args, "unit", None):
        design["blocking"].append(f"pre/post units differ ({u_pre[0]} vs {u_post[0]}); confirm with --unit")
    design["needs_confirmation"] = needs_confirmation
    return design


def decide_task(prof, design):
    numeric = [c for c, m in prof["columns"].items() if m["dtype"] == "numeric"]
    pairs = [c for c in numeric if norm(c) in PRE_WORDS]
    posts = [c for c in numeric if norm(c) in POST_WORDS]
    if design.get("count") and design.get("group") and not design.get("dose"):
        return "ranked-counts"
    if design.get("dose") and design.get("response"):
        return "dose-response"
    if pairs and posts:
        return "paired"
    return "generic"


# -------------------------------------------------------------------- suggest

def suggest(task, prof, design, args):
    cols = prof["columns"]
    out = {"task": task, "needs_confirmation": list(design.get("needs_confirmation", []))}
    if task == "dose-response":
        dose = (design.get("dose") or [None])[0]
        resp = design["response"][0] if design.get("response") else None
        if dose is None or resp is None:
            # R2-09: never index empty role lists; explain what is missing and how to specify it.
            missing = [name for name, vals in (("dose (--x)", design.get("dose")), ("response (--y)", design.get("response"))) if not vals]
            out.update(recommended="insufficient columns for a dose-response figure; nothing will be plotted",
                       why=[f"required column(s) not identified: {', '.join(missing)}",
                            "specify them explicitly, e.g. --x <dose column> --y <response column>, or run without --task to let the design be inferred"],
                       roles={"x": dose, "y": resp}, alternatives=[], do_not=["plot without a defined dose and response"])
            return out
        indep = design.get("independent") or []
        tech = (design.get("technical") or [None])[0]
        group_cols = design.get("group") or []
        unit = getattr(args, "unit", None) or cols[dose]["unit"]
        indep_names = ", ".join(indep) if indep else None
        group_names = ", ".join(group_cols) if group_cols else None
        out.update(recommended="dose-response lines, one line per independent experiment, control dose off the log axis",
                   why=[f"'{dose}' is an ordered dose with {cols[dose]['n_unique']} levels" + (f" in {cols[dose]['unit'] or getattr(args, 'dose_unit', None)}" if (cols[dose]["unit"] or getattr(args, "dose_unit", None)) else ""),
                        f"'{resp}' is the response" if resp else "no unique response column",
                        f"'{indep_names}' identify independent experiments" if indep_names else "no independent-experiment column found; each row is one observation",
                        f"'{group_names}' separate the curves" if group_names else "no group column found; all rows form one series",
                        f"'{tech}' are technical replicates merged per experiment first" if tech else "no technical-replicate column found"],
                   roles={"x": dose, "y": resp, "group": group_cols, "independent": indep, "technical": tech,
                          "dose_unit": getattr(args, "dose_unit", None) or cols[dose]["unit"], "unit": getattr(args, "unit", None),
                          "group_label": ("group" if len(group_cols) > 1 else (group_cols[0] if group_cols else "Sample")).replace("_", " ").capitalize(),
                          "run_label": ("experiment" if len(indep) > 1 else (indep[0] if indep else "run")).replace("_", " ")},
                   alternatives=["mean ± SD per dose with points (hides run-to-run consistency)", "small multiples per group"],
                   do_not=["fit a curve or derive EC50/Kd from these data", "plot technical wells as if independent",
                           "place the 0 control on a log axis", "connect the 0 control with a sloped line", "shift points off their true dose"])
    elif task == "paired":
        numeric = [c for c in cols if cols[c]["dtype"] == "numeric"]
        pre_cols = [c for c in numeric if norm(c) in PRE_WORDS]
        post_cols = [c for c in numeric if norm(c) in POST_WORDS]
        if not pre_cols or not post_cols:
            out.update(recommended="ambiguous paired design; specify pre/post columns explicitly",
                       why=["pre/post measurement columns not unambiguously identified"], alternatives=[], do_not=["guess columns"])
            return out
        pre, post = pre_cols[0], post_cols[0]
        subject_candidates = design.get("subject") or design.get("independent") or [c for c in cols if cols[c]["dtype"] == "categorical"]
        if not subject_candidates:
            # R3-06: without a subject id the rows cannot be paired; say so instead of crashing.
            out.update(recommended="no subject identifier column; rows cannot be paired",
                       why=["a paired slope chart needs one row per subject with an identifier",
                            "add a donor/subject id column or pass --subject <column>"],
                       roles={"pre": pre, "post": post, "subject": None}, alternatives=[],
                       do_not=["pair rows by table order without an identifier"])
            return out
        subject = subject_candidates[0]
        unit = getattr(args, "unit", None) or unit_of(pre)
        out.update(recommended="paired slope chart (pre -> post per subject), unpaired subjects shown as single points",
                   why=[f"'{pre}' and '{post}' are two measurements of the same subject", f"'{subject}' identifies the subject",
                        f"unit: {unit}" if unit else "no unit given; the axis states that the unit is not specified"],
                   roles={"pre": pre, "post": post, "subject": subject, "unit": unit},
                   alternatives=["Bland-Altman if agreement is the question", "bar of deltas (loses individual change)"],
                   do_not=["impute or zero-fill a missing value", "draw a line for an unpaired subject", "hide the no-change subject", "invent a unit"])
    elif task == "ranked-counts":
        count = (design.get("count") or [None])[0]
        label = (design.get("group") or [None])[0]
        flag = (design.get("flag") or [None])[0]
        if count is None or label is None:
            out.update(recommended="insufficient columns for ranked counts; nothing will be plotted",
                       why=[f"required column(s) not identified: {', '.join(name for name, vals in (('count (--count)', design.get('count')), ('label (--group)', design.get('group'))) if not vals)}"],
                       roles={"count": count, "label": label, "flag": flag}, alternatives=[], do_not=["rank rows without a defined count and label"])
            return out
        out.update(recommended="ranked horizontal bars with hit highlighting; zero counts shown as not detected without a rank",
                   why=[f"'{count}' is a count per '{label}'", f"'{flag}' marks screen hits (parsed explicitly)" if flag else "no hit flag"],
                   roles={"count": count, "label": label, "flag": flag},
                   alternatives=["dot plot", "pie (not recommended)"],
                   do_not=["infer affinity or function from abundance", "drop ties or rank them arbitrarily", "hide a hit with zero reads", "give a not-detected entry a rank"])
    else:
        out.update(recommended="inspect columns; no executable method for this shape in this version",
                   why=["no dose/replicate structure, no paired columns and no count column recognised"], alternatives=[], do_not=[])
    return out


# -------------------------------------------------------------------- prepare

def hit_states(series):
    """Explicit true/false/unknown parsing. Unrecognised values are returned as unknown and listed."""
    states, unknown = [], set()
    for value in series:
        if value is None or (isinstance(value, float) and math.isnan(value)) or (not isinstance(value, (int, float, str))):
            states.append(None)
            continue
        if isinstance(value, bool):
            states.append(value)
            continue
        text = str(value).strip().lower()
        if text in TRUE_VALUES or text in ("1", "1.0"):
            states.append(True)
        elif text in FALSE_VALUES or text in ("0", "0.0"):
            states.append(False)
        else:
            states.append(None)
            unknown.add(str(value))
    return states, sorted(unknown)


def pre_flight_blockers(task, df, roles, design):
    """R2-02/04/07: stop BEFORE any aggregation when the design would change the result.

    Returns a list of blocking messages (empty = safe to proceed)."""
    blockers = []
    indep_cols = roles.get("independent") or []
    if isinstance(indep_cols, str):
        indep_cols = [indep_cols]
    group_cols = roles.get("group") or []
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    if task == "dose-response":
        keys = [c for c in (*group_cols, *indep_cols, roles.get("x")) if c]
        # R2-02: multiple rows for the same experiment and dose with no technical-replicate
        # column is an undefined merge (the review measured a silent first-row keep).
        if keys and not roles.get("technical"):
            dup = df.duplicated(subset=keys, keep=False)
            if bool(dup.any()):
                example = df.loc[dup, keys].head(2).to_dict("records")
                blockers.append(
                    "same experiment and dose has multiple rows but no technical-replicate column is defined; "
                    f"the merge rule is undefined (example rows for {example}). Add --technical, merge upstream, "
                    "or confirm the intended rule")
        # R3-03: the same well observed twice for the same experiment and dose is a
        # re-measurement or a plate duplicate — the read relationship must be confirmed,
        # not averaged silently (the review measured 10/90 -> "2 wells, mean 50").
        if keys and roles.get("technical"):
            full_keys = keys + [c for c in (roles.get("technical"),) if c]
            dup_well = df.duplicated(subset=full_keys, keep=False)
            if bool(dup_well.any()):
                example = df.loc[dup_well, full_keys].head(2).to_dict("records")
                blockers.append(
                    f"the same {roles['technical']} is recorded more than once for the same experiment and dose "
                    f"(example rows for {example}); confirm the read relationship (re-measurement, plate duplicate "
                    "or data-entry error) before merging")
        # R2-07: an unassigned ambiguous column that varies inside would-be series changes
        # the aggregation (the review measured 6 rows collapsing into 3 means). Confirm first.
        ambig = design.get("_ambiguous", [])
        if ambig and not roles.get("independent") and keys:
            varying = []
            for col in ambig:
                if col not in df.columns:
                    continue
                if df.groupby(keys, dropna=False)[col].nunique(dropna=False).max() > 1:
                    varying.append(col)
            if varying:
                blockers.append(
                    f"ambiguous column(s) {varying} vary within experiment/dose groups and would change the "
                    "aggregation; assign them explicitly (--independent/--group/--technical/--x) or remove them")
    if task == "ranked-counts":
        count = roles.get("count")
        if count and count in df.columns:
            values = df[count].dropna().astype(float)
            # R3-05: counts must be finite non-negative integers — the same validation for
            # auto-inferred and explicitly mapped columns.
            if len(values):
                neg = sorted(values[values < 0])[:4]
                if neg:
                    blockers.append(
                        f"count column '{count}' has negative value(s) {neg}; counts cannot be negative. "
                        "Correct the data or map the true count column")
                if bool(((values % 1) != 0).any()):
                    blockers.append(
                        f"count column '{count}' contains fractional values ({sorted(v for v in values if v % 1)[:4]}); "
                        "counts must be non-negative integers. If these are relative abundances, say so explicitly "
                        "(e.g. rename the column or pre-scale) — the figure refuses to guess the unit")
            # R3-05: a percent/ratio column is a proportion, not a read count (60+30+10 would
            # otherwise be announced as "100 reads"). Proportions need their own figure type.
            key = norm(count)
            if any(t in key for t in ("pct", "percent", "ratio", "fraction")) or key.endswith("_pct"):
                blockers.append(
                    f"count column '{count}' looks like a proportion (percent/ratio), not a discrete count. "
                    "This figure ranks discrete counts; confirm the unit semantics or supply raw counts")
    return blockers


def prepare(task, df, roles):
    log_ = []
    if task == "dose-response":
        x, y = roles["x"], roles["y"]
        indep_cols = roles.get("independent") or []
        if isinstance(indep_cols, str):
            indep_cols = [indep_cols]
        group_cols = roles.get("group") or []
        if isinstance(group_cols, str):
            group_cols = [group_cols]
        tech = roles.get("technical")
        log_.append(f"{len(df)} rows; {int(df[y].isna().sum())} missing {y} value(s) excluded from plotting")
        excluded = [{"row": int(i), "reason": f"{y} missing"} for i in df.index[df[y].isna()]]
        valid = df[df[y].notna()]
        # R3-04: every key column (group columns, independent columns, dose) must be present
        # per row. Rows with an empty key are explicit exclusions with source row numbers —
        # never silently dropped by the group-by, and a missing dose is never coerced to 0.
        for key_col in [c for c in (*group_cols, *indep_cols, x) if c]:
            null_mask = valid[key_col].isna()
            for i in valid.index[null_mask]:
                excluded.append({"row": int(i), "reason": f"{key_col} missing (key is empty); row cannot be assigned to a series or dose"})
                log_.append(f"excluded source row {int(i)}: {key_col} is empty; row cannot be assigned to a series or dose and is not drawn")
            valid = valid[valid[key_col].notna()]
        # R3-03: several independent columns form a composite experiment identity; every
        # combination stays its own series (donors are never averaged into one curve).
        if len(indep_cols) > 1:
            valid = valid.copy()
            valid["__run"] = valid[indep_cols].astype(str).agg(" · ".join, axis=1)
            run_col = "__run"
            log_.append(f"composite experiment identity from {indep_cols}: each combination is kept as its own series")
        else:
            run_col = indep_cols[0] if indep_cols else None
        # R4-02: several explicit group columns (e.g. clone AND condition) all become part
        # of the series identity — dropping one would merge treatment with control.
        if len(group_cols) > 1:
            valid["__group"] = valid[group_cols].astype(str).agg(" · ".join, axis=1)
            gcol = "__group"
            log_.append(f"composite group identity from {group_cols}: every combination is its own curve")
        else:
            gcol = group_cols[0] if group_cols else None
        keys = [c for c in ([gcol] if gcol else []) + ([run_col] if run_col else []) + [x] if c]
        if tech:
            agg = valid.groupby(keys, sort=False)[y].agg(["mean", "count"]).reset_index().rename(columns={"mean": "value", "count": "n_wells"})
            log_.append(f"technical replicates ('{tech}') merged per experiment: mean of valid wells")
        else:
            agg = valid[keys + [y]].rename(columns={y: "value"})
            agg["n_wells"] = 1
        rows_map = {}
        for idx, row in valid.iterrows():
            rows_map.setdefault(tuple(row[c] for c in keys), []).append(int(idx))
        rename = {x: "dose"}
        if run_col:
            rename[run_col] = "run"
        if gcol:
            rename[gcol] = "group"
        agg = agg.rename(columns=rename)
        keys_r = [rename.get(k, k) for k in keys]
        agg["source_rows"] = [rows_map.get(tuple(r), []) for r in agg[keys_r].itertuples(index=False, name=None)]
        grid = sorted(float(d) for d in df[x].dropna().unique())
        # re-index every series to the full dose grid (all observed dose levels) so a missing level becomes an explicit gap
        full = []
        series_cols = [c for c in ("group", "run") if c in agg.columns]
        grouped = agg.groupby(series_cols, sort=False) if series_cols else [((), agg)]
        for key, part in grouped:
            key = key if isinstance(key, tuple) else (key,)
            for dose in grid:
                hit_rows = part[part["dose"] == dose]
                if len(hit_rows):
                    full.append(hit_rows.iloc[0].to_dict())
                else:
                    row = {c: v for c, v in zip(series_cols, key)}
                    row.update({"dose": dose, "value": float("nan"), "n_wells": 0, "source_rows": []})
                    full.append(row)
                    log_.append(f"missing level: {', '.join(f'{c}={v}' for c, v in zip(series_cols, key)) + ', ' if series_cols else ''}dose={dose:g} -> line break, no connection")
        out = __import__("pandas").DataFrame(full)
        for _, r in out[out["n_wells"] == 1].iterrows():
            log_.append("single valid well: " + ", ".join(f"{c}={r[c]}" for c in series_cols + ["dose"]))
        zero = out[out["dose"] == 0]
        if gcol and len(zero):
            sets = zero.groupby("group")["value"].apply(lambda s: tuple(sorted(round(float(v), 6) for v in s)))
            if len(set(sets)) == 1 and len(sets) > 1:
                log_.append("0-dose control values coincide across groups (points overlap in the control slot; kept per group, not merged)")
        for e in excluded:
            row = df.loc[e["row"]]
            log_.append(f"excluded source row {e['row']}: {e['reason']} (" + ", ".join(f"{c}={row[c]}" for c in df.columns if c != y) + ")")
        out.attrs["exclusions"] = excluded
        return out, log_
    if task == "paired":
        pre, post, subject = roles["pre"], roles["post"], roles["subject"]
        out = df[[subject, pre, post]].copy().rename(columns={subject: "subject", pre: "pre", post: "post"})
        out["source_row"] = [int(i) for i in out.index]
        out["paired"] = out["pre"].notna() & out["post"].notna()
        out["delta"] = (out["post"] - out["pre"]).where(out["paired"])
        log_.append(f"{int(out['paired'].sum())} paired observation(s); {int((~out['paired']).sum())} not paired")
        for _, r in out.iterrows():
            missing = [c for c in ("pre", "post") if pd_isna(r[c])]
            if not missing:
                continue
            if len(missing) == 2:
                log_.append(f"{r['subject']}: both values missing; excluded, nothing drawn")
            else:
                log_.append(f"{r['subject']}: {missing[0]} missing; kept as a single point with no line, no imputation")
        dup = out["subject"].duplicated()
        if dup.any():
            log_.append("duplicate subject ids: " + ", ".join(out.loc[dup, "subject"].astype(str)))
        return out, log_
    if task == "ranked-counts":
        count, label, flag = roles["count"], roles["label"], roles.get("flag")
        # R3-05: an entry with a missing count is excluded with its row number — it is
        # never treated as a zero read (that would fabricate a "not detected" result).
        missing_mask = df[count].isna()
        excluded = [{"row": int(i), "reason": f"{count} missing; entry cannot be ranked and is excluded"} for i in df.index[missing_mask]]
        for e in excluded:
            log_.append(f"excluded source row {e['row']}: {e['reason']}")
        work = df[df[count].notna()]
        out = work[[label, count] + ([flag] if flag else [])].copy()
        out["source_row"] = [int(i) for i in out.index]
        out = out.sort_values([count, label], ascending=[False, True], kind="mergesort").reset_index(drop=True)
        out["not_detected"] = out[count] == 0
        out["rank"] = out[count].rank(ascending=False, method="min").where(~out["not_detected"])
        out["tie"] = out[count].duplicated(keep=False) & ~out["not_detected"]
        if flag:
            states, unknown = hit_states(out[flag])
            out["hit_state"] = states
            if unknown:
                log_.append(f"unrecognised hit values {unknown}: treated as unknown, not highlighted")
            out = out.drop(columns=[flag])
        log_.append(f"{out[count].sum():g} {count} in total across {len(out)} entries")
        for value, part in out.groupby(count, sort=False):
            if len(part) > 1 and not bool(part["not_detected"].iloc[0]):
                log_.append(f"tie kept: {', '.join(part[label].astype(str))} share rank {int(part['rank'].iloc[0])} with {value:g} {count}")
        for _, r in out[out["not_detected"]].iterrows():
            hit = r.get("hit_state")
            log_.append(f"{r[label]}: 0 {count} = not detected in this run; drawn as ND without a rank" + (" although flagged as a screen hit" if hit is True else ""))
        out.attrs["exclusions"] = excluded
        return out, log_
    return df, ["no derived table for this task"]


def pd_isna(v):
    return v != v


# ----------------------------------------------------------------------- plot

def setup_matplotlib(lang, journal=None, font_mode="reproducible"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cjk = ["Microsoft YaHei", "Noto Sans SC", "PingFang SC", "SimHei"] if lang == "zh" else []
    if journal and jp is not None and journal != "personal":
        rc = jp.matplotlib_rc(journal, font_mode=font_mode, lang=lang)
        rc.pop("_palette_colors", None)
        rc.pop("_palette_name", None)
        rc["figure.dpi"] = 110
        rc.setdefault("savefig.dpi", 300)
        plt.rcParams.update(rc)
        return plt
    base_fonts = (["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]
                  if font_mode == "journal" else ["DejaVu Sans", "Arial"])
    plt.rcParams.update({
        "svg.fonttype": "none", "pdf.fonttype": 42, "font.family": "sans-serif",
        # DejaVu-first in reproducible mode: it ships with matplotlib on every OS, so text
        # layout and the SVG's primary font family are identical on Windows and Linux.
        "font.sans-serif": base_fonts + cjk,
        "axes.unicode_minus": False,
        "font.size": 8, "axes.labelsize": 8.5, "axes.titlesize": 9.5, "xtick.labelsize": 8,
        "ytick.labelsize": 8, "legend.fontsize": 7, "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": PALETTE["ink"], "axes.labelcolor": PALETTE["ink"], "xtick.color": PALETTE["ink"],
        "ytick.color": PALETTE["ink"], "text.color": PALETTE["ink"], "axes.linewidth": 0.8,
        "legend.frameon": False, "figure.dpi": 110, "savefig.dpi": 300,
    })
    return plt


def new_fig(plt, width_mm, height_ratio=0.62):
    width_in = width_mm / 25.4
    return plt.figure(figsize=(width_in, width_in * height_ratio))


def pretty_label(column, unit=None, capitalize=False):
    base = str(column)
    if unit and base.endswith("_" + unit):
        base = base[: -len(unit) - 1]
    base = base.replace("_", " ").strip()
    text = f"{base} ({unit})" if unit else base
    return text[0].upper() + text[1:] if capitalize and text else text


def measured_wrap(fig, text, fontsize, max_frac=0.97):
    """Wrap one note to the figure width using the actual renderer, not a character estimate.

    The measurement runs at a raised DPI: at the figure's default ~110 DPI the hinting of
    ~7 pt glyphs quantizes per-glyph advances downward, so lines pass the wrap test but
    measure wider in the exported SVG (the R2 cross-platform overflow). 300 DPI makes the
    hinted advances track the true outline widths within ~2 %."""
    limit_px = fig.bbox.width * max_frac
    old_dpi = fig.dpi
    fig.set_dpi(300)
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        probe = fig.text(0, 0, "", fontsize=fontsize)
        try:
            words, lines, current = text.split(), [], ""
            for word in words:
                candidate = (current + " " + word).strip()
                probe.set_text(candidate)
                if current and probe.get_window_extent(renderer).width > limit_px * (300.0 / old_dpi):
                    lines.append(current)
                    current = word
                else:
                    current = candidate
            if current:
                lines.append(current)
        finally:
            fig.texts.remove(probe)
    finally:
        fig.set_dpi(old_dpi)
        fig.canvas.draw()
    return lines


def finish(fig, notes, width_mm, note_pt=7, min_axes_mm=42, top_pad_mm=0):
    """Reserve physical height for notes and top legends so axes are never squashed or overlapped."""
    fig.canvas.draw()
    lines = []
    for note in notes:
        # Wrap at 85% of the figure width: notes laid out with one font (e.g. Arial on
        # Windows) are re-measured with a wider substitute (e.g. DejaVu on Linux QA) and
        # must still fit — the review measured overflow on exactly this cross-font path.
        lines.extend(measured_wrap(fig, note, note_pt, max_frac=0.85) or [""])
    line_h_mm = note_pt * 1.28 * 25.4 / 72.0
    notes_h_mm = len(lines) * line_h_mm + 5.0
    w_mm, h_mm = fig.get_figwidth() * 25.4, fig.get_figheight() * 25.4
    total_h_mm = max(h_mm, min_axes_mm + top_pad_mm + notes_h_mm)
    fig.set_size_inches(w_mm / 25.4, total_h_mm / 25.4)
    bottom_frac = notes_h_mm / total_h_mm
    top_frac = (1.0 - top_pad_mm / total_h_mm) if top_pad_mm else 1.0
    fig.tight_layout(rect=(0, bottom_frac, 1, top_frac))
    fig.text(3.0 / w_mm, 2.0 / total_h_mm, "\n".join(lines), fontsize=note_pt, color=PALETTE["muted"],
             va="bottom", ha="left", linespacing=1.25)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    note_artists = [t for t in fig.texts if t.get_text()]
    note_top = max(t.get_window_extent(renderer).y1 for t in note_artists)
    axes_bottom = min(ax.get_window_extent(renderer).y0 for ax in fig.axes)
    # xlabel sits below ax.get_window_extent().y0, so compare against tight_layout's reserved band
    band_bottom_px = bottom_frac * fig.bbox.height
    if note_top > band_bottom_px - 2:
        extra_mm = (note_top - band_bottom_px) / fig.bbox.height * total_h_mm + 2.0
        bottom_frac = min(bottom_frac + extra_mm / total_h_mm, 0.6)
        fig.tight_layout(rect=(0, bottom_frac, 1, top_frac))
    return lines


def dose_positions(doses):
    """log10 for positive doses; the 0 control gets its own slot one decade left of the smallest dose."""
    positive = sorted(d for d in doses if d > 0)
    pos = {d: math.log10(d) for d in positive}
    if 0 in doses:
        pos[0] = (math.log10(positive[0]) - 1.0) if positive else -1.0
    return pos


def _series_color(index, palette_name=None):
    if palette_name and jp is not None:
        cols = jp.get_palette(palette_name)
        return cols[index % len(cols)]
    return PALETTE[SERIES[index % len(SERIES)][0]]


def plot_dose_response(derived, roles, width_mm, lang, *, journal=None, palette_name=None, font_mode="reproducible"):
    plt = setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    fig = new_fig(plt, width_mm, 0.72)
    ax = fig.subplots()
    groups = sorted(derived["group"].dropna().unique()) if "group" in derived else [None]
    runs = sorted(derived["run"].dropna().unique()) if "run" in derived else [None]
    pos = dose_positions(set(float(d) for d in derived["dose"]))
    positive_doses = sorted(d for d in pos if d > 0)
    control_slot = pos.get(0)
    jitters = (-0.16, 0.16, -0.24, 0.0, 0.24) if len(groups) > 1 else (0.0,)
    group_jitter = {g: jitters[i % len(jitters)] for i, g in enumerate(groups)}
    handles, singles = [], []
    for gi, g in enumerate(groups):
        _, marker = SERIES[gi % len(SERIES)]
        c_hex = _series_color(gi, palette_name)
        sub = derived[derived["group"] == g] if g is not None else derived
        for ri, r in enumerate(runs):
            part = sub[sub["run"] == r] if r is not None else sub
            style, alpha = RUN_STYLES[ri % len(RUN_STYLES)], RUN_ALPHAS[ri % len(RUN_ALPHAS)]
            if positive_doses:
                body = part[part["dose"] > 0].set_index("dose").reindex(positive_doses)
                ax.plot([pos[d] for d in positive_doses], body["value"].astype(float).tolist(), color=c_hex, marker=marker,
                        ms=3.6, lw=1.2, ls=style, alpha=alpha, markeredgecolor="white", markeredgewidth=0.5, zorder=3)
            control = part[part["dose"] == 0]
            if len(control) and control_slot is not None:
                cx = [control_slot + (group_jitter[g] if len(groups) > 1 else 0.0)] * len(control)
                ax.plot(cx, control["value"].astype(float).tolist(), color=c_hex,
                        marker=marker, ms=3.6, lw=0, ls="none", alpha=alpha, markeredgecolor="white", markeredgewidth=0.5, zorder=3)
            for _, row in part.iterrows():
                if row["n_wells"] == 1 and not pd_isna(row["value"]):
                    d = float(row["dose"])
                    # R4-05: the ring must share the FINAL plotted position — the zero-slot
                    # points are group-offset, and a ring at the raw slot centre drifted
                    # ~3.95 mm away from its point (measured by the R4 review).
                    x_final = pos[d] + (group_jitter[g] if (d == 0 and len(groups) > 1) else 0.0)
                    singles.append((x_final, row["value"], marker))
        handles.append(plt.Line2D([], [], color=c_hex, marker=marker, ms=4, lw=1.2, label=str(g) if g is not None else pretty_label(roles["y"])))
    for x, y, marker in singles:
        ax.plot([x], [y], marker=marker, ms=7.5, mfc="none", mec=PALETTE["orange"], mew=1.0, ls="none", zorder=4)
    ticks = sorted(pos.values())
    labels = ["0" if d == 0 else f"{d:g}" for d in sorted(pos, key=lambda d: pos[d])]
    if control_slot is not None and positive_doses:
        ax.axvline((control_slot + pos[positive_doses[0]]) / 2, color=PALETTE["line"], lw=0.8, ls=(0, (2, 2)))
    from matplotlib.ticker import NullLocator
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xticks(ticks)
    ax.set_xticklabels(labels)
    ax.set_xlim(ticks[0] - 0.45, ticks[-1] + 0.45)
    # R2-05: the x-axis unit comes only from the dose column name or --dose-unit;
    # --unit always describes the y (response) axis, independently of the x unit.
    x_unit = roles.get("dose_unit") or unit_of(roles["x"])
    x_text = pretty_label(roles["x"], x_unit, capitalize=True)
    ax.set_xlabel(x_text + (", log scale" if positive_doses else ""))
    y_unit = roles.get("unit")
    ax.set_ylabel(pretty_label(roles["y"], y_unit, capitalize=True) if y_unit else pretty_label(roles["y"], capitalize=True))
    leg1 = ax.legend(handles=handles, loc="upper left", title=(roles.get("group_label") or "Sample"), title_fontsize=7)
    # R2-08: ax.legend() already attaches leg1; re-adding it draws every label twice.
    # Keep the first legend alive only when a second (run-style) legend replaces it.
    if len(runs) > 1:
        ax.add_artist(leg1)
        run_handles = [plt.Line2D([], [], color=PALETTE["muted"], lw=1.2, ls=RUN_STYLES[i % len(RUN_STYLES)], alpha=RUN_ALPHAS[i % len(RUN_ALPHAS)],
                                  label=f"{roles.get('run_label') or 'run'} {r}") for i, r in enumerate(runs)]
        ax.legend(handles=run_handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0, fontsize=7, handlelength=2.2)
    # R3 §4: the figure keeps only the reading aids (axis semantics, zero control, ring,
    # provenance); experiment-structure methodology lives in the summary processing log.
    notes = [("Positive doses are on a log10 axis; the 0 control sits in its own off-axis slot and is never connected to log-scaled doses." if control_slot is not None and positive_doses
              else "Doses are plotted at log10(dose); no 0 control present." if positive_doses else "Only control (0) measurements present; no log axis.")
             + (" Orange ring = single valid well." if singles else "")
             + (" Control points of different groups are slightly offset within the control slot only." if len(groups) > 1 else ""),
             roles.get("source_note", "Data source: not specified.")]
    finish(fig, notes, width_mm)
    return fig


def plot_paired(derived, roles, width_mm, lang, *, journal=None, palette_name=None, font_mode="reproducible"):
    import textwrap
    plt = setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    fig = new_fig(plt, width_mm, 0.80)
    ax = fig.subplots()
    unit = roles.get("unit")
    for i, (_, r) in enumerate(derived.iterrows()):
        _, marker = SERIES[i % len(SERIES)]
        c_hex = _series_color(i, palette_name)
        if r["paired"]:
            ax.plot([0, 1], [r["pre"], r["post"]], color=c_hex, lw=1.3, marker=marker, ms=4.5,
                    markeredgecolor="white", markeredgewidth=0.5, label=textwrap.fill(str(r["subject"]), 24), zorder=3)
        elif not (pd_isna(r["pre"]) and pd_isna(r["post"])):
            x, y = (0, r["pre"]) if not pd_isna(r["pre"]) else (1, r["post"])
            ax.plot([x], [y], marker=marker, ms=6, mfc="white", mec=c_hex, mew=1.3, ls="none",
                    label=textwrap.fill(f"{r['subject']} ({'post' if x == 0 else 'pre'} missing)", 24), zorder=3)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([pretty_label(roles["pre"]).capitalize(), pretty_label(roles["post"]).capitalize()])
    ax.set_xlim(-0.3, 1.5)
    pre_label = pretty_label(roles["pre"], unit) if unit else pretty_label(roles["pre"]).capitalize() + " (unit not specified)"
    ax.set_ylabel(pre_label)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), title=(roles.get("subject") or "subject").capitalize(), title_fontsize=7)
    both_missing = int((derived["pre"].isna() & derived["post"].isna()).sum())
    finish(fig, ["One line per subject with both measurements; a subject lacking one value is a single open point at the measured side.",
                 "No imputation; an unchanged subject is drawn as a flat line." + (f" {both_missing} subject(s) missing both values are omitted." if both_missing else ""),
                 roles.get("source_note", "Data source: not specified.")], width_mm)
    return fig


def plot_ranked_counts(derived, roles, width_mm, lang, *, journal=None, palette_name=None, font_mode="reproducible"):
    plt = setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    count, label, flag = roles["count"], roles["label"], roles.get("flag")
    has_states = "hit_state" in derived.columns
    n = len(derived)
    ncols = max(1, math.ceil(n / 24)) if n > 24 else 1
    per_col = math.ceil(n / ncols)
    fig = new_fig(plt, width_mm * ncols, max(0.52, min(0.85, 0.032 * min(per_col, 24) + 0.28)))
    axes = [fig.add_subplot(1, ncols, i + 1) for i in range(ncols)]
    maximum = float(derived[count].max()) if n else 1.0
    maximum = maximum if maximum > 0 else 1.0
    base_color = _series_color(0, palette_name)
    hit_color = _series_color(1, palette_name) if palette_name else PALETTE["orange"]
    handles = [plt.Line2D([], [], marker="s", ls="none", color=base_color, label="not hit" if has_states else "entry"),
               plt.Line2D([], [], marker="x", ls="none", color=PALETTE["muted"], label="ND (0 reads), no rank")]
    if has_states:
        handles.insert(1, plt.Line2D([], [], marker="s", ls="none", color=hit_color, label="hit †"))
    for ci, ax in enumerate(axes):
        chunk = derived.iloc[ci * per_col:(ci + 1) * per_col]
        ys = list(range(len(chunk)))[::-1]
        for y, (_, r) in zip(ys, chunk.iterrows()):
            state = r["hit_state"] if has_states else None
            hit = bool(state) if state is not None and not pd_isna(state) else False
            color = hit_color if hit else base_color
            if r["not_detected"]:
                ax.barh(y, 0.03 * maximum, height=0.62, facecolor="none", edgecolor=PALETTE["muted"], hatch="////", lw=0.7)
                ax.plot([-0.045 * maximum], [y], marker="x", ms=5, color=PALETTE["muted"], mew=1.1, ls="none", clip_on=False, zorder=4)
                ax.annotate("ND", (0.035 * maximum, y), xytext=(4, 0), textcoords="offset points", fontsize=7, color=PALETTE["muted"], va="center")
            else:
                ax.barh(y, r[count], height=0.62, color=color, edgecolor="white", lw=0.5)
                value = float(r[count])
                ax.annotate(f"{value:g}" if value != int(value) else f"{int(value)}", (r[count], y), xytext=(3, 0), textcoords="offset points", fontsize=7, va="center")
        labels = []
        for _, r in chunk.iterrows():
            text = str(r[label])
            if r["tie"]:
                text += f"  (rank {int(r['rank'])}=)"
            state = r["hit_state"] if has_states else None
            if state is not None and not pd_isna(state) and bool(state):
                text += "  †"
            labels.append(text)
        ax.set_yticks(ys)
        ax.set_yticklabels(labels, fontsize=8)
        ax.set_xlim(-0.10 * maximum, maximum * 1.18)
        ax.set_xlabel("Reads" if norm(count).endswith("reads") else pretty_label(count))
        ax.tick_params(axis="y", length=2.5)
    # Vertical in-axes legend: stays inside the canvas for every font (DejaVu is wider than Arial)
    # and never covers the bars (the longest bar is at the top, the ND entry at the bottom left).
    axes[0].legend(handles=handles, loc="lower right", ncol=1, fontsize=7, frameon=False,
                   labelspacing=0.35, borderaxespad=0.6, handletextpad=0.5)
    legend_note = (f"Orange bars and † = screen hit from '{flag}'; 'not hit' = explicit false or unknown flag (unknown values are never highlighted). "
                   if has_states else "No hit-flag column supplied; no hit highlighting is applied. ")
    finish(fig, [f"{derived[count].sum():g} {count} in total; equal counts share a rank (method='min'). ND (0 {count}) is hatched with an x at 0 and no rank. "
                 + ("Long lists are split across side-by-side panels of at most 24 entries. " if ncols > 1 else "") + legend_note,
                 "Abundance does not indicate binding affinity or function.",
                 roles.get("source_note", "Data source: not specified.")], width_mm,
           min_axes_mm=max(36, 5.4 * min(per_col, 24) + 12))
    return fig


# ----------------------------------------------------------------------- main

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    _clinical_tasks = {"group-comparison", "survival", "time-course", "correlation", "roc"}
    for i, tok in enumerate(sys.argv[1:]):
        if tok == "--task" and i + 2 < len(sys.argv) and sys.argv[i + 2] in _clinical_tasks:
            import plot_clinical
            return plot_clinical.main(sys.argv[1:])
        if tok.startswith("--task=") and tok.split("=", 1)[1] in _clinical_tasks:
            import plot_clinical
            return plot_clinical.main(sys.argv[1:])

    parser = argparse.ArgumentParser(description="Design-aware chart suggestion and faithful plotting.")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--task", default="auto", choices=["auto", "dose-response", "paired", "ranked-counts", *_clinical_tasks])
    parser.add_argument("--suggest", action="store_true", help="print the recommendation only")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", default="figure")
    parser.add_argument("--journal", default=None, choices=["personal", "nature", "science", "cell", "pnas"],
                        help="optional target journal preset (sets default single-column width and typography)")
    parser.add_argument("--column", default="single", choices=["single", "one-and-half", "double", "full"],
                        help="named journal column width used with --journal when --width-mm is omitted")
    parser.add_argument("--width-mm", type=float, default=None)
    parser.add_argument("--palette", default=None, help="palette preset name (e.g. personal, okabe_ito_on_white, tol_muted)")
    parser.add_argument("--font-mode", default="reproducible", choices=["reproducible", "journal"],
                        help="reproducible = DejaVu Sans first; journal = Arial/Helvetica first")
    parser.add_argument("--lang", default="en", choices=["en", "zh"])
    parser.add_argument("--unit", help="unit of the response / measurement (e.g. MFI, a.u.); only shown when explicitly known")
    parser.add_argument("--dose-unit", help="dose unit override for the x axis (default: unit parsed from dose column name)")
    parser.add_argument("--synthetic", action="store_true", help="declare the table as synthetic test data")
    parser.add_argument("--source", help="free-text data source shown on the figure (e.g. experiment date, assay)")
    for role in ("independent", "technical", "group", "subject", "count", "flag"):
        parser.add_argument(f"--{role}", action="append", help=f"column acting as {role}")
    parser.add_argument("--x", help="dose/concentration column")
    parser.add_argument("--y", help="response column")
    args = parser.parse_args()

    if args.width_mm is None:
        if args.journal and jp is not None:
            args.width_mm = jp.resolve_width_mm(args.journal, args.column, default_column="single")
        else:
            args.width_mm = 90.0

    try:
        df = load(args.csv)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": f"cannot read CSV: {exc}"}, ensure_ascii=True))
        return 2
    prof = profile(df)
    design = resolve_design(prof, infer_roles(prof), args)
    task = args.task if args.task != "auto" else decide_task(prof, design)
    suggestion = suggest(task, prof, design, args)
    roles = suggestion.get("roles", {})
    source_note = ("Synthetic data" + (f" ({args.source})" if args.source else "") + ".") if args.synthetic else \
                  (f"Data source: {args.source}." if args.source else "Data source: not specified.")
    if args.suggest or not args.out:
        print(json.dumps({"profile": prof, "design": design, "suggestion": suggestion, "source_note": source_note,
                          "arguments": vars(args) | {"csv": str(args.csv), "out": str(args.out) if args.out else None}}, ensure_ascii=True, indent=2, default=str))
        return 0
    blocking = list(design.get("blocking", []))
    # R2-02/04/07 + R3-03/05: data-driven blockers evaluated before any aggregation or drawing.
    pre_flight = pre_flight_blockers(task, df, roles, design)
    # R3-06: every figure type validates ALL of its required fields up front and names them.
    required = {"dose-response": ("x", "y"), "paired": ("pre", "post", "subject"), "ranked-counts": ("count", "label")}
    field_hints = {"x": "dose column (--x)", "y": "response column (--y)", "pre": "pre measurement",
                   "post": "post measurement", "subject": "subject id (--subject)",
                   "count": "count column (--count)", "label": "label column (--group)"}
    missing_fields = [f for f in required.get(task, ()) if not roles.get(f)]
    if task == "generic" or missing_fields or blocking or pre_flight:
        all_blocking = list(blocking) + list(pre_flight)
        if missing_fields:
            all_blocking.append(f"missing required field(s) for {task}: {', '.join(missing_fields)}; "
                                f"specify them explicitly ({', '.join(field_hints[f] for f in missing_fields)})")
        log("[plot_data] design ambiguous; run with --suggest and confirm roles:", json.dumps(all_blocking))
        print(json.dumps({"status": "needs_confirmation", "design": design, "suggestion": suggestion,
                          "needs_confirmation": all_blocking}, ensure_ascii=True, indent=2, default=str))
        return 2

    # R3-01: the input hash is recorded at READ time — before anything could overwrite it —
    # so the summary can always attest the original input even on a later collision.
    input_sha = sha256(args.csv)
    try:
        derived, processing = prepare(task, df, roles)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": f"cannot prepare data: {exc}"}, ensure_ascii=True))
        return 2
    roles["source_note"] = source_note
    plot_fn = {"dose-response": plot_dose_response, "paired": plot_paired, "ranked-counts": plot_ranked_counts}[task]
    fig = plot_fn(derived, roles, args.width_mm, args.lang,
                  journal=args.journal, palette_name=args.palette, font_mode=args.font_mode)
    # R3-01: output names are used verbatim (no Path.suffix stripping: "Fig.1" stays
    # "Fig.1.svg"); every planned path is compared with the input by resolved path and
    # file identity, and the run refuses before ANY write on a collision.
    stem = args.name
    planned = [args.out / (stem + ext) for ext in (".svg", ".pdf", ".png", "_plot_table.csv", "_summary.json")]
    input_path = args.csv.resolve()
    for p in planned:
        rp = p.resolve()
        if rp == input_path or (rp.exists() and input_path.exists() and os.path.samefile(rp, input_path)):
            print(json.dumps({"status": "error",
                              "error": f"refusing to write: planned output '{rp}' is the same file as the input '{args.csv}'. "
                              "Choose a different --name or --out; the input was NOT modified"}, ensure_ascii=True))
            return 2
    args.out.mkdir(parents=True, exist_ok=True)
    out_svg = args.out / (stem + ".svg")
    for ext in ("svg", "pdf", "png"):
        fig.savefig(args.out / (stem + "." + ext), facecolor="white")
    sys.modules["matplotlib.pyplot"].close(fig)
    derived.to_csv(args.out / (stem + "_plot_table.csv"), index=False)

    qa = None
    qa_script = Path(__file__).resolve().parent / "qa_svg.py"
    if qa_script.is_file():
        qa_cmd = [sys.executable, "-B", str(qa_script), str(out_svg), "--json"]
        if args.journal:
            qa_cmd += ["--journal", args.journal]
        proc = subprocess.run(qa_cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
        try:
            qa = {"returncode": proc.returncode, "summary": json.loads(proc.stdout)["summary"], "findings": json.loads(proc.stdout)["findings"]}
        except ValueError:
            qa = {"returncode": proc.returncode or 2, "error": proc.stderr[-300:]}
    status = "ok" if qa and qa.get("returncode") == 0 else "draft_qa_failed"
    outputs = [args.out / (stem + "." + e) for e in ("svg", "pdf", "png")] + [args.out / (stem + "_plot_table.csv")]
    summary = {
        "status": status,
        "input": {"path": str(args.csv), "sha256": input_sha, "rows": int(len(df))},
        "task": task, "width_mm": args.width_mm, "lang": args.lang, "unit": args.unit, "dose_unit": args.dose_unit,
        "journal": args.journal or "personal", "palette": args.palette or "personal", "font_mode": args.font_mode,
        "profile": prof, "design": design, "suggestion": suggestion, "processing_log": processing,
        "exclusions": derived.attrs.get("exclusions", []),
        "source_note": source_note, "synthetic": args.synthetic,
        "derived_rows": int(len(derived)),
        "outputs": [str(p) for p in outputs],
        "qa_svg": qa,
        "arguments": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "reproduce": shlex.join(["python", Path(__file__).name] + sys.argv[1:]),
    }
    (args.out / (stem + "_summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"status": status, "task": task, "outputs": summary["outputs"], "processing_log": processing,
                      "qa_svg": qa.get("summary") if qa and "summary" in qa else qa}, ensure_ascii=True, indent=2, default=str))
    return 0 if status == "ok" else 1


def load(path):
    """R4-01: read every cell as its original text first, then convert ONLY columns that
    are confirmed quantitative. Identifier text survives verbatim — clone "00" is not the
    clone "0", and reading with default type inference silently merged them."""
    import pandas as pd
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
    df = raw.copy()
    for col in df.columns:
        key = norm(col)
        if hint_match(col, QUANT_HINTS) or unit_of(col) is not None or key in PRE_WORDS or key in POST_WORDS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            continue
        if hint_match(col, ID_NAME_HINTS) or key.endswith(("_id", "_name", "_code")) or key in ("id", "name", "code"):
            continue  # identifier text, kept exactly as written
        # Unnamed column: convert only when every value parses as a number AND no value
        # carries a leading-zero pattern (any "00"/"01" sibling marks an identifier column).
        values = [v for v in raw[col].dropna().tolist()]
        if values and all(_looks_numeric_text(v) for v in values) and not any(_LEADING_ZERO_RE.fullmatch(v.strip()) for v in values):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


if __name__ == "__main__":
    sys.exit(main())
