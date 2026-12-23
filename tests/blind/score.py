"""Score qa_svg against a blind variant directory. Usage: python score.py VARIANTS_DIR QA_SVG.py [--engine NAME]
A case passes when the expected defect is reported as an error on the expected objects, or (expected None)
when no error-level finding is reported. Names are used only for reporting, never for detection."""
import json, subprocess, sys
from pathlib import Path

def main(variants, qa, engine=None):
    variants, qa = Path(variants), Path(qa)
    expected = json.loads((variants / "expected.json").read_text(encoding="utf-8"))
    rows, detected, false_alarms = [], 0, 0
    for name in sorted(expected):
        cmd = [sys.executable, "-B", str(qa), str(variants / f"{name}.svg"), "--json"]
        if engine:
            cmd += ["--engine", engine]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=180)
        report = json.loads(proc.stdout)
        errors = [f for f in report["findings"] if f["severity"] == "error"]
        want = expected[name]
        if want is None:
            ok = not errors
            false_alarms += not ok
        else:
            ok = any(f["code"] == want["code"] and set(want["ids"]) <= set(f["ids"]) for f in errors)
            detected += ok
        rows.append((name, "PASS" if ok else "FAIL", proc.returncode,
                     [(f["code"], f["ids"]) for f in report["findings"]], report["engine"]["name"]))
    for row in rows:
        print(f"{row[0]:12} {row[1]:4} rc={row[2]} engine={row[4]} {row[3]}")
    bad = sum(1 for k in expected if expected[k] is not None)
    print(f"\nvariants: detected {detected}/{bad}; false alarms {false_alarms}/{len(expected) - bad}")
    return 0 if detected == bad and false_alarms == 0 else 1

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    engine = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else None
    sys.exit(main(args[0], args[1], engine))
