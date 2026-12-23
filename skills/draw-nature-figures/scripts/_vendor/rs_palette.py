"""Palette compliance check adapted from Research Skills (figures plugin, BSD-3-Clause).

Source: plugins/figures/agents/figure-qa-scripts/check_svg.py
License: BSD-3-Clause, Copyright (c) 2026, Seyed (Yahya) Shirazi (see LICENSE-research-skills.txt).
Modification: packaged without lxml / theme_lib; accepts an explicit hex allow-list and works
with xml.etree.ElementTree roots. Type annotations simplified to plain Python.
"""
from __future__ import annotations
import re

_HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![0-9a-fA-F])")


def _hex_to_rgb(s: str) -> tuple[int, int, int]:
    """Convert a 3/4/6/8-digit CSS hex color to an (R, G, B) triple. Alpha bytes
    on 4- and 8-digit inputs are intentionally discarded (palette compliance
    only checks color, not opacity)."""
    s = s.lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    elif len(s) == 4:  # RGBA shorthand
        s = "".join(c * 2 for c in s[:3])
    elif len(s) == 8:  # RRGGBBAA
        s = s[:6]
    if len(s) != 6:
        raise ValueError(f"unexpected hex length after normalization: '#{s}'")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _rgb_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    # Simple Euclidean in RGB — fast and good enough for "this color is way off
    # the allowed palette."
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _is_near_gray(rgb: tuple[int, int, int], tol: int = 15) -> bool:
    """True when all three channels are within tol of each other (axis spines,
    ticks, gridlines, background neutrals)."""
    return (
        abs(rgb[0] - rgb[1]) <= tol
        and abs(rgb[1] - rgb[2]) <= tol
        and abs(rgb[0] - rgb[2]) <= tol
    )


def _extract_fill_stroke_colors(root) -> set[str]:  # type: ignore[no-untyped-def]
    """Walk all elements; collect any fill= / stroke= color attribute that looks like a hex."""
    colors: set[str] = set()
    for el in root.iter():
        for attr in ("fill", "stroke"):
            val = el.get(attr)
            if val and val.startswith("#") and _HEX_RE.fullmatch(val):
                colors.add(val.lower())
        style = el.get("style") or ""
        for m in re.finditer(r"(?:fill|stroke)\s*:\s*(" + _HEX_RE.pattern + ")", style):
            colors.add(m.group(1).lower())
    return colors


def _palette_compliance(root, palette_name, allowed):
    if palette_name is None:
        return None
    name = palette_name or "custom"
    allowed_rgb = [_hex_to_rgb(c) for c in allowed]
    issues = []
    seen = _extract_fill_stroke_colors(root)
    for hex_color in seen:
        try:
            rgb = _hex_to_rgb(hex_color)
        except ValueError:
            # Skip values our regex shouldn't admit; do not crash the whole check.
            continue
        # Skip backgrounds and near-gray colors (axes, ticks, gridlines).
        if hex_color in ("#fff", "#ffffff", "#000", "#000000"):
            continue
        if _is_near_gray(rgb):
            continue
        nearest = min(_rgb_distance(rgb, allowed) for allowed in allowed_rgb)
        if nearest > 30:  # Euclidean RGB cutoff for "clearly off-palette"
            issues.append(
                {
                    "color": hex_color,
                    "rgb": list(rgb),
                    "nearest_distance": round(nearest, 2),
                }
            )
    return {
        "palette": name,
        "available": True,
        "distinct_colors_seen": len(seen),
        "off_palette_count": len(issues),
        "off_palette": issues,
    }




def palette_compliance(root, palette_name, allowed_hex):
    return _palette_compliance(root, palette_name, list(allowed_hex))
