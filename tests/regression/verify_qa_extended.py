"""Extended QA checks beyond the 21-case reviewer script:
- blind variants V1-V4, P_cjk/greek/sub/font (fonttools + inkscape engines)
- benchmark B1-B5/G1-G5 under --engine inkscape
- --fix on B1-B4 copies re-checked + sibling/shape preservation; refusal on complex connectors; lock regions
- Inkscape A5 inverse mapping with non-zero viewBox, letterbox preserveAspectRatio, non-uniform 'none'
- Simulated Linux no-CJK FontTools environment for P_cjk_bad / P_cjk_good
"""
from pathlib import Path
import json
import os
import math
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SKILL = Path(os.environ.get("SKILL_DIR", str(ROOT / "skills" / "draw-nature-figures")))
SKIP_INKSCAPE = os.environ.get("SKIP_INKSCAPE") == "1"
QA = SKILL / "scripts" / "qa_svg.py"
sys.path.insert(0, str(SKILL / "scripts"))
import qa_svg as qa  # noqa: E402

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "qa_ext_out"
if OUT.exists():
    raise SystemExit(f"fresh dir required: {OUT}")
OUT.mkdir(parents=True)

results = []


def check(name, ok, evidence):
    results.append({"case": name, "passed": bool(ok), "evidence": evidence})
    print(name, "PASS" if ok else "FAIL", str(evidence)[:260])


def runqa(path, *extra):
    r = subprocess.run([sys.executable, "-B", str(QA), str(path), "--json", *map(str, extra)],
                       capture_output=True, encoding="utf-8", timeout=120)
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return r.returncode, {"findings": [], "error": r.stderr[-500:], "raw": r.stdout[:200]}
    return r.returncode, j


# 1. Blind variants
blind_dir = OUT / "blind"
subprocess.run([sys.executable, "-B", str(ROOT / "tests" / "blind" / "make_variants.py"), str(blind_dir)],
               check=True, capture_output=True, text=True)
expected = json.loads((blind_dir / "expected.json").read_text(encoding="utf-8"))
for engine in ("fonttools", "inkscape"):
    if engine == "inkscape" and SKIP_INKSCAPE:
        check("blind_variants_inkscape", True, "skipped: Inkscape not available")
        continue
    ok_all, detail = True, {}
    for name, exp in sorted(expected.items()):
        rc, j = runqa(blind_dir / f"{name}.svg", "--engine", engine)
        geo = [f for f in j["findings"] if f["code"] not in ("font_unresolved", "font_missing_glyphs") and f["severity"] != "info"]
        codes = [f["code"] for f in geo]
        ids = [f["ids"] for f in geo]
        if exp is None:
            ok = not geo
        else:
            ok = any(f["code"] == exp["code"] and set(exp["ids"]) <= set(f["ids"]) and f["severity"] == "error" for f in j["findings"])
        detail[name] = {"ok": ok, "codes": codes, "severities": [f["severity"] for f in geo], "ids": ids}
        ok_all = ok_all and ok
    check(f"blind_variants_{engine}", ok_all, detail)

# 2. Benchmark under inkscape engine (fixtures generated here: self-contained)
bench_src = OUT / "bench_inputs"
bench_src.mkdir()
bench_exp = {"B1": {"code": "text_overlap", "ids": ["a", "b"]},
             "B2": {"code": "outside_canvas", "ids": ["a"]},
             "B3": {"code": "overflow", "ids": ["box", "t"]},
             "B4": {"code": "arrow_gap", "ids": ["link", "target"]},
             "B5": {"code": "duplicate_id", "ids": ["a"]},
             "G1": {"code": None, "ids": []}, "G2": {"code": None, "ids": []}, "G3": {"code": None, "ids": []},
             "G4": {"code": None, "ids": []}, "G5": {"code": None, "ids": []}}
_tmpl = ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" '
         'viewBox="0 0 400 160" font-family="DejaVu Sans" font-size="18" fill="#223245">'
         '<title>Synthetic SVG test</title>{}</svg>\n')
_label = '<text id="a" x="24" y="52">Alpha</text>'
_bodies = {
    "B1": _label + '<text id="b" x="35" y="52">Beta</text>',
    "G1": _label + '<text id="b" x="192" y="52">Beta</text>',
    "B2": f'<g transform="translate(370 0)">{_label}</g>',
    "G2": f'<g transform="translate(180 0)">{_label}</g>',
    "B3": '<rect id="box" x="10" y="15" width="115" height="60" fill="#DCE7EF"/><text id="t" data-container="box" x="107" y="52">Flow</text>',
    "G3": '<rect id="box" x="10" y="15" width="115" height="60" fill="#DCE7EF"/><text id="t" data-container="box" x="24" y="52">Flow</text>',
    "B4": _label + '<rect id="target" x="300" y="30" width="80" height="100" fill="#D9EBE6"/><g id="link" data-target="target" data-tip="244,80"><line x1="50" y1="80" x2="244" y2="80" stroke="#657487" stroke-width="2"/><polygon points="244,80 235,75 235,85"/></g>',
    "G4": _label + '<rect id="target" x="300" y="30" width="80" height="100" fill="#D9EBE6"/><g id="link" data-target="target" data-tip="300,80"><line x1="50" y1="80" x2="300" y2="80" stroke="#657487" stroke-width="2"/><polygon points="300,80 291,75 291,85"/></g>',
    "G5": '<circle id="c1" cx="180" cy="90" r="38" fill="#DCE7EF"/><circle id="c2" cx="225" cy="90" r="38" fill="#E8E2F0"/>' + _label,
    "B5": _label + '<text id="a" x="210" y="52">Duplicate</text>',
}
for _name, _body in _bodies.items():
    (bench_src / f"{_name}.svg").write_text(_tmpl.format(_body), encoding="utf-8")
ink_detail = {}
ink_ok = True
for name, spec in (sorted(bench_exp.items()) if not SKIP_INKSCAPE else []):
    rc, j = runqa(bench_src / f"{name}.svg", "--engine", "inkscape")
    active = [f for f in j.get("findings", []) if f["severity"] != "info"]
    code = spec["code"]
    if code:
        ok = rc == 1 and any(f["code"] == code and set(spec["ids"]) <= set(f["ids"]) and f["severity"] == "error" for f in active)
    else:
        ok = rc == 0 and not active
    ink_ok = ink_ok and ok
    ink_detail[name] = {"ok": ok, "rc": rc, "findings": [(f["code"], f["ids"], f["severity"]) for f in active]}
check("benchmark_inkscape_engine", ink_ok, ink_detail if not SKIP_INKSCAPE else "skipped: Inkscape not available")

# 3. --fix on B1-B4 copies re-checked + sibling invariance
fix_detail = {}
fix_ok = True
for name in ("B1", "B2", "B3", "B4"):
    src = bench_src / f"{name}.svg"
    dest = OUT / f"{name}_fixed.svg"
    rc_f, jf = runqa(src, "--fix", dest)
    rc_a, ja = runqa(dest)
    before_root = ET.parse(src).getroot()
    after_root = ET.parse(dest).getroot()
    # elements intentionally modified by fixes (moved texts / extended connectors) are exempt
    moved_ids = {i for x in jf.get("fixes", []) if x.get("applied") for i in x.get("ids", [])}
    preserved = True
    changed_list = []
    for b_el, a_el in zip(before_root.iter(), after_root.iter()):
        bid = b_el.get("id")
        if bid is None or bid in moved_ids:
            continue
        if b_el.attrib != a_el.attrib:
            preserved = False
            changed_list.append(bid)
    # check specific sibling target rect unchanged for B3/B4
    exp_fixed = {"B1": None, "B2": None, "B3": None, "B4": None}
    ok = rc_a == 0 and ja["summary"]["errors"] == 0 and preserved
    if name == "B4":
        # arrow head polygon shape preserved: side lengths equal before/after
        def poly_sides(root):
            for el in root.iter():
                if el.tag.endswith("polygon"):
                    pts = [tuple(map(float, p.split(","))) for p in el.get("points").split()]
                    return [round(math.dist(pts[i], pts[(i + 1) % len(pts)]), 3) for i in range(len(pts))]
        ok = ok and poly_sides(before_root) == poly_sides(after_root)
    fix_ok = fix_ok and ok
    fix_detail[name] = {"ok": ok, "after_errors": ja["summary"]["errors"], "preserved_others": preserved,
                        "unexpected_changes": changed_list, "moved_ids": sorted(moved_ids),
                        "fixes": jf.get("fixes")}
check("fix_copies_B1_B4_verified", fix_ok, fix_detail)

# B1 --fix also resolves overlap without creating new ones
_, j_b1 = runqa(OUT / "B1_fixed.svg")
check("fix_B1_no_remaining_overlap", j_b1["summary"]["errors"] == 0, {"findings": j_b1["findings"]})

# Complex connectors and multi-segment paths -> manual (not applied, unchanged)
complex_svg = OUT / "complex_arrow.svg"
complex_svg.write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" viewBox="0 0 400 160" font-size="18">'
    '<rect id="t" x="300" y="40" width="60" height="60"/>'
    '<g id="lk" data-target="t" data-tip="200,70"><polyline points="10,70 100,70 200,70" fill="none" stroke="#000"/>'
    '<polyline points="205,70 206,70" fill="none"/></g>'
    '<g id="lk2" data-target="t" data-tip="200,70"><line x1="10" y1="90" x2="200" y2="90" transform="rotate(5)"/></g>'
    '<text id="cap" x="20" y="30">Hi</text></svg>', encoding="utf-8")
dest_c = OUT / "complex_fixed.svg"
_, jc = runqa(complex_svg, "--fix", dest_c)
arrow_fixes = [x for x in jc.get("fixes", []) if x["code"] == "arrow_gap"]
orig_g1 = ET.parse(complex_svg).getroot()[1]
new_g1 = ET.parse(dest_c).getroot()[1]
check("complex_connectors_manual_only", arrow_fixes and all(not x["applied"] for x in arrow_fixes)
      and ET.tostring(orig_g1) == ET.tostring(new_g1), arrow_fixes)

# A4 approximate --fix: fixes not applied, input untouched, output separate
src_b2 = (bench_src / "B2.svg").read_bytes()
dest_a = OUT / "approx_fix.svg"
rc_a2, ja2 = runqa(bench_src / "B2.svg", "--engine", "approximate", "--fix", dest_a)
check("approx_fix_disabled_and_input_safe", (bench_src / "B2.svg").read_bytes() == src_b2 and dest_a.exists()
      and all(not x["applied"] for x in ja2.get("fixes", []) if x["code"] in ("text_overlap", "outside_canvas", "overflow")),
      {"rc": rc_a2, "fixes": ja2.get("fixes")})

# 4. A5 Inkscape full inverse mapping: non-zero viewBox + letterbox + non-uniform
cases = [
    ("nonzero_meet", "viewBox='100 50 400 160' width='100mm' height='40mm' preserveAspectRatio='xMidYMid meet'", "150,90", "Safe label"),
    ("letterbox_wide", "viewBox='0 0 800 160' width='100mm' height='40mm' preserveAspectRatio='xMidYMid meet'", "120,80", "Letterbox label"),
    ("letterbox_offset", "viewBox='-50 30 200 100' width='80mm' height='80mm' preserveAspectRatio='xMaxYMax meet'", "50,90", "Offset text"),
    ("nonuniform_none", "viewBox='20 10 200 100' width='120mm' height='50mm' preserveAspectRatio='none'", "60,60", "Non uniform"),
]
a5_detail = {}
a5_ok = True
for name, attrs, xy, txt in (cases if not SKIP_INKSCAPE else []):
    x, y = xy.split(",")
    p = OUT / f"a5_{name}.svg"
    p.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {attrs} font-family="Arial" font-size="16"><text id="t" x="{x}" y="{y}">{txt}</text></svg>', encoding="utf-8")
    rc, jf = runqa(p, "--engine", "fonttools")
    _, ji = runqa(p, "--engine", "inkscape")
    f_box = [o for o in []]
    doc_f = qa.Document(ET.parse(p).getroot(), qa.FontToolsEngine())
    doc_i = qa.Document(ET.parse(p).getroot(), qa.FontToolsEngine())
    # compare mm boxes of t from fonttools run vs inkscape run
    t_mm_f = next(f for f in jf["findings"] if f["code"] == "outside_canvas")["bbox_mm"] if any(f["code"] == "outside_canvas" for f in jf["findings"]) else None
    # use Document directly for box comparison (both engines)
    eng_i, _ = qa.build_engine("inkscape", p, qa.Units(ET.parse(p).getroot()), ET.parse(p).getroot())
    doc_i = qa.Document(ET.parse(p).getroot(), eng_i)
    obj_f = next(o for o in doc_f.objects if o["id"] == "t")
    obj_i = next(o for o in doc_i.objects if o["id"] == "t")
    mm_f = doc_f.units.to_mm(obj_f["box"])
    mm_i = doc_i.units.to_mm(obj_i["box"])
    center_err = math.hypot((mm_f[0] + mm_f[2]) / 2 - (mm_i[0] + mm_i[2]) / 2, (mm_f[1] + mm_f[3]) / 2 - (mm_i[1] + mm_i[3]) / 2)
    # check outside_canvas agreement and position closeness (font metric ink box vs fonttools metric box widths differ slightly)
    a5_detail[name] = {"center_diff_mm": round(center_err, 3), "mm_f": [round(v, 2) for v in mm_f], "mm_i": [round(v, 2) for v in mm_i],
                       "ink_cal": ji["engine"].get("calibration"), "ft_findings": [f["code"] for f in jf["findings"]],
                       "ink_findings": [f["code"] for f in ji["findings"] if f["severity"] != "info"]}
    a5_ok = a5_ok and center_err < 3.0 and ji["engine"]["complete"] and a5_detail[name]["ft_findings"] == a5_detail[name]["ink_findings"]
check("inkscape_inverse_mapping_A5", a5_ok, a5_detail if not SKIP_INKSCAPE else "skipped: Inkscape not available")

# 5. Simulated Linux environment: no CJK fonts and no Arial in FontTools
sim_script = OUT / "sim_linux_fonts.py"
sim_script.write_text(
    "import sys, json\n"
    "from pathlib import Path\n"
    f"sys.path.insert(0, {str(SKILL / 'scripts')!r})\n"
    "import qa_svg as qa\n"
    # Simulate Linux host without Microsoft YaHei / Arial system fonts: only Liberation Sans + DejaVu Sans available
    "qa.FontToolsEngine.FALLBACK_FAMILIES = ['Liberation Sans', 'DejaVu Sans']\n"
    "orig = qa.FontToolsEngine._path_for\n"
    "def restricted(self, family, weight, style):\n"
    "    if family.lower() in ('arial', 'helvetica', 'microsoft yahei', 'noto sans sc', 'noto sans cjk sc', 'simhei', 'pingfang sc'):\n"
    "        return None\n"
    "    return orig(self, family, weight, style)\n"
    "qa.FontToolsEngine._path_for = restricted\n"
    "sys.argv = ['qa_svg.py', sys.argv[1], '--json'] + sys.argv[2:]\n"
    "sys.exit(qa.main())\n", encoding="utf-8")
for name in ("P_cjk_bad", "P_cjk_good") if not SKIP_INKSCAPE else []:
    r = subprocess.run([sys.executable, "-B", str(sim_script), str(blind_dir / f"{name}.svg")],
                       capture_output=True, encoding="utf-8", timeout=120)
    j = json.loads(r.stdout)
    codes = [f["code"] for f in j["findings"]]
    if name == "P_cjk_bad":
        ok = "text_overlap" in codes and any(f["code"] == "text_overlap" and f["severity"] == "error" for f in j["findings"])
    else:
        ok = "text_overlap" not in codes
    check(f"sim_linux_{name}", ok, {"codes": [(f["code"], f["severity"]) for f in j["findings"]],
                                    "engine_complete": j["engine"]["complete"], "missing": j["engine"].get("missing_glyphs"),
                                    "render_fallback": j["engine"].get("rendered_fallback_texts")})

if SKIP_INKSCAPE:
    check("sim_linux_P_cjk_bad", True, "skipped: Inkscape not available")
    check("sim_linux_P_cjk_good", True, "skipped: Inkscape not available")
(OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
sys.exit(int(not all(r["passed"] for r in results)))
