"""R6 panels. Inputs are fitted scores, set membership or explicit interactions."""
from collections import Counter
import math

SCHEMAS = {
    "heatmap": ("feature sample", "value"),
    "pca": ("id group", "pc1 pc2"),
    "gsea": ("", "rank running_es hit"),
    "upset": ("id", ""),
    "network": ("source target", "r q"),
    "communication": ("sender receiver ligand receptor", "score q"),
}
OPTIONS = {"heatmap": {"cluster", "center", "annotate"}, "pca": {"variance"}, "network": {"layers"}}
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


def cluster_data(p):
    rows = p["rows"]
    names, samples = categories(rows, "feature"), categories(rows, "sample")
    check(len(rows) == len(names)*len(samples), "heatmap needs a complete rectangular table")
    check(type(p.setdefault("annotate", False)) is bool, "annotate must be boolean")
    mode = p.setdefault("cluster", "both")
    check(mode in ("rows", "columns", "both", "none"), "invalid cluster mode")
    check("center" not in p or numeric(p["center"]), "center must be finite")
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


def validate(p):
    kind, rows = p["kind"], p["rows"]
    if kind == "heatmap":
        cluster_data(p)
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
        p.update(hit_count=count, peak_rank=int(peak["rank"]), peak_es=peak["running_es"])
    elif kind == "upset":
        fields = p["sets"]
        check(len(fields) >= 2, "provide at least two set: columns")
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
        check(all(-1 <= r["r"] <= 1 for r in rows), "correlation outside [-1,1]")
        p.update(left=categories(rows, "source"), right=categories(rows, "target"))
    elif kind == "communication":
        check(all(r["score"] >= 0 for r in rows), "negative communication score")
        p["absent_cells"] = (len(unique(rows, "sender", "receiver")) *
                             len(unique(rows, "ligand", "receptor")) - len(rows))
        p["max_score"] = max(r["score"] for r in rows)


def height(p):
    kind = p["kind"]
    if kind == "heatmap":
        return 1.6 + .185*len(p["row_order"])
    if kind == "network":
        return 1.45 + .26*max(len(p["left"]), len(p["right"]))
    if kind == "communication":
        return 1.8 + .27*len(unique(p["rows"], "ligand", "receptor"))
    if kind == "upset":
        return 1.95 + .22*len(p["sets"])
    return 2.8


def heatmap(ax, p):
    from matplotlib.colors import LinearSegmentedColormap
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
                xx, yy = a, -top*(.07+.9*b)
            else:
                right = .16*w
                xx, yy = w+right*(.07+.9*b), a
            ax.plot(xx, yy, color=MUTED, lw=.6)
    ax.set(xlim=(0, w+right), ylim=(h, -top))
    ax.set_yticks([i+.5 for i in range(h)], y)
    ax.set_xticks([i+.5 for i in range(w)], x, rotation=55, ha="right", rotation_mode="anchor")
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
                   color=palette[i], s=18 if len(rows) < 500 else 4, marker="os^DvP<X"[i],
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
    ax.set(xlim=(-.01*len(rows), len(rows)*1.01), ylim=(lo-.11*span, max(y)+.08*span),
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
    ax.axhline(0, lw=.6, color=MUTED)
    ticks = [t for t in MaxNLocator(4, integer=True).tick_values(0, peak) if 0 < t <= peak]
    labs = [f"{s[4:]}  ({v})" for s, v in zip(p["sets"], p["totals"])]
    ax.set_yticks(levels+ticks, labs+[f"{v:g}" for v in ticks])
    ax.set(xlim=(-.6, n-.4), ylim=(levels[-1]-.6*step, peak*1.2), xticks=[],
           xlabel=f"Set totals in parentheses   ·   Outside all sets: {p['outside']}")
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)


def network(ax, p):
    from matplotlib.lines import Line2D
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
    ax.set_xlabel(f"Thicker = larger |r|   ·   Solid if q < {p['alpha']:g}")
    handles = [Line2D([], [], color=c, label=label) for c, label in
               [(BLUE, "Negative"), (MUTED, "Zero"), (ORANGE, "Positive")]]
    ax.legend(handles=handles, ncol=3, loc="upper center", bbox_to_anchor=(.5, -.14),
              columnspacing=1.1, handlelength=1.6)


def communication(ax, p):
    rows = p["rows"]
    pairs = unique(rows, "sender", "receiver")
    signals = unique(rows, "ligand", "receptor")
    for r in rows:
        x = pairs.index((r["sender"], r["receiver"]))
        y = signals.index((r["ligand"], r["receptor"]))
        if r["score"] == 0:
            ax.plot(x, y, "+", color=MUTED, ms=5)
        else:
            ax.scatter(x, y, s=110*(r["score"]/p["max_score"]), lw=.7, edgecolors=TEAL,
                       facecolors=TEAL if r["significant"] else "white")
    ax.set_xticks(range(len(pairs)), [f"{a} → {b}" for a,b in pairs], rotation=35, ha="right",
                  rotation_mode="anchor")
    ax.set_yticks(range(len(signals)), [f"{a} / {b}" for a,b in signals])
    ax.set(xlim=(-.5, len(pairs)-.5), ylim=(len(signals)-.5, -.5),
           xlabel=f"Area = {p['unit']}   ·   Filled if q < {p['alpha']:g}\n+ zero   ·   blank unreported")
    ax.tick_params(length=0)
    ax.grid(color=LIGHT, linewidth=.4)
    ax.spines[:].set_visible(False)


def draw(ax, p, palette):
    if p["kind"] == "pca":
        pca(ax, p, palette)
    else:
        {"heatmap": heatmap, "gsea": gsea, "upset": upset, "network": network,
         "communication": communication}[p["kind"]](ax, p)
