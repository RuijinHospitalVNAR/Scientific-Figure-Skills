"""One-shot portable reproduction of every R1 deliverable (G0 entry point).

Run from the workspace root that contains draw-nature-figures/ and inputs/:
    python deliverables_r1/run_all.py            # writes into deliverables_r1/first_run_<n>
    python deliverables_r1/run_all.py --out DIR  # fresh directory is required

Steps: regenerate the three input CSVs -> D1/D2/D3 via plot_data -> S1/S2/M2a/D1/M2 via
make_r1_figures -> E1 edit demo -> M1 composite -> qa_svg on every SVG -> original
check_svg.py vs new qa_svg.py first-run comparison on the fixed benchmark cases ->
MANIFEST with SHA-256 of every input and output. Exit 1 if any QA error or mismatch."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SKILL = ROOT / "skills" / "draw-nature-figures"
sys.path.insert(0, str(SKILL / "scripts"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(cmd, timeout=240):
    return subprocess.run([sys.executable, "-B", *map(str, cmd)], capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout, cwd=str(ROOT))


CSV_ROWS = {
    "binding.csv": [["sample", "run", "well", "concentration_nM", "MFI"]]
    + [[s, r, w, x, "" if (s, r, w, x) == ("B", 2, 2, 10) else round(20 + 2 * r + w - 5 + (0 if x == 0 else (100 if s == "A" else 60) * x / (x + 10)), 6)]
       for s in ("A", "B") for r in (1, 2, 3) for w in (1, 2) for x in (0, 1, 10, 100)],
    "paired.csv": [["donor", "pre", "post"], ["P1", 1, 3], ["P2", 5, 4], ["P3", 2, 2], ["P4", 4, ""]],
    "clones.csv": [["clone", "reads", "screen_hit"], ["v1", 100, 0], ["v2", 40, 1], ["v3", 20, 1], ["v4", 20, 0], ["v5", 0, 1]],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    base = args.out.resolve() if args.out else HERE / "first_run_1"
    if base.exists():
        print(f"[run_all] output directory must be fresh: {base}", file=sys.stderr)
        return 2
    base.mkdir(parents=True)
    # R2-11: synthetic inputs are written to THIS run's artifact directory, never to the
    # committed examples/r1/inputs — a custom --out must not touch repository files.
    inputs = base / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    for name, rows in CSV_ROWS.items():
        lines = [",".join("" if v is None else str(v) for v in row) for row in rows]
        (inputs / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    report = {"environment": {"python": sys.version.split()[0]}, "steps": {}, "outputs": {}}

    # D1-D3 (design-aware data plots)
    plots = base / "plots"
    for name, csv, extra in [("D1", "binding.csv", ["--synthetic"]),
                             ("D2", "paired.csv", ["--synthetic", "--unit", "a.u."]),
                             ("D3", "clones.csv", ["--synthetic"])]:
        r = run([SKILL / "scripts" / "plot_data.py", inputs / csv, "--out", plots, "--name", name, *extra])
        summary = json.loads((plots / f"{name}_summary.json").read_text(encoding="utf-8")) if (plots / f"{name}_summary.json").exists() else {}
        report["steps"][f"plot_{name}"] = {"rc": r.returncode, "status": summary.get("status"),
                                           "qa": summary.get("qa_svg", {}).get("summary") if summary else None,
                                           "stderr_tail": r.stderr[-400:] if r.returncode else "",
                                           "stdout_tail": r.stdout[-200:] if r.returncode else ""}

    # S1 / S2 / M2a / M2 (fresh copies into base/figures)
    figs = base / "figures"
    figs.mkdir()
    r = run([HERE / "make_r1_figures.py", figs, "--inputs", inputs])
    fig_report = json.loads((figs / "figures_report.json").read_text(encoding="utf-8")) if (figs / "figures_report.json").exists() else {}
    report["steps"]["schematics_and_m2"] = {"rc": r.returncode, "qa": fig_report.get("qa"),
                                            "stderr_tail": r.stderr[-300:] if r.returncode else ""}

    # E1 local edit demo (translate one caption, prove the locked group unchanged)
    edit_src = figs / "S1_schematic.svg"
    r = run([SKILL / "scripts" / "edit_svg.py", edit_src, "--out", base / "E1_edited.svg",
             "--replace-text", "Candidate binder=Candidate binder (edited)", "--expect-unchanged", "gpcr", "--json"])
    try:
        e1 = json.loads(r.stdout)
    except ValueError:
        e1 = {"error": r.stderr[-300:]}
    report["steps"]["edit_E1"] = {"rc": r.returncode, "status": e1.get("status"),
                                  "violations": e1.get("violations"), "unchanged_objects": e1.get("unchanged_objects")}

    # M1 two-panel composite from the benchmark panels (regenerate panels first)
    panel_src = base / "panel_A.svg"
    svg_tmpl = ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" viewBox="0 0 400 160" '
                'font-family="DejaVu Sans" font-size="18" fill="#223245"><title>Synthetic SVG test</title>{}</svg>\n')
    panel_src.write_text(svg_tmpl.format('<defs><clipPath id="clip"><rect width="400" height="160"/></clipPath></defs>'
                                         '<g id="plot" clip-path="url(#clip)"><circle fill="#527FA2" cx="75" cy="80" r="22"/>'
                                         '<text id="tag" x="130" y="87">Panel A</text></g>'), encoding="utf-8")
    panel_b = base / "panel_B.svg"
    panel_b.write_text(svg_tmpl.format('<defs><clipPath id="clip"><rect width="400" height="160"/></clipPath></defs>'
                                       '<g id="plot" clip-path="url(#clip)"><circle fill="#7C6BA3" cx="75" cy="80" r="22"/>'
                                       '<text id="tag" x="130" y="87">Panel B</text></g>'), encoding="utf-8")
    r = run([SKILL / "scripts" / "compose_svg.py", "--panels", panel_src, panel_b, "--labels", "a", "b",
             "--equal-height", "--width-mm", "180", "--out", base / "M1", "--name", "M1"])
    m1 = json.loads(r.stdout) if r.stdout.strip() else {}
    report["steps"]["compose_M1"] = {"rc": r.returncode,
                                     "verify": {k: m1.get("verification", {}).get(k) for k in ("duplicate_ids", "unresolved_refs", "pdf")}}

    # QA every produced SVG
    qa_all = {}
    for p in sorted(base.rglob("*.svg")):
        r = run([SKILL / "scripts" / "qa_svg.py", p, "--json"])
        try:
            j = json.loads(r.stdout)
            qa_all[str(p.relative_to(base))] = {"rc": r.returncode, "errors": j["summary"]["errors"],
                                                "warnings": j["summary"]["warnings"]}
        except ValueError:
            qa_all[str(p.relative_to(base))] = {"rc": r.returncode, "invalid_json": True}
    report["qa_all"] = qa_all

    # first-run comparison: original structural checker vs new qa_svg on the fixed defect/control cases
    comparison = {}
    bench_cases = {"B1": "text_overlap", "B2": "outside_canvas", "B3": "overflow", "B4": "arrow_gap", "B5": "duplicate_id",
                   "G1": None, "G2": None, "G3": None, "G4": None, "G5": None}
    bench_dir = base / "benchmark_inputs"
    bench_dir.mkdir()
    svg_tmpl2 = ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" '
                 'viewBox="0 0 400 160" font-family="DejaVu Sans" font-size="18" fill="#223245">'
                 '<title>Synthetic SVG test</title>{}</svg>\n')
    label = '<text id="a" x="24" y="52">Alpha</text>'
    bodies = {
        "B1": label + '<text id="b" x="35" y="52">Beta</text>',
        "G1": label + '<text id="b" x="192" y="52">Beta</text>',
        "B2": f'<g transform="translate(370 0)">{label}</g>',
        "G2": f'<g transform="translate(180 0)">{label}</g>',
        "B3": '<rect id="box" x="10" y="15" width="115" height="60" fill="#DCE7EF"/><text id="t" data-container="box" x="107" y="52">Flow</text>',
        "G3": '<rect id="box" x="10" y="15" width="115" height="60" fill="#DCE7EF"/><text id="t" data-container="box" x="24" y="52">Flow</text>',
        "B4": label + '<rect id="target" x="300" y="30" width="80" height="100" fill="#D9EBE6"/><g id="link" data-target="target" data-tip="244,80"><line x1="50" y1="80" x2="244" y2="80" stroke="#657487" stroke-width="2"/><polygon points="244,80 235,75 235,85"/></g>',
        "G4": label + '<rect id="target" x="300" y="30" width="80" height="100" fill="#D9EBE6"/><g id="link" data-target="target" data-tip="300,80"><line x1="50" y1="80" x2="300" y2="80" stroke="#657487" stroke-width="2"/><polygon points="300,80 291,75 291,85"/></g>',
        "G5": '<circle id="c1" cx="180" cy="90" r="38" fill="#DCE7EF"/><circle id="c2" cx="225" cy="90" r="38" fill="#E8E2F0"/>' + label,
        "B5": label + '<text id="a" x="210" y="52">Duplicate</text>',
    }
    for case, body in bodies.items():
        f = bench_dir / f"{case}.svg"
        f.write_text(svg_tmpl2.format(body), encoding="utf-8")
        legacy = run([SKILL / "scripts" / "check_svg.py", f], timeout=60)
        new = run([SKILL / "scripts" / "qa_svg.py", f, "--json"], timeout=60)
        expected = bench_cases[case]
        try:
            j = json.loads(new.stdout)
            new_codes = [x["code"] for x in j["findings"] if x["severity"] != "info"]
            new_ok = (any(c == expected for c in new_codes) if expected else not new_codes)
        except ValueError:
            new_codes, new_ok = ["<invalid>"], False
        try:
            lobj = json.loads(legacy.stdout)
            lerrors = bool(lobj.get("errors"))
        except Exception:
            lerrors = None
        comparison[case] = {"expected": expected or "clean", "legacy_errors": lerrors,
                            "new_codes": new_codes, "new_ok": bool(new_ok)}
    report["first_run_comparison"] = comparison

    # manifest of every input/output. Paths are relative to THIS run's output directory
    # (R3-07: relative_to(ROOT) crashed with ValueError for output directories outside
    # the repository, and the run died before writing RUN_REPORT.json). Inputs live under
    # base/inputs since R2-11, so every entry is relative to `base` and works anywhere.
    manifest = {}
    for p in sorted(inputs.iterdir()):
        manifest[f"inputs/{p.name}"] = {"sha256": sha(p), "bytes": p.stat().st_size}
    for p in sorted(base.rglob("*")):
        if p.is_file():
            manifest[str(p.relative_to(base))] = {"sha256": sha(p), "bytes": p.stat().st_size}
    report["manifest"] = manifest

    qa_ok = all(v.get("errors") == 0 for v in qa_all.values()) and all(v["new_ok"] for v in comparison.values())
    # R2-06: the run only succeeds when EVERY required step succeeded AND every expected
    # artifact exists. The review measured a top-level ok=true despite a failed schematic
    # step (rc 17) and a failed edit (rc 2).
    required_artifacts = [
        "inputs/binding.csv", "inputs/paired.csv", "inputs/clones.csv",
        "plots/D1.svg", "plots/D2.svg", "plots/D3.svg",
        "figures/S1_schematic.svg", "figures/S2_pipeline.svg", "figures/M2_panel_a.svg",
        "figures/M2/M2.svg", "M1/M1.svg", "E1_edited.svg",
    ]
    missing = [a for a in required_artifacts if not (base / a).is_file()]
    steps_ok = all(v.get("rc") == 0 for v in report["steps"].values())
    edit_ok = report["steps"]["edit_E1"].get("status") == "ok"
    m1_ok = not report["steps"]["compose_M1"].get("verify", {}).get("duplicate_ids") \
        and not report["steps"]["compose_M1"].get("verify", {}).get("unresolved_refs")
    report["gates"] = {"steps_ok": steps_ok, "edit_ok": edit_ok, "m1_ok": m1_ok,
                       "missing_artifacts": missing, "qa_ok": bool(qa_ok)}
    report["ok"] = bool(steps_ok and edit_ok and m1_ok and not missing and qa_ok)
    (base / "RUN_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "out": str(base),
                      "qa_errors_total": sum(v.get("errors", 0) for v in qa_all.values()),
                      "comparison_ok": all(v["new_ok"] for v in comparison.values()),
                      "gates": report["gates"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
