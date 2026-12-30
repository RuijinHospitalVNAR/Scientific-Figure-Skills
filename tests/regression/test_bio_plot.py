"""R5 synthetic offline acceptance tests. No external datasets."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

CLI = Path(__file__).resolve().parents[2] / "skills/draw-nature-figures/scripts/bio_plot.py"
FIXTURES = {
    "forest": "label,effect,low,high,series\n001,-1,-2,0,A\n001,0,-1,0.2,B\n1,1,0.1,2,A",
    "enrichment": "label,nes,q\nAlpha,-1.2,0.05\nBeta,1.3,0.001",
    "evidence": "gene,study,effect,q\nNA,S1,0,0.5\n001,S1,-1,0.03\n001,S2,ND,\n1,S1,1,0.05\n1,S2,,",
    "rank": "label,score\n001,0\n1,-1\nB,2",
    "volcano": "gene,log2fc,q\n001,1,0\n1,-0.4,0.4\nA,0,1",
    "umap": "id,x,y,group\n001,1,2,A\n1,-2,2,B",
    "spatial": "id,x,y,value\n001,1,1,0\n1,2,3,2",
    "dot": "gene,group,pct,mean\n001,A,0,0\n1,B,55,-1\n1,A,100,0.4",
}


class BioPlot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_plot(self, inputs, rc=0, **extra):
        panels = []
        for kind, data in inputs.items():
            name = kind + ".csv"
            (self.root / name).write_text(data + "\n", encoding="utf-8-sig")
            panels.append(dict(kind=kind, file=name, title=kind.title(), **extra))
        spec = self.root / "test.json"
        spec.write_text(json.dumps(dict(panels=panels)), encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", str(CLI), str(spec),
                                 "--synthetic", "--out", str(self.root / "out")],
                                capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, rc, result.stdout + result.stderr)
        if rc == 2:
            self.assertEqual(json.loads(result.stdout)["status"], "invalid")
            return
        out = self.root / "out"
        report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["qa"]["errors"], 0)
        self.assertTrue(all((out / ("figure." + ext)).stat().st_size > 500 for ext in ("svg", "pdf", "png")))
        svg = ET.parse(out / "figure.svg")
        self.assertTrue(svg.findall(".//{*}text"))
        return report["panels"]

    def test_estimates(self):
        f, e, m, r = self.run_plot(dict(list(FIXTURES.items())[:4]))
        self.assertEqual([p["label"] for p in f["rows"]], ["001", "001", "1"])
        self.assertEqual([p["significant"] for p in e["rows"]], [False, True])
        self.assertEqual([p["state"] for p in m["rows"]], ["zero", "down", "ND", "ns", "missing"])
        self.assertEqual(m["absent_cells"], 1)
        self.assertEqual(r["order"], ["B", "001", "1"])
        self.assertEqual(f["rows"][0]["line"], 2)
        self.assertEqual(len(f["sha256"]), 64)
        self.run_plot({"rank": FIXTURES["rank"]}, 2)

    def test_coordinates(self):
        v, u, s, d = self.run_plot(dict(list(FIXTURES.items())[4:]))
        self.assertEqual(v["zero_q_count"], 1)
        self.assertEqual(v["rows"][0]["q"], 0)
        self.assertEqual(u["rows"][0]["id"], "001")
        self.assertEqual(s["rows"][0]["value"], 0)
        self.assertEqual(d["absent_cells"], 1)

    def test_membership(self):
        head = "gene,study,effect,q,set:Core\nA,T1,-1,0.03,1\nA,T2,NA,,"
        self.run_plot({"evidence": head + "0"}, 2)
        self.run_plot({"evidence": head + "unknown"}, 2)
        m, = self.run_plot({"evidence": head + "1"})
        self.assertEqual(m["membership"], {"A": ["1"]})
        out = self.root / "out"
        report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        subprocess.run(report["reproduce_argv"], check=True, capture_output=True, timeout=120)
        replay = json.loads((self.root / "out-replay/summary.json").read_text(encoding="utf-8"))
        self.assertEqual(report["panels"], replay["panels"])

    def test_invalid(self):
        for kind, row in [("forest", "B,1,2,3,A"), ("enrichment", "B,0,1.5"),
                          ("evidence", "001,S1,2,0"), ("dot", "B,C,-1,2"),
                          ("umap", "1,4,2,C"), ("spatial", "B,nan,1,0"),
                          ("volcano", "B,1,-1"), ("rank", "B,2")]:
            with self.subTest(kind=kind):
                self.run_plot({kind: FIXTURES[kind] + "\n" + row}, 2)
        self.run_plot({"rank": "label,score,score\nA,1,2"}, 2)
        self.run_plot({"forest": "label,effect,low,high\nA,0,-1,1"}, 2, alpha=0)
        self.assertFalse((self.root / "out").exists())

    def test_evidence_one_sided_missing_rejected(self):
        """R5-01 (#59): reject one-sided missing effect/q; keep both-missing NA/ND valid."""
        head = "gene,study,effect,q\n"
        for bad_row in ("G1,S1,1.5,NA", "G1,S2,-2.5,ND", "G2,S1,ND,0.001", "G2,S2,NA,0.05"):
            with self.subTest(bad_row=bad_row):
                (self.root / "evidence.csv").write_text(head + bad_row + "\n", encoding="utf-8-sig")
                spec = self.root / "one_sided.json"
                spec.write_text(json.dumps(dict(panels=[dict(kind="evidence", file="evidence.csv", title="Ev")])),
                                encoding="utf-8")
                res = subprocess.run([sys.executable, "-B", str(CLI), str(spec),
                                      "--synthetic", "--out", str(self.root / "out_bad")],
                                     capture_output=True, encoding="utf-8", timeout=120)
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                payload = json.loads(res.stdout)
                self.assertEqual(payload["status"], "invalid")
                self.assertIn("evidence.csv:2", payload["error"])
                self.assertFalse((self.root / "out_bad").exists())
        # Both-missing (NA,NA and ND,ND) plus normal numeric row must still succeed
        ev, = self.run_plot({"evidence": head + "G1,S1,1.2,0.01\nG1,S2,NA,NA\nG2,S1,ND,ND"})
        self.assertEqual([r["state"] for r in ev["rows"]], ["up", "missing", "ND"])


if __name__ == "__main__":
    unittest.main()
