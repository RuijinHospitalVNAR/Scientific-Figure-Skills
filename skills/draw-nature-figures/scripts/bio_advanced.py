"""R6/P1 advanced bioinformatics panels. Inputs are fitted scores, set membership or explicit interactions."""
from collections import Counter
import csv
import io
import math
from pathlib import Path

SCHEMAS = {
    "heatmap": ("feature sample", "value"),
    "pca": ("id group", "pc1 pc2"),
    "gsea": ("", "rank running_es hit"),
    "upset": ("id", ""),
    "network": ("source target", "r q"),
    "communication": ("sender receiver ligand receptor", "score q"),
}
OPTIONS = {
    "heatmap": {"cluster", "center", "annotate", "col_annotations"},
    "pca": {"variance"},
    "gsea": {"nes", "q"},
    "upset": {"show_set_sizes"},
    "network": {"layers", "layout", "shared_feature_ids"},
    "communication": {"color_by"},
}
try:
    from journal_presets import PERSONAL_BIO_ACCENTS as _ACC
    BLUE, ORANGE, TEAL, LIGHT, MUTED = _ACC["blue"], _ACC["orange"], _ACC["teal"], _ACC["light"], _ACC["muted"]
except ImportError:  # pragma: no cover
    BLUE, ORANGE, TEAL, LIGHT, MUTED = "#416F95", "#BA602B", "#337F77", "#E6EDF2", "#61778B"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def numeric(x):
    return type(x) in (int, float) and math.isfinite(x)


def unique(rows, *fields):
    return list(dict.fromkeys(tuple(row[k] for k in fields) for row in rows))


def categories(rows, key):
    return [item[0] for item in unique(rows, key)]


def _read_col_annotations(path: Path, expected_samples: list[str]) -> dict:
    check(path.suffix.lower() in (".csv", ".tsv"), "col_annotations must be CSV or TSV")
    raw = path.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""),
                        delimiter="\t" if path.suffix.lower() == ".tsv" else ",", strict=True)
    head = [s.strip() for s in next(reader, [])]
    check(len(head) >= 2 and head[0] == "sample" and len(head) == len(set(head)),
          "col_annotations needs 'sample' as first column plus >=1 annotation track")
    tracks = head[1:]
    check(len(tracks) <= 3, "col_annotations supports at most 3 tracks per heatmap")
    by_sample = {}
    for fields in reader:
        check(len(fields) == len(head), f"{path.name}:{reader.line_num}: wrong column count")
        vals = [x.strip() for x in fields]
        sid = vals[0]
        check(sid and sid not in by_sample, f"{path.name}:{reader.line_num}: empty or duplicate sample {sid!r}")
        check(all(vals[1:]), f"{path.name}:{reader.line_num}: empty annotation value for {sid}")
        by_sample[sid] = dict(zip(tracks, vals[1:]))
    missing = [s for s in expected_samples if s not in by_sample]
    check(not missing, f"col_annotations missing samples: {missing[:5]}")
    return {"tracks": tracks, "by_sample": {s: by_sample[s] for s in expected_samples}}


def cluster_data(p, base=None):
    rows = p["rows"]
    names, samples = categories(rows, "feature"), categories(rows, "sample")
    check(len(rows) == len(names)*len(samples), "heatmap needs a complete rectangular table")
    check(type(p.setdefault("annotate", False)) is bool, "annotate must be boolean")
    mode = p.setdefault("cluster", "both")
    check(mode in ("rows", "columns", "both", "none"), "invalid cluster mode")
    check("center" not in p or numeric(p["center"]), "center must be finite")
    if "col_annotations" in p:
        check(isinstance(p["col_annotations"], str) and p["col_annotations"].strip(),
              "col_annotations must be a relative CSV/TSV path")
        check(base is not None, "base path required to resolve col_annotations")
        p["_col_ann"] = _read_col_annotations(Path(base) / p["col_annotations"], samples)
    values = {(r["feature"], r["sample"]): r["value"] for r in rows}
    matrix = [[values[g, s] for s in samples] for g in names]
    for axis, ids, vectors in (("row", names, matrix), ("column", samples, list(zip(*matrix)))):
        order = list(range(len(ids)))
        if mode in ("both", axis+"s") and len(ids) > 1:
            import scipy
            from scipy.cluster.hierarchy import linkage, dendrogram
            tree = linkage(vectors, method="average", metric="euclidean")
            order = dendrogram(tree, no_plot=True)["leaves"]
            p[axis+"_linkage"] = tree.tolist()
            p.update(method="average", metric="euclidean", scipy_version=scipy.__version__)
        p[axis+"_order"] = [ids[i] for i in order]


def validate(p, base=None):
    kind, rows = p["kind"], p["rows"]
    if kind == "heatmap":
        cluster_data(p, base=base)
    elif kind == "pca":
        if "variance" in p:
            v = p["variance"]
            check(isinstance(v, list) and len(v) == 2 and all(numeric(x) for x in v)
                  and 0 <= v[1] <= v[0] and sum(v) <= 100.000001,
                  "variance must be descending PC1,PC2 percentages totaling at most 100")
    elif kind == "gsea":
        previous = 0
        for i, row in enumerate(rows, 1):
            check(row["rank"] == i, "ranks must run from 1 to N in order")
            check(row["hit"] in (0, 1), "hit must be 0 or 1")
            current = row["running_es"]
            check(abs(current) <= 1.000001, "running ES outside [-1,1]")
            delta = current-previous
            check(delta >= -1e-6 if row["hit"] else delta <= 1e-6,
                  f"line {row['line']}: running ES contradicts hit flag")
            previous = current
        count = sum(int(r["hit"]) for r in rows)
        check(0 < count < len(rows) and abs(previous) <= 1e-5, "need hits, misses and terminal ES near 0")
        peak = max(rows, key=lambda r: abs(r["running_es"]))
        check(abs(peak["running_es"]) > 0, "empty running signal")
        if "nes" in p:
            check(numeric(p["nes"]), "gsea nes must be finite number")
        if "q" in p:
            check(numeric(p["q"]) and 0 <= p["q"] <= 1, "gsea q outside [0,1]")
        p.update(hit_count=count, peak_rank=int(peak["rank"]), peak_es=peak["running_es"],
                 has_metric=("metric" in rows[0]))
    elif kind == "upset":
        fields = p["sets"]
        check(len(fields) >= 2, "provide at least two set: columns")
        check(type(p.setdefault("show_set_sizes", False)) is bool, "show_set_sizes must be boolean")
        counts = Counter()
        for r in rows:
            check(all(r[k] in ("0", "1") for k in fields), f"line {r['line']}: expected set flags 0/1")
            counts["".join(r[k] for k in fields)] += 1
        p["outside"] = counts.pop("0"*len(fields), 0)
        check(counts, "no items in any set")
        p["totals"] = [sum(int(r[k]) for r in rows) for k in fields]
        p["intersections"] = [dict(bits=b, count=c) for b, c in
                              sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
    elif kind == "network":
        layers = p.get("layers")
        check(isinstance(layers, list) and len(layers) == 2 and
              all(isinstance(x, str) and x.strip() for x in layers) and
              layers[0].strip() != layers[1].strip(), "specify two distinct layers")
        layout_mode = p.setdefault("layout", "bipartite")
        check(layout_mode in ("bipartite", "circular"), "network layout must be 'bipartite' or 'circular'")
        shared_ids = p.setdefault("shared_feature_ids", False)
        check(type(shared_ids) is bool, "shared_feature_ids must be boolean")
        check(all(-1 <= r["r"] <= 1 for r in rows), "correlation outside [-1,1]")
        left = categories(rows, "source")
        right = categories(rows, "target")
        if not shared_ids:
            seen_undirected = {}
            for r in rows:
                pair = tuple(sorted((r["source"], r["target"])))
                if pair in seen_undirected:
                    check(
                        False,
                        f"{p['file']}:{r['line']}: duplicate undirected pair ({r['source']}, {r['target']}) "
                        f"already seen at line {seen_undirected[pair]}",
                    )
                seen_undirected[pair] = r["line"]
            overlap = sorted(set(left) & set(right))
            if overlap:
                bad_lines = sorted({r["line"] for r in rows if r["source"] in overlap or r["target"] in overlap})
                check(
                    False,
                    f"{p['file']}: lines {bad_lines}: identifier(s) {overlap} appear in both "
                    f"'{layers[0]}' (source) and '{layers[1]}' (target); qualify layer-specific IDs "
                    f"(e.g. '{layers[0]}:{overlap[0]}' vs '{layers[1]}:{overlap[0]}') or set "
                    '"shared_feature_ids": true if both layers intentionally share feature symbols',
                )
        p.update(left=left, right=right)
    elif kind == "communication":
        check(all(r["score"] >= 0 for r in rows), "negative communication score")
        color_by = p.setdefault("color_by", "binary")
        check(color_by in ("binary", "q"), "communication color_by must be 'binary' or 'q'")
        p["absent_cells"] = (len(unique(rows, "sender", "receiver")) *
                             len(unique(rows, "ligand", "receptor")) - len(rows))
        p["max_score"] = max(r["score"] for r in rows)


def height(p):
    kind = p["kind"]
    if kind == "heatmap":
        extra = 0.24 * len(p["_col_ann"]["tracks"]) if "_col_ann" in p else 0.0
        return 1.65 + .185*len(p["row_order"]) + extra
    if kind == "network":
        if p.get("layout") == "circular":
            return 3.0
        return 1.65 + .26*max(len(p["left"]), len(p["right"]))
    if kind == "communication":
        return 2.0 + .28*len(unique(p["rows"], "ligand", "receptor"))
    if kind == "upset":
        return 2.0 + .24*len(p["sets"])
    if kind == "gsea" and p.get("has_metric"):
        return 3.1
    return 2.8


def heatmap(ax, p, palette=None):
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import MaxNLocator
    x, y = p["column_order"], p["row_order"]
    data = {(r["feature"], r["sample"]): r["value"] for r in p["rows"]}
    values = [[data[g, s] for s in x] for g in y]
    kwargs = {"cmap": "viridis"}
    if "center" in p:
        mid = p["center"]
        radius = max(abs(t-mid) for t in data.values()) or 1
        kwargs = dict(vmin=mid-radius, vmax=mid+radius,
                      cmap=LinearSegmentedColormap.from_list("signed", [BLUE, "#F8FAFB", ORANGE]))
    mesh = ax.pcolormesh(values, ec="white", lw=.35, **kwargs)
    if p["annotate"]:
        for i, row in enumerate(values):
            for j, val in enumerate(row):
                r, g, b, _ = mesh.cmap(mesh.norm(val))
                tone = "white" if .2126*r + .7152*g + .0722*b < .53 else "#152638"
                ax.text(j+.5, i+.5, f"{val:.3g}", ha="center", va="center", color=tone, size=6.5)
    cb = ax.figure.colorbar(mesh, ax=ax, shrink=.64, pad=.04, label=p["unit"], ticks=MaxNLocator(5))
    cb.solids.set_rasterized(False)
    w, h = len(x), len(y)

    # Optional ComplexHeatmap-style top sample annotation tracks
    ann_band = 0.0
    if "_col_ann" in p:
        ann = p["_col_ann"]
        tracks = ann["tracks"]
        ann_palette = list(palette or [TEAL, "#786697", ORANGE, BLUE, "#A3516D", "#95812D"])
        strip_h = max(0.38, 0.055 * h)
        gap_h = 0.10 * strip_h
        legend_items = []
        color_cursor = 0
        for ti, track in enumerate(tracks):
            levels = list(dict.fromkeys(ann["by_sample"][s][track] for s in x))
            lvl_color = {}
            for lv in levels:
                lvl_color[lv] = ann_palette[color_cursor % len(ann_palette)]
                color_cursor += 1
                legend_items.append((f"{track}:{lv}", lvl_color[lv]))
            y_top = -(ti + 1) * (strip_h + gap_h)
            for j, s in enumerate(x):
                ax.add_patch(Rectangle((j, y_top), 1.0, strip_h,
                                       fc=lvl_color[ann["by_sample"][s][track]], ec="white", lw=0.4))
            ax.text(-0.18, y_top + strip_h * 0.5, track, ha="right", va="center", fontsize=6, color="#223245")
        ann_band = len(tracks) * (strip_h + gap_h) + 0.18
        from matplotlib.patches import Patch
        handles = [Patch(fc=c, ec="none", label=lbl) for lbl, c in legend_items[:8]]
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, -0.22),
                  ncol=min(3, len(handles)), frameon=False, fontsize=6, handlelength=1.0, columnspacing=0.8)

    right = top = 0
    for axis in ("column", "row"):
        if axis+"_linkage" not in p:
            continue
        from scipy.cluster.hierarchy import dendrogram
        import numpy as np
        d = dendrogram(np.asarray(p[axis+"_linkage"]), no_plot=True)
        maximum = max(max(ds) for ds in d["dcoord"])
        if maximum == 0:
            continue
        for coords, dist in zip(d["icoord"], d["dcoord"]):
            a = np.asarray(coords)/10
            b = np.asarray(dist)/maximum
            if axis == "column":
                top = .18*h
                xx, yy = a, -ann_band - top*(.07+.9*b)
            else:
                right = .16*w
                xx, yy = w+right*(.07+.9*b), a
            ax.plot(xx, yy, color=MUTED, lw=.6)
    ax.set(xlim=(0, w+right), ylim=(h, -(ann_band + top)))
    ax.set_yticks([i+.5 for i in range(h)], y)
    ax.set_xticks([i+.5 for i in range(w)], x, rotation=55, ha="right", rotation_mode="anchor")
    if "method" in p and "_col_ann" not in p:
        ax.set_xlabel(f"Cluster: {p['method']} · {p['metric']}")
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)


def pca(ax, p, palette):
    ax.axvline(0, lw=.5, color="#A0AFBA", ls="--")
    ax.axhline(0, lw=.5, color="#A0AFBA", ls="--")
    rows = p["rows"]
    p["rasterized_points"] = len(rows) > 2000
    for i, group in enumerate(categories(rows, "group")):
        group_rows = [r for r in rows if r["group"] == group]
        ax.scatter([r["pc1"] for r in group_rows], [r["pc2"] for r in group_rows],
                   color=palette[i % len(palette)], s=18 if len(rows) < 500 else 4, marker="os^DvP<X"[i % 8],
                   lw=0, label=f"{group} ({len(group_rows)})", rasterized=p["rasterized_points"])
    for i, setter in enumerate((ax.set_xlabel, ax.set_ylabel)):
        label = f"PC{i+1}"
        if "variance" in p:
            label += f" ({p['variance'][i]:g}%)"
        setter(label)
    ax.set_aspect("equal", adjustable="datalim")
    ax.legend(loc="center left", bbox_to_anchor=(1, .5), handletextpad=.25)


def gsea(ax, p):
    rows = p["rows"]
    y = [0.] + [r["running_es"] for r in rows]
    span = max(y)-min(y)
    lo = min(y)-.19*span
    c = BLUE if p["peak_es"] < 0 else TEAL
    ax.axhline(0, lw=.7, color=MUTED)
    ax.plot(range(len(y)), y, lw=1.15, color=c)
    ax.vlines(p["peak_rank"], 0, p["peak_es"], lw=.7, ls="--", color=ORANGE)
    ax.plot(p["peak_rank"], p["peak_es"], "o", ms=4, color=ORANGE)
    ax.eventplot([r["rank"] for r in rows if r["hit"]], lineoffsets=lo,
                 linelengths=.14*span, colors=BLUE, linewidths=.6)
    bottom_lim = lo - .11*span
    if p.get("has_metric"):
        metrics = [r["metric"] for r in rows]
        m_max = max(abs(m) for m in metrics) or 1.0
        band_center = lo - .26 * span
        band_half = .14 * span
        scaled = [band_center + (m / m_max) * band_half for m in metrics]
        ranks = [r["rank"] for r in rows]
        ax.axhline(band_center, lw=.45, color="#B8C6D2")
        ax.fill_between(ranks, band_center, scaled, color="#9EB4C7", alpha=0.45, lw=0)
        bottom_lim = band_center - band_half - .08 * span
    if "nes" in p or "q" in p:
        parts = []
        if "nes" in p:
            parts.append(f"NES = {p['nes']:.2f}")
        if "q" in p:
            parts.append(f"q = {p['q']:.3g}")
        ax.text(0.97, 0.94, "  ·  ".join(parts), transform=ax.transAxes,
                ha="right", va="top", fontsize=6.5, color="#223245")
    ax.set(xlim=(-.01*len(rows), len(rows)*1.01), ylim=(bottom_lim, max(y)+.08*span),
           xlabel=f"Rank   ·   {p['hit_count']} hits   ·   peak at {p['peak_rank']}", ylabel="Running ES")
    ax.set_yticks([v for v in ax.get_yticks() if min(y)-.01*span <= v <= max(y)+.01*span])


def upset(ax, p):
    from matplotlib.ticker import MaxNLocator
    parts = p["intersections"]
    n, peak = len(parts), parts[0]["count"]
    step = peak*.155
    levels = [-step*(j+1) for j in range(len(p["sets"]))]
    bars = ax.bar(range(n), [t["count"] for t in parts], width=.61, color=BLUE)
    ax.bar_label(bars, padding=2, fontsize=7)
    for j, y in enumerate(levels):
        if j % 2 == 0:
            ax.axhspan(y-.48*step, y+.48*step, color="#F1F5F7", zorder=0)
    for i, part in enumerate(parts):
        yy = [y for bit, y in zip(part["bits"], levels) if bit == "1"]
        ax.plot([i, i], [min(yy), max(yy)], lw=1.2, color=TEAL)
        ax.scatter([i]*len(levels), levels, c=[TEAL if bit == "1" else "#D6DFE6"
                                             for bit in part["bits"]], s=17, lw=0, zorder=3)
    x_left = -.6
    if p.get("show_set_sizes"):
        max_tot = max(p["totals"]) or 1
        bar_span = max(1.15, 0.28 * n)
        for y, tot in zip(levels, p["totals"]):
            w_bar = bar_span * (tot / max_tot)
            ax.barh(y, -w_bar, left=-0.65, height=step * 0.56, color=TEAL, alpha=0.72, edgecolor="none", zorder=2)
        ax.axvline(-0.65, color=MUTED, lw=.5, ymin=0, ymax=0.45)
        x_left = -0.65 - bar_span - 0.15
    ax.axhline(0, lw=.6, color=MUTED)
    ticks = [t for t in MaxNLocator(4, integer=True).tick_values(0, peak) if 0 < t <= peak]
    labs = [f"{s[4:]}  ({v})" for s, v in zip(p["sets"], p["totals"])]
    ax.set_yticks(levels+ticks, labs+[f"{v:g}" for v in ticks])
    ax.set(xlim=(x_left, n-.4), ylim=(levels[-1]-.6*step, peak*1.2), xticks=[],
           xlabel=f"Set totals in parentheses   ·   Outside all sets: {p['outside']}")
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)


def network(ax, p):
    from matplotlib.lines import Line2D
    from matplotlib.path import Path as MplPath
    from matplotlib.patches import PathPatch
    layout_mode = p.get("layout", "bipartite")
    if layout_mode == "circular":
        nodes = [(0, name) for name in p["left"]] + [(1, name) for name in p["right"]]
        total = len(nodes)
        pos = {}
        for idx, node in enumerate(nodes):
            ang = math.pi / 2 - 2 * math.pi * idx / total
            pos[node] = (math.cos(ang), math.sin(ang), ang)
        for row in sorted(p["rows"], key=lambda r: (r["significant"], abs(r["r"]))):
            x0, y0, _ = pos[0, row["source"]]
            x1, y1, _ = pos[1, row["target"]]
            color = (BLUE if row["r"] < 0 else ORANGE) if row["r"] else MUTED
            curve = MplPath([(x0, y0), (0.0, 0.0), (x1, y1)], [MplPath.MOVETO, MplPath.CURVE3, MplPath.CURVE3])
            ax.add_patch(PathPatch(curve, fc="none", ec=color, lw=.6 + 1.9 * abs(row["r"]),
                                   ls="-" if row["significant"] else "--",
                                   alpha=.92 if row["significant"] else .6, zorder=2))
        for (k, name), (px, py, ang) in pos.items():
            ax.plot(px, py, "o", ms=5.5, mec="white", color=[TEAL, "#786697"][k], zorder=3)
            lx, ly = 1.16 * px, 1.16 * py
            ha = "left" if px >= -0.05 else "right"
            ax.text(lx, ly, name, ha=ha, va="center", fontsize=6.5)
        ax.set(xlim=(-1.55, 1.55), ylim=(-1.35, 1.35), xticks=[], yticks=[], aspect="equal")
        ax.spines[:].set_visible(False)
        ax.set_xlabel(f"{p['layers'][0]} (teal) / {p['layers'][1]} (purple)")
        handles = [
            Line2D([], [], color=BLUE, lw=1.6, label="r < 0"),
            Line2D([], [], color=ORANGE, lw=1.6, label="r > 0"),
            Line2D([], [], color=MUTED, lw=1.3, ls="-", label=f"q < {p['alpha']:g}"),
            Line2D([], [], color=MUTED, lw=1.3, ls="--", label="NS"),
        ]
        ax.legend(handles=handles, ncol=4, loc="upper center", bbox_to_anchor=(.5, -.08),
                  columnspacing=0.9, handlelength=1.4, fontsize=6)
        return

    pos = {}
    for k, names in enumerate((p["left"], p["right"])):
        for i, name in enumerate(names):
            pos[k, name] = 1-(i+.5)/len(names)
    for row in sorted(p["rows"], key=lambda r: (r["significant"], abs(r["r"]))):
        a, b = pos[0, row["source"]], pos[1, row["target"]]
        color = (BLUE if row["r"] < 0 else ORANGE) if row["r"] else MUTED
        ax.plot([0, 1], [a, b], color=color, lw=.7+2*abs(row["r"]),
                ls="-" if row["significant"] else "--", alpha=.95 if row["significant"] else .65)
    for (k, name), y in pos.items():
        ax.plot(k, y, "o", ms=5.5, mec="white", color=[TEAL, "#786697"][k], zorder=3)
        ax.text(k+.055*(2*k-1), y, name, ha="left" if k else "right", va="center")
    for k, label in enumerate(p["layers"]):
        ax.text(k, 1.03, label, weight="bold", ha="center")
    ax.set(xlim=(-.34, 1.34), ylim=(0, 1.14), xticks=[], yticks=[])
    ax.spines[:].set_visible(False)
    ax.set_xlabel(f"Line width = |r| (0.3 / 0.8)   ·   Solid if q < {p['alpha']:g}")
    handles = [
        Line2D([], [], color=BLUE, lw=1.6, label="Negative"),
        Line2D([], [], color=MUTED, lw=1.2, label="Zero"),
        Line2D([], [], color=ORANGE, lw=1.6, label="Positive"),
        Line2D([], [], color=MUTED, lw=1.2, ls="--", label="NS"),
        Line2D([], [], color="#223245", lw=.7+2*0.3, label="|r|=0.3"),
        Line2D([], [], color="#223245", lw=.7+2*0.8, label="|r|=0.8"),
    ]
    ax.legend(handles=handles, ncol=3, loc="upper center", bbox_to_anchor=(.5, -.15),
              columnspacing=0.9, handlelength=1.4, fontsize=6)


def communication(ax, p):
    from matplotlib.lines import Line2D
    rows = p["rows"]
    pairs = unique(rows, "sender", "receiver")
    signals = unique(rows, "ligand", "receptor")
    max_s = p["max_score"] or 1.0
    color_by_q = p.get("color_by") == "q"
    if color_by_q:
        import journal_presets as jp
        cmap = jp.resolve_colormap("nature_seq")
        q_vals = [-math.log10(max(r["q"], 1e-6)) for r in rows if r["score"] > 0]
        q_max = max(q_vals) if q_vals else 1.0
        xs, ys, ss, cs, ecs = [], [], [], [], []
        for r in rows:
            x = pairs.index((r["sender"], r["receiver"]))
            y = signals.index((r["ligand"], r["receptor"]))
            if r["score"] == 0:
                ax.plot(x, y, "+", color=MUTED, ms=5)
            else:
                xs.append(x); ys.append(y)
                ss.append(110 * (r["score"] / max_s))
                cs.append(-math.log10(max(r["q"], 1e-6)))
                ecs.append("#152638" if r["significant"] else "#9AA8B5")
        if xs:
            sc = ax.scatter(xs, ys, s=ss, c=cs, cmap=cmap, vmin=0, vmax=max(q_max, 1.5),
                            lw=0.75, edgecolors=ecs)
            ax.figure.colorbar(sc, ax=ax, shrink=0.65, label="−log10 q").solids.set_rasterized(False)
    else:
        for r in rows:
            x = pairs.index((r["sender"], r["receiver"]))
            y = signals.index((r["ligand"], r["receptor"]))
            if r["score"] == 0:
                ax.plot(x, y, "+", color=MUTED, ms=5)
            else:
                ax.scatter(x, y, s=110*(r["score"]/max_s), lw=.7, edgecolors=TEAL,
                           facecolors=TEAL if r["significant"] else "white")

    # Quantitative bubble-area size legend above the panel (matches DotPlot convention)
    ref_vals = [0.25 * max_s, 0.5 * max_s, max_s]
    size_handles = [
        Line2D([], [], marker="o", ls="none", color=TEAL, mew=0,
               ms=math.sqrt(110 * (v / max_s)), label=f"{v:.2g}")
        for v in ref_vals
    ]
    ax.legend(handles=size_handles, loc="lower center", bbox_to_anchor=(.5, 1.0),
              ncol=3, columnspacing=1.0, borderaxespad=0, handletextpad=.3, fontsize=6)

    ax.set_xticks(range(len(pairs)), [f"{a} → {b}" for a, b in pairs], rotation=35, ha="right",
                  rotation_mode="anchor")
    ax.set_yticks(range(len(signals)), [f"{a} / {b}" for a, b in signals])
    sig_note = "Dark outline if q < %g" % p["alpha"] if color_by_q else "Filled if q < %g" % p["alpha"]
    ax.set(xlim=(-.5, len(pairs)-.5), ylim=(len(signals)-.5, -.5),
           xlabel=f"Area = {p['unit']}   ·   {sig_note}\n+ zero   ·   blank unreported")
    ax.tick_params(length=0)
    ax.grid(color=LIGHT, linewidth=.4)
    ax.spines[:].set_visible(False)


def draw(ax, p, palette):
    if p["kind"] == "pca":
        pca(ax, p, palette)
    elif p["kind"] == "heatmap":
        heatmap(ax, p, palette)
    else:
        {"gsea": gsea, "upset": upset, "network": network,
         "communication": communication}[p["kind"]](ax, p)
