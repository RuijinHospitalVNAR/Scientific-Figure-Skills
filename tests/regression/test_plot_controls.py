"""Local control tests for plot_data.py R1 (five required contrasts + stability + extra edges)."""
from pathlib import Path
import json
import os
import subprocess
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SKILL = Path(os.environ.get("SKILL_DIR", str(ROOT / "skills" / "draw-nature-figures")))
SCRIPT = SKILL / "scripts" / "plot_data.py"
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "bench" / "r1" / "plot_controls_out"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(SKILL / "scripts"))
import plot_data as plot  # noqa: E402

results = []


def check(name, ok, evidence):
    results.append({"case": name, "passed": bool(ok), "evidence": evidence})
    print(name, "PASS" if ok else "FAIL", str(evidence)[:300])


def run_cli(csv_path, *extra):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), str(csv_path), *map(str, extra)],
                          capture_output=True, encoding="utf-8", timeout=120)


# 1. Standard three tables (explicit synthetic provenance)
std_dir = ROOT / "examples" / "r1" / "inputs"
for name, src, extra in [
    ("D1", std_dir / "binding.csv", ["--synthetic"]),
    ("D2", std_dir / "paired.csv", ["--synthetic", "--unit", "a.u."]),
    ("D3", std_dir / "clones.csv", ["--synthetic"]),
]:
    r = run_cli(src, "--out", OUT / "standard", "--name", name, *extra)
    summary_p = OUT / "standard" / f"{name}_summary.json"
    summary = json.loads(summary_p.read_text(encoding="utf-8")) if summary_p.exists() else {}
    svg = (OUT / "standard" / f"{name}.svg").read_text(encoding="utf-8") if (OUT / "standard" / f"{name}.svg").exists() else ""
    check(f"standard_{name}", r.returncode == 0 and summary.get("qa_svg", {}).get("returncode") == 0 and "Synthetic data" in svg,
          {"rc": r.returncode, "qa": summary.get("qa_svg", {}).get("summary"), "stderr": r.stderr[-300:]})

# 2. Low concentrations: 0, 0.01, 0.1, 1, 10
rows = [{"sample": g, "run": r, "well": w, "concentration_nM": d, "MFI": (20 + 5 * r) if d == 0 else (10 * r + {0.01: 5, 0.1: 12, 1: 40, 10: 90}[d])}
        for g in ("A", "B") for r in (1, 2, 3) for w in (1, 2) for d in (0, 0.01, 0.1, 1, 10)]
low_csv = OUT / "low.csv"
pd.DataFrame(rows).to_csv(low_csv, index=False)
r = run_cli(low_csv, "--out", OUT / "low", "--name", "low", "--synthetic")
low_der = pd.read_csv(OUT / "low" / "low_plot_table.csv")
check("low_concentrations", r.returncode == 0 and sorted(low_der["dose"].unique()) == [0, 0.01, 0.1, 1, 10]
      and len(low_der) == 2 * 3 * 5, {"rc": r.returncode, "doses": sorted(low_der["dose"].unique().tolist()), "rows": len(low_der)})

# 3. Missing entire dose level (10 nM absent for B run 2 only + a level missing for all runs)
df_miss = pd.DataFrame(rows)
df_miss.loc[(df_miss["sample"] == "B") & (df_miss["run"] == 2) & (df_miss["concentration_nM"] == 10), "MFI"] = None
df_miss = df_miss[~((df_miss["concentration_nM"] == 1) & (df_miss["run"] == 3))]
miss_csv = OUT / "missing_level.csv"
df_miss.to_csv(miss_csv, index=False)
r = run_cli(miss_csv, "--out", OUT / "missing", "--name", "missing", "--synthetic")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import importlib
fig = plot.plot_dose_response(*[None] * 0) if False else None
d_der, _ = plot.prepare("dose-response", df_miss, {"x": "concentration_nM", "y": "MFI", "independent": "run", "technical": "well", "group": "sample"})
fig = plot.plot_dose_response(d_der, {"x": "concentration_nM", "y": "MFI", "technical": "well", "source_note": "Synthetic data."}, 90, "en")
line_y = [list(map(float, z.get_ydata())) for z in fig.axes[0].lines if z.get_marker() in ("o", "s") and len(z.get_xdata()) > 1]
plt.close(fig)
has_gap = any(any(pd.isna(v) for v in ys) for ys in line_y)
check("missing_level_breaks_line", r.returncode == 0 and has_gap and len(line_y) == 6,
      {"rc": r.returncode, "lines": len(line_y), "any_nan_break": has_gap})

# 4. Text hit flags yes/no/negative/unknown/true/false
hit_df = pd.DataFrame({"clone": ["c1", "c2", "c3", "c4", "c5", "c6"], "reads": [50, 30, 20, 10, 0, 0],
                       "screen_hit": ["yes", "no", "negative", "unknown", "true", "false"]})
hit_csv = OUT / "text_hit.csv"
hit_df.to_csv(hit_csv, index=False)
r = run_cli(hit_csv, "--out", OUT / "hit", "--name", "hit", "--synthetic")
d_hit, log_hit = plot.prepare("ranked-counts", hit_df, {"label": "clone", "count": "reads", "flag": "screen_hit"})
fig = plot.plot_ranked_counts(d_hit, {"label": "clone", "count": "reads", "flag": "screen_hit", "source_note": "Synthetic data."}, 90, "en")
ylabs = [t.get_text() for t in fig.axes[0].get_yticklabels()]
plt.close(fig)
check("text_hit_flags", r.returncode == 0 and sum("†" in t for t in ylabs) == 2
      and any(t.startswith("c1") and "†" in t for t in ylabs) and any(t.startswith("c5") and "†" in t for t in ylabs),
      {"rc": r.returncode, "labels": ylabs, "log_unknown": [m for m in log_hit if "unrecognised" in m]})

# 5. Numeric sample IDs 101/102/103 + shuffled columns + time/replicate columns
base = pd.read_csv(std_dir / "binding.csv")
variants = {
    "numeric_ids": base.assign(sample=[101, 102, 103, 104] * (len(base) // 4)),
    "permuted": base[base.columns[::-1]],
    "with_time": base.assign(time_min=[0, 5, 15] * (len(base) // 3)),
    "with_replicate_col": base.assign(replicate=[1, 2] * (len(base) // 2)),
    "string_run_ids": base.assign(run=base["run"].map(lambda v: f"R{v}")),
}
# R3-03: the independent role is a LIST of columns (composite experiment identities are
# supported); a single column is reported as a one-element list.
expected_roles = {"x": "concentration_nM", "y": "MFI", "group": ["sample"], "independent": ["run"], "technical": "well"}
for key, vdf in variants.items():
    p = OUT / f"{key}.csv"
    vdf.to_csv(p, index=False)
    rc = run_cli(p, "--suggest")
    j = json.loads(rc.stdout)
    got = j["suggestion"].get("roles", {})
    ok = j["suggestion"]["task"] == "dose-response" and all(got.get(k) == v for k, v in expected_roles.items())
    check(f"role_stability_{key}", ok, {"task": j["suggestion"]["task"], "roles": got, "needs_confirmation": j["suggestion"].get("needs_confirmation")})

# 6. No zero control + 6 independent experiments + single well ring
no0 = pd.DataFrame({"group": ["A"] * 36, "run": [f"E{i}" for i in range(1, 7) for _ in range(6)],
                    "well": [1, 2, 1, 2, 1, 2] * 6, "dose": [0.1, 0.1, 1, 1, 10, 10] * 6,
                    "value": [10 + i + (0 if w == 1 else 2) for i in range(6) for w in (1, 2, 1, 2, 1, 2)]})
no0 = no0[~((no0["run"] == "E6") & (no0["well"] == 2) & (no0["dose"] == 10))]
no0_csv = OUT / "no_zero_6runs.csv"
no0.to_csv(no0_csv, index=False)
r = run_cli(no0_csv, "--out", OUT / "no0", "--name", "no0", "--synthetic")
no0_sum = json.loads((OUT / "no0" / "no0_summary.json").read_text(encoding="utf-8"))
no0_svg = (OUT / "no0" / "no0.svg").read_text(encoding="utf-8") if (OUT / "no0" / "no0.svg").exists() else ""
check("no_zero_and_6_runs", r.returncode == 0 and "0 control sits" not in no0_svg and "no 0 control present" in no0_svg,
      {"rc": r.returncode, "qa": no0_sum.get("qa_svg", {}), "stderr": r.stderr[-300:]})

# 7. Paired missing pre / missing post / both missing / unit unspecified
p_df = pd.DataFrame({"person": ["A", "B", "C", "D"], "pre": [5, None, None, 2], "post": [5, 9, None, 4]})
p_csv = OUT / "paired_edges.csv"
p_df.to_csv(p_csv, index=False)
r1 = run_cli(p_csv, "--task", "paired", "--subject", "person", "--out", OUT / "paired", "--name", "p_nounit", "--source", "assay 2026-12")
s1 = json.loads((OUT / "paired" / "p_nounit_summary.json").read_text(encoding="utf-8"))
r2 = run_cli(p_csv, "--task", "paired", "--subject", "person", "--out", OUT / "paired", "--name", "p_au", "--unit", "a.u.", "--source", "assay 2026-12")
s2 = json.loads((OUT / "paired" / "p_au_summary.json").read_text(encoding="utf-8"))
svg_nounit = (OUT / "paired" / "p_nounit.svg").read_text(encoding="utf-8")
svg_au = (OUT / "paired" / "p_au.svg").read_text(encoding="utf-8")
check("paired_units_and_missing", r1.returncode == 0 and r2.returncode == 0 and "unit not specified" in svg_nounit
      and "(a.u.)" in svg_au and "assay 2026-12" in svg_nounit and "Synthetic data" not in svg_nounit,
      {"rc1": r1.returncode, "rc2": r2.returncode, "log": s1["processing_log"]})

(OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
sys.exit(int(not all(x["passed"] for x in results)))
