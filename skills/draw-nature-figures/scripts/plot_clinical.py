"""Clinical and wet-lab statistical figures for Nature / Science / Cell styles.

Supports five high-frequency biomedical chart types while preserving the same
design-aware scientific integrity, row-level provenance, input-file protection,
and qa_svg self-check contract as plot_data.py:

  - group-comparison : box / violin / bar + mandatory individual data points,
                       technical-replicate merging before plotting, optional
                       upstream --bracket or explicit --stat mann-whitney|welch
  - survival         : Kaplan-Meier curves, censoring ticks, Greenwood log-log
                       95% CI bands, aligned Number-at-Risk table, optional
                       --logrank or upstream --stat-note
  - time-course      : longitudinal curves (mean +/- SD/SEM or median/IQR) with
                       faint individual trajectories, gap breaks, and per-time n
  - correlation      : bivariate scatter (no unsolicited fit; optional explicit
                       --trend pearson|spearman|linear)
  - roc              : ROC curves with exact trapezoidal AUC (from label/score
                       or precomputed fpr/tpr), equal aspect, diagonal baseline

Can be invoked directly or routed via `plot_data.py --task <kind>`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import journal_presets as jp  # noqa: E402
import plot_data as pd_base  # noqa: E402

CLINICAL_TASKS = ("group-comparison", "survival", "time-course", "correlation", "roc")

EVENT_TRUE = {"1", "1.0", "true", "yes", "y", "event", "dead", "deceased", "progressed", "relapse", "failed"}
EVENT_FALSE = {"0", "0.0", "false", "no", "n", "censored", "alive", "censor", "none"}

TIME_HINTS = ("time", "day", "days", "week", "weeks", "month", "months", "year", "years", "hour", "hours", "os_time", "pfs_time", "follow_up")
EVENT_HINTS = ("event", "status", "death", "dead", "censored", "outcome", "vital_status")
LABEL_HINTS = ("label", "truth", "y_true", "target", "outcome", "class", "diagnosis")
SCORE_HINTS = ("score", "prob", "probability", "pred", "prediction", "y_score", "risk")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pick_col(df, explicit: str | None, hints: tuple[str, ...], numeric_only: bool = False) -> str | None:
    if explicit:
        if explicit not in df.columns:
            raise ValueError(f"specified column {explicit!r} not found in CSV")
        return explicit
    for col in df.columns:
        key = pd_base.norm(col)
        if any(key == h or key.startswith(h + "_") or key.endswith("_" + h) for h in hints):
            if numeric_only:
                vals = df[col].dropna()
                if len(vals) == 0 or not vals.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all():
                    continue
            return col
    return None


def _to_float_series(df, col: str):
    import pandas as pd
    return pd.to_numeric(df[col], errors="coerce")


def _parse_binary_series(series, true_set, false_set, field_name: str):
    out, unknown = [], set()
    for val in series:
        if val is None or (isinstance(val, float) and math.isnan(val)):
            out.append(None)
            continue
        if isinstance(val, bool):
            out.append(int(val))
            continue
        txt = str(val).strip().lower()
        if txt == "":
            out.append(None)
        elif txt in true_set:
            out.append(1)
        elif txt in false_set:
            out.append(0)
        else:
            out.append(None)
            unknown.add(str(val))
    if unknown:
        raise ValueError(f"unrecognised {field_name} values {sorted(unknown)}; encode explicitly as 0/1 or standard terms")
    return out


def _palette_colors(journal: str | None, palette_name: str | None) -> list[str]:
    if palette_name:
        return jp.get_palette(palette_name)
    if journal and journal != "personal":
        return jp.get_palette(jp.get_journal_spec(journal)["default_palette"])
    return jp.get_palette("personal")


def _deterministic_jitter(values: list[float], half_width: float = 0.16) -> list[float]:
    """Deterministic symmetric horizontal spread for overlapping points (no RNG)."""
    n = len(values)
    if n <= 1:
        return [0.0] * n
    order = sorted(range(n), key=lambda i: values[i])
    offsets = [0.0] * n
    # Place points in deterministic alternating slots around 0 inside each local y-band.
    vmin, vmax = min(values), max(values)
    span = (vmax - vmin) or 1.0
    band_size = span / max(8.0, min(20.0, float(n)))
    bands: dict[int, list[int]] = {}
    for idx in order:
        b = int(round((values[idx] - vmin) / band_size))
        bands.setdefault(b, []).append(idx)
    for idxs in bands.values():
        k = len(idxs)
        if k == 1:
            offsets[idxs[0]] = 0.0
        else:
            for rank, idx in enumerate(idxs):
                # Alternate left/right from center so dense clusters remain visually centered
                pos = (rank - (k - 1) / 2.0) / max(1.0, (k - 1) / 2.0)
                offsets[idx] = pos * half_width * min(1.0, k / 4.0 + 0.35)
    return offsets


def _format_p(p: float) -> str:
    if p <= 0 or p < 1e-300:
        return "P < 1e-300"
    if p < 1e-4:
        return f"P = {p:.2e}"
    if p < 0.001:
        return f"P = {p:.4f}"
    return f"P = {p:.3f}"


# ---------------------------------------------------------------------------
# 1. Group comparison (box / violin / bar + mandatory individual points)
# ---------------------------------------------------------------------------

def _parse_bracket(spec: str) -> tuple[str, str, str]:
    parts = spec.split(":", 2)
    if len(parts) != 3 or not all(p.strip() for p in parts):
        raise ValueError(f"invalid --bracket {spec!r}; expected 'GroupA:GroupB:Label'")
    return parts[0].strip(), parts[1].strip(), parts[2].strip()


def prepare_group_comparison(df, args):
    import pandas as pd
    y_col = _pick_col(df, args.y, ("value", "response", "mfi", "expression", "score", "volume", "signal", "measurement"), numeric_only=False)
    g_col = _pick_col(df, (args.group[0] if args.group else None), ("group", "condition", "treatment", "cohort", "sample", "genotype", "arm"))
    if not y_col or not g_col:
        raise ValueError("group-comparison requires --group <column> and --y <column>")
    indep_col = (args.independent[0] if args.independent else None)
    tech_col = (args.technical[0] if args.technical else None)
    for name, c in (("independent", indep_col), ("technical", tech_col)):
        if c and c not in df.columns:
            raise ValueError(f"--{name} column {c!r} not found")

    work = df.copy()
    work["__y"] = _to_float_series(work, y_col)
    exclusions, log_ = [], []
    for idx in work.index[work["__y"].isna()]:
        exclusions.append({"row": int(idx), "reason": f"{y_col} missing or non-numeric"})
    for idx in work.index[work[g_col].isna() | (work[g_col].astype(str).str.strip() == "")]:
        exclusions.append({"row": int(idx), "reason": f"{g_col} missing"})
    valid = work[work["__y"].notna() & work[g_col].notna() & (work[g_col].astype(str).str.strip() != "")].copy()
    if valid.empty:
        raise ValueError("no valid rows left after excluding missing group/y values")
    valid["__g"] = valid[g_col].astype(str).str.strip()

    if tech_col:
        if not indep_col:
            raise ValueError("technical replicate column specified without --independent; specify independent unit before merging")
        for idx in valid.index[valid[indep_col].isna() | (valid[indep_col].astype(str).str.strip() == "")]:
            exclusions.append({"row": int(idx), "reason": f"{indep_col} missing"})
        valid = valid[valid[indep_col].notna() & (valid[indep_col].astype(str).str.strip() != "")].copy()
        valid["__ind"] = valid[indep_col].astype(str).str.strip()
        rows = []
        for (g, ind), part in valid.groupby(["__g", "__ind"], sort=False):
            rows.append({
                "group": g, "unit": ind, "value": float(part["__y"].mean()),
                "n_tech": int(len(part)), "source_rows": [int(i) for i in part.index],
            })
        derived = pd.DataFrame(rows)
        log_.append(f"technical replicates ('{tech_col}') averaged within each independent unit ('{indep_col}') before plotting")
    else:
        derived = pd.DataFrame({
            "group": valid["__g"].tolist(),
            "unit": valid[indep_col].astype(str).tolist() if indep_col else [f"row_{int(i)}" for i in valid.index],
            "value": valid["__y"].astype(float).tolist(),
            "n_tech": [1] * len(valid),
            "source_rows": [[int(i)] for i in valid.index],
        })
        log_.append(f"{len(derived)} independent observation(s) across {derived['group'].nunique()} group(s)")

    groups = list(dict.fromkeys(derived["group"].tolist()))
    stats_out = {}
    for g in groups:
        vals = derived.loc[derived["group"] == g, "value"].tolist()
        mean_v = sum(vals) / len(vals)
        sd_v = math.sqrt(sum((v - mean_v) ** 2 for v in vals) / (len(vals) - 1)) if len(vals) > 1 else 0.0
        svals = sorted(vals)
        mid = len(svals) // 2
        med_v = svals[mid] if len(svals) % 2 else 0.5 * (svals[mid - 1] + svals[mid])
        stats_out[g] = {"n": len(vals), "mean": round(mean_v, 6), "sd": round(sd_v, 6), "median": round(med_v, 6)}

    brackets = [_parse_bracket(b) for b in (args.bracket or [])]
    for a, b, _ in brackets:
        if a not in groups or b not in groups:
            raise ValueError(f"--bracket names unknown group(s): {a!r}, {b!r} (available: {groups})")

    stat_results = []
    if args.stat and len(groups) >= 2:
        from scipy import stats as sp_stats
        raw_pairs = []
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                va = derived.loc[derived["group"] == groups[i], "value"].tolist()
                vb = derived.loc[derived["group"] == groups[j], "value"].tolist()
                if len(va) < 2 or len(vb) < 2:
                    continue
                if args.stat == "mann-whitney":
                    res = sp_stats.mannwhitneyu(va, vb, alternative="two-sided")
                    pval = float(res.pvalue)
                    method = "Two-sided Mann-Whitney U"
                else:
                    res = sp_stats.ttest_ind(va, vb, equal_var=False)
                    pval = float(res.pvalue)
                    method = "Two-sided Welch's t-test"
                raw_pairs.append((groups[i], groups[j], pval, method))
        # Holm-Bonferroni adjustment for multiple comparisons
        m = len(raw_pairs)
        order = sorted(range(m), key=lambda k: raw_pairs[k][2])
        adj = [0.0] * m
        running_max = 0.0
        for rank, idx in enumerate(order):
            val = min(1.0, raw_pairs[idx][2] * (m - rank))
            running_max = max(running_max, val)
            adj[idx] = running_max
        auto_brackets = not brackets
        for idx, (ga, gb, p_raw, method) in enumerate(raw_pairs):
            p_adj = adj[idx]
            stat_results.append({
                "group_a": ga, "group_b": gb, "method": method,
                "p_raw": round(p_raw, 6), "p_holm": round(p_adj, 6),
                "adjusted": m > 1,
            })
            if auto_brackets:
                label = _format_p(p_adj) + (" (Holm)" if m > 1 else "")
                brackets.append((ga, gb, label))
        log_.append(f"explicit statistical comparison: {args.stat}" + (f" with Holm-Bonferroni adjustment across {m} pairs" if m > 1 else ""))

    meta = {
        "y_col": y_col, "g_col": g_col, "groups": groups, "group_stats": stats_out,
        "brackets": brackets, "stat_results": stat_results,
        "unit": args.unit or pd_base.unit_of(y_col),
        "style": args.style, "exclusions": exclusions,
    }
    return derived, log_, meta


def draw_group_comparison(derived, meta, width_mm, lang, journal, palette_name, font_mode, source_note):
    import numpy as np
    plt = pd_base.setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    groups = meta["groups"]
    colors = _palette_colors(journal, palette_name)
    ratio = 0.76 if len(groups) <= 4 else 0.68
    fig = pd_base.new_fig(plt, width_mm, ratio)
    ax = fig.subplots()

    data_by_g = [derived.loc[derived["group"] == g, "value"].astype(float).tolist() for g in groups]
    positions = list(range(len(groups)))
    style = meta["style"]

    if style == "violin":
        parts = ax.violinplot(data_by_g, positions=positions, widths=0.62, showmeans=False, showmedians=True, showextrema=False)
        for i, body in enumerate(parts["bodies"]):
            c = colors[i % len(colors)]
            body.set_facecolor(c)
            body.set_edgecolor(c)
            body.set_alpha(0.24)
            body.set_linewidth(0.9)
        parts["cmedians"].set_color(pd_base.PALETTE["ink"])
        parts["cmedians"].set_linewidth(1.3)
    elif style == "bar":
        for i, vals in enumerate(data_by_g):
            c = colors[i % len(colors)]
            mean_v = float(np.mean(vals))
            sd_v = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
            ax.bar(i, mean_v, width=0.56, facecolor=c, alpha=0.32, edgecolor=c, linewidth=0.9, zorder=2)
            if len(vals) > 1:
                ax.errorbar(i, mean_v, yerr=sd_v, fmt="none", ecolor=pd_base.PALETTE["ink"], elinewidth=0.9, capsize=3, zorder=3)
    else:  # box (default)
        bp = ax.boxplot(
            data_by_g, positions=positions, widths=0.50, patch_artist=True, showfliers=False,
            medianprops={"color": pd_base.PALETTE["ink"], "linewidth": 1.3},
            whiskerprops={"color": pd_base.PALETTE["ink"], "linewidth": 0.8},
            capprops={"color": pd_base.PALETTE["ink"], "linewidth": 0.8},
        )
        for i, box in enumerate(bp["boxes"]):
            c = colors[i % len(colors)]
            box.set_facecolor(c)
            box.set_alpha(0.25)
            box.set_edgecolor(c)
            box.set_linewidth(0.9)

    # Mandatory individual data points (never hide independent observations)
    markers = "os^DvP<X"
    for i, vals in enumerate(data_by_g):
        c = colors[i % len(colors)]
        jitter = _deterministic_jitter(vals, half_width=0.15)
        ax.scatter(
            [i + dx for dx in jitter], vals,
            color=c, marker=markers[i % len(markers)], s=16, linewidths=0.4,
            edgecolors="white", zorder=4,
        )

    # Optional brackets (upstream or explicit --stat)
    all_vals = [v for sub in data_by_g for v in sub]
    ymin, ymax = min(all_vals), max(all_vals)
    span = (ymax - ymin) or 1.0
    top_y = ymax + 0.08 * span
    if meta["brackets"]:
        step = 0.165 * span
        for bi, (ga, gb, label) in enumerate(meta["brackets"]):
            x1, x2 = groups.index(ga), groups.index(gb)
            if x1 > x2:
                x1, x2 = x2, x1
            y = top_y + bi * step
            h = 0.03 * span
            ax.plot([x1, x1, x2, x2], [y, y + h, y + h, y], lw=0.8, color=pd_base.PALETTE["ink"])
            ax.text((x1 + x2) / 2.0, y + h + 0.015 * span, label, ha="center", va="bottom",
                    fontsize=6.5, color=pd_base.PALETTE["ink"])
        ax.set_ylim(bottom=min(0.0, ymin - 0.08 * span) if style == "bar" and ymin >= 0 else ymin - 0.1 * span,
                    top=top_y + len(meta["brackets"]) * step + 0.09 * span)
    else:
        ax.set_ylim(bottom=min(0.0, ymin - 0.08 * span) if style == "bar" and ymin >= 0 else ymin - 0.1 * span,
                    top=ymax + 0.12 * span)

    ax.set_xticks(positions)
    ax.set_xticklabels([f"{g}\n(n={meta['group_stats'][g]['n']})" for g in groups])
    y_label = pd_base.pretty_label(meta["y_col"], meta["unit"], capitalize=True)
    if not meta["unit"]:
        y_label += " (unit not specified)"
    ax.set_ylabel(y_label)
    style_desc = {"box": "Box = IQR, center = median, points = independent observations.",
                  "violin": "Violin = kernel density, bar = median, points = independent observations.",
                  "bar": "Bar = mean +/- SD, points = independent observations."}[style]
    notes = [style_desc, source_note]
    pd_base.finish(fig, notes, width_mm)
    return fig


# ---------------------------------------------------------------------------
# 2. Kaplan-Meier survival curve + Greenwood 95% CI + Risk table
# ---------------------------------------------------------------------------

def _kaplan_meier(times: list[float], events: list[int]) -> dict[str, Any]:
    """Exact Kaplan-Meier estimator with Greenwood log-log 95% CI."""
    pairs = sorted(zip(times, events), key=lambda x: x[0])
    n_total = len(pairs)
    unique_t = sorted(set(t for t, _ in pairs))
    curve_t = [0.0]
    curve_s = [1.0]
    ci_lo = [1.0]
    ci_hi = [1.0]
    censor_t, censor_s = [], []
    s = 1.0
    greenwood_sum = 0.0
    at_risk = n_total
    idx = 0
    for t in unique_t:
        d = 0
        c = 0
        while idx < n_total and pairs[idx][0] == t:
            if pairs[idx][1] == 1:
                d += 1
            else:
                c += 1
            idx += 1
        if d > 0 and at_risk > 0:
            s *= (1.0 - d / at_risk)
            if at_risk > d:
                greenwood_sum += d / (at_risk * (at_risk - d))
            curve_t.append(t)
            curve_s.append(s)
            if s <= 0.0 or s >= 1.0 or greenwood_sum <= 0.0:
                ci_lo.append(s)
                ci_hi.append(s)
            else:
                se_log_log = math.sqrt(greenwood_sum) / abs(math.log(s))
                z = 1.959963984540054
                lo = s ** math.exp(z * se_log_log)
                hi = s ** math.exp(-z * se_log_log)
                ci_lo.append(max(0.0, min(1.0, lo)))
                ci_hi.append(max(0.0, min(1.0, hi)))
        if c > 0:
            censor_t.append(t)
            censor_s.append(s)
            if curve_t[-1] < t:
                curve_t.append(t)
                curve_s.append(s)
                ci_lo.append(ci_lo[-1])
                ci_hi.append(ci_hi[-1])
        at_risk -= (d + c)

    median = None
    for t, sv in zip(curve_t, curve_s):
        if sv <= 0.5:
            median = t
            break
    return {
        "t": curve_t, "s": curve_s, "ci_lo": ci_lo, "ci_hi": ci_hi,
        "censor_t": censor_t, "censor_s": censor_s,
        "n": n_total, "events": sum(events), "censored": n_total - sum(events),
        "median": median,
    }


def _mantel_cox_logrank(group_data: dict[str, tuple[list[float], list[int]]]) -> dict[str, Any]:
    """Exact two- or k-group Mantel-Cox log-rank test using SciPy chi2.sf."""
    import numpy as np
    from scipy.stats import chi2
    groups = list(group_data.keys())
    k = len(groups)
    all_event_times = sorted(set(
        t for ts, es in group_data.values() for t, e in zip(ts, es) if e == 1
    ))
    obs = np.zeros(k, dtype=float)
    exp = np.zeros(k, dtype=float)
    cov = np.zeros((k, k), dtype=float)
    for t in all_event_times:
        n_i = np.array([sum(1 for x in group_data[g][0] if x >= t) for g in groups], dtype=float)
        d_i = np.array([sum(1 for x, e in zip(*group_data[g]) if x == t and e == 1) for g in groups], dtype=float)
        n_tot = float(n_i.sum())
        d_tot = float(d_i.sum())
        if n_tot <= 1.0 or d_tot <= 0.0:
            continue
        obs += d_i
        exp += d_tot * (n_i / n_tot)
        factor = d_tot * (n_tot - d_tot) / (n_tot * n_tot * (n_tot - 1.0))
        for a in range(k):
            for b in range(k):
                if a == b:
                    cov[a, b] += factor * n_i[a] * (n_tot - n_i[a])
                else:
                    cov[a, b] -= factor * n_i[a] * n_i[b]
    diff = (obs - exp)[:-1]
    v = cov[:-1, :-1]
    stat = float(diff @ np.linalg.pinv(v) @ diff) if diff.size else 0.0
    df_deg = k - 1
    pval = float(chi2.sf(stat, df_deg))
    return {"method": "Mantel-Cox log-rank", "chi2": round(stat, 4), "df": df_deg, "p_value": round(pval, 6)}


def prepare_survival(df, args):
    import pandas as pd
    t_col = _pick_col(df, args.time or args.x, TIME_HINTS, numeric_only=False)
    e_col = _pick_col(df, args.event or args.y, EVENT_HINTS, numeric_only=False)
    g_col = _pick_col(df, (args.group[0] if args.group else None), ("group", "arm", "treatment", "cohort", "stratum", "subtype"))
    if not t_col or not e_col:
        raise ValueError("survival requires --time <column> and --event <column>")

    work = df.copy()
    work["__t"] = _to_float_series(work, t_col)
    work["__e"] = _parse_binary_series(work[e_col], EVENT_TRUE, EVENT_FALSE, f"event column '{e_col}'")
    exclusions = []
    for idx in work.index[work["__t"].isna() | work["__e"].isna()]:
        exclusions.append({"row": int(idx), "reason": "missing time or event"})
    valid = work[work["__t"].notna() & work["__e"].notna()].copy()
    if valid.empty:
        raise ValueError("no valid survival observations")
    if (valid["__t"] < 0).any():
        raise ValueError(f"negative survival time found in '{t_col}'")

    valid["__g"] = valid[g_col].astype(str).str.strip() if g_col else "All"
    if g_col:
        for idx in valid.index[valid["__g"] == ""]:
            exclusions.append({"row": int(idx), "reason": f"{g_col} missing"})
        valid = valid[valid["__g"] != ""].copy()

    groups = list(dict.fromkeys(valid["__g"].tolist()))
    km_by_group = {}
    group_raw = {}
    max_t = float(valid["__t"].max())
    # Choose 5–6 clean risk-table tick positions spanning [0, max_t]
    step = _nice_step(max_t, 5)
    risk_ticks = [round(i * step, 6) for i in range(int(math.floor(max_t / step)) + 1)]
    if risk_ticks[-1] < max_t * 0.999:
        risk_ticks.append(round(risk_ticks[-1] + step, 6))

    derived_rows = []
    risk_table = {}
    for g in groups:
        sub = valid[valid["__g"] == g]
        ts = sub["__t"].astype(float).tolist()
        es = sub["__e"].astype(int).tolist()
        group_raw[g] = (ts, es)
        km = _kaplan_meier(ts, es)
        km_by_group[g] = km
        risk_table[g] = [sum(1 for x in ts if x >= tick) for tick in risk_ticks]
        for t, s, lo, hi in zip(km["t"], km["s"], km["ci_lo"], km["ci_hi"]):
            derived_rows.append({"group": g, "time": t, "survival": round(s, 6), "ci_low": round(lo, 6), "ci_high": round(hi, 6)})

    logrank = _mantel_cox_logrank(group_raw) if (args.logrank and len(groups) >= 2) else None
    log_ = [f"{len(valid)} subject(s), {int(valid['__e'].sum())} event(s), {int((valid['__e'] == 0).sum())} censored across {len(groups)} group(s)"]
    if logrank:
        log_.append(f"{logrank['method']}: chi2={logrank['chi2']}, df={logrank['df']}, {_format_p(logrank['p_value'])}")
    meta = {
        "t_col": t_col, "e_col": e_col, "g_col": g_col, "groups": groups,
        "km": km_by_group, "risk_ticks": risk_ticks, "risk_table": risk_table,
        "logrank": logrank, "stat_note": args.stat_note,
        "time_unit": args.time_unit or pd_base.unit_of(t_col),
        "show_ci": not args.no_ci, "exclusions": exclusions,
    }
    return pd.DataFrame(derived_rows), log_, meta


def _nice_step(max_val: float, target_ticks: int = 5) -> float:
    if max_val <= 0:
        return 1.0
    raw = max_val / max(1, target_ticks)
    mag = 10 ** math.floor(math.log10(raw))
    for mult in (1, 2, 2.5, 5, 10):
        if mult * mag >= raw:
            return mult * mag
    return 10 * mag


def draw_survival(derived, meta, width_mm, lang, journal, palette_name, font_mode, source_note):
    plt = pd_base.setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    groups = meta["groups"]
    colors = _palette_colors(journal, palette_name)
    risk_h = 0.14 * len(groups) + 0.18
    width_in = width_mm / 25.4
    fig = plt.figure(figsize=(width_in, width_in * (0.72 + 0.11 * len(groups))))
    gs = fig.add_gridspec(2, 1, height_ratios=[3.6, max(0.95, 0.38 * len(groups) + 0.35)], hspace=0.46)
    ax = fig.add_subplot(gs[0])
    ax_r = fig.add_subplot(gs[1])

    for i, g in enumerate(groups):
        c = colors[i % len(colors)]
        km = meta["km"][g]
        lbl = f"{g} (n={km['n']})"
        ax.step(km["t"], km["s"], where="post", color=c, lw=1.35, label=lbl, zorder=3)
        if meta["show_ci"]:
            ax.fill_between(km["t"], km["ci_lo"], km["ci_hi"], step="post", color=c, alpha=0.14, lw=0, zorder=2)
        if km["censor_t"]:
            ax.plot(km["censor_t"], km["censor_s"], "|", color=c, ms=5.0, mew=0.9, ls="none", zorder=4)

    ticks = meta["risk_ticks"]
    x_pad = max(ticks[-1] * 0.05, 0.2)
    ax.set_xlim(-x_pad, ticks[-1] + x_pad)
    ax.set_ylim(-0.02, 1.04)
    ax.set_xticks(ticks)
    ax.set_ylabel("Survival probability")
    t_label = pd_base.pretty_label(meta["t_col"], meta["time_unit"], capitalize=True)
    ax.set_xlabel(t_label)
    ax.legend(loc="lower left", fontsize=6.5, frameon=False)

    stat_txt = meta["stat_note"]
    if not stat_txt and meta["logrank"]:
        stat_txt = f"Log-rank {_format_p(meta['logrank']['p_value'])}"
    if stat_txt:
        ax.text(0.98, 0.96, stat_txt, transform=ax.transAxes, ha="right", va="top",
                fontsize=6.5, color=pd_base.PALETTE["ink"])

    # Aligned Number-at-Risk table (same x-limits & tick positions, padded group labels)
    ax_r.set_xlim(-x_pad, ticks[-1] + x_pad)
    ax_r.set_ylim(-0.6, len(groups) - 0.3)
    ax_r.set_yticks(range(len(groups)))
    ax_r.set_yticklabels(groups[::-1], fontsize=6.5)
    ax_r.set_xticks(ticks)
    ax_r.set_xticklabels([])
    ax_r.tick_params(axis="x", length=0)
    ax_r.tick_params(axis="y", length=0, pad=6)
    for spine in ax_r.spines.values():
        spine.set_visible(False)
    ax_r.set_title("Number at risk", loc="left", fontsize=7, fontweight="bold", pad=3)
    for idx, g in enumerate(groups):
        y_pos = len(groups) - 1 - idx
        c = colors[idx % len(colors)]
        for tx, cnt in zip(ticks, meta["risk_table"][g]):
            ax_r.text(tx, y_pos, str(cnt), ha="center", va="center", fontsize=6.5, color=c)

    ci_note = "Shaded bands = 95% Greenwood log-log CI; vertical ticks = censored." if meta["show_ci"] else "Vertical ticks = censored subjects."
    pd_base.finish(fig, [ci_note, source_note], width_mm, min_axes_mm=56)
    return fig


# ---------------------------------------------------------------------------
# 3. Longitudinal time-course (mean +/- SD/SEM + faint individual trajectories)
# ---------------------------------------------------------------------------

def prepare_time_course(df, args):
    import numpy as np
    import pandas as pd
    t_col = _pick_col(df, args.time or args.x, TIME_HINTS, numeric_only=False)
    y_col = _pick_col(df, args.y, ("value", "volume", "tumor_volume", "weight", "response", "signal", "mfi", "concentration"), numeric_only=False)
    g_col = _pick_col(df, (args.group[0] if args.group else None), ("group", "treatment", "arm", "condition", "cohort"))
    indep_col = _pick_col(df, (args.independent[0] if args.independent else None), ("mouse", "animal", "subject", "donor", "patient", "id", "run"))
    if not t_col or not y_col:
        raise ValueError("time-course requires --time/--x <column> and --y <column>")

    work = df.copy()
    work["__t"] = _to_float_series(work, t_col)
    work["__y"] = _to_float_series(work, y_col)
    exclusions = []
    for idx in work.index[work["__t"].isna() | work["__y"].isna()]:
        exclusions.append({"row": int(idx), "reason": "missing time or response"})
    valid = work[work["__t"].notna() & work["__y"].notna()].copy()
    if valid.empty:
        raise ValueError("no valid time-course rows")
    valid["__g"] = valid[g_col].astype(str).str.strip() if g_col else "All"
    if g_col:
        valid = valid[valid["__g"] != ""].copy()

    # Merge technical replicates if specified
    tech_col = (args.technical[0] if args.technical else None)
    if tech_col:
        if not indep_col:
            raise ValueError("technical replicate column specified without --independent")
        valid = valid.groupby(["__g", indep_col, "__t"], sort=False)["__y"].mean().reset_index()

    groups = list(dict.fromkeys(valid["__g"].tolist()))
    grid = sorted(valid["__t"].unique().tolist())
    err_mode = args.error
    summary_rows = []
    for g in groups:
        sub = valid[valid["__g"] == g]
        for t in grid:
            vals = sub.loc[sub["__t"] == t, "__y"].astype(float).tolist()
            if not vals:
                summary_rows.append({"group": g, "time": t, "center": float("nan"), "lo": float("nan"), "hi": float("nan"), "n": 0})
                continue
            arr = np.asarray(vals, dtype=float)
            if err_mode == "iqr":
                c = float(np.median(arr))
                lo, hi = float(np.percentile(arr, 25)), float(np.percentile(arr, 75))
            else:
                c = float(np.mean(arr))
                sd = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
                spread = sd / math.sqrt(len(arr)) if err_mode == "sem" else sd
                lo, hi = c - spread, c + spread
            summary_rows.append({"group": g, "time": t, "center": round(c, 6), "lo": round(lo, 6), "hi": round(hi, 6), "n": len(vals)})

    indiv = {}
    if indep_col and not args.hide_individuals:
        for g in groups:
            sub = valid[valid["__g"] == g]
            indiv[g] = []
            for ind_id, part in sub.groupby(indep_col, sort=False):
                part = part.sort_values("__t")
                indiv[g].append((str(ind_id), part["__t"].tolist(), part["__y"].tolist()))

    derived = pd.DataFrame(summary_rows)
    n_summary = {}
    for g in groups:
        pos_n = derived.loc[(derived["group"] == g) & (derived["n"] > 0), "n"]
        n_lo, n_hi = int(pos_n.min()), int(pos_n.max())
        n_summary[g] = f"n={n_lo}" if n_lo == n_hi else f"n={n_lo}–{n_hi}"
    log_ = [f"{len(valid)} observation(s) across {len(groups)} group(s) and {len(grid)} time point(s); error={err_mode}; per-time counts {n_summary}"]
    meta = {
        "t_col": t_col, "y_col": y_col, "g_col": g_col, "indep_col": indep_col,
        "groups": groups, "indiv": indiv, "error": err_mode,
        "time_unit": args.time_unit or pd_base.unit_of(t_col),
        "unit": args.unit or pd_base.unit_of(y_col),
        "n_summary": n_summary, "exclusions": exclusions,
    }
    return derived, log_, meta


def draw_time_course(derived, meta, width_mm, lang, journal, palette_name, font_mode, source_note):
    plt = pd_base.setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    fig = pd_base.new_fig(plt, width_mm, 0.72)
    ax = fig.subplots()
    colors = _palette_colors(journal, palette_name)
    markers = "os^DvP<X"
    for i, g in enumerate(meta["groups"]):
        c = colors[i % len(colors)]
        m = markers[i % len(markers)]
        for _, it, iy in meta["indiv"].get(g, []):
            ax.plot(it, iy, color=c, lw=0.6, alpha=0.26, zorder=2)
        sub = derived[derived["group"] == g]
        ax.fill_between(sub["time"], sub["lo"], sub["hi"], color=c, alpha=0.16, lw=0, zorder=2)
        ax.plot(sub["time"], sub["center"], color=c, lw=1.4, marker=m, ms=3.8,
                markeredgecolor="white", markeredgewidth=0.45,
                label=f"{g} ({meta['n_summary'][g]})", zorder=3)
    ax.set_xlabel(pd_base.pretty_label(meta["t_col"], meta["time_unit"], capitalize=True))
    y_lbl = pd_base.pretty_label(meta["y_col"], meta["unit"], capitalize=True)
    if not meta["unit"]:
        y_lbl += " (unit not specified)"
    ax.set_ylabel(y_lbl)
    ax.legend(loc="upper left", frameon=False, fontsize=6.5)
    err_txt = {"sd": "mean +/- SD", "sem": "mean +/- SEM", "iqr": "median with IQR"}[meta["error"]]
    ind_txt = " Faint lines = individual subjects." if any(meta["indiv"].values()) else ""
    pd_base.finish(fig, [f"Thick line & band = {err_txt}.{ind_txt} Missing time points break lines.", source_note], width_mm)
    return fig


# ---------------------------------------------------------------------------
# 4. Bivariate correlation scatter (no unsolicited fit)
# ---------------------------------------------------------------------------

def prepare_correlation(df, args):
    import pandas as pd
    num_cols = [c for c in df.columns if _to_float_series(df, c).notna().sum() >= 2]
    x_col = args.x or (num_cols[0] if len(num_cols) >= 2 else None)
    y_col = args.y or (num_cols[1] if len(num_cols) >= 2 else None)
    g_col = (args.group[0] if args.group else None)
    if not x_col or not y_col:
        raise ValueError("correlation requires --x <column> and --y <column>")
    work = df.copy()
    work["__x"] = _to_float_series(work, x_col)
    work["__y"] = _to_float_series(work, y_col)
    exclusions = [{"row": int(i), "reason": "missing x or y"} for i in work.index[work["__x"].isna() | work["__y"].isna()]]
    valid = work[work["__x"].notna() & work["__y"].notna()].copy()
    if len(valid) < 2:
        raise ValueError("need at least 2 valid (x, y) pairs")
    valid["__g"] = valid[g_col].astype(str).str.strip() if g_col else "All"

    stat = None
    if args.trend:
        from scipy import stats as sp_stats
        xs = valid["__x"].astype(float).tolist()
        ys = valid["__y"].astype(float).tolist()
        if args.trend == "spearman":
            res = sp_stats.spearmanr(xs, ys)
            stat = {"method": "Spearman rank", "rho": round(float(res.statistic), 4), "p_value": float(res.pvalue), "n": len(xs)}
        else:
            res = sp_stats.linregress(xs, ys)
            stat = {
                "method": "Pearson / OLS linear", "r": round(float(res.rvalue), 4),
                "r2": round(float(res.rvalue ** 2), 4), "p_value": float(res.pvalue),
                "slope": float(res.slope), "intercept": float(res.intercept), "n": len(xs),
            }
    derived = pd.DataFrame({
        "x": valid["__x"].astype(float).tolist(),
        "y": valid["__y"].astype(float).tolist(),
        "group": valid["__g"].tolist(),
        "source_row": [int(i) for i in valid.index],
    })
    log_ = [f"{len(derived)} paired (x, y) observation(s); trend={args.trend or 'none'}"]
    meta = {
        "x_col": x_col, "y_col": y_col, "g_col": g_col,
        "groups": list(dict.fromkeys(derived["group"].tolist())),
        "x_unit": args.dose_unit or pd_base.unit_of(x_col),
        "y_unit": args.unit or pd_base.unit_of(y_col),
        "trend": args.trend, "stat": stat, "exclusions": exclusions,
    }
    return derived, log_, meta


def draw_correlation(derived, meta, width_mm, lang, journal, palette_name, font_mode, source_note):
    import numpy as np
    plt = pd_base.setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    fig = pd_base.new_fig(plt, width_mm, 0.78)
    ax = fig.subplots()
    colors = _palette_colors(journal, palette_name)
    markers = "os^DvP<X"
    for i, g in enumerate(meta["groups"]):
        sub = derived[derived["group"] == g]
        ax.scatter(sub["x"], sub["y"], color=colors[i % len(colors)], marker=markers[i % len(markers)],
                   s=18, edgecolors="white", linewidths=0.45,
                   label=(g if meta["g_col"] else None), zorder=3)
    st = meta["stat"]
    if st and meta["trend"] in ("linear", "pearson"):
        xs = np.linspace(float(derived["x"].min()), float(derived["x"].max()), 80)
        ys = st["slope"] * xs + st["intercept"]
        ax.plot(xs, ys, color=pd_base.PALETTE["ink"], lw=1.1, ls="--", zorder=4)
        note_txt = f"r = {st['r']:.2f}, R² = {st['r2']:.2f}\n{_format_p(st['p_value'])} (n = {st['n']})"
        ax.text(0.04, 0.96, note_txt, transform=ax.transAxes, ha="left", va="top", fontsize=6.5, color=pd_base.PALETTE["ink"])
    elif st and meta["trend"] == "spearman":
        note_txt = f"Spearman ρ = {st['rho']:.2f}\n{_format_p(st['p_value'])} (n = {st['n']})"
        ax.text(0.04, 0.96, note_txt, transform=ax.transAxes, ha="left", va="top", fontsize=6.5, color=pd_base.PALETTE["ink"])
    ax.set_xlabel(pd_base.pretty_label(meta["x_col"], meta["x_unit"], capitalize=True))
    ax.set_ylabel(pd_base.pretty_label(meta["y_col"], meta["y_unit"], capitalize=True))
    if meta["g_col"]:
        ax.legend(loc="lower right", frameon=False, fontsize=6.5)
    fit_note = f"Explicit trend: {st['method']}." if st else "Observed pairs only; no trend line fitted."
    pd_base.finish(fig, [fit_note, source_note], width_mm)
    return fig


# ---------------------------------------------------------------------------
# 5. ROC curve with exact trapezoidal AUC
# ---------------------------------------------------------------------------

def _compute_roc(labels: list[int], scores: list[float]) -> tuple[list[float], list[float], float]:
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        raise ValueError("ROC requires both positive (1) and negative (0) labels in every group")
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    fprs, tprs = [0.0], [0.0]
    tp = fp = 0
    i = 0
    while i < len(order):
        s = scores[order[i]]
        while i < len(order) and scores[order[i]] == s:
            if labels[order[i]] == 1:
                tp += 1
            else:
                fp += 1
            i += 1
        fprs.append(fp / n_neg)
        tprs.append(tp / n_pos)
    auc = sum(0.5 * (tprs[k] + tprs[k - 1]) * (fprs[k] - fprs[k - 1]) for k in range(1, len(fprs)))
    return fprs, tprs, auc


def prepare_roc(df, args):
    import pandas as pd
    g_col = _pick_col(df, (args.group[0] if args.group else None), ("model", "group", "method", "classifier", "cohort"))
    precomputed = {"fpr", "tpr"} <= set(df.columns)
    curves = {}
    derived_rows = []
    exclusions = []
    if precomputed:
        work = df.copy()
        work["__fpr"] = _to_float_series(work, "fpr")
        work["__tpr"] = _to_float_series(work, "tpr")
        valid = work[work["__fpr"].notna() & work["__tpr"].notna()].copy()
        valid["__g"] = valid[g_col].astype(str).str.strip() if g_col else "Model"
        for g, part in valid.groupby("__g", sort=False):
            part = part.sort_values(["__fpr", "__tpr"])
            fprs, tprs = part["__fpr"].tolist(), part["__tpr"].tolist()
            auc = sum(0.5 * (tprs[k] + tprs[k - 1]) * (fprs[k] - fprs[k - 1]) for k in range(1, len(fprs)))
            curves[g] = {"fpr": fprs, "tpr": tprs, "auc": round(auc, 4), "n": len(part)}
            for f, t in zip(fprs, tprs):
                derived_rows.append({"model": g, "fpr": round(f, 6), "tpr": round(t, 6)})
    else:
        l_col = _pick_col(df, args.label, LABEL_HINTS)
        s_col = _pick_col(df, args.score or args.y, SCORE_HINTS)
        if not l_col or not s_col:
            raise ValueError("roc requires (--label and --score) or precomputed (fpr, tpr) columns")
        work = df.copy()
        work["__l"] = _parse_binary_series(work[l_col], pd_base.TRUE_VALUES, pd_base.FALSE_VALUES, f"label column '{l_col}'")
        work["__s"] = _to_float_series(work, s_col)
        for idx in work.index[work["__l"].isna() | work["__s"].isna()]:
            exclusions.append({"row": int(idx), "reason": "missing label or score"})
        valid = work[work["__l"].notna() & work["__s"].notna()].copy()
        valid["__g"] = valid[g_col].astype(str).str.strip() if g_col else "Model"
        for g, part in valid.groupby("__g", sort=False):
            fprs, tprs, auc = _compute_roc(part["__l"].astype(int).tolist(), part["__s"].astype(float).tolist())
            curves[g] = {"fpr": fprs, "tpr": tprs, "auc": round(auc, 4), "n": len(part),
                         "n_pos": int(part["__l"].sum()), "n_neg": int((part["__l"] == 0).sum())}
            for f, t in zip(fprs, tprs):
                derived_rows.append({"model": g, "fpr": round(f, 6), "tpr": round(t, 6)})

    log_ = [f"ROC computed for {len(curves)} curve(s): " + ", ".join(f"{g} AUC={v['auc']:.3f}" for g, v in curves.items())]
    return pd.DataFrame(derived_rows), log_, {"curves": curves, "exclusions": exclusions}


def draw_roc(derived, meta, width_mm, lang, journal, palette_name, font_mode, source_note):
    plt = pd_base.setup_matplotlib(lang, journal=journal, font_mode=font_mode)
    fig = pd_base.new_fig(plt, width_mm, 0.96)
    ax = fig.subplots()
    colors = _palette_colors(journal, palette_name)
    ax.plot([0, 1], [0, 1], ls="--", lw=0.8, color=pd_base.PALETTE["muted"], label="Chance (AUC = 0.500)")
    for i, (g, info) in enumerate(meta["curves"].items()):
        c = colors[i % len(colors)]
        ax.plot(info["fpr"], info["tpr"], color=c, lw=1.4, label=f"{g} (AUC = {info['auc']:.3f})", zorder=3)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("1 − Specificity (FPR)")
    ax.set_ylabel("Sensitivity (TPR)")
    ax.legend(loc="lower right", frameon=False, fontsize=6.5)
    pd_base.finish(fig, ["Trapezoidal AUC from supplied labels/scores; no unrequested CI assumed.", source_note], width_mm)
    return fig


# ---------------------------------------------------------------------------
# Unified runner & CLI
# ---------------------------------------------------------------------------

def run_clinical(args) -> int:
    try:
        df = pd_base.load(args.csv)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": f"cannot read CSV: {exc}"}, ensure_ascii=True))
        return 2

    if args.width_mm is None:
        args.width_mm = jp.resolve_width_mm(args.journal, args.column, default_column="single") if args.journal else 90.0

    source_note = ("Synthetic data" + (f" ({args.source})" if args.source else "") + ".") if args.synthetic else \
                  (f"Data source: {args.source}." if args.source else "Data source: not specified.")
    input_sha = _sha256(args.csv)

    dispatch = {
        "group-comparison": (prepare_group_comparison, draw_group_comparison),
        "survival": (prepare_survival, draw_survival),
        "time-course": (prepare_time_course, draw_time_course),
        "correlation": (prepare_correlation, draw_correlation),
        "roc": (prepare_roc, draw_roc),
    }
    prep_fn, draw_fn = dispatch[args.task]
    try:
        derived, processing, meta = prep_fn(df, args)
    except Exception as exc:
        print(json.dumps({"status": "needs_confirmation", "task": args.task, "error": str(exc)}, ensure_ascii=True))
        return 2

    if not args.out:
        print(json.dumps({"status": "suggest", "task": args.task, "processing_log": processing,
                          "exclusions": meta.get("exclusions", [])}, ensure_ascii=True, indent=2, default=str))
        return 0

    stem = args.name
    planned = [args.out / (stem + ext) for ext in (".svg", ".pdf", ".png", "_plot_table.csv", "_summary.json")]
    input_path = args.csv.resolve()
    for p in planned:
        rp = p.resolve()
        if rp == input_path or (rp.exists() and input_path.exists() and os.path.samefile(rp, input_path)):
            print(json.dumps({"status": "error", "error": f"refusing to overwrite input file '{args.csv}'"}, ensure_ascii=True))
            return 2

    fig = draw_fn(derived, meta, args.width_mm, args.lang, args.journal, args.palette, args.font_mode, source_note)
    args.out.mkdir(parents=True, exist_ok=True)
    out_svg = args.out / (stem + ".svg")
    for ext in ("svg", "pdf", "png"):
        fig.savefig(args.out / (stem + "." + ext), facecolor="white")
    sys.modules["matplotlib.pyplot"].close(fig)
    derived.to_csv(args.out / (stem + "_plot_table.csv"), index=False)

    qa = None
    qa_script = HERE / "qa_svg.py"
    if qa_script.is_file():
        qa_cmd = [sys.executable, "-B", str(qa_script), str(out_svg), "--json"]
        if args.journal:
            qa_cmd += ["--journal", args.journal]
        proc = subprocess.run(qa_cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
        try:
            qa_j = json.loads(proc.stdout)
            qa = {"returncode": proc.returncode, "summary": qa_j["summary"], "findings": qa_j["findings"]}
        except ValueError:
            qa = {"returncode": proc.returncode or 2, "error": proc.stderr[-300:]}

    status = "ok" if qa and qa.get("returncode") == 0 else "draft_qa_failed"
    outputs = [args.out / (stem + "." + e) for e in ("svg", "pdf", "png")] + [args.out / (stem + "_plot_table.csv")]
    summary = {
        "status": status, "task": args.task,
        "input": {"path": str(args.csv), "sha256": input_sha, "rows": int(len(df))},
        "width_mm": args.width_mm, "lang": args.lang,
        "journal": args.journal or "personal", "palette": args.palette or "personal", "font_mode": args.font_mode,
        "processing_log": processing, "exclusions": meta.get("exclusions", []),
        "meta": {k: v for k, v in meta.items() if k not in ("km", "indiv")},
        "source_note": source_note, "synthetic": args.synthetic,
        "derived_rows": int(len(derived)), "outputs": [str(p) for p in outputs],
        "qa_svg": qa, "reproduce": shlex.join(["python", Path(__file__).name] + sys.argv[1:]),
    }
    (args.out / (stem + "_summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"status": status, "task": args.task, "outputs": summary["outputs"],
                      "processing_log": processing, "qa_svg": qa.get("summary") if qa else None},
                     ensure_ascii=True, indent=2, default=str))
    return 0 if status == "ok" else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Clinical & wet-lab statistical figures with design-aware provenance.")
    p.add_argument("csv", type=Path)
    p.add_argument("--task", required=True, choices=list(CLINICAL_TASKS))
    p.add_argument("--out", type=Path)
    p.add_argument("--name", default="figure")
    p.add_argument("--journal", default=None, choices=list(jp.JOURNAL_CHOICES))
    p.add_argument("--column", default="single", choices=["single", "one-and-half", "double", "full"])
    p.add_argument("--width-mm", type=float, default=None)
    p.add_argument("--palette", default=None)
    p.add_argument("--font-mode", default="reproducible", choices=["reproducible", "journal"])
    p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--unit", default=None)
    p.add_argument("--dose-unit", default=None)
    p.add_argument("--time-unit", default=None)
    p.add_argument("--synthetic", action="store_true")
    p.add_argument("--source", default=None)
    p.add_argument("--x", default=None)
    p.add_argument("--y", default=None)
    p.add_argument("--time", default=None)
    p.add_argument("--event", default=None)
    p.add_argument("--label", default=None)
    p.add_argument("--score", default=None)
    for role in ("independent", "technical", "group"):
        p.add_argument(f"--{role}", action="append", default=None)
    # Task-specific explicit options
    p.add_argument("--style", default="box", choices=["box", "violin", "bar"])
    p.add_argument("--bracket", action="append", default=None, metavar="A:B:LABEL")
    p.add_argument("--stat", default=None, choices=["mann-whitney", "welch"])
    p.add_argument("--logrank", action="store_true")
    p.add_argument("--no-ci", action="store_true")
    p.add_argument("--stat-note", default=None)
    p.add_argument("--error", default="sd", choices=["sd", "sem", "iqr"])
    p.add_argument("--hide-individuals", action="store_true")
    p.add_argument("--trend", default=None, choices=["pearson", "spearman", "linear"])
    return p


def main(argv=None) -> int:
    return run_clinical(build_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
