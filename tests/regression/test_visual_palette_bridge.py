#!/usr/bin/env python3
"""Offline cross-platform regression checks for visual-deck-builder palette bridge and 7-skill inventory."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BRIDGE_SCRIPT = REPO_ROOT / "skills" / "visual-deck-builder" / "scripts" / "export_journal_palette.py"
EXPECTED_SKILLS = [
    "draw-nature-figures",
    "visual-deck-builder",
    "nature-paper2ppt",
    "nature-image2ppt",
    "bizard",
    "giiisp-scientific-image-generation",
    "manim-agent",
]


class TestVisualPaletteBridge(unittest.TestCase):
    def test_all_journal_presets_export_valid_palette(self) -> None:
        for journal in ("personal", "nature", "science", "cell", "pnas"):
            proc = subprocess.run(
                [sys.executable, "-B", str(BRIDGE_SCRIPT), "--journal", journal],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["journal"], journal)
            self.assertGreaterEqual(len(data["colors"]), 4)
            self.assertTrue(data["accent_primary"].startswith("#"))
            self.assertTrue(data["font_family"])

    def test_export_to_file_and_palette_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "palette.json"
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(BRIDGE_SCRIPT),
                    "--journal",
                    "cell",
                    "--palette",
                    "okabe_ito_on_white",
                    "--out",
                    str(out),
                ],
                check=True,
            )
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["journal"], "cell")
            self.assertEqual(data["palette_name"], "okabe_ito_on_white")
            self.assertGreaterEqual(len(data["colors"]), 5)

    def test_all_seven_skills_have_valid_frontmatter(self) -> None:
        skills_dir = REPO_ROOT / "skills"
        for name in EXPECTED_SKILLS:
            sdir = skills_dir / name
            self.assertTrue(sdir.is_dir(), f"Missing skill dir: {name}")
            skill_md = sdir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md: {name}")
            text = skill_md.read_text(encoding="utf-8", errors="replace")
            m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
            self.assertIsNotNone(m, f"Missing YAML frontmatter in {name}/SKILL.md")
            assert m is not None
            self.assertRegex(m.group(1), rf"(?m)^name:\s*{re.escape(name)}\s*$")


if __name__ == "__main__":
    unittest.main()
