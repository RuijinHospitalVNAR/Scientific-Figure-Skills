"""Offline acceptance for R6, including scientific input contracts."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples/r6"
CLI = ROOT / "skills/draw-nature-figures/scripts/bio_plot.py"


class R6(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def run_cli(self, layout, valid=False):
        out = self.base / "out"
        run = subprocess.run([sys.executable, "-B", str(CLI), str(layout), "--synthetic",
                              "--out", str(out)], capture_output=True, text=True, timeout=180)
        result = json.loads(run.stdout)
        if not valid:
            self.assertEqual((run.returncode, result["status"]), (2, "invalid"), run.stdout)
            self.assertFalse(out.exists())
            return
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(report["version"], "R6")
        self.assertEqual(report["qa"]["errors"], 0)
        self.assertEqual(report["qa"]["raster_images"], 0)
        self.assertGreater(len(ET.parse(out / "figure.svg").findall(".//{*}text")), 3)
        return report["panels"]

    def test_gallery(self):
        heat, pca, gsea, sets, graph, comm = self.run_cli(EXAMPLES / "layout.json", True)
        self.assertCountEqual(heat["row_order"], ["G"+str(i) for i in range(1, 10)])
        self.assertEqual(len(heat["column_order"]), 6)
        self.assertEqual(pca["variance"], [48.2, 23.7])
        self.assertEqual([r["id"] for r in pca["rows"][:2]], ["001", "1"])
        self.assertEqual(gsea["hit_count"], 16)
        self.assertEqual(gsea["peak_rank"], 26)
        self.assertEqual(sets["outside"], 1)
        self.assertEqual(sets["intersections"][0], {"bits": "110", "count": 4})
        self.assertEqual(sum(x["count"] for x in sets["intersections"]), 11)
        self.assertEqual(graph["rows"][0]["source"], graph["rows"][0]["target"])
        self.assertFalse(graph["rows"][1]["significant"])
        self.assertEqual(comm["absent_cells"], 2)
        self.assertEqual(comm["rows"][4]["score"], 0)
        self.assertNotEqual(comm["rows"][0]["sender"], comm["rows"][1]["sender"])

    def panel(self, kind, content, **options):
        (self.base/"table.tsv").write_text(content.replace(",", "\t"), encoding="utf-8")
        path = self.base/"layout.json"
        path.write_text(json.dumps({"panels":[dict(kind=kind, title="Example", file="table.tsv", **options)]}))
        return path

    def test_signed_negative_gsea(self):
        panel = self.panel("gsea", "rank,running_es,hit\n1,-0.5,0\n2,-1,0\n3,0,1")
        g, = self.run_cli(panel, True)
        self.assertEqual((g["peak_rank"], g["peak_es"]), (2, -1))

    def test_annotated_one_axis(self):
        panel = self.panel("heatmap", "feature,sample,value\nA,X,0\nB,X,-0.00004\nC,X,2",
                           center=0, cluster="rows", annotate=True)
        h, = self.run_cli(panel, True)
        self.assertNotIn("column_linkage", h)
        self.assertEqual(len(h["row_linkage"]), 2)
        text = "".join(ET.parse(self.base/"out/figure.svg").getroot().itertext())
        self.assertIn("-4e-05", text)

    def test_invalid(self):
        for kind, data, options in [
            ("heatmap", "feature,sample,value\nA,X,0\nA,Y,1\nB,Y,1", {}),
            ("heatmap", "feature,sample,value\nA,X,nan", {}),
            ("heatmap", "feature,sample,value\nA,X,1", {"annotate":"no"}),
            ("pca", "id,group,pc1,pc2\nA,X,1,2\nA,Y,2,1", {}),
            ("pca", "id,group,pc1,pc2\nA,X,1,2", {"variance":[75,30]}),
            ("gsea", "rank,running_es,hit\n1,1,1\n3,0,0", {}),
            ("gsea", "rank,running_es,hit\n1,1,0\n2,0,1", {}),
            ("gsea", "rank,running_es,hit\n1,1,1\n2,0.1,0", {}),
            ("upset", "id,set:A,set:B\nX,1,NA", {}),
            ("upset", "id,set:A,set:B\nX,1,1\nX,0,0", {}),
            ("network", "source,target,r,q\nX,Y,1.2,0.4", {"layers":["A","B"]}),
            ("network", "source,target,r,q\nX,Y,0.9,0.4", {}),
            ("network", "source,target,r,q\nRNA1,Prot1,0.8,0.01\nProt1,RNA1,0.8,0.01", {"layers":["RNA","Protein"]}),
            ("network", "source,target,r,q\nRNA1,Prot1,0.8,0.01\nProt1,RNA2,0.5,0.02", {"layers":["RNA","Protein"]}),
            ("network", "source,target,r,q\nRNA2,RNA2,1.0,0.001", {"layers":["RNA","Protein"]}),
            ("network", "source,target,r,q\nRNA1,Prot1,0.8,0.01", {"layers":["RNA","Protein"], "shared_feature_ids": "yes"}),
            ("communication", "sender,receiver,ligand,receptor,score,q\nA,B,L,R,-1,0.1", {}),
            ("communication", "sender,receiver,ligand,receptor,score,q\nA,B,L,R,1,1.1", {}),
        ]:
            with self.subTest(kind=kind, data=data):
                self.run_cli(self.panel(kind, data, **options))

    def test_network_layer_prefixed_valid(self):
        """R6-01 (#60): disjoint two-layer IDs (incl. layer-prefixed same-name molecules and ns edges) succeed."""
        csv_data = (
            "source,target,r,q\n"
            "RNA:TP53,Prot:TP53,0.85,0.002\n"
            "RNA:TP53,Prot:MDM2,-0.62,0.01\n"
            "RNA:MDM2,Prot:TP53,0.24,0.35"
        )
        net, = self.run_cli(self.panel("network", csv_data, layers=["RNA", "Protein"]), True)
        self.assertEqual(net["left"], ["RNA:TP53", "RNA:MDM2"])
        self.assertEqual(net["right"], ["Prot:TP53", "Prot:MDM2"])
        self.assertEqual([r["significant"] for r in net["rows"]], [True, True, False])


if __name__ == "__main__":
    unittest.main()
