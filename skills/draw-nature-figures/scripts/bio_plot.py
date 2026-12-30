"""Plot precomputed bioinformatics results. See references/bioinformatics.md."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

import bio_advanced
import journal_presets as jp

HERE = Path(__file__).resolve().parent
# Identifier columns, quantitative columns. Identifiers never pass through NA inference.
SCHEMAS = {
    "forest": ("label", "effect low high"),
    "enrichment": ("label", "nes q"),
    "evidence": ("gene study", "effect q"),
    "volcano": ("gene", "log2fc q"),
    "umap": ("id group", "x y"),
    "umap_feature": ("id", "x y value"),
    "spatial": ("id", "x y value"),
    "dot": ("gene group", "pct mean"),
    "rank": ("label", "score"),
}
OPTION = {
    "forest": {"reference"},
    "spatial": {"invert_y", "cmap", "scale_bar"},
    "volcano": {"fc_cutoff", "label_genes", "top_n"},
    "umap": {"label_clusters"},
    "umap_feature": {"cmap"},
    "dot": {"cmap"},
}
SCHEMAS.update(bio_advanced.SCHEMAS)
OPTION.update(bio_advanced.OPTIONS)
MISSING = {"", "NA", "N/A", "ND"}
PALETTE = list(jp.PERSONAL_CATEGORICAL)
INK = jp.PERSONAL_COLORS["ink"]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, f"duplicate option {k}")
        obj[k] = v
    return obj


def number(value, field):
    require(type(value) in (str, int, float), f"invalid {field}")
    x = float(value)
    require(math.isfinite(x), f"nonfinite {field}")
    return x


def labels(rows, key):
    return list(dict.fromkeys(row[key] for row in rows))


def read_panel(spec, base):
    require(isinstance(spec, dict), "expected a panel object")
    kind = spec["kind"]
    ids, values = SCHEMAS[kind]
    allowed = {"kind", "title", "file", "unit"} | OPTION.get(kind, set())
    if "q" in values.split():
        allowed.add("alpha")
    require(not set(spec) - allowed, f"{kind}: invalid option {set(spec) - allowed}")
    for key in ("title", "file", "unit"):
        require(isinstance(spec.get(key, "-"), str) and spec.get(key, "-").strip(), f"invalid {key}")
    require("title" in spec and "file" in spec, "each panel needs title and file")
    p = dict(spec)
    p.setdefault("unit", "unspecified")
    if "alpha" in allowed:
        p["alpha"] = number(p.get("alpha", 0.05), "alpha")
        require(0 < p["alpha"] <= 1, "alpha outside (0,1]")
    if kind == "forest":
        p["reference"] = number(p.get("reference", 0), "reference")
    if kind == "spatial":
        require(type(p.setdefault("invert_y", False)) is bool, "invert_y must be boolean")
        if "scale_bar" in p:
            sb = p["scale_bar"]
            require(isinstance(sb, dict) and set(sb) == {"length", "unit"},
                    "scale_bar must be {\"length\": <positive number>, \"unit\": <text>}")
            sb["length"] = number(sb["length"], "scale_bar.length")
            require(sb["length"] > 0 and isinstance(sb["unit"], str) and sb["unit"].strip(),
                    "invalid scale_bar length or unit")
    if "cmap" in p:
        require(isinstance(p["cmap"], str) and p["cmap"].strip(), "invalid cmap")
    if kind == "umap":
        require(type(p.setdefault("label_clusters", False)) is bool, "label_clusters must be boolean")
    if kind == "volcano":
        p["fc_cutoff"] = number(p.get("fc_cutoff", 0), "fc_cutoff")
        require(p["fc_cutoff"] >= 0, "negative fc_cutoff")
        if "label_genes" in p:
            lg = p["label_genes"]
            require(isinstance(lg, list) and all(isinstance(g, str) and g.strip() for g in lg),
                    "label_genes must be a list of gene names")
        if "top_n" in p:
            require(type(p["top_n"]) is int and 0 <= p["top_n"] <= 10, "top_n must be an integer in 0..10")
    file = base / p["file"]
    require(file.suffix.lower() in (".csv", ".tsv"), "use CSV or TSV")
    raw = file.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""),
                        delimiter="\t" if file.suffix.lower() == ".tsv" else ",", strict=True)
    head = [s.strip() for s in next(reader, [])]
    require(head and all(head) and len(head) == len(set(head)), f"{file}: missing or duplicate header")
    keys = ids.split()
    val_cols = values.split()
    if kind in ("forest", "enrichment") and "series" in head:
        keys.append("series")
    if kind == "gsea" and "metric" in head:
        val_cols.append("metric")
    expected = set(keys + val_cols)
    if kind in ("evidence", "upset"):
        flags = [s for s in head if s.startswith("set:")]
        require(all(s[4:].strip() for s in flags), "empty set name")
        expected.update(flags)
        p["sets"] = flags
        if kind == "evidence":
            p["membership"] = {}
    require(expected == set(head), f"{kind}: check columns {expected ^ set(head)}")
    seen, rows = set(), []
    for fields in reader:
        line = reader.line_num
        where = f"{file.name}:{line}"
        require(len(head) == len(fields), f"{where}: wrong column count")
        item = dict(zip(head, (x.strip() for x in fields)))
        key = tuple(item[k] for k in keys if k != "group" or kind not in ("umap", "pca"))
        if kind == "gsea":
            key = (item["rank"],)
        require(all(item[k] for k in keys), f"{where}: empty identifier")
        require(key not in seen, f"{where}: duplicate {key}")
        seen.add(key)
        item["line"] = line
        absent = []
        raw_vals = {}
        for k in val_cols:
            v = item[k]
            raw_vals[k] = v
            if kind == "evidence" and v in MISSING:
                absent.append(v)
                item[k] = None
            else:
                try:
                    item[k] = number(v, k)
                except ValueError as exc:
                    raise ValueError(f"{where}: invalid {k} ({v})") from exc
        if item.get("q") is not None:
            require(0 <= item["q"] <= 1, f"{where}: q outside [0,1]")
            item["significant"] = item["q"] < p["alpha"]
        if kind == "forest":
            require(item["low"] <= item["effect"] <= item["high"], f"{where}: invalid interval")
        if kind == "dot":
            require(0 <= item["pct"] <= 100, f"{where}: pct outside [0,100]")
        if kind == "evidence":
            membership = [item.pop(k) for k in flags]
            require(all(v in ("0", "1") for v in membership), f"{where}: use 0/1 for set flags")
            require(p["membership"].setdefault(item["gene"], membership) == membership,
                    f"{where}: inconsistent set membership")
            if absent:
                require(
                    len(absent) == len(val_cols),
                    f"{where}: inconsistent one-sided missing value in evidence row "
                    f"(effect={raw_vals['effect']!r}, q={raw_vals['q']!r}); "
                    "both effect and q must be numeric or both missing/ND",
                )
                item["state"] = "ND" if "ND" in absent else "missing"
                item["significant"] = None
            elif item["effect"] == 0:
                item["state"] = "zero"
            elif item["significant"]:
                item["state"] = "up" if item["effect"] > 0 else "down"
            else:
                item["state"] = "ns"
        rows.append(item)
    require(rows, f"{file}: no rows")
    if kind in ("evidence", "dot"):
        p["absent_cells"] = len(labels(rows, keys[0])) * len(labels(rows, keys[1])) - len(rows)
    if kind == "rank":
        p["order"] = [r["label"] for r in sorted(rows, key=lambda r: -r["score"])]
    if kind == "volcano":
        cutoff = p["fc_cutoff"]
        p["zero_q_count"] = sum(r["q"] == 0 for r in rows)
        p["zero_q_height"] = max((-math.log10(r["q"]) for r in rows if r["q"]),
                                 default=0)
        p["zero_q_height"] = max(p["zero_q_height"], -math.log10(p["alpha"])) + 1
        p["up_count"] = sum(1 for r in rows if r["significant"] and r["log2fc"] > cutoff)
        p["down_count"] = sum(1 for r in rows if r["significant"] and r["log2fc"] < -cutoff)
    for k in ("series", "group") if kind != "dot" else ():
        if k in head:
            max_levels = 20 if kind == "umap" else len(PALETTE)
            require(len(labels(rows, k)) <= max_levels, f"split into panels with <={max_levels} {k} levels")
    p.update(rows=rows, sha256=sha(raw), excluded=[])
    if kind in bio_advanced.SCHEMAS:
        bio_advanced.validate(p, base=base)
    return p


def estimates(ax, p, palette=PALETTE):
    rows, kind = p["rows"], p["kind"]
    order = p.get("order", labels(rows, "label"))
    series = labels(rows, "series") if "series" in rows[0] else [""]
    ref = p.get("reference", 0)
    ax.axvline(ref, lw=.7, ls="--", color="#90A4B4")
    ax.grid(axis="x", color="#E6EBEF", lw=.4)
    seen = set()
    for r in rows:
        j = series.index(r.get("series", ""))
        c = palette[j % len(palette)]
        y = order.index(r["label"]) + .78 * ((j+.5) / len(series) - .5)
        v = r[{"forest": "effect", "enrichment": "nes", "rank": "score"}[kind]]
        if kind == "forest":
            ax.hlines(y, r["low"], r["high"], colors=c, lw=1)
            ax.plot([r["low"], r["high"]], [y, y], "|", ms=4, color=c)
        else:
            ax.hlines(y, 0, v, colors=c, alpha=.5, lw=1.3)
        ax.plot(v, y, marker="os^DvP<X"[j], ms=4, color=c, ls="none",
                mfc=c if r.get("significant", True) else "white",
                label=series[j] if j not in seen else None)
        seen.add(j)
    ax.set_yticks(range(len(order)), order)
    ax.set_ylim(len(order)-.5, -.5)
    ax.set_xlabel(("NES   (filled if q < %g)" % p["alpha"]) if kind == "enrichment" else p["unit"])
    if series != [""]:
        ax.legend(loc="upper left", bbox_to_anchor=(0, -.19), ncol=min(3, len(series)), borderaxespad=0)


def matrix(ax, p, palette=PALETTE):
    from matplotlib.patches import Rectangle
    rows = p["rows"]
    is_dot = p["kind"] == "dot"
    field = "group" if is_dot else "study"
    xs, ys = labels(rows, field), labels(rows, "gene")
    x, y = [xs.index(r[field]) for r in rows], [ys.index(r["gene"]) for r in rows]
    ticks = xs + [k[4:] for k in p.get("sets", [])]
    ax.set_xticks(range(len(ticks)), ticks, rotation=70 if len(ticks) > 7 else 35, ha="right", rotation_mode="anchor")
    ax.set_yticks(range(len(ys)), ys)
    ax.set(xlim=(-.5, len(ticks)-.5), ylim=(len(ys)-.5, -.5))
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    if is_dot:
        zeros = [(a, b) for a, b, r in zip(x, y, rows) if r["pct"] == 0]
        if zeros:
            zx, zy = zip(*zeros)
            ax.scatter(zx, zy, s=18, marker="+", color="#657487", lw=.7)
        sc = ax.scatter(x, y, s=[.95*r["pct"] for r in rows],
                        c=[r["mean"] for r in rows],
                        cmap=jp.resolve_colormap(p.get("cmap"), "viridis"), linewidths=0)
        ax.figure.colorbar(sc, ax=ax, shrink=.65, label=p["unit"]).solids.set_rasterized(False)
        from matplotlib.lines import Line2D
        handles = [Line2D([], [], marker="o", ls="none", color="#657487", mew=0,
                          ms=math.sqrt(.95*n), label=f"{n}%") for n in (10, 50, 100)]
        ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, 1),
                  ncol=3, columnspacing=.9, borderaxespad=0, handletextpad=.25)
        ax.set_xlabel("Area = % expressing\n+ = 0%   ·   blank = absent")
        return
    colors = {"down": palette[0], "up": palette[1 % len(palette)], "ns": "#EAF0F5", "zero": "#EAF0F5"}
    for a, b, r in zip(x, y, rows):
        state = r["state"]
        ax.add_patch(Rectangle((a-.485, b-.47), .97, .94, fc=colors.get(state, "white"), ec="none"))
        symbol = {"missing": "–", "ND": "ND", "zero": "0"}.get(state)
        if not symbol:
            symbol = "↑" if r["effect"] > 0 else "↓"
        ax.text(a, b, symbol, va="center", ha="center",
                color="white" if state in ("down", "up") else INK)
    if p["sets"]:
        set_color = palette[2 % len(palette)]
        ax.axvline(len(xs)-.5, color="#B8C6D2", lw=.6)
        for j, gene in enumerate(ys):
            for i, bit in enumerate(p["membership"][gene]):
                ax.plot(len(xs)+i, j, "o", ms=4, mew=.65, mec=set_color,
                        mfc=set_color if bit == "1" else "white")
    ax.set_xlabel(f"Blue / orange if q < {p['alpha']:g}   ·   grey otherwise\n"
                  "– missing   ·   ND undetected   ·   blank absent"
                  + ("\nFilled = in set   ·   open = outside set" if p["sets"] else ""))


def _place_volcano_labels(ax, rows, p):
    """Deterministically label selected/top volcano genes without text overlap."""
    explicit = list(p.get("label_genes") or [])
    top_n = int(p.get("top_n", 0) or 0)
    if not explicit and top_n <= 0:
        p["labeled_genes"] = []
        return
    cutoff = p["fc_cutoff"]
    by_gene = {r["gene"]: r for r in rows}

    def y_of(r):
        return p["zero_q_height"] if r["q"] == 0 else -math.log10(r["q"])

    selected = []
    seen = set()
    for g in explicit:
        if g in by_gene and g not in seen:
            selected.append(by_gene[g])
            seen.add(g)
    if top_n > 0:
        up = [r for r in rows if r["significant"] and r["log2fc"] > cutoff and r["gene"] not in seen]
        down = [r for r in rows if r["significant"] and r["log2fc"] < -cutoff and r["gene"] not in seen]
        up.sort(key=lambda r: (y_of(r), abs(r["log2fc"])), reverse=True)
        down.sort(key=lambda r: (y_of(r), abs(r["log2fc"])), reverse=True)
        for r in up[:top_n] + down[:top_n]:
            selected.append(r)
            seen.add(r["gene"])
    if not selected:
        p["labeled_genes"] = []
        return

    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    x_span = max(x1 - x0, 1e-6)
    y_span = max(y1 - y0, 1e-6)
    x0 -= 0.14 * x_span
    x1 += 0.14 * x_span
    y1 += 0.18 * y_span
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    x_span = x1 - x0
    y_span = y1 - y0
    min_dy = 0.105 * y_span

    placed_genes = []
    left_side = sorted([r for r in selected if r["log2fc"] < 0], key=lambda r: y_of(r), reverse=True)
    right_side = sorted([r for r in selected if r["log2fc"] >= 0], key=lambda r: y_of(r), reverse=True)

    for side_rows, is_right in ((right_side, True), (left_side, False)):
        used_y = []
        for r in side_rows:
            px, py = r["log2fc"], y_of(r)
            ty = min(py + 0.04 * y_span, y1 - 0.05 * y_span)
            for uy in used_y:
                if abs(ty - uy) < min_dy:
                    ty = uy - min_dy
            if ty < y0 + 0.10 * y_span:
                continue
            used_y.append(ty)
            if is_right:
                tx = min(px + 0.06 * x_span, x1 - 0.22 * x_span)
                ha = "left"
                if tx <= px + 0.01 * x_span:
                    tx = max(px - 0.05 * x_span, x0 + 0.22 * x_span)
                    ha = "right"
            else:
                tx = max(px - 0.06 * x_span, x0 + 0.22 * x_span)
                ha = "right"
                if tx >= px - 0.01 * x_span:
                    tx = min(px + 0.05 * x_span, x1 - 0.22 * x_span)
                    ha = "left"
            ax.annotate(
                r["gene"], xy=(px, py), xytext=(tx, ty),
                fontsize=6.0, color=INK, ha=ha, va="center",
                arrowprops=dict(arrowstyle="-", color="#657487", lw=0.45, shrinkA=0, shrinkB=1.5),
            )
            placed_genes.append(r["gene"])
    p["labeled_genes"] = placed_genes


def scatter(ax, p, palette=PALETTE):
    rows, kind = p["rows"], p["kind"]
    def col(key):
        return [r[key] for r in rows]
    style = dict(s=7 if len(rows) < 1000 else 2, lw=0, rasterized=len(rows) > 2000)
    p["rasterized_points"] = style["rasterized"]
    if kind == "volcano":
        from matplotlib.lines import Line2D
        cutoff = p["fc_cutoff"]
        ax.axhline(-math.log10(p["alpha"]), color="#657487", ls="--", lw=.6)
        for x in sorted({-cutoff, cutoff}):
            ax.axvline(x, color="#657487", lw=.6, ls=":")
        for zero in (False, True):
            group = [r for r in rows if (r["q"] == 0) == zero]
            if not group:
                continue
            colors = [palette[int(r["log2fc"] > 0) % len(palette)] if r["significant"] and
                      abs(r["log2fc"]) > cutoff else "#A4AFBB" for r in group]
            ax.scatter([r["log2fc"] for r in group],
                       [p["zero_q_height"] if zero else -math.log10(r["q"]) for r in group],
                       c=colors, marker="^" if zero else "o", **style)
        _place_volcano_labels(ax, rows, p)
        handles = [
            Line2D([], [], marker="o", ls="none", color=palette[1 % len(palette)], mew=0, ms=4,
                   label=f"Up ({p.get('up_count', 0)})"),
            Line2D([], [], marker="o", ls="none", color=palette[0], mew=0, ms=4,
                   label=f"Down ({p.get('down_count', 0)})"),
            Line2D([], [], marker="o", ls="none", color="#A4AFBB", mew=0, ms=4, label="NS"),
        ]
        ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.0),
                  ncol=3, columnspacing=0.8, borderaxespad=0, handletextpad=0.25, frameon=False)
        ax.set(xlabel="log2 fold change" + ("   (triangle = q reported as 0)" if p["zero_q_count"] else ""),
               ylabel="−log10 q")
    elif kind == "umap":
        groups = labels(rows, "group")
        colors = jp.extended_categorical(palette, len(groups))
        centroids = []
        for i, g in enumerate(groups):
            subset = [r for r in rows if r["group"] == g]
            xs_g = sorted(r["x"] for r in subset)
            ys_g = sorted(r["y"] for r in subset)
            ax.scatter([r["x"] for r in subset], [r["y"] for r in subset],
                       color=colors[i], label=g, **style)
            centroids.append((g, xs_g[len(xs_g) // 2], ys_g[len(ys_g) // 2]))
        ax.set(xlabel="UMAP 1", ylabel="UMAP 2", aspect="equal")
        if p.get("label_clusters"):
            x0, x1 = ax.get_xlim()
            y0, y1 = ax.get_ylim()
            min_dx = 0.14 * max(x1 - x0, 1e-6)
            min_dy = 0.085 * max(y1 - y0, 1e-6)
            placed = []
            for g, cx, cy in centroids:
                ny = cy
                for px, py in placed:
                    if abs(cx - px) < min_dx and abs(ny - py) < min_dy:
                        ny = py + min_dy
                placed.append((cx, ny))
                ax.text(cx, ny, g, ha="center", va="center", fontsize=6.0, fontweight="bold",
                        color=INK, bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.78))
            if len(groups) <= 10:
                ax.legend(loc="center left", bbox_to_anchor=(1, .5), frameon=False)
        else:
            ncol = 2 if len(groups) > 10 else 1
            ax.legend(loc="center left", bbox_to_anchor=(1, .5), ncol=ncol,
                      fontsize=6.0 if ncol > 1 else None, frameon=False)
    elif kind == "umap_feature":
        cmap = jp.resolve_colormap(p.get("cmap"), "nature_seq")
        sc = ax.scatter(col("x"), col("y"), c=col("value"), cmap=cmap, **style)
        ax.figure.colorbar(sc, ax=ax, label=p["unit"], shrink=.7).solids.set_rasterized(False)
        ax.set(xlabel="UMAP 1", ylabel="UMAP 2", aspect="equal")
    else:
        cmap = jp.resolve_colormap(p.get("cmap"), "viridis")
        sc = ax.scatter(col("x"), col("y"), c=col("value"), cmap=cmap, **style)
        ax.figure.colorbar(sc, ax=ax, label=p["unit"], shrink=.7).solids.set_rasterized(False)
        ax.set(xlabel="x", ylabel="y", aspect="equal")
        if p["invert_y"]:
            ax.invert_yaxis()
        if p.get("scale_bar"):
            sb = p["scale_bar"]
            x0, x1 = ax.get_xlim()
            y_bot, y_top = ax.get_ylim()
            y_dir = y_top - y_bot  # positive normally, negative when y is inverted
            y_bot_new = y_bot - 0.16 * y_dir
            ax.set_ylim(y_bot_new, y_top)
            x_end = x1 - 0.04 * (x1 - x0)
            x_start = x_end - sb["length"]
            y_bar = y_bot_new + 0.045 * (y_top - y_bot_new)
            ax.plot([x_start, x_end], [y_bar, y_bar], color=INK, lw=1.8, solid_capstyle="butt")
            y_txt = y_bar + 0.025 * (y_top - y_bot_new)
            ax.text((x_start + x_end) / 2.0, y_txt, f"{sb['length']:g} {sb['unit']}",
                    ha="center", va="bottom", fontsize=6.0, color=INK)


def draw(panels, columns, source, dest, *, journal="personal", width_mm=None,
         palette_name=None, font_mode="reproducible", lang="en"):
    import matplotlib as mpl
    mpl.use("Agg")
    import matplotlib.pyplot as plt
    import warnings
    style = HERE.parent / "assets/kdense/nature.mplstyle"
    legacy_mode = (journal == "personal" and width_mm is None and palette_name is None
                   and font_mode == "reproducible" and lang == "en")
    if legacy_mode:
        palette = list(PALETTE)
        opts = {"text.parse_math": False, "text.usetex": False, "axes.titleweight": "bold",
                "axes.titlesize": 9, "axes.edgecolor": INK, "text.color": INK, "axes.labelcolor": INK,
                "font.sans-serif": ["DejaVu Sans", "Noto Sans CJK SC", "Microsoft YaHei"],
                "svg.hashsalt": "bio-r5", "savefig.dpi": 360}
        width_in = 7.1
        style_stack = [str(style), opts]
    else:
        rc = jp.matplotlib_rc(journal, palette=palette_name, font_mode=font_mode, lang=lang)
        palette = rc.pop("_palette_colors")
        rc.pop("_palette_name", None)
        rc["svg.hashsalt"] = "bio-r5"
        rc.setdefault("savefig.dpi", 360)
        # Preserve safe minimum 6 pt ticks/legend for Science/Cell/PNAS journal checks
        spec = jp.get_journal_spec(journal)
        min_pt = float(spec["min_font_pt"])
        for k in ("font.size", "axes.labelsize", "xtick.labelsize", "ytick.labelsize", "legend.fontsize"):
            if float(rc.get(k, min_pt)) < min_pt:
                rc[k] = min_pt
        width_in = float(width_mm) / 25.4
        style_stack = [str(style), rc]
    nrow = math.ceil(len(panels) / columns)
    heights = [2.6] * nrow
    for i, p in enumerate(panels):
        rows = p["rows"]
        if p["kind"] in bio_advanced.SCHEMAS:
            heights[i//columns] = max(heights[i//columns], bio_advanced.height(p))
            continue
        n = len(labels(rows, "gene")) if p["kind"] in ("dot", "evidence") else (
            len(rows) if "label" in rows[0] else 0)
        heights[i//columns] = max(heights[i//columns], 1.4 + (.17 if "label" in rows[0] else .215)*n)
    with plt.style.context(style_stack), warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always", UserWarning)
        fig, axes = plt.subplots(nrow, columns, squeeze=False, layout="constrained",
                                 figsize=(width_in, sum(heights)+.32), gridspec_kw={"height_ratios": heights})
        for i, ax in enumerate(axes.flat):
            if i >= len(panels):
                ax.remove()
                continue
            p = panels[i]
            ax.set_gid(f"panel-{i+1}-{p['kind']}")
            tag = jp.panel_label_for(i, journal) if len(panels) > 1 else ""
            top_pad = 21 if p["kind"] in ("dot", "communication", "volcano") else 9
            ax.set_title((tag + "   " if tag else "") + p["title"], loc="left", pad=top_pad)
            if p["kind"] in bio_advanced.SCHEMAS:
                bio_advanced.draw(ax, p, palette)
            elif p["kind"] in ("forest", "rank", "enrichment"):
                estimates(ax, p, palette)
            elif p["kind"] in ("dot", "evidence"):
                matrix(ax, p, palette)
            else:
                scatter(ax, p, palette)
        fig.get_layout_engine().set(w_pad=.085, h_pad=.085)
        fig.supxlabel(source, fontsize=6.5, color="#657487")
        for ext in ("svg", "pdf", "png"):
            fig.savefig(dest / ("figure." + ext))
        plt.close(fig)
        return sorted(set(str(w.message) for w in ws if issubclass(w.category, UserWarning)))


def execute(args):
    out = args.out.resolve()
    require(not out.exists(), f"output already exists: {out}")
    raw = args.spec.read_bytes()
    cfg = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(cfg, dict) and set(cfg) <= {"panels", "columns"}, "unknown layout setting")
    items = cfg["panels"]
    require(isinstance(items, list) and 1 <= len(items) <= 8, "provide 1–8 panels")
    cols = cfg.get("columns", min(2, len(items)))
    require(type(cols) is int and 1 <= cols <= min(2, len(items)), "invalid columns")
    panels = [read_panel(p, args.spec.parent) for p in items]
    source = "Synthetic data" if args.synthetic else args.source.strip()
    require(source, "provide a source")

    journal = args.journal or "personal"
    spec = jp.get_journal_spec(journal)
    if args.width_mm is not None:
        width_mm = jp.resolve_width_mm(journal, args.width_mm)
    elif args.column is not None:
        width_mm = jp.resolve_width_mm(journal, args.column)
    elif journal != "personal":
        width_mm = jp.resolve_width_mm(journal, "single" if cols == 1 else "full")
    else:
        width_mm = None
    resolved_palette = args.palette or spec["default_palette"]
    palette_colors = jp.get_palette(resolved_palette)

    command = [sys.executable, str(Path(__file__).resolve()), str(args.spec.resolve()),
               "--out", str(out.with_name(out.name + "-replay"))]
    command += ["--synthetic"] if args.synthetic else ["--source", source]
    if args.journal:
        command += ["--journal", args.journal]
    if args.column:
        command += ["--column", args.column]
    if args.width_mm is not None:
        command += ["--width-mm", str(args.width_mm)]
    if args.palette:
        command += ["--palette", args.palette]
    if args.font_mode != "reproducible":
        command += ["--font-mode", args.font_mode]
    if args.lang != "en":
        command += ["--lang", args.lang]

    report = dict(
        version="R6", source=source, synthetic=args.synthetic, spec_sha256=sha(raw),
        columns=cols, journal=journal, width_mm=round(width_mm, 3) if width_mm else 180.34,
        palette=resolved_palette, font_mode=args.font_mode, lang=args.lang,
        accessibility=jp.audit_palette_accessibility(palette_colors, name=resolved_palette),
        panels=panels, reproduce_argv=command,
        reproduce=subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp) / "result"
        dest.mkdir()
        report["render_warnings"] = draw(
            panels, cols, source, dest,
            journal=journal, width_mm=width_mm, palette_name=args.palette,
            font_mode=args.font_mode, lang=args.lang,
        )
        qa = [sys.executable, "-B", str(HERE / "qa_svg.py"), "figure.svg", "--json"]
        if args.journal:
            qa += ["--journal", args.journal]
        if any(p.get("rasterized_points") for p in panels):
            qa.append("--allow-raster")
        run = subprocess.run(qa, capture_output=True, encoding="utf-8", cwd=dest,
                             env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=180)
        (dest / "qa.json").write_text(run.stdout, encoding="utf-8")
        report["qa"] = json.loads(run.stdout).get("summary", {})
        bad = run.returncode or report["qa"].get("errors", 1) or report["render_warnings"]
        report["status"] = "draft" if bad else "ok"
        (dest / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                       allow_nan=False), encoding="utf-8")
        require(not out.exists(), "output directory appeared during rendering")
        dest.rename(out)
    print(json.dumps(dict(status=report["status"], output=str(out), qa=report["qa"],
                          warnings=report["render_warnings"])))
    return int(bool(bad))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="JSON layout with panels and relative CSV/TSV files")
    parser.add_argument("--out", required=True, type=Path, help="new output folder")
    parser.add_argument("--journal", default=None, choices=list(jp.JOURNAL_CHOICES),
                        help="target journal preset (nature, science, cell, pnas, personal)")
    parser.add_argument("--column", default=None, choices=["single", "one-and-half", "double", "full"],
                        help="named journal column width (default: single for 1 col, full for 2 cols when --journal is set)")
    parser.add_argument("--width-mm", type=float, default=None, help="explicit figure width in millimetres")
    parser.add_argument("--palette", default=None, help="palette preset name (e.g. personal, okabe_ito_on_white, tol_muted)")
    parser.add_argument("--font-mode", default="reproducible", choices=["reproducible", "journal"],
                        help="reproducible = DejaVu Sans first (cross-platform identical); journal = Arial/Helvetica first")
    parser.add_argument("--lang", default="en", choices=["en", "zh"], help="add CJK fallback font when 'zh'")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--source")
    src.add_argument("--synthetic", action="store_true")
    try:
        return execute(parser.parse_args())
    except (KeyError, TypeError, ValueError, OSError, csv.Error, OverflowError,
            subprocess.SubprocessError, ImportError) as exc:
        print(json.dumps(dict(status="invalid", error=str(exc))))
        return 2


if __name__ == "__main__":
    sys.exit(main())
