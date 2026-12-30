#!/usr/bin/env python3
"""Bridge draw-nature-figures journal_presets into visual-deck-builder slide palette JSON.

Ensures paper figures and presentation slides share identical colorblind-safe
palettes and typography across Nature / Science / Cell / PNAS / personal presets.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DNF_SCRIPTS = REPO_ROOT / "skills" / "draw-nature-figures" / "scripts"
if str(DNF_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(DNF_SCRIPTS))

import journal_presets  # type: ignore  # noqa: E402


def build_slide_palette(journal: str = "nature", palette: str | None = None) -> dict:
    preset = journal_presets.get_journal_spec(journal)
    pal_name = palette or preset.get("default_palette", "okabe_ito_on_white")
    colors = list(journal_presets.get_palette(pal_name))
    fonts = preset.get("font_sans_journal") or ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]
    return {
        "source": "skills/draw-nature-figures/scripts/journal_presets.py",
        "journal": journal,
        "journal_label": preset.get("label", journal),
        "palette_name": pal_name,
        "colors": colors,
        "accent_primary": colors[0] if colors else "#0072B2",
        "accent_secondary": colors[1] if len(colors) > 1 else "#D55E00",
        "background": "#FFFFFF",
        "text_primary": "#1A1A1A",
        "text_muted": "#555555",
        "font_family": ", ".join(fonts),
        "panel_label_case": preset.get("panel_label_case", "lower"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Export draw-nature-figures journal preset as slide deck palette JSON")
    ap.add_argument("--journal", default="nature", choices=["personal", "nature", "science", "cell", "pnas"])
    ap.add_argument("--palette", default=None, help="Optional palette override (e.g. okabe_ito_on_white, tol_muted)")
    ap.add_argument("--out", type=Path, default=None, help="Write JSON to file (default: stdout)")
    args = ap.parse_args(argv)

    payload = build_slide_palette(args.journal, args.palette)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
