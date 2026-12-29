"""Offline regression tests for P2 biomedical SVG component library & nature_svg extensions."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/draw-nature-figures/scripts"
BIO_PRIM = SCRIPTS / "bio_primitives.py"
COMPOSE = SCRIPTS / "compose_svg.py"
QA_SVG = SCRIPTS / "qa_svg.py"

sys.path.insert(0, str(SCRIPTS))

import bio_primitives  # noqa: E402
from nature_svg import Figure  # noqa: E402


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


class TestP2BioPrimitives(unittest.TestCase):
    def test_catalog_cli_list_and_demo_zero_qa_errors_and_warnings(self):
        proc = _run([sys.executable, "-B", str(BIO_PRIM), "--list"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["count"], 16)
        for required in ("lipid_bilayer", "gpcr_7tm", "nanobody", "antibody_igg",
                         "g_protein_trimer", "receptor_rtk", "dna_helix", "schematic_curve_box"):
            self.assertIn(required, data["components"])

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            p_demo = _run([sys.executable, "-B", str(BIO_PRIM), "--demo", str(out), "--journal", "nature"])
            self.assertEqual(p_demo.returncode, 0, f"stderr={p_demo.stderr}\nstdout={p_demo.stdout}")
            svg_path = out / "bio_primitives_catalog.svg"
            self.assertTrue(svg_path.is_file())

            qa = _run([sys.executable, "-B", str(QA_SVG), str(svg_path), "--json", "--journal", "nature"])
            qa_j = json.loads(qa.stdout)
            self.assertEqual(qa.returncode, 0, qa_j)
            self.assertEqual(qa_j["summary"]["errors"], 0, qa_j["findings"])
            self.assertEqual(qa_j["summary"]["warnings"], 0, qa_j["findings"])
            self.assertEqual(qa_j["summary"]["raster_images"], 0)
            self.assertGreaterEqual(qa_j["summary"]["editable_text_objects"], 50)

    def test_nature_svg_extended_primitives_and_qa_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            svg_path = Path(td) / "ext.svg"
            fig = Figure.from_journal("Connector & shape test", journal="cell", column="full", aspect=0.45)
            fig.text(40, 60, "Extended primitives test", size=34, weight=700)
            w1, h1 = fig.badge(60, 140, "Ligand input", color="blue", size=22, filled=True, name="src-node")
            w2, h2 = fig.badge(520, 140, "Receptor activation", color="teal", size=22, filled=True, name="dst-node")
            w3, h3 = fig.badge(1040, 140, "Downstream block", color="orange", size=22, filled=True, name="blk-node")
            fig.curved_arrow(60 + w1, 140 + h1 * 0.5, 520, 140 + h2 * 0.5,
                             bend=-0.18, target="dst-node-frame", name="c-arr")
            fig.inhibitory_arrow(520 + w2, 140 + h2 * 0.5, 1040, 140 + h3 * 0.5,
                                 target="blk-node-frame", name="inh-arr")
            fig.orthogonal_arrow([(1040 + w3 * 0.5, 140 + h3), (1040 + w3 * 0.5, 290),
                                  (60 + w1 * 0.5, 290), (60 + w1 * 0.5, 140 + h1)],
                                 dashed=True, target="src-node-frame", name="fb-arr")
            fig.ellipse(260, 460, 90, 46, fill="purple_light", stroke="purple")
            fig.polygon([(460, 420), (540, 460), (460, 500)], fill="teal_light", stroke="teal")
            fig.polyline([(620, 460), (700, 430), (780, 490)], stroke="blue", sw=2.4)
            fig.callout(860, 460, 780, 490, "Signal readout", "editable vector text", color="blue", size=22)
            bh = fig.multiline_text(60, 560, "Wrapped caption line verifying multiline text helper keeps readable spacing.",
                                    max_width=640, size=22, fill="muted")
            self.assertGreater(bh, 25)
            fig.save(svg_path)

            # Verify QA metadata attributes on all new arrows
            root = ET.parse(svg_path).getroot()
            by_id = {el.get("id"): el for el in root.iter() if el.get("id")}
            for aid, target in (("c-arr", "dst-node-frame"), ("inh-arr", "blk-node-frame"), ("fb-arr", "src-node-frame")):
                self.assertIn(aid, by_id)
                self.assertEqual(by_id[aid].get("data-qa-arrow"), "1")
                self.assertEqual(by_id[aid].get("data-target"), target)
                self.assertTrue(by_id[aid].get("data-tip"))

            qa = _run([sys.executable, "-B", str(QA_SVG), str(svg_path), "--json", "--journal", "cell"])
            qa_j = json.loads(qa.stdout)
            self.assertEqual(qa.returncode, 0, qa_j)
            self.assertEqual(qa_j["summary"]["errors"], 0, qa_j["findings"])

    def test_scientific_grammar_guardrails_and_anchors(self):
        fig = Figure(1200, 800, "Guardrails")
        # 7TM GPCR must always produce 7 helix anchors
        gpcr = fig.bio.gpcr_7tm(200, 260, width=210, height=150, highlight_tm=6)
        self.assertEqual(len(gpcr["helices"]), 7)
        self.assertEqual(len(gpcr["pocket"]), 2)
        self.assertEqual(len(gpcr["cyto"]), 2)

        # Invalid TM index rejected
        with self.assertRaises(ValueError):
            fig.bio.gpcr_7tm(200, 260, highlight_tm=8)

        # Invalid nanobody orientation rejected
        with self.assertRaises(ValueError):
            fig.bio.nanobody(300, 200, orientation="diagonal")

        # Illustrative curve box refuses empty schematic_note (scientific-grammar.md)
        with self.assertRaises(ValueError):
            fig.bio.schematic_curve_box(100, 100, schematic_note="   ")

        # All 4 nanobody orientations succeed and return distinct paratopes
        paratopes = {fig.bio.nanobody(500, 400, orientation=o)["paratope"] for o in ("down", "up", "left", "right")}
        self.assertEqual(len(paratopes), 4)

    def test_bio_primitive_svg_composes_cleanly_in_compose_svg(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            p1 = d / "mech_a.svg"
            p2 = d / "mech_b.svg"
            for idx, (path, title) in enumerate(((p1, "Monomer state"), (p2, "Dimer state"))):
                fig = Figure.from_journal(title, journal="nature", column="single", aspect=0.78, logical_width=800)
                fig.bio.lipid_bilayer(40, 310, 720, height=72, pitch=20, gap=(280, 520),
                                      labels=("Extracellular", "Intracellular"), label_size=22)
                fig.bio.receptor_rtk(400, 310, width=140, height=220, dimer=(idx == 1),
                                     phosphorylated=(idx == 1), label=title, label_size=24)
                fig.save(path)

            out = d / "comp"
            proc = _run([
                sys.executable, "-B", str(COMPOSE),
                "--panels", str(p1), str(p2),
                "--titles", "Unliganded", "Ligand-bound dimer",
                "--journal", "nature", "--column", "full",
                "--out", str(out), "--name", "rtk_comp", "--export",
            ])
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
            report = json.loads((out / "rtk_comp_compose.json").read_text(encoding="utf-8"))
            self.assertEqual(report["verification"]["duplicate_ids"], [])
            self.assertEqual(report["verification"]["unresolved_refs"], [])
            qa = _run([sys.executable, "-B", str(QA_SVG), str(out / "rtk_comp.svg"), "--json", "--journal", "nature"])
            qa_j = json.loads(qa.stdout)
            self.assertEqual(qa_j["summary"]["errors"], 0, qa_j["findings"])


if __name__ == "__main__":
    unittest.main()
