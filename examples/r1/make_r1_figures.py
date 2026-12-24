"""Regenerate every R1 deliverable figure from scratch. Relative paths only.

Usage: python make_r1_figures.py [OUT_DIR] [--inputs INPUT_DIR]   (defaults to this file's directory)
Outputs: S1_schematic.*, M2_panel_a.*, S2_pipeline.*, plots/D1.* , M2/M2.*
QA (qa_svg.py) must report zero errors for each; the script exits 1 otherwise."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                 # repository root containing skills/draw-nature-figures/
SKILL = ROOT / "skills" / "draw-nature-figures"
sys.path.insert(0, str(SKILL / "scripts"))
from nature_svg import Figure  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out", nargs="?", default=None, help="output directory (default: this file's directory)")
ap.add_argument("--inputs", type=Path, default=None, help="directory containing binding.csv (default: OUT/inputs, falling back to HERE/inputs)")
args = ap.parse_args()
OUT = Path(args.out).resolve() if args.out else HERE
INP = Path(args.inputs).resolve() if args.inputs else (OUT / "inputs" if (OUT / "inputs" / "binding.csv").is_file() else HERE / "inputs")
PLOTS = OUT / "plots"
PLOTS.mkdir(parents=True, exist_ok=True)
results = {}


def run(cmd):
    return subprocess.run([sys.executable, "-B", *map(str, cmd)], capture_output=True, text=True,
                          encoding="utf-8", timeout=240, cwd=str(ROOT))


def qa(path):
    r = run([SKILL / "scripts" / "qa_svg.py", path, "--json"])
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return {"rc": r.returncode, "error": r.stderr[-300:]}
    return {"rc": r.returncode, "errors": j["summary"]["errors"],
            "warnings": [f["code"] for f in j["findings"] if f["severity"] == "warning"],
            "min_pt": j.get("typography", {}).get("min_effective_pt"),
            "journal_issues": (j.get("typography", {}).get("journal_minimum_check") or {}).get("issue_count")}


def schematic(mode):
    if mode == "panel":
        W, H, G = 640, 520, 0.64
        FS = dict(label=27, small=19, foot=19, orient=19)
        name = "M2_panel_a"
    else:
        W, H, G = 1000, 760, 1.0
        FS = dict(title=32, sub=20, label=24, small=18, foot=18, orient=19)
        name = "S1_schematic"

    def X(v):
        return round(v * G, 2)

    fig = Figure(W, H, "Hypothetical GPCR - single-domain binder complex")
    if mode == "full":
        # R2-10/§4: one title and ONE caption; the former subtitle and the inline
        # dashed-line note repeated the footer and were removed.
        fig.text(40, 62, "Hypothetical GPCR - single-domain binder complex", size=FS["title"], weight=700)
    else:
        fig.text(X(40), X(100), "Schematic hypothesis.", size=20, fill="muted")

    offsets = (-10, 2, -6, 6, -8, 0, -4)
    with fig.group("membrane"):
        for x in range(60, 980, 24):
            fig.line(X(x), X(412), X(x), X(432), "membrane", 2 * G)
            fig.line(X(x + 6), X(412), X(x + 6), X(432), "membrane", 2 * G)
            fig.circle(X(x + 3), X(404), 7 * G, "membrane")
            fig.line(X(x), X(468), X(x), X(448), "membrane", 2 * G)
            fig.line(X(x + 6), X(468), X(x + 6), X(448), "membrane", 2 * G)
            fig.circle(X(x + 3), X(476), 7 * G, "membrane")
        fig.text(X(960), X(388), "Extracellular", size=FS["orient"], fill="muted", anchor="end")
        fig.text(X(960), X(520), "Intracellular", size=FS["orient"], fill="muted", anchor="end")

    with fig.group("gpcr"):
        for i, dy in enumerate(offsets):
            fig.rect(X(300 + i * 46), X(360 + dy), 34 * G, 158 * G, "teal_light", "teal", 14 * G, 2.2 * G)
        fig.text(X(462), X(560), "GPCR (7TM)", size=FS["label"], weight=600, anchor="middle")
        fig.text(X(462), X(590), "receptor cartoon", size=FS["small"], fill="muted", anchor="middle")

    bx, by, bw, bh = (380, 186, 132, 150) if mode == "full" else (392, 196, 100, 120)
    with fig.group("candidate-binder"):
        fig.rect(X(bx), X(by), X(bw), X(bh), "blue_light", "blue", 18 * G, 2.4 * G)
        for fx in ((0.30, 0.62) if mode == "full" else (0.32, 0.64)):
            sx = bx + bw * fx
            sy = by + bh * 0.56
            w, hh, head = (18 * G, 40 * G, 11 * G) if mode == "full" else (14 * G, 32 * G, 9 * G)
            fig.rect(X(sx - w / 2), X(sy), X(w), X(hh), "#C7D6E4", "#7E9BB8", 2 * G, 1.4 * G)
            fig.path(f"M{X(sx - w / 2)} {X(sy)} L{X(sx)} {X(sy - head)} L{X(sx + w / 2)} {X(sy)} Z",
                     "none", fill="#A9BFD6")
        # R3 §4: two front strands instead of three same-direction arrows, so the single
        # domain is not misread as three separate units; the back sheet stays lighter.
        for fx in (0.28, 0.72):
            sx = bx + bw * fx
            sy = by + bh * 0.38
            w, hh, head = (20 * G, 44 * G, 12 * G) if mode == "full" else (16 * G, 35 * G, 10 * G)
            fig.rect(X(sx - w / 2), X(sy), X(w), X(hh), "blue", "blue", 2 * G, 1.2 * G)
            fig.path(f"M{X(sx - w / 2)} {X(sy)} L{X(sx)} {X(sy - head)} L{X(sx + w / 2)} {X(sy)} Z",
                     "none", fill="blue")
        fig.path(f"M{X(bx + 12)} {X(by + bh - 6)} q {12 * G:.1f} {16 * G:.1f} {26 * G:.1f} {2 * G:.1f}"
                 f" q {12 * G:.1f} {16 * G:.1f} {26 * G:.1f} {2 * G:.1f}", "blue", sw=2.4 * G)
        tops = [360 + offsets[1], 360 + offsets[2]]
        fig.line(X(bx + 24), X(by + bh + 8), X(bx + 8), X(tops[0]), "muted", 1.8 * G, stroke_dasharray="5 5")
        fig.line(X(bx + bw - 24), X(by + bh + 8), X(bx + bw + 6), X(tops[1]), "muted", 1.8 * G, stroke_dasharray="5 5")
        lx = bx + bw + (56 if mode == "full" else 44)
        ly = by + 34
        fig.circle(X(lx), X(ly), 10 * G, "blue")
        fig.text(X(lx + 18 * G + 8), X(ly + 7), "Candidate binder", size=FS["label"], weight=600, fill="blue")
        fig.text(X(lx + 26 * G + 8), X(ly + 7 + 30), "Ig-like fold (cartoon)", size=FS["small"], fill="muted")

    # R2-10: the previous inline "Dashed lines: / hypothetical binding" note repeated the
    # caption and its two 26-unit-spaced lines overlapped by 0.624 mm under FontTools
    # (DejaVu) metrics. The single caption below uses 34-unit spacing, clear of both engines.
    if mode == "full":
        fig.text(40, X(706), "Schematic hypothesis; dashed lines show hypothetical binding, not measured contacts.",
                 size=FS["foot"], fill="muted")
    else:
        fig.text(X(40), X(656), "Schematic hypothesis; dashed lines show", size=FS["foot"], fill="muted")
        fig.text(X(40), X(690), "hypothetical binding, not measured contacts.", size=FS["foot"], fill="muted")
    svg = fig.save(OUT / f"{name}.svg")
    return OUT / f"{name}.svg"


s1 = schematic("full")
m2a = schematic("panel")

fig = Figure(1600, 900, "Model-guided binder design workflow")
fig.text(60, 80, "Model-guided binder design workflow", size=44, weight=700)
fig.text(60, 118, "Boxes describe workflow stages, not specific software products; the landscape is illustrative.", size=22, fill="muted")
Y, H, W = 170, 560, 420
X1, X2, X3 = 60, 590, 1120
fig.card(X1, Y, W, H, "1", "Generate", "candidate binder sequences", color="blue")
fig.card(X2, Y, W, H, "2", "Assess", "complex prediction and scoring", color="teal")
fig.card(X3, Y, W, H, "3", "Validate", "binding measurement in the lab", color="purple")
with fig.group("generate-summary"):
    fig.text(X1 + 22, Y + 200, "Input: target receptor structure", size=22)
    fig.text(X1 + 22, Y + 236, "Output: candidate sequences", size=22)
    fig.text(X1 + 22, Y + 290, "Candidates are hypotheses until", size=20, fill="muted")
    fig.text(X1 + 22, Y + 320, "experimentally tested.", size=20, fill="muted")
with fig.group("assess-summary"):
    fig.text(X2 + 22, Y + 200, "Predicted binder-receptor complex", size=22)
    fig.text(X2 + 22, Y + 236, "Confidence score is not affinity", size=20, fill="muted")
    fig.line(X2 + 22, Y + 252, X2 + W - 22, Y + 252, "line", 1.5)
with fig.group("energy-optional"):
    # Chip is wide enough for its label under DejaVu metrics too (R2 review: S2 warning).
    fig.rect(X2 + 20, Y + 274, W - 40, 54, "#FFFFFF", "orange", 12, 1.8)
    fig.text(X2 + W / 2, Y + 308, "Energy refinement (optional)", size=19, weight=600, fill="orange", anchor="middle")
with fig.group("schematic-energy-landscape"):
    fig.energy_landscape(X2 + 50, Y + 342, width=320, height=180)
    fig.text(X2 + W / 2, Y + 546, "Illustrative landscape, not computed", size=17, fill="muted", anchor="middle")
with fig.group("validate-summary"):
    fig.text(X3 + 22, Y + 200, "Measured binding signal (MFI)", size=22)
    fig.text(X3 + 22, Y + 236, "Independent experiments, replicates", size=20, fill="muted")
    fig.text(X3 + 22, Y + 290, "Binding does not establish", size=20, fill="muted")
    fig.text(X3 + 22, Y + 320, "agonism or antagonism.", size=20, fill="muted")
fig.arrow(X1 + W, Y + 110, X2, Y + 110, target="panel-2", name="arrow-generate-assess")
fig.arrow(X2 + W, Y + 110, X3, Y + 110, target="panel-3", name="arrow-assess-validate")
fig.arrow(X2 + 250, Y + 252, X2 + 250, Y + 274, dashed=True, target="energy-optional", name="arrow-optional-in")
fig.arrow(X2 + 170, Y + 274, X2 + 170, Y + 252, dashed=True, target="assess-summary", name="arrow-optional-out")
with fig.group("feedback-loop"):
    fig.line(X3 + W / 2, Y + H, X3 + W / 2, 820, "muted", 2.5, stroke_dasharray="8 7")
    fig.line(X3 + W / 2, 820, X1 + W / 2, 820, "muted", 2.5, stroke_dasharray="8 7")
fig.arrow(X1 + W / 2, 820, X1 + W / 2, Y + H, dashed=True, target="panel-1", name="arrow-feedback")
fig.text(800, 858, "Experimental feedback returns to the generation step", size=22, fill="muted", anchor="middle")
s2 = fig.save(OUT / "S2_pipeline.svg")

r = run([SKILL / "scripts" / "plot_data.py", INP / "binding.csv", "--out", PLOTS, "--name", "D1", "--synthetic"])
if r.returncode != 0:
    raise SystemExit(f"D1 plotting failed (rc={r.returncode}): {r.stderr[-400:]}")
d1_qa = json.loads((PLOTS / "D1_summary.json").read_text(encoding="utf-8"))["qa_svg"]
r = run([SKILL / "scripts" / "compose_svg.py", "--panels", m2a, PLOTS / "D1.svg",
         "--labels", "a", "b",
         "--titles", "Hypothetical binder-GPCR complex (schematic)", "Flow binding signal by concentration (synthetic)",
         "--relative-widths", "1", "1.35", "--width-mm", "180", "--out", OUT / "M2", "--name", "M2"])
if r.returncode != 0:
    # R2-06: a failed compose step must fail the whole pipeline, not pass silently.
    raise SystemExit(f"M2 composition failed (rc={r.returncode}): {r.stderr[-400:]}")
m2_report = json.loads(r.stdout) if r.stdout.strip() else {}

for label, path in [("S1", s1), ("S2", s2), ("M2a", m2a), ("D1", PLOTS / "D1.svg"), ("M2", OUT / "M2" / "M2.svg")]:
    results[label] = qa(path)
for p in (s1, s2, m2a):
    Figure.export(p, formats=("pdf", "png"), png_width=2000)

ok = all(v.get("errors") == 0 for v in results.values()) and d1_qa.get("returncode") == 0 \
     and not m2_report.get("verification", {}).get("duplicate_ids") and not m2_report.get("verification", {}).get("unresolved_refs")
(OUT / "figures_report.json").write_text(json.dumps({"qa": results, "d1": d1_qa, "m2_verify": m2_report.get("verification")},
                                                    ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"ok": ok, "qa": results}, ensure_ascii=False))
sys.exit(0 if ok else 1)
