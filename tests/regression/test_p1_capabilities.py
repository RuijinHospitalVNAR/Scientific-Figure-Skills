"""Offline regression tests for P1 capabilities:

- P1-A: High-frequency wet-lab & clinical statistical plots (plot_clinical.py + plot_data.py routing)
        group-comparison, survival, time-course, correlation, roc
- P1-B: Enhanced bioinformatics panels (bio_plot.py + bio_advanced.py)
        volcano labels/counts, 12-cluster UMAP + label_clusters, umap_feature,
        spatial scale_bar + custom cmap, heatmap col_annotations, gsea metric + nes/q,
        upset show_set_sizes, network circular layout + width/sig legend,
        communication top bubble size legend + color_by='q'
- P1-C: 2D multi-row grids (--grid ROWS COLS) & asymmetric spanning layouts (--layout JSON)
        plus optional raster image panel embedding with vector scale bar / channels / kDa markers
"""
from __future__ import annotations

import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/draw-nature-figures/scripts"
PLOT_DATA = SCRIPTS / "plot_data.py"
PLOT_CLINICAL = SCRIPTS / "plot_clinical.py"
BIO_PLOT = SCRIPTS / "bio_plot.py"
COMPOSE = SCRIPTS / "compose_svg.py"
QA_SVG = SCRIPTS / "qa_svg.py"

sys.path.insert(0, str(SCRIPTS))


def _run(cmd, cwd=None, timeout=180):
    return subprocess.run(
        cmd,
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=timeout,
    )


def _write_csv(path: Path, headers: list[str], rows: list[list]):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def _make_sample_svg(path: Path, width_mm: float, height_mm: float, title: str, color: str):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_mm}mm" height="{height_mm}mm" '
        f'viewBox="0 0 {width_mm} {height_mm}">'
        f'<defs><clipPath id="clip1"><rect x="2" y="2" width="{width_mm - 4}" height="{height_mm - 4}"/></clipPath></defs>'
        f'<g id="body" clip-path="url(#clip1)">'
        f'<rect id="box" x="4" y="4" width="{width_mm - 8}" height="{height_mm - 8}" rx="2" fill="{color}" fill-opacity="0.22" stroke="{color}" stroke-width="0.6"/>'
        f'<text id="lbl" x="{width_mm / 2:.2f}" y="{height_mm / 2:.2f}" text-anchor="middle" '
        f'font-family="DejaVu Sans, Arial, sans-serif" font-size="3.0" fill="#223245">{title}</text>'
        f'</g></svg>\n'
    )
    path.write_text(svg, encoding="utf-8")


def _make_sample_png(path: Path, width: int = 160, height: int = 120):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (width, height), (18, 28, 42))
    draw = ImageDraw.Draw(im)
    for cx, cy, r, col in (
        (45, 45, 18, (86, 180, 233)),
        (105, 58, 22, (230, 159, 0)),
        (78, 82, 14, (0, 158, 115)),
    ):
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    im.save(path, format="PNG")


class TestP1AClinicalPlots(unittest.TestCase):
    def test_group_comparison_tech_merge_and_explicit_stat(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            csv_path = d / "tumor.csv"
            rows = []
            # 3 groups x 5 mice x 2 technical wells each + 1 missing value row
            base = {"Vehicle": [100, 112, 95, 108, 104], "Drug_Low": [78, 84, 72, 81, 75], "Drug_High": [42, 48, 39, 51, 45]}
            for g, vals in base.items():
                for m_idx, v in enumerate(vals, start=1):
                    rows.append([g, f"{g}_M{m_idx}", "W1", v - 1.5])
                    rows.append([g, f"{g}_M{m_idx}", "W2", v + 1.5])
            rows.append(["Vehicle", "Vehicle_M6", "W1", "NA"])
            _write_csv(csv_path, ["group", "mouse_id", "well", "tumor_volume_mm3"], rows)

            out = d / "out_gc"
            proc = _run([
                sys.executable, "-B", str(PLOT_DATA), str(csv_path),
                "--task", "group-comparison",
                "--group", "group", "--independent", "mouse_id", "--technical", "well",
                "--y", "tumor_volume_mm3", "--unit", "mm3",
                "--style", "box", "--stat", "mann-whitney",
                "--journal", "nature", "--column", "single",
                "--synthetic", "--out", str(out), "--name", "gc_box",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            summary = json.loads((out / "gc_box_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["derived_rows"], 15)  # 30 tech rows merged to 15 mice!
            self.assertEqual(len(summary["exclusions"]), 1)
            self.assertEqual(summary["qa_svg"]["summary"]["errors"], 0)
            self.assertTrue(len(summary["meta"]["brackets"]) >= 2)
            self.assertTrue((out / "gc_box.svg").is_file())
            self.assertTrue((out / "gc_box_plot_table.csv").is_file())

            # Violin style + explicit upstream --bracket (no automatic stat)
            out_v = d / "out_gc_violin"
            proc_v = _run([
                sys.executable, "-B", str(PLOT_CLINICAL), str(csv_path),
                "--task", "group-comparison",
                "--group", "group", "--independent", "mouse_id", "--technical", "well",
                "--y", "tumor_volume_mm3", "--unit", "mm3",
                "--style", "violin", "--bracket", "Vehicle:Drug_High:p = 0.008",
                "--journal", "cell", "--column", "single",
                "--synthetic", "--out", str(out_v), "--name", "gc_violin",
            ])
            self.assertEqual(proc_v.returncode, 0, f"stderr={proc_v.stderr}\nstdout={proc_v.stdout}")
            sv = json.loads((out_v / "gc_violin_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(sv["status"], "ok")
            self.assertEqual(sv["qa_svg"]["summary"]["errors"], 0)

    def test_survival_km_risk_table_logrank_and_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            csv_path = d / "km.csv"
            rows = [
                # Arm A (worse survival)
                ["Control", 2, 1], ["Control", 4, 1], ["Control", 5, 0], ["Control", 6, 1],
                ["Control", 8, 1], ["Control", 10, 1], ["Control", 11, 0], ["Control", 14, 1],
                ["Control", 16, 1], ["Control", 18, 0],
                # Arm B (better survival)
                ["VNAR-CAR", 6, 0], ["VNAR-CAR", 9, 1], ["VNAR-CAR", 12, 0], ["VNAR-CAR", 15, 1],
                ["VNAR-CAR", 18, 0], ["VNAR-CAR", 20, 0], ["VNAR-CAR", 22, 1], ["VNAR-CAR", 24, 0],
                ["VNAR-CAR", 26, 0], ["VNAR-CAR", 30, 0],
            ]
            _write_csv(csv_path, ["arm", "os_months", "event"], rows)
            out = d / "out_km"
            proc = _run([
                sys.executable, "-B", str(PLOT_DATA), str(csv_path),
                "--task", "survival", "--group", "arm", "--time", "os_months", "--event", "event",
                "--time-unit", "months", "--logrank",
                "--journal", "nature", "--column", "one-and-half",
                "--synthetic", "--out", str(out), "--name", "km_os",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            summary = json.loads((out / "km_os_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["qa_svg"]["summary"]["errors"], 0)
            self.assertIsNotNone(summary["meta"]["logrank"])
            self.assertLess(summary["meta"]["logrank"]["p_value"], 0.1)
            svg_txt = (out / "km_os.svg").read_text(encoding="utf-8")
            self.assertIn("Number at risk", svg_txt)
            self.assertIn("Log-rank", svg_txt)

            # Reject negative survival time
            bad_csv = d / "km_bad.csv"
            _write_csv(bad_csv, ["arm", "os_months", "event"], [["A", -3, 1], ["A", 5, 0]])
            proc_bad = _run([
                sys.executable, "-B", str(PLOT_CLINICAL), str(bad_csv),
                "--task", "survival", "--synthetic", "--out", str(d / "out_bad"),
            ])
            self.assertEqual(proc_bad.returncode, 2)

            # Reject unknown event value
            bad_ev = d / "km_bad_ev.csv"
            _write_csv(bad_ev, ["arm", "os_months", "event"], [["A", 3, "maybe"], ["A", 5, "0"]])
            proc_ev = _run([
                sys.executable, "-B", str(PLOT_CLINICAL), str(bad_ev),
                "--task", "survival", "--synthetic", "--out", str(d / "out_bad_ev"),
            ])
            self.assertEqual(proc_ev.returncode, 2)

    def test_time_course_gap_and_individuals(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            csv_path = d / "tc.csv"
            rows = []
            # Vehicle has days 0, 3, 7, 14; Treated skips day 7 (gap break!)
            for m in range(1, 5):
                for day, val in ((0, 50 + m * 2), (3, 75 + m * 3), (7, 120 + m * 5), (14, 210 + m * 8)):
                    rows.append(["Vehicle", f"V{m}", day, val])
                for day, val in ((0, 52 + m * 2), (3, 60 + m * 2), (14, 48 + m * 3)):
                    rows.append(["Treated", f"T{m}", day, val])
            _write_csv(csv_path, ["group", "mouse_id", "day", "volume_mm3"], rows)
            out = d / "out_tc"
            proc = _run([
                sys.executable, "-B", str(PLOT_DATA), str(csv_path),
                "--task", "time-course", "--group", "group", "--independent", "mouse_id",
                "--time", "day", "--y", "volume_mm3", "--time-unit", "days", "--unit", "mm3",
                "--error", "sem", "--journal", "science", "--column", "single",
                "--synthetic", "--out", str(out), "--name", "tc_sem",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            summary = json.loads((out / "tc_sem_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["qa_svg"]["summary"]["errors"], 0)
            # Check gap row exists with n=0 and empty center for Treated at day=7
            with (out / "tc_sem_plot_table.csv").open("r", encoding="utf-8", newline="") as f:
                table_rows = list(csv.DictReader(f))
            gap = [r for r in table_rows if r["group"] == "Treated" and float(r["time"]) == 7.0]
            self.assertEqual(len(gap), 1)
            self.assertEqual(gap[0]["n"], "0")
            self.assertEqual(gap[0]["center"], "")

    def test_correlation_no_unsolicited_fit_and_explicit_trend(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            csv_path = d / "corr.csv"
            rows = [[i, 2.1 * i + (i % 3 - 1) * 0.8, "CohortA" if i <= 8 else "CohortB"] for i in range(1, 17)]
            _write_csv(csv_path, ["expression_tpm", "affinity_score", "cohort"], rows)

            # Default: NO fit line
            out_raw = d / "out_corr_raw"
            p1 = _run([
                sys.executable, "-B", str(PLOT_DATA), str(csv_path),
                "--task", "correlation", "--x", "expression_tpm", "--y", "affinity_score",
                "--group", "cohort", "--synthetic", "--out", str(out_raw), "--name", "corr_raw",
            ])
            self.assertEqual(p1.returncode, 0, f"stderr={p1.stderr}\nstdout={p1.stdout}")
            s1 = json.loads((out_raw / "corr_raw_summary.json").read_text(encoding="utf-8"))
            self.assertIsNone(s1["meta"]["stat"])
            self.assertEqual(s1["qa_svg"]["summary"]["errors"], 0)

            # Explicit --trend pearson
            out_fit = d / "out_corr_fit"
            p2 = _run([
                sys.executable, "-B", str(PLOT_DATA), str(csv_path),
                "--task", "correlation", "--x", "expression_tpm", "--y", "affinity_score",
                "--trend", "pearson", "--journal", "pnas", "--column", "single",
                "--synthetic", "--out", str(out_fit), "--name", "corr_fit",
            ])
            self.assertEqual(p2.returncode, 0, f"stderr={p2.stderr}\nstdout={p2.stdout}")
            s2 = json.loads((out_fit / "corr_fit_summary.json").read_text(encoding="utf-8"))
            self.assertGreater(s2["meta"]["stat"]["r"], 0.95)
            self.assertEqual(s2["qa_svg"]["summary"]["errors"], 0)

    def test_roc_raw_and_precomputed_and_single_class_reject(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            csv_path = d / "roc_raw.csv"
            rows = []
            # Model A: perfect separation (AUC = 1.0)
            for s in (0.95, 0.90, 0.85, 0.80, 0.75):
                rows.append(["VNAR-Panel", 1, s])
            for s in (0.40, 0.30, 0.20, 0.10, 0.05):
                rows.append(["VNAR-Panel", 0, s])
            # Model B: moderate separation
            for s in (0.85, 0.65, 0.55, 0.45, 0.35):
                rows.append(["Baseline", 1, s])
            for s in (0.60, 0.50, 0.30, 0.20, 0.10):
                rows.append(["Baseline", 0, s])
            _write_csv(csv_path, ["model", "label", "score"], rows)

            out = d / "out_roc"
            proc = _run([
                sys.executable, "-B", str(PLOT_DATA), str(csv_path),
                "--task", "roc", "--group", "model", "--label", "label", "--score", "score",
                "--journal", "nature", "--column", "single",
                "--synthetic", "--out", str(out), "--name", "roc_fig",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            summary = json.loads((out / "roc_fig_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            self.assertAlmostEqual(summary["meta"]["curves"]["VNAR-Panel"]["auc"], 1.0, places=3)
            self.assertEqual(summary["qa_svg"]["summary"]["errors"], 0)

            # Reject single-class ROC input
            bad_roc = d / "roc_bad.csv"
            _write_csv(bad_roc, ["model", "label", "score"], [["M1", 1, 0.9], ["M1", 1, 0.7]])
            p_bad = _run([
                sys.executable, "-B", str(PLOT_CLINICAL), str(bad_roc),
                "--task", "roc", "--synthetic", "--out", str(d / "out_roc_bad"),
            ])
            self.assertEqual(p_bad.returncode, 2)


class TestP1BBioUpgrades(unittest.TestCase):
    def test_bio_p1_enhanced_panels_part1(self):
        """Volcano labels + 12-cluster UMAP with centroid labels + umap_feature + spatial scale_bar."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # 1. Volcano
            v_rows = []
            for i in range(40):
                fc = ((i % 10) - 4.5) * 0.65
                q = 10 ** (-(0.5 + (abs(fc) * 1.4))) if abs(fc) > 1.0 else 0.4
                v_rows.append([f"G{i:02d}", round(fc, 3), f"{min(q, 1.0):.2e}"])
            v_rows += [
                ["PDCD1", 3.4, "1e-9"], ["IFNG", 2.8, "3e-7"], ["GZMB", 2.3, "2e-5"],
                ["FOXP3", -3.1, "5e-8"], ["CTLA4", -2.5, "4e-6"], ["TIGIT", -2.1, "2e-4"],
            ]
            _write_csv(d / "volcano.csv", ["gene", "log2fc", "q"], v_rows)

            # 2. 12-cluster UMAP (>8!)
            u_rows = []
            uf_rows = []
            for cl in range(12):
                ang = 2 * math.pi * cl / 12
                cx, cy = 6.0 * math.cos(ang), 6.0 * math.sin(ang)
                for j in range(12):
                    dx = ((j % 4) - 1.5) * 0.35
                    dy = ((j // 4) - 1.0) * 0.35
                    cid = f"C{cl:02d}_{j:02d}"
                    u_rows.append([cid, f"Cl{cl:02d}", round(cx + dx, 3), round(cy + dy, 3)])
                    uf_rows.append([cid, round(cx + dx, 3), round(cy + dy, 3), round(max(0.0, cx + 6.0) / 12.0, 3)])
            _write_csv(d / "umap12.csv", ["id", "group", "x", "y"], u_rows)
            _write_csv(d / "umap_feat.csv", ["id", "x", "y", "value"], uf_rows)

            # 3. Spatial with scale_bar + nature_seq
            sp_rows = [[f"S{i}", (i % 10) * 50, (i // 10) * 50, round((i % 10) * 0.1 + (i // 10) * 0.08, 3)]
                       for i in range(80)]
            _write_csv(d / "spatial.csv", ["id", "x", "y", "value"], sp_rows)

            spec = {
                "columns": 2,
                "panels": [
                    {"kind": "volcano", "title": "DEG volcano", "file": "volcano.csv",
                     "fc_cutoff": 1.0, "label_genes": ["PDCD1", "FOXP3"], "top_n": 2},
                    {"kind": "umap", "title": "12-cluster UMAP", "file": "umap12.csv", "label_clusters": True},
                    {"kind": "umap_feature", "title": "IFNG expression", "file": "umap_feat.csv",
                     "unit": "log1p", "cmap": "nature_seq"},
                    {"kind": "spatial", "title": "Spatial expression", "file": "spatial.csv",
                     "unit": "score", "invert_y": True, "cmap": "nature_warm",
                     "scale_bar": {"length": 100, "unit": "µm"}},
                ],
            }
            (d / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            out = d / "out_bio1"
            proc = _run([
                sys.executable, "-B", str(BIO_PLOT), str(d / "spec.json"),
                "--out", str(out), "--journal", "nature", "--column", "full", "--synthetic",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["qa"]["errors"], 0)
            self.assertIn("PDCD1", summary["panels"][0]["labeled_genes"])
            self.assertIn("FOXP3", summary["panels"][0]["labeled_genes"])
            svg_txt = (out / "figure.svg").read_text(encoding="utf-8")
            self.assertIn("100 µm", svg_txt)
            self.assertIn("Cl11", svg_txt)

    def test_bio_p1_enhanced_panels_part2(self):
        """Heatmap col_annotations + GSEA metric/NES + UpSet set sizes + Network circular + Communication q-color."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # 1. Heatmap + col_annotations
            samples = [f"S{i}" for i in range(1, 7)]
            genes = [f"Gene{i}" for i in range(1, 7)]
            hm_rows = []
            for gi, g in enumerate(genes):
                for si, s in enumerate(samples):
                    val = (1.5 if si < 3 else -1.3) * (1 if gi < 3 else -1) + 0.1 * (si - gi)
                    hm_rows.append([g, s, round(val, 3)])
            _write_csv(d / "hm.csv", ["feature", "sample", "value"], hm_rows)
            _write_csv(d / "hm_ann.csv", ["sample", "Condition", "Batch"], [
                ["S1", "Ctrl", "B1"], ["S2", "Ctrl", "B1"], ["S3", "Ctrl", "B2"],
                ["S4", "Treat", "B1"], ["S5", "Treat", "B2"], ["S6", "Treat", "B2"],
            ])

            # 2. GSEA with metric + nes/q (exact zero-terminal running ES)
            gsea_rows = []
            hit_ranks = {3, 5, 7, 9, 12, 16, 20, 25}
            n_tot = 60
            inc = 1.0 / len(hit_ranks)
            dec = 1.0 / (n_tot - len(hit_ranks))
            es = 0.0
            for r in range(1, n_tot + 1):
                hit = 1 if r in hit_ranks else 0
                es += inc if hit else -dec
                metric = round(3.0 - 0.1 * r, 3)
                gsea_rows.append([r, f"{es:.8f}", hit, metric])
            _write_csv(d / "gsea.csv", ["rank", "running_es", "hit", "metric"], gsea_rows)

            # 3. UpSet with show_set_sizes
            up_rows = [
                ["G1", 1, 1, 0], ["G2", 1, 1, 0], ["G3", 1, 0, 1],
                ["G4", 0, 1, 1], ["G5", 1, 1, 1], ["G6", 1, 0, 0],
                ["G7", 0, 1, 0], ["G8", 0, 0, 1],
            ]
            _write_csv(d / "upset.csv", ["id", "set:RNA", "set:ATAC", "set:Proteome"], up_rows)

            # 4. Network circular
            net_rows = [
                ["CD8", "IFNG", 0.82, 0.002], ["CD8", "GZMB", 0.74, 0.01],
                ["Treg", "IFNG", -0.68, 0.008], ["Mac", "IL6", 0.55, 0.08],
                ["Mac", "GZMB", -0.45, 0.12],
            ]
            _write_csv(d / "net.csv", ["source", "target", "r", "q"], net_rows)

            # 5. Communication with color_by="q"
            comm_rows = [
                ["CAF", "Tcell", "TGFB1", "TGFBR1", 0.85, 0.001],
                ["CAF", "Tcell", "CXCL12", "CXCR4", 0.62, 0.02],
                ["Mac", "Tcell", "TGFB1", "TGFBR1", 0.40, 0.09],
                ["Mac", "Tcell", "PDL1", "PD1", 0.92, 0.0005],
                ["Tumor", "Tcell", "PDL1", "PD1", 0.78, 0.004],
            ]
            _write_csv(d / "comm.csv", ["sender", "receiver", "ligand", "receptor", "score", "q"], comm_rows)

            spec = {
                "columns": 2,
                "panels": [
                    {"kind": "heatmap", "title": "Annotated heatmap", "file": "hm.csv",
                     "unit": "z-score", "cluster": "both", "col_annotations": "hm_ann.csv"},
                    {"kind": "gsea", "title": "Hallmark IFNG", "file": "gsea.csv",
                     "unit": "ES", "nes": 2.14, "q": 0.002},
                    {"kind": "upset", "title": "Multi-omics overlap", "file": "upset.csv",
                     "show_set_sizes": True},
                    {"kind": "network", "title": "Circular network", "file": "net.csv",
                     "layers": ["Cell", "Cytokine"], "layout": "circular"},
                    {"kind": "communication", "title": "L-R signaling", "file": "comm.csv",
                     "unit": "score", "color_by": "q"},
                ],
            }
            (d / "spec2.json").write_text(json.dumps(spec), encoding="utf-8")
            out = d / "out_bio2"
            proc = _run([
                sys.executable, "-B", str(BIO_PLOT), str(d / "spec2.json"),
                "--out", str(out), "--journal", "cell", "--column", "full", "--synthetic",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["qa"]["errors"], 0)
            svg_txt = (out / "figure.svg").read_text(encoding="utf-8")
            self.assertIn("NES = 2.14", svg_txt)
            self.assertIn("Set totals", svg_txt)
            self.assertIn("Condition", svg_txt)


class TestP1CCompose2DAndRaster(unittest.TestCase):
    def test_grid_2x2_svg_composition(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            p_paths = []
            for idx, (lbl, col) in enumerate((("P1", "#527FA2"), ("P2", "#C99455"), ("P3", "#58948D"), ("P4", "#7C6BA3"))):
                p = d / f"panel_{idx}.svg"
                _make_sample_svg(p, 80, 60, f"Panel {lbl}", col)
                p_paths.append(p)
            out = d / "out_grid"
            proc = _run([
                sys.executable, "-B", str(COMPOSE),
                "--panels", *(str(p) for p in p_paths),
                "--grid", "2", "2",
                "--titles", "First", "Second", "Third", "Fourth",
                "--journal", "nature", "--column", "full",
                "--out", str(out), "--name", "grid2x2", "--export",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            report = json.loads((out / "grid2x2_compose.json").read_text(encoding="utf-8"))
            self.assertEqual(report["layout"]["mode"], "grid-2d")
            self.assertEqual(report["layout"]["rows"], 2)
            self.assertEqual(report["layout"]["cols"], 2)
            self.assertEqual(report["layout"]["width_mm"], 183.0)
            self.assertEqual(report["verification"]["duplicate_ids"], [])
            self.assertEqual(report["verification"]["unresolved_refs"], [])
            # Row 2 panels must have strictly greater y_mm than row 1 panels
            ps = report["layout"]["panels"]
            self.assertGreater(ps[2]["y_mm"], ps[0]["y_mm"] + ps[0]["height_mm"])
            # QA check on composed SVG
            qa = _run([sys.executable, "-B", str(QA_SVG), str(out / "grid2x2.svg"), "--json", "--journal", "nature"])
            qa_j = json.loads(qa.stdout)
            self.assertEqual(qa_j["summary"]["errors"], 0, qa_j)

    def test_asymmetric_spanning_layout_with_raster_panel_and_reject_l_shape(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            _make_sample_svg(d / "tall.svg", 70, 110, "Tall Mechanism", "#527FA2")
            _make_sample_svg(d / "small_b.svg", 80, 50, "Bar Summary", "#58948D")
            _make_sample_svg(d / "wide_d.svg", 160, 48, "Wide Timeline", "#7C6BA3")
            _make_sample_png(d / "microscopy.png", 200, 140)

            layout_cfg = {
                "journal": "cell",
                "column": "full",
                "col_weights": [1.0, 1.2],
                "grid": [
                    ["a", "b"],
                    ["a", "c"],
                    ["d", "d"],
                ],
                "panels": {
                    "a": {"file": "tall.svg", "title": "Mechanism overview"},
                    "b": {"file": "small_b.svg", "title": "Quantification"},
                    "c": {
                        "type": "image",
                        "file": "microscopy.png",
                        "title": "Immunofluorescence",
                        "scale_bar": {"fraction": 0.22, "label": "50 µm", "color": "#FFFFFF"},
                        "channels": [{"text": "DAPI", "color": "#56B4E9"}, {"text": "CD8", "color": "#E69F00"}],
                        "kda_markers": [{"y_frac": 0.35, "label": "70 kDa"}],
                    },
                    "d": {"file": "wide_d.svg", "title": "Longitudinal readout"},
                },
            }
            layout_path = d / "layout.json"
            layout_path.write_text(json.dumps(layout_cfg), encoding="utf-8")

            out = d / "out_asym"
            proc = _run([
                sys.executable, "-B", str(COMPOSE),
                "--layout", str(layout_path),
                "--out", str(out), "--name", "cell_asym", "--export",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            report = json.loads((out / "cell_asym_compose.json").read_text(encoding="utf-8"))
            self.assertEqual(report["layout"]["width_mm"], 174.0)  # Cell full width!
            self.assertEqual([p["label"] for p in report["layout"]["panels"]], ["A", "B", "C", "D"])
            self.assertEqual(report["layout"]["raster_panels"], 1)
            self.assertEqual(report["verification"]["raster_images"], 1)
            self.assertEqual(report["verification"]["duplicate_ids"], [])
            self.assertEqual(report["verification"]["unresolved_refs"], [])
            # Verify spanning dimensions: panel A spans 2 rows, panel D spans 2 cols
            by_key = {p["key"]: p for p in report["layout"]["panels"]}
            self.assertGreater(by_key["a"]["slot_height_mm"], by_key["b"]["slot_height_mm"] + by_key["c"]["slot_height_mm"])
            self.assertGreater(by_key["d"]["slot_width_mm"], by_key["b"]["slot_width_mm"] * 1.5)
            # Vector overlays present in SVG
            svg_txt = (out / "cell_asym.svg").read_text(encoding="utf-8")
            self.assertIn("50 µm", svg_txt)
            self.assertIn("DAPI", svg_txt)
            self.assertIn("70 kDa", svg_txt)
            # QA check with --allow-raster passes with 0 errors
            qa = _run([
                sys.executable, "-B", str(QA_SVG), str(out / "cell_asym.svg"),
                "--json", "--journal", "cell", "--allow-raster",
            ])
            qa_j = json.loads(qa.stdout)
            self.assertEqual(qa_j["summary"]["errors"], 0, qa_j)

            # Reject L-shaped non-rectangular span cleanly
            bad_cfg = {
                "grid": [["a", "a"], ["a", "b"]],
                "panels": {"a": {"file": "tall.svg"}, "b": {"file": "small_b.svg"}},
            }
            bad_path = d / "bad_layout.json"
            bad_path.write_text(json.dumps(bad_cfg), encoding="utf-8")
            p_bad = _run([
                sys.executable, "-B", str(COMPOSE),
                "--layout", str(bad_path), "--out", str(d / "out_bad"), "--export",
            ])
            self.assertEqual(p_bad.returncode, 2)
            self.assertIn("non-rectangular", p_bad.stderr)


if __name__ == "__main__":
    unittest.main()
