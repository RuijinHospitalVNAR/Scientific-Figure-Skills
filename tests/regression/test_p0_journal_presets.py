"""Offline regression tests for P0 unified journal presets, palettes, and QA checks."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "draw-nature-figures" / "scripts"
EXAMPLES = ROOT / "examples"


class P0JournalPresets(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def run_py(self, script, *args):
        return subprocess.run(
            [sys.executable, "-B", str(script), *map(str, args)],
            capture_output=True, text=True, encoding="utf-8", timeout=180,
        )

    def test_journal_presets_cli_and_specs(self):
        r = self.run_py(SCRIPTS / "journal_presets.py", "--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        for j in ("personal", "nature", "science", "cell", "pnas"):
            self.assertIn(j, data["journals"])
        for p in ("personal", "okabe_ito_on_white", "tol_muted", "tol_bright"):
            self.assertIn(p, data["palettes"])

        r_cell = self.run_py(SCRIPTS / "journal_presets.py", "--show", "cell")
        cell = json.loads(r_cell.stdout)
        self.assertEqual(cell["widths_mm"]["single"], 85.0)
        self.assertEqual(cell["widths_mm"]["full"], 174.0)
        self.assertEqual(cell["panel_label_case"], "upper")
        self.assertEqual(cell["min_font_pt"], 6.0)

        r_sci = self.run_py(SCRIPTS / "journal_presets.py", "--show", "science")
        sci = json.loads(r_sci.stdout)
        self.assertEqual(sci["widths_mm"]["single"], 57.0)
        self.assertEqual(sci["widths_mm"]["full"], 184.0)
        self.assertEqual(sci["panel_label_case"], "upper")

        r_aud = self.run_py(SCRIPTS / "journal_presets.py", "--audit-palette", "personal")
        self.assertEqual(r_aud.returncode, 0, r_aud.stderr)
        aud = json.loads(r_aud.stdout)
        self.assertEqual(aud["contrast_screen"]["review_count"], 0)

    def test_qa_journal_font_and_width_checks(self):
        # 5.5 pt passes Nature (5 pt) but triggers Science/Cell (6 pt), and 200 mm exceeds Cell full width (174 mm).
        svg = self.base / "small_wide.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="60mm" viewBox="0 0 200 60" '
            'font-family="DejaVu Sans">'
            '<rect x="0" y="0" width="200" height="60" fill="#FFFFFF"/>'
            '<rect id="r1" x="10" y="10" width="20" height="20" fill="#527FA2"/>'
            '<text id="t1" x="40" y="25" font-size="5.5pt" fill="#223245">Small label</text>'
            '</svg>\n',
            encoding="utf-8",
        )
        r_nat = self.run_py(SCRIPTS / "qa_svg.py", svg, "--journal", "nature", "--json")
        nat = json.loads(r_nat.stdout)
        nat_codes = [f["code"] for f in nat["findings"]]
        self.assertNotIn("font_below_journal_min", nat_codes)
        self.assertIn("journal_width_exceeded", nat_codes)

        r_cell = self.run_py(
            SCRIPTS / "qa_svg.py", svg, "--journal", "cell", "--strict-journal",
            "--check-palette", "--audit-accessibility", "--json",
        )
        self.assertEqual(r_cell.returncode, 1, r_cell.stdout)
        cell = json.loads(r_cell.stdout)
        cell_codes = [f["code"] for f in cell["findings"]]
        self.assertIn("font_below_journal_min", cell_codes)
        self.assertIn("journal_width_exceeded", cell_codes)
        self.assertEqual(cell["palette"]["off_palette_count"], 0)
        self.assertEqual(cell["accessibility"]["contrast_screen"]["review_count"], 0)

    def test_bio_plot_cell_and_science_presets(self):
        out_cell = self.base / "bio_cell"
        r = self.run_py(
            SCRIPTS / "bio_plot.py", EXAMPLES / "r5" / "layout.json",
            "--journal", "cell", "--synthetic", "--out", out_cell,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        summary = json.loads((out_cell / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["journal"], "cell")
        self.assertAlmostEqual(summary["width_mm"], 174.0, places=1)
        self.assertEqual(summary["palette"], "tol_muted")
        qa = json.loads((out_cell / "qa.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(qa["canvas"]["width_mm"], 174.0, delta=0.5)
        self.assertEqual(qa["typography"]["journal_minimum_check"]["journal"], "cell")
        self.assertEqual(qa["typography"]["journal_minimum_check"]["issue_count"], 0)
        svg_text = "".join(ET.parse(out_cell / "figure.svg").getroot().itertext())
        self.assertIn("A   Expression by study", svg_text)
        self.assertIn("B   Gene sets", svg_text)

    def test_plot_data_nature_preset_and_palette(self):
        out_dir = self.base / "plot_nature"
        r = self.run_py(
            SCRIPTS / "plot_data.py", EXAMPLES / "r1" / "inputs" / "binding.csv",
            "--journal", "nature", "--palette", "okabe_ito_on_white",
            "--out", out_dir, "--name", "D1_nat", "--synthetic",
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        summary = json.loads((out_dir / "D1_nat_summary.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(summary["width_mm"], 89.0, places=1)
        self.assertEqual(summary["journal"], "nature")
        self.assertEqual(summary["palette"], "okabe_ito_on_white")
        svg = (out_dir / "D1_nat.svg").read_text(encoding="utf-8")
        self.assertIn("#0072b2", svg.lower())

    def test_compose_svg_science_uppercase_and_width(self):
        tmpl = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="80mm" height="50mm" viewBox="0 0 80 50">'
            '<rect width="80" height="50" fill="#FFFFFF"/>'
            '<text x="10" y="25" font-size="8pt" fill="#223245">{}</text></svg>\n'
        )
        p1, p2 = self.base / "p1.svg", self.base / "p2.svg"
        p1.write_text(tmpl.format("One"), encoding="utf-8")
        p2.write_text(tmpl.format("Two"), encoding="utf-8")
        out_dir = self.base / "comp_sci"
        r = self.run_py(
            SCRIPTS / "compose_svg.py", "--panels", p1, p2,
            "--journal", "science", "--export", "--out", out_dir, "--name", "S_comp",
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rep = json.loads((out_dir / "S_comp_compose.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(rep["layout"]["width_mm"], 184.0, places=1)
        self.assertEqual([p["label"] for p in rep["layout"]["panels"]], ["A", "B"])

    def test_nature_svg_from_journal_physical_scale(self):
        sys.path.insert(0, str(SCRIPTS))
        from nature_svg import Figure
        fig = Figure.from_journal("Physical mm test", journal="cell", column="single", aspect=0.6)
        fig.text(80, 140, "Cell single-column schematic", size=56, weight=700)
        svg_path = fig.save(self.base / "cell_schematic.svg")
        r = self.run_py(SCRIPTS / "qa_svg.py", svg_path, "--journal", "cell", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rep = json.loads(r.stdout)
        self.assertAlmostEqual(rep["canvas"]["width_mm"], 85.0, delta=0.2)
        self.assertFalse(rep["typography"]["journal_minimum_check"]["root_scale_uncertain"])
        self.assertEqual(rep["typography"]["journal_minimum_check"]["issue_count"], 0)


if __name__ == "__main__":
    unittest.main()
