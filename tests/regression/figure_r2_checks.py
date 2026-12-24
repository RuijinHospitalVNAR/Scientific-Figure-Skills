"""Offline scientific-figure review. Only run in a trusted checkout.
python -B figure_r2_checks.py skills/draw-nature-figures --out fresh_folder
All input is synthetic. Exit 1 indicates at least one unmet expectation.
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("skill", type=Path)
parser.add_argument("--out", required=True, type=Path)
args = parser.parse_args()
scripts = args.skill.resolve() / "scripts"
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=False)
os.environ["OPENBLAS_NUM_THREADS"] = "1"

normal = "run,well,dose_nM,MFI\n1,A1,0,2\n1,A2,1,10\n1,A3,1,90\n1,A4,10,100\n"
cases = {
    "distinct_wells": (normal, []),
    "duplicate_well": (normal.replace("A3", "A2"), []),
    "null_run": (normal.replace("1,A3", ",A3"), []),
    "null_dose": (normal.replace("A3,1,", "A3,,"), []),
    "two_donors": ("run,donor,well,dose_nM,MFI\n1,P1,A1,0,2\n1,P1,A2,1,10\n1,P1,A3,10,100\n1,P2,B1,0,8\n1,P2,B2,1,90\n1,P2,B3,10,130\n",
                   ["--independent","run","--independent","donor"]),
    "qc_pass_control": ("clone,reads,qc_pass\na,100,1\nb,40,0\nc,0,1\n", []),
    "qc_flag": ("clone,reads,qc_flag\na,100,1\nb,40,0\nc,0,1\n", []),
    "explicit_hit_priority": ("clone,reads,qc_flag,screen_hit\na,100,1,0\nb,40,0,1\nc,0,0,0\n", []),
    "reordered_hit": ("clone,reads,screen_hit,qc_flag\na,100,0,1\nb,40,1,0\nc,0,0,0\n", []),
    "manual_hit": ("clone,reads,qc_flag,screen_hit\na,100,1,0\nb,40,0,1\nc,0,0,0\n", ["--flag","screen_hit"]),
    "negative_reads": ("clone,reads\na,100\nb,40\nc,-5\n", ["--count","reads"]),
    "missing_reads": ("clone,reads\na,100\nb,40\nc,\n", []),
    "percent": ("clone,abundance_pct\na,60\nb,30\nc,10\n", []),
    "paired_no_id": ("pre,post\n10,15\n20,25\n30,35\n", ["--task","paired"]),
    "no_dose": ("run,signal\n1,2\n1,10\n1,100\n", ["--task","dose-response"]),
}

def chart(folder, name, data, extra, source="input.csv"):
    folder.mkdir(exist_ok=True)
    f = folder / source
    f.write_bytes(data.encode("utf-8"))
    proc = subprocess.run([sys.executable,"-B",str(scripts/"plot_data.py"),str(f),
                           "--out",str(folder),"--name",name,"--synthetic",*extra],
                          capture_output=True, text=True, encoding="utf-8", timeout=150)
    msg = json.loads(proc.stdout) if proc.stdout.strip() else {}
    table = folder / (name + "_plot_table.csv")
    rows = []
    if table.exists():
        with table.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    summary = folder / (name + "_summary.json")
    s = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
    labels = []
    for file in folder.glob("*.svg"):
        labels.extend("".join(t.itertext()) for t in ET.parse(file).iter() if t.tag.endswith("}text"))
    return dict(rc=proc.returncode,status=msg.get("status"),error=msg.get("error"),
                stderr=proc.stderr.strip().splitlines()[-1:] if proc.returncode else [],
                roles=s.get("suggestion",{}).get("roles"),exclusions=s.get("exclusions",[]),
                rows=rows,labels=labels,qa_errors=s.get("qa_svg",{}).get("summary",{}).get("errors"))

def probe(case):
    data, extra = cases[case]
    d = chart(out/case,"test",data,extra)
    rows = d["rows"]
    stop = d["rc"] == 2 and d["status"] in ("needs_confirmation","error") and not rows
    ready = d["rc"] == 0 and d["status"] == "ok"
    if case == "distinct_wells":
        ok = ready and len(rows)==3 and float(rows[1]["value"])==50 and int(rows[1]["n_wells"])==2
    elif case in ("null_run","null_dose"):
        ok = stop or (ready and any(e.get("row")==2 and e.get("reason") for e in d["exclusions"]))
    elif case == "two_donors":
        ok = stop or (ready and len(rows)==6 and sorted(float(r["value"]) for r in rows if float(r["dose"])==1)==[10,90])
    elif case in ("qc_pass_control","qc_flag"):
        ok = ready and not any("†" in s for s in d["labels"]) and not any("hit_state" in r for r in rows)
        if case=="qc_flag":
            ok = ok or stop
    elif case in ("explicit_hit_priority","reordered_hit","manual_hit"):
        ok = (stop and case!="manual_hit") or (ready and [r["clone"] for r in rows if r.get("hit_state")=="True"]==["b"])
    elif case == "percent":
        ok = stop or (ready and not any("reads" in s.lower() for s in d["labels"]))
    elif case == "missing_reads":
        ok = stop or (ready and bool(d["exclusions"]))
    elif case == "no_dose":
        ok = stop and (d["status"]=="needs_confirmation" or "dose" in str(d["error"]).lower())
    elif case == "paired_no_id":
        ok = stop or (ready and len(rows)==3)
    else:
        ok = stop
    return dict(case=case, passed=bool(ok), input_csv=data, extra=extra, **d)

def names_case():
    folder = out / "names"
    def hashes():
        return {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in folder.glob("*.svg")}
    first = chart(folder, "Fig.1", normal, [], "one.csv")
    before = hashes()
    second = chart(folder, "Fig.2", normal.replace(",90\n",",30\n"), [], "two.csv")
    after = hashes()
    kept = bool(before) and all(after.get(k)==v for k,v in before.items())
    return dict(case="names",passed=first["rc"]==0 and kept and (second["rc"]==2 or len(after)==2),
                rc=[first["rc"],second["rc"]],before=before,after=after)

def table_collision():
    folder = out / "input_collision"
    source = "test_plot_table.csv"
    before = hashlib.sha256(normal.encode()).hexdigest()
    d = chart(folder, "test", normal, [], source)
    after = hashlib.sha256((folder/source).read_bytes()).hexdigest()
    path = folder / "test_summary.json"
    logged = json.loads(path.read_text(encoding="utf-8"))["input"]["sha256"] if path.exists() else None
    return dict(case="input_collision",passed=before==after and d["rc"]!=0,rc=d["rc"],
                status=d["status"],before=before,after=after,logged_input_sha=logged)

if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(probe,cases))
    results.append(names_case())
    results.append(table_collision())
    (out/"results.json").write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding="utf-8")
    for row in results:
        print(row["case"], "PASS" if row["passed"] else "FAIL", row["rc"],row.get("status"))
    sys.exit(int(any(not x["passed"] for x in results)))
