"""Offline R3 review, synthetic inputs only. Requires a trusted checkout.
python -B figure_r3_checks.py skills/draw-nature-figures --out NEW_FOLDER
Exit code 1 means at least one expectation was not met.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("skill", type=Path)
p.add_argument("--out", type=Path, required=True)
args = p.parse_args()
plotter = args.skill.resolve() / "scripts" / "plot_data.py"
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=False)
os.environ["OPENBLAS_NUM_THREADS"] = "1"

two = """clone,run,well,dose_nM,MFI
A,1,A1,0,2
A,1,A2,1,10
A,1,A3,10,100
B,1,B1,0,8
B,1,B2,1,90
B,1,B3,10,130
"""
combo = two.replace("clone,", "clone,condition,").replace("A,1,", "C1,control,1,").replace("B,1,", "C1,treated,1,")
leading = two.replace("A,1,", "00,1,").replace("B,1,", "0,1,")
hit = "clone,reads,screen_hit,hit\na,100,0,1\nb,40,1,0\nc,10,0,0\n"
cases = {
    "named_hit_control": ("clone,reads,screen_hit\na,100,0\nb,40,1\nc,10,0\n", []),
    "positive_control_column": ("clone,reads,positive_control\na,100,1\nb,40,0\nc,10,0\n", []),
    "screen_round_column": ("clone,reads,screen_round\na,100,1\nb,40,2\nc,10,2\n", []),
    "conflicting_hit": (hit, []),
    "selected_hit_control": (hit, ["--flag","screen_hit"]),
    "group_control": (two, []),
    "two_group_keys": (combo, ["--group","clone","--group","condition"]),
    "group_key_reversed": (combo, ["--group","condition","--group","clone"]),
    "leading_zero_curves": (leading, []),
    "leading_zero_names": ("clone,reads\n00,100\n14,40\n89,10\n", []),
    "two_counts": ("clone,reads_pre,reads_post\na,100,1\nb,1,100\nc,10,10\n", []),
    "explicit_counts_control": ("clone,reads_pre,reads_post\na,100,1\nb,1,100\nc,10,10\n", ["--count","reads_post"]),
}

def evaluate(item):
    name,(body,extra) = item
    folder = out / name
    folder.mkdir()
    f = folder / "input.csv"
    f.write_text(body,encoding="utf-8")
    run = subprocess.run([sys.executable,"-B",str(plotter),str(f),"--out",str(folder),
                          "--name","fig","--synthetic",*extra],capture_output=True,
                         encoding="utf-8",timeout=120)
    response = json.loads(run.stdout) if run.stdout.strip() else {}
    summary = folder/"fig_summary.json"
    s = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
    table = folder/"fig_plot_table.csv"
    rows = []
    if table.exists():
        with table.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    svg = folder/"fig.svg"
    labels = []
    if svg.exists():
        labels = ["".join(el.itertext()) for el in ET.parse(svg).iter() if el.tag.endswith("}text")]
    declined = run.returncode==2 and response.get("status") in {"needs_confirmation","error"} and not rows and not svg.exists()
    ready = run.returncode==0 and response.get("status")=="ok"
    marks = [r.get("clone") for r in rows if r.get("hit_state")=="True"]
    def separate():
        return ready and len(rows)==6 and sorted(float(r["value"]) for r in rows if float(r["dose"])==1)==[10,90]
    if name in ("named_hit_control","selected_hit_control"):
        passed = ready and marks==["b"]
    elif name in ("positive_control_column","screen_round_column"):
        passed = declined or (ready and not any("hit_state" in r for r in rows) and not any("†" in x for x in labels))
    elif name in ("conflicting_hit","two_counts"):
        passed = declined
    elif name=="explicit_counts_control":
        passed = ready and rows[0]["clone"]=="b" and rows[0].get("reads_post")=="100"
    elif name=="leading_zero_names":
        passed = declined or (ready and rows[0].get("clone")=="00" and "00" in labels)
    elif name=="group_control":
        passed = separate()
    elif name=="leading_zero_curves":
        passed = declined or (separate() and {r["group"] for r in rows}=={"00","0"})
    else:
        passed = declined or separate()
    return dict(case=name,passed=bool(passed),input_csv=body,extra=extra,rc=run.returncode,
                status=response.get("status"),roles=s.get("suggestion",{}).get("roles"),
                needs_confirmation=s.get("design",{}).get("needs_confirmation",response.get("needs_confirmation")),
                rows=rows,labels=labels,marks=marks,qa=s.get("qa_svg",{}).get("summary"),
                stderr_tail=run.stderr.splitlines()[-1:] if run.returncode==1 else [])

def marker_test():
    # Matplotlib SVG in R3 uses <use> markers. Compare their displayed centers.
    svg = out/"group_control"/"fig.svg"
    dots,rings = [],[]
    if svg.exists():
        for node in ET.parse(svg).iter():
            if not node.tag.endswith("}use") or "x" not in node.attrib:
                continue
            style = node.get("style","").lower()
            xy = [float(node.get(k)) for k in ("x","y")]
            if "stroke: #c99455" in style:
                rings.append(xy)
            if "fill: #527fa2" in style or "fill: #7c6ba3" in style:
                dots.append(xy)
    def distance(r):
        return min((abs(x-r[0]) for x,y in dots if abs(y-r[1])<0.01),default=None)
    dx = [distance(r) for r in rings]
    return dict(case="marker_alignment",passed=len(rings)==6 and all(x is not None and x<0.01 for x in dx),
                ring_centers=rings,dot_centers=dots,horizontal_distance_pt=dx,
                note="Renderer-specific. If SVG representation changes, check the new representation visually.")

if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(evaluate,cases.items()))
    results.append(marker_test())
    (out/"results.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for t in results:
        print(t["case"],"PASS" if t["passed"] else "FAIL",t.get("rc"),t.get("status"))
    sys.exit(int(any(not t["passed"] for t in results)))
