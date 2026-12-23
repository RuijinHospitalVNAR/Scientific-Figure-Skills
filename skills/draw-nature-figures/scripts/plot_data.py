"""Choose a chart from the experimental design, then plot the data faithfully.

    python plot_data.py binding.csv --suggest
    python plot_data.py binding.csv --out OUT --name D1 [--width-mm 90]
    python plot_data.py paired.csv --task paired --out OUT --name D2
    python plot_data.py clones.csv --task ranked-counts --out OUT --name D3

Roles are inferred from column names and may be overridden with --independent,
--technical, --x (dose), --y (response), --group, --subject, --count, --flag.
Outputs per run: NAME.svg (text kept editable), NAME.pdf, NAME.png,
NAME_plot_table.csv (what was actually drawn) and NAME_summary.json (profile,
suggestion, processing log, verification numbers, qa_svg self-check).
--suggest prints the recommendation only. Nothing is fitted, imputed or inferred
beyond the table; 0-dose controls stay off the log axis; missing stays missing.
"""
import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

PALETTE = {"blue": "#527FA2", "purple": "#7C6BA3", "teal": "#58948D", "orange": "#C99455",
           "ink": "#223245", "muted": "#657487", "line": "#D8DFE7"}
SERIES = [("blue", "o"), ("purple", "s"), ("teal", "^"), ("orange", "D")]
ROLE_HINTS = {
    "independent": ["run", "experiment", "exp", "batch", "biological_replicate", "bio_rep", "donor", "subject", "animal", "patient", "mouse"],
    "technical": ["well", "technical_replicate", "tech_rep", "replicate_well"],
    "dose": ["concentration", "conc", "dose", "dilution"],
    "count": ["reads", "count", "counts", "abundance", "n_reads", "nreads"],
    "flag": ["screen_hit", "hit", "flag", "positive", "is_hit"],
    "group": ["sample", "group", "condition", "treatment", "variant", "clone", "construct", "antibody"],
    "subject": ["donor", "subject", "patient", "animal", "mouse", "id"],
}
PRE_WORDS = ("pre", "before", "baseline", "t0")
POST_WORDS = ("post", "after", "t1", "treated", "follow")


def log(*parts):
    print(*parts, file=sys.stderr)


# --------------------------------------------------------------------- profile

def norm(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


UNIT_RE = re.compile(r"^(?:[pnuµmkM]?(?:M|g|L|l|mol|m|s|min|h|Hz|V|W|A|J|Pa)|°C|cells|U|IU|cfu|CFU|dpi|rpm|%|a\.u\.)$")


def unit_of(name):
    """Unit suffix after the last underscore when it is a recognisable unit (concentration_nM -> nM)."""
    parts = name.rsplit("_", 1)
    return parts[1] if len(parts) == 2 and UNIT_RE.match(parts[1]) else None


def infer_roles(columns):
    roles = {}
    for col in columns:
        key = norm(col)
        for role, hints in ROLE_HINTS.items():
            if any(key == h or key.startswith(h + "_") or key.endswith("_" + h) for h in hints):
                roles.setdefault(role, []).append(col)
    # a column cannot be both independent and subject; prefer 'independent' for run/experiment
    if "subject" in roles and "independent" in roles:
        roles["subject"] = [c for c in roles["subject"] if c not in roles["independent"]]
    return {k: v for k, v in roles.items() if v}


def profile(df):
    columns = {}
    for col in df.columns:
        series = df[col]
        numeric = bool(len(series.dropna())) and series.dropna().map(lambda v: isinstance(v, (int, float)) or (isinstance(v, str) and re.fullmatch(r"-?\d*\.?\d+", v.strip()) is not None)).all()
        values = series.dropna()
        columns[col] = {"dtype": "numeric" if numeric else "categorical", "missing": int(series.isna().sum()),
                        "n_unique": int(values.nunique()),
                        "range": [float(values.astype(float).min()), float(values.astype(float).max())] if numeric and len(values) else None,
                        "unit": unit_of(col)}
    return {"rows": int(len(df)), "columns": columns, "inferred_roles": infer_roles(list(df.columns))}


def load(path):
    import pandas as pd
    return pd.read_csv(path)


# -------------------------------------------------------------------- suggest

def decide_task(prof, roles):
    cols = prof["columns"]
    numeric = [c for c, m in cols.items() if m["dtype"] == "numeric" and not (m["n_unique"] <= 2 and m["range"] and m["range"][0] == 0 and m["range"][1] == 1)]
    dose = [c for c in roles.get("dose", []) if c in numeric] or [c for c in numeric if cols[c]["unit"] and 3 <= cols[c]["n_unique"] <= 12]
    response = [c for c in numeric if c not in dose and c not in roles.get("independent", []) and c not in roles.get("technical", [])]
    if roles.get("count") and roles.get("group"):
        return "ranked-counts"
    if dose and response:
        return "dose-response"
    pairs = [c for c in numeric if norm(c) in PRE_WORDS or any(norm(c).startswith(w) for w in PRE_WORDS)]
    posts = [c for c in numeric if norm(c) in POST_WORDS or any(norm(c).startswith(w) for w in POST_WORDS)]
    if pairs and posts:
        return "paired"
    return "generic"


def suggest(task, prof, roles, args):
    cols = prof["columns"]
    out = {"task": task}
    if task == "dose-response":
        indep = (args.independent or roles.get("independent", [None]))[0]
        tech = (args.technical or roles.get("technical", [None]))[0]
        numeric = [c for c, m in cols.items() if m["dtype"] == "numeric" and m["n_unique"] > 2]
        dose = args.x or (roles.get("dose") or [c for c in numeric if cols[c]["unit"]])[0]
        resp = args.y or [c for c in numeric if c != dose and c not in (indep, tech)][0]
        out.update(recommended="dose-response lines, one line per independent experiment, control dose off the log axis",
                   why=[f"'{dose}' is a ordered dose with {cols[dose]['n_unique']} levels including 0",
                        f"'{indep}' identifies independent experiments" if indep else "no independent-experiment column found; each row treated as one observation",
                        f"'{tech}' are technical replicates and are merged per experiment first" if tech else "no technical-replicate column found"],
                   roles={"x": dose, "y": resp, "group": (args.group or roles.get("group", [None]))[0], "independent": indep, "technical": tech},
                   alternatives=["mean ± SD per dose with points (hides run-to-run consistency)", "small multiples per group"],
                   do_not=["fit a curve or derive EC50/Kd from these data", "plot technical wells as if independent", "place the 0 control on a log axis", "connect the 0 control with a sloped line"])
    elif task == "paired":
        numeric = [c for c in cols if cols[c]["dtype"] == "numeric"]
        pre = [c for c in numeric if norm(c) in PRE_WORDS or any(norm(c).startswith(w) for w in PRE_WORDS)][0]
        post = [c for c in numeric if norm(c) in POST_WORDS or any(norm(c).startswith(w) for w in POST_WORDS)][0]
        subject = (args.subject or roles.get("subject") or roles.get("independent") or [c for c in cols if cols[c]["dtype"] == "categorical"])[0]
        out.update(recommended="paired slope chart (pre -> post per subject), unpaired subjects shown as single points",
                   why=[f"'{pre}' and '{post}' are two measurements of the same subject",
                        f"'{subject}' identifies the subject",
                        "no unit column found; values shown as arbitrary units" if not unit_of(pre) else f"unit: {unit_of(pre)}"],
                   roles={"pre": pre, "post": post, "subject": subject},
                   alternatives=["Bland-Altman if agreement is the question", "bar of deltas (loses individual change)"],
                   do_not=["impute or zero-fill a missing post value", "draw a line for an unpaired subject", "hide the no-change subject"])
    elif task == "ranked-counts":
        count = (args.count or roles.get("count", [None]))[0]
        label = (args.group or roles.get("group", [None]))[0]
        flag = (args.flag or roles.get("flag", [None]))[0]
        out.update(recommended="ranked horizontal bars with hit highlighting; zero counts shown as not detected",
                   why=[f"'{count}' is a count per '{label}'", f"'{flag}' marks screen hits" if flag else "no hit flag"],
                   roles={"count": count, "label": label, "flag": flag},
                   alternatives=["dot plot", "pie (not recommended)"],
                   do_not=["infer affinity or function from abundance", "drop ties or rank them arbitrarily", "hide a hit with zero reads"])
    else:
        out.update(recommended="inspect columns; no executable method for this shape in this version",
                   why=["no dose/replicate structure, no paired columns and no count column recognized"], alternatives=[], do_not=[])
    return out


# -------------------------------------------------------------------- prepare

def prepare(task, df, roles):
    log_ = []
    if task == "dose-response":
        x, y, indep, tech, group = roles["x"], roles["y"], roles["independent"], roles["technical"], roles.get("group")
        rows = int(len(df))
        valid = df[df[y].notna()]
        log_.append(f"{rows} rows, {int(df[y].isna().sum())} missing {y} value(s) dropped from plotting (listed below)")
        for _, r in df[df[y].isna()].iterrows():
            log_.append("missing: " + ", ".join(f"{c}={r[c]}" for c in df.columns if c != y))
        keys = [c for c in ([group, indep, x] if group else [indep, x]) if c]
        if tech:
            agg = valid.groupby(keys, sort=False)[y].agg(["mean", "count"]).reset_index()
            agg = agg.rename(columns={"mean": "value", "count": "n_wells"})
            log_.append(f"technical replicates ('{tech}') merged per experiment: mean of valid wells")
            for _, r in agg[agg["n_wells"] == 1].iterrows():
                log_.append("single valid well: " + ", ".join(f"{k}={r[k]}" for k in keys))
        else:
            agg = valid[keys + [y]].rename(columns={y: "value"})
            agg["n_wells"] = 1
        agg = agg.rename(columns={x: "dose", indep: "run"} if indep else {x: "dose"})
        if group:
            agg = agg.rename(columns={group: "group"})
        return agg, log_
    if task == "paired":
        pre, post, subject = roles["pre"], roles["post"], roles["subject"]
        out = df[[subject, pre, post]].copy().rename(columns={subject: "subject", pre: "pre", post: "post"})
        out["paired"] = out["pre"].notna() & out["post"].notna()
        out["delta"] = (out["post"] - out["pre"]).where(out["paired"])
        log_.append(f"{int(out['paired'].sum())} paired observation(s), {int((~out['paired']).sum())} unpaired")
        for _, r in out[~out["paired"]].iterrows():
            missing = "post" if pd_isna(r["post"]) else "pre"
            log_.append(f"{r['subject']}: {missing} value missing; kept as a single point, no line, no imputation")
        return out, log_
    if task == "ranked-counts":
        count, label, flag = roles["count"], roles["label"], roles.get("flag")
        out = df[[label, count] + ([flag] if flag else [])].copy()
        out = out.sort_values([count, label], ascending=[False, True], kind="mergesort").reset_index(drop=True)
        out["rank"] = out[count].rank(ascending=False, method="min").astype(int)
        out["tie"] = out[count].duplicated(keep=False)
        out["not_detected"] = out[count] == 0
        log_.append(f"{int(out[count].sum())} reads total across {len(out)} entries")
        for value, part in out.groupby(count, sort=False):
            if len(part) > 1:
                log_.append(f"tie kept: {', '.join(part[label].astype(str))} share rank {int(part['rank'].iloc[0])} with {value} reads")
        for _, r in out[out["not_detected"]].iterrows():
            hit = bool(r[flag]) if flag else None
            log_.append(f"{r[label]}: 0 reads = not detected in this run; drawn as ND" + (" although flagged as a screen hit" if hit else ""))
        return out, log_
    return df, ["no derived table for this task"]


def pd_isna(v):
    return v != v


# ----------------------------------------------------------------------- plot

def setup_matplotlib(lang):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cjk = ["Microsoft YaHei", "Noto Sans SC", "PingFang SC", "SimHei"] if lang == "zh" else []
    plt.rcParams.update({
        "svg.fonttype": "none", "pdf.fonttype": 42, "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"] + cjk,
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
    base = column
    if unit and base.endswith("_" + unit):
        base = base[: -len(unit) - 1]
    base = base.replace("_", " ").strip()
    text = f"{base} ({unit})" if unit else base
    return text[0].upper() + text[1:] if capitalize and text else text


def finish(fig, notes, width_mm, note_pt=7):
    """Wrap the notes to the figure width, reserve space for them, then tighten the layout."""
    import textwrap
    max_chars = max(40, int(width_mm / 25.4 * 72 / (0.5 * note_pt)))
    lines = []
    for note in notes:
        lines.extend(textwrap.wrap(note, max_chars) or [""])
    fig.text(0.01, 0.012, "\n".join(lines), fontsize=note_pt, color=PALETTE["muted"], va="bottom", ha="left", linespacing=1.25)
    fig_height_mm = fig.get_size_inches()[1] * 25.4
    bottom = (len(lines) * note_pt * 1.25 * 25.4 / 72 + 3.0) / fig_height_mm
    fig.tight_layout(rect=(0, bottom, 1, 1))
    return lines


def plot_dose_response(derived, roles, width_mm, lang):
    plt = setup_matplotlib(lang)
    fig = new_fig(plt, width_mm, 0.70)
    ax = fig.subplots()
    groups = sorted(derived["group"].unique()) if "group" in derived else [None]
    runs = sorted(derived["run"].unique()) if "run" in derived else [None]
    dodge = {r: off for r, off in zip(runs, (-0.18, 0.0, 0.18, -0.09, 0.09, 0.27))}
    alphas = {r: a for r, a in zip(runs, (1.0, 0.72, 0.48, 0.36))}
    handles = []
    singles = []
    for gi, g in enumerate(groups):
        color, marker = SERIES[gi % len(SERIES)]
        sub = derived[derived["group"] == g] if g is not None else derived
        for r in runs:
            part = sub[sub["run"] == r].sort_values("dose") if r is not None else sub.sort_values("dose")
            pos = [(-1.0 if d == 0 else math.log10(d)) + dodge.get(r, 0.0) for d in part["dose"]]
            on_axis = [d > 0 for d in part["dose"]]
            ax.plot([p for p, ok in zip(pos, on_axis) if ok], [v for v, ok in zip(part["value"], on_axis) if ok],
                    color=PALETTE[color], marker=marker, ms=3.6, lw=1.2, alpha=alphas.get(r, 1.0),
                    markeredgecolor="white", markeredgewidth=0.5, zorder=3)
            ax.plot([p for p, ok in zip(pos, on_axis) if not ok], [v for v, ok in zip(part["value"], on_axis) if not ok],
                    color=PALETTE[color], marker=marker, ms=3.6, lw=0, alpha=alphas.get(r, 1.0),
                    markeredgecolor="white", markeredgewidth=0.5, zorder=3, ls="none")
            for (_, row), x in zip(part.iterrows(), pos):
                if row["n_wells"] == 1:
                    singles.append((x, row["value"], marker))
        handles.append(plt.Line2D([], [], color=PALETTE[color], marker=marker, ms=4, lw=1.2, label=str(g) if g is not None else pretty_label(roles["y"])))
    for x, y, marker in singles:
        ax.plot([x], [y], marker=marker, ms=7.5, mfc="none", mec=PALETTE["orange"], mew=1.0, ls="none", zorder=4)
    ax.axvline(-0.5, color=PALETTE["line"], lw=0.8, ls=(0, (2, 2)))
    ticks = sorted({-1.0 if d == 0 else math.log10(d) for d in derived["dose"]})
    ax.set_xticks(ticks)
    ax.set_xticklabels(["0" if t == -1.0 else f"{10 ** t:g}" for t in ticks])
    ax.set_xlim(-1.45, max(ticks) + 0.45)
    ax.set_xlabel(pretty_label(roles["x"], roles.get("unit"), capitalize=True) + ", log scale; 0 = control")
    ax.set_ylabel(pretty_label(roles["y"], capitalize=True))
    leg1 = ax.legend(handles=handles, loc="upper left", title=(roles.get("group_label") or "Sample").capitalize(), title_fontsize=7)
    ax.add_artist(leg1)
    if len(runs) > 1:
        run_handles = [plt.Line2D([], [], color=PALETTE["muted"], lw=1.2, alpha=alphas[r], label=f"{roles.get('run_label') or 'run'} {r}") for r in runs]
        ax.legend(handles=run_handles, loc="lower right", title_fontsize=7)
    notes = ["Synthetic data. Wells merged per experiment; each line = one independent experiment; the 0 control is not connected to the log-scaled doses.",
             "Dashed line = axis break. No curve fitting." + (" Orange ring = single valid well." if singles else "")]
    finish(fig, notes, width_mm)
    return fig


def plot_paired(derived, roles, width_mm, lang):
    plt = setup_matplotlib(lang)
    fig = new_fig(plt, width_mm, 0.80)
    ax = fig.subplots()
    unit = unit_of(roles["pre"]) or unit_of(roles["post"])
    for i, (_, r) in enumerate(derived.iterrows()):
        color, marker = SERIES[i % len(SERIES)]
        if r["paired"]:
            ax.plot([0, 1], [r["pre"], r["post"]], color=PALETTE[color], lw=1.3, marker=marker, ms=4.5,
                    markeredgecolor="white", markeredgewidth=0.5, label=str(r["subject"]), zorder=3)
        else:
            x, y = (0, r["pre"]) if not pd_isna(r["pre"]) else (1, r["post"])
            ax.plot([x], [y], marker=marker, ms=6, mfc="white", mec=PALETTE[color], mew=1.3, ls="none", label=f"{r['subject']} ({'post' if x == 0 else 'pre'} n/a)", zorder=3)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([pretty_label(roles["pre"]).capitalize(), pretty_label(roles["post"]).capitalize()])
    ax.set_xlim(-0.3, 1.5)
    ax.set_ylabel(pretty_label(roles["pre"], unit).split(" (")[0] if unit else "Measurement (a.u.)")
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), title=(roles.get("subject") or "subject").capitalize(), title_fontsize=7)
    finish(fig, ["Synthetic data. One line per subject with both measurements; a subject lacking a post value is a single open point with no line.",
                 "No imputation; an unchanged subject is drawn as a flat line."], width_mm)
    return fig


def plot_ranked_counts(derived, roles, width_mm, lang):
    plt = setup_matplotlib(lang)
    fig = new_fig(plt, width_mm, 0.62)
    ax = fig.subplots()
    count, label, flag = roles["count"], roles["label"], roles.get("flag")
    ys = list(range(len(derived)))[::-1]
    for y, (_, r) in zip(ys, derived.iterrows()):
        hit = bool(r[flag]) if flag else False
        color = PALETTE["orange"] if hit else PALETTE["blue"]
        if r["not_detected"]:
            ax.barh(y, 0.0, color="none", edgecolor=PALETTE["muted"], hatch="////", lw=0.8)
            ax.plot([0], [y], marker="x", ms=5, color=PALETTE["muted"], mew=1.0, ls="none")
            ax.annotate("ND (0 reads)", (0, y), xytext=(6, 0), textcoords="offset points", fontsize=7, color=PALETTE["muted"], va="center")
        else:
            ax.barh(y, r[count], height=0.62, color=color, edgecolor="white", lw=0.5)
            ax.annotate(f"{int(r[count])}", (r[count], y), xytext=(3, 0), textcoords="offset points", fontsize=7, va="center")
    labels = []
    for _, r in derived.iterrows():
        text = str(r[label])
        if r["tie"]:
            text += f"  (rank {r['rank']}=)"
        if flag and bool(r[flag]):
            text += "  †"
        labels.append(text)
    ax.set_yticks(ys)
    ax.set_yticklabels(labels)
    ax.set_xlabel(pretty_label(count, unit_of(count) or "reads") if not norm(count).endswith("reads") else "Reads")
    ax.set_xlim(0, derived[count].max() * 1.18 if derived[count].max() else 1)
    hit_label = f"† screen hit ({flag})" if flag else "† screen hit"
    handles = [plt.Line2D([], [], marker="s", ls="none", color=PALETTE["blue"], label="not a screen hit"),
               plt.Line2D([], [], marker="s", ls="none", color=PALETTE["orange"], label=hit_label),
               plt.Line2D([], [], marker="x", ls="none", color=PALETTE["muted"], label="ND = not detected (0 reads)")]
    ax.legend(handles=handles, loc="lower right", fontsize=6.5)
    finish(fig, [f"Synthetic data. {int(derived[count].sum())} reads in total; equal counts share a rank.",
                 "Abundance does not indicate binding affinity or function."], width_mm)
    return fig


# ----------------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description="Design-aware chart suggestion and faithful plotting.")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--task", default="auto", choices=["auto", "dose-response", "paired", "ranked-counts"])
    parser.add_argument("--suggest", action="store_true", help="print the recommendation only")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", default="figure")
    parser.add_argument("--width-mm", type=float, default=90)
    parser.add_argument("--lang", default="en", choices=["en", "zh"])
    for role in ("independent", "technical", "group", "subject", "count", "flag"):
        parser.add_argument(f"--{role}", action="append", help=f"column acting as {role}")
    parser.add_argument("--x", help="dose/concentration column")
    parser.add_argument("--y", help="response column")
    args = parser.parse_args()

    df = load(args.csv)
    prof = profile(df)
    roles = dict(prof["inferred_roles"])
    for role in ("independent", "technical", "group", "subject", "count", "flag"):
        if getattr(args, role):
            roles[role] = getattr(args, role)
    task = args.task if args.task != "auto" else decide_task(prof, roles)
    suggestion = suggest(task, prof, roles, args)
    if args.x:
        suggestion["roles"]["x"] = args.x
    if args.y and "roles" in suggestion:
        suggestion["roles"]["y"] = args.y
    if task == "dose-response" and "roles" in suggestion:
        suggestion["roles"]["unit"] = prof["columns"][suggestion["roles"]["x"]]["unit"]
        suggestion["roles"]["group_label"] = suggestion["roles"].get("group", "").replace("_", " ") if suggestion["roles"].get("group") else "Sample"
        suggestion["roles"]["run_label"] = suggestion["roles"]["independent"] if suggestion["roles"].get("independent") else "run"

    if args.suggest or not args.out:
        print(json.dumps({"profile": prof, "suggestion": suggestion}, ensure_ascii=False, indent=2))
        return 0

    derived, processing = prepare(task, df, suggestion["roles"]) if task != "generic" else (df, [])
    if derived is None:
        derived, processing = df, []
    fig = {"dose-response": plot_dose_response, "paired": plot_paired, "ranked-counts": plot_ranked_counts}[task](derived, suggestion["roles"], args.width_mm, args.lang)
    args.out.mkdir(parents=True, exist_ok=True)
    base = args.out / args.name
    for ext in ("svg", "pdf", "png"):
        fig.savefig(base.with_suffix("." + ext), facecolor="white")
    plt_mod = sys.modules["matplotlib.pyplot"]
    plt_mod.close(fig)
    derived.to_csv(base.with_name(base.name + "_plot_table.csv"), index=False)

    qa = None
    qa_script = Path(__file__).resolve().parent / "qa_svg.py"
    if qa_script.is_file():
        proc = subprocess.run([sys.executable, "-B", str(qa_script), str(base.with_suffix(".svg")), "--json"],
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        try:
            qa = json.loads(proc.stdout)
            qa = {"returncode": proc.returncode, "summary": qa["summary"], "findings": qa["findings"]}
        except ValueError:
            qa = {"returncode": proc.returncode, "error": proc.stderr[-300:]}
    summary = {
        "input": str(args.csv), "task": task, "width_mm": args.width_mm, "lang": args.lang,
        "profile": prof, "suggestion": suggestion, "processing_log": processing,
        "derived_rows": int(len(derived)),
        "outputs": [str(base.with_suffix("." + e)) for e in ("svg", "pdf", "png")] + [str(base.with_name(base.name + "_plot_table.csv"))],
        "qa_svg": qa,
        "reproduce": f"python plot_data.py {args.csv.name} --task {task} --out {args.out.name} --name {args.name} --width-mm {args.width_mm:g}",
    }
    base.with_name(base.name + "_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"task": task, "outputs": summary["outputs"], "processing_log": processing,
                      "qa_svg": qa["summary"] if qa and "summary" in qa else qa}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
