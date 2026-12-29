"""Unified journal style presets, color palettes, and accessibility audit adapter.

Single source of truth shared across bio_plot.py, plot_data.py, compose_svg.py,
nature_svg.py, and qa_svg.py. Delegates publisher dimensions/styles/palettes and
WCAG/grayscale auditing to unmodified vendored K-Dense MIT modules, and aligns
minimum font-size checks with vendored Research Skills (BSD-3-Clause)
`rs_validate_fonts.py`.

Journal presets are planning starting points based on dated snapshots — they do
not certify publisher compliance; verify the target journal's current guidelines.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
VENDOR_DIR = SCRIPT_DIR / "_vendor"
KDENSE_ROOT = VENDOR_DIR / "kdense"
KDENSE_SCRIPTS = KDENSE_ROOT / "scripts"
KDENSE_ASSETS = KDENSE_ROOT / "assets"

# ---------------------------------------------------------------------------
# Unified personal low-saturation palette (replaces 4 formerly diverging tables)
# ---------------------------------------------------------------------------

PERSONAL_COLORS: dict[str, str] = {
    "ink": "#223245",
    "muted": "#657487",
    "line": "#D8DFE7",
    "blue": "#527FA2",
    "blue_light": "#DCE7EF",
    "purple": "#7C6BA3",
    "purple_light": "#E8E2F0",
    "teal": "#58948D",
    "teal_light": "#D9EBE6",
    "orange": "#C99455",
    "orange_light": "#F2E5D6",
    "slate": "#A4AFBB",
    "membrane": "#A7BAC8",
}

# R5/R6 8-color categorical extension of the personal style; every color passes
# WCAG 3:1 graphical contrast against white (#FFFFFF).
PERSONAL_CATEGORICAL: list[str] = [
    "#527FA2",  # steel blue
    "#BA672E",  # warm burnt orange
    "#40847D",  # deep teal
    "#7C6BA3",  # muted purple
    "#A3516D",  # muted berry
    "#657487",  # slate ink
    "#95812D",  # muted ochre
    "#42705B",  # forest sage
]

# R6 signed-heatmap & subtle accent constants unified under the personal family.
PERSONAL_BIO_ACCENTS: dict[str, str] = {
    "blue": "#416F95",
    "orange": "#BA602B",
    "teal": "#337F77",
    "light": "#E6EDF2",
    "muted": "#61778B",
    "purple_alt": "#786697",
    "grid": "#E6EBEF",
    "ns_fill": "#EAF0F5",
    "ref_line": "#90A4B4",
    "divider": "#B8C6D2",
    "stripe": "#F1F5F7",
    "dot_off": "#D6DFE6",
    "dark_ink": "#152638",
    "mid_white": "#F8FAFB",
}

NEUTRAL_HEXES: list[str] = [
    "#223245", "#657487", "#D8DFE7", "#A4AFBB", "#A7BAC8",
    "#FFFFFF", "#000000", "#152638", "#F8FAFB", "#E6EDF2",
    "#E6EBEF", "#EAF0F5", "#90A4B4", "#B8C6D2", "#F1F5F7", "#D6DFE6",
]

CJK_FONT_FALLBACK: list[str] = [
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Microsoft YaHei",
    "PingFang SC",
    "SimHei",
]

# ---------------------------------------------------------------------------
# Lazy loaders for unmodified vendored K-Dense modules
# ---------------------------------------------------------------------------

_MODULE_CACHE: dict[str, Any] = {}


def _load_kdense_module(name: str, path: Path) -> Any:
    if name in _MODULE_CACHE:
        return _MODULE_CACHE[name]
    scripts_str = str(KDENSE_SCRIPTS)
    if scripts_str not in sys.path:
        sys.path.insert(0, scripts_str)
    spec = importlib.util.spec_from_file_location(f"_kdense_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load vendored K-Dense module: {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _MODULE_CACHE[name] = mod
    return mod


def kdense_color_palettes() -> Any:
    return _load_kdense_module("color_palettes", KDENSE_ASSETS / "color_palettes.py")


def kdense_palette_audit() -> Any:
    return _load_kdense_module("palette_audit", KDENSE_SCRIPTS / "palette_audit.py")


def kdense_style_presets() -> Any:
    return _load_kdense_module("style_presets", KDENSE_SCRIPTS / "style_presets.py")


def load_publisher_profiles() -> dict[str, Any]:
    path = KDENSE_ASSETS / "publisher_profiles.json"
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Palettes & WCAG / grayscale accessibility audit
# ---------------------------------------------------------------------------

def available_palettes() -> dict[str, list[str]]:
    """Return all available categorical palettes (personal + K-Dense curated)."""
    palettes: dict[str, list[str]] = {
        "personal": list(PERSONAL_CATEGORICAL),
        "personal_4": [
            PERSONAL_COLORS["blue"],
            PERSONAL_COLORS["purple"],
            PERSONAL_COLORS["teal"],
            PERSONAL_COLORS["orange"],
        ],
    }
    try:
        kd = kdense_color_palettes()
        for name, colors in kd.PALETTES.items():
            palettes[name] = list(colors)
    except Exception:
        pass
    return palettes


def get_palette(name: str = "personal") -> list[str]:
    palettes = available_palettes()
    key = name.strip().lower().replace("-", "_")
    if key not in palettes:
        raise ValueError(f"unknown palette {name!r}; available: {', '.join(sorted(palettes))}")
    return list(palettes[key])


def get_palette_allowlist(name: str = "personal") -> list[str]:
    """Complete hex allow-list for `qa_svg.py --check-palette`."""
    key = name.strip().lower().replace("-", "_")
    if key == "personal":
        ordered = (
            list(PERSONAL_COLORS.values())
            + list(PERSONAL_CATEGORICAL)
            + list(PERSONAL_BIO_ACCENTS.values())
            + list(NEUTRAL_HEXES)
        )
        return list(dict.fromkeys(c.upper() for c in ordered))
    colors = get_palette(key)
    ordered = list(colors) + list(NEUTRAL_HEXES)
    return list(dict.fromkeys(c.upper() for c in ordered))


def extended_categorical(base_palette: list[str], count: int) -> list[str]:
    """Return up to 20 distinct categorical colors starting with `base_palette`,
    extending with K-Dense curated Tol/Okabe-Ito colors when count > len(base_palette)."""
    out = [c.upper() for c in base_palette]
    if count <= len(out):
        return out[:count]
    extras: list[str] = []
    for name in ("tol_muted", "tol_bright", "okabe_ito", "tol_vibrant"):
        try:
            extras.extend(c.upper() for c in get_palette(name))
        except Exception:
            pass
    for c in extras:
        if c not in out and c not in ("#FFFFFF", "#DDDDDD", "#BBBBBB"):
            out.append(c)
        if len(out) >= count:
            break
    return out


def resolve_colormap(name: str | None, default: str = "viridis"):
    """Resolve a Matplotlib colormap name, including custom low-saturation presets:
    'nature_seq' (pale mist -> teal-blue -> deep steel) and 'nature_warm'."""
    key = (name or default).strip()
    if key == "nature_seq":
        from matplotlib.colors import LinearSegmentedColormap
        return LinearSegmentedColormap.from_list(
            "nature_seq", ["#EEF3F7", "#9BBFD4", "#527FA2", "#223E5C"]
        )
    if key == "nature_warm":
        from matplotlib.colors import LinearSegmentedColormap
        return LinearSegmentedColormap.from_list(
            "nature_warm", ["#F7F3EE", "#E2BC8E", "#C97F42", "#7A3418"]
        )
    return key


def audit_palette_accessibility(
    colors: Iterable[str],
    *,
    background: str = "#FFFFFF",
    role: str = "graphical",
    grayscale_min_delta: float = 10.0,
    name: str | None = None,
) -> dict[str, Any]:
    """Run vendored K-Dense WCAG 2.2 + CIE L* grayscale audit on a color list."""
    mod = kdense_palette_audit()
    unique_colors = list(dict.fromkeys(c.strip().upper() for c in colors if c and c.strip()))
    if not unique_colors:
        return {"available": True, "color_count": 0, "skipped": "no colors supplied"}
    truncated = len(unique_colors) > 32
    sample = unique_colors[:32]
    report = mod.audit_palette(
        sample,
        background=background,
        role=role,
        grayscale_min_delta=grayscale_min_delta,
        name=name,
    )
    if truncated:
        report["truncated_from"] = len(unique_colors)
    return report


# ---------------------------------------------------------------------------
# Journal specification profiles (Nature / Science / Cell / PNAS / personal)
# ---------------------------------------------------------------------------

def _build_journal_specs() -> dict[str, dict[str, Any]]:
    doc = load_publisher_profiles()
    profiles = doc.get("profiles", {})
    accessed_default = doc.get("accessed", "2026-10-01")
    notice = doc.get(
        "notice",
        "Dated publisher snapshots for planning only; verify current target-journal guidelines.",
    )

    nat = profiles.get("nature", {})
    sci = profiles.get("science", {})
    cel = profiles.get("cell", {})

    return {
        "personal": {
            "label": "Personal Nature-inspired (legacy default)",
            "journal_font_key": "nature",
            "widths_mm": {
                "single": 90.0,
                "one-and-half": 135.0,
                "double": 180.34,
                "full": 180.34,
            },
            "max_height_mm": 247.0,
            "recommended_max_height_mm": None,
            "min_font_pt": 5.0,
            "panel_label_case": "lower",
            "panel_label_pt": 9.0,
            "panel_label_mm": 3.5,
            "title_mm": 2.8,
            "default_palette": "personal",
            "font_sans_journal": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
            "font_sans_reproducible": ["DejaVu Sans", "Arial", "Helvetica"],
            "kdense_style": "nature",
            "accessed": accessed_default,
            "source_status": "internal-default",
            "sources": nat.get("sources", []),
            "notice": notice,
        },
        "nature": {
            "label": nat.get("label", "Nature (flagship)"),
            "journal_font_key": "nature",
            "widths_mm": {
                "single": float(nat.get("widths_mm", {}).get("single", 89.0)),
                "one-and-half": float(nat.get("widths_mm", {}).get("one-and-half-min", 120.0)),
                "one-and-half-max": float(nat.get("widths_mm", {}).get("one-and-half-max", 136.0)),
                "double": float(nat.get("widths_mm", {}).get("full", 183.0)),
                "full": float(nat.get("widths_mm", {}).get("full", 183.0)),
            },
            "max_height_mm": float(nat.get("max_height_mm", 247.0)),
            "recommended_max_height_mm": None,
            "min_font_pt": 5.0,
            "panel_label_case": "lower",
            "panel_label_pt": 8.0,
            "panel_label_mm": 2.82,  # 8 pt bold lowercase
            "title_mm": 2.47,        # 7 pt
            "default_palette": "personal",
            "font_sans_journal": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
            "font_sans_reproducible": ["DejaVu Sans", "Arial", "Helvetica"],
            "kdense_style": "nature",
            "accessed": nat.get("accessed", accessed_default),
            "source_status": nat.get("source_status", "reviewed"),
            "sources": nat.get("sources", []),
            "notice": notice,
        },
        "science": {
            "label": sci.get("label", "Science (AAAS)"),
            "journal_font_key": "science",
            "widths_mm": {
                "single": float(sci.get("widths_mm", {}).get("single", 57.0)),
                "one-and-half": float(sci.get("widths_mm", {}).get("double", 121.0)),
                "double": float(sci.get("widths_mm", {}).get("double", 121.0)),
                "full": float(sci.get("widths_mm", {}).get("full", 184.0)),
            },
            "max_height_mm": sci.get("max_height_mm"),
            "recommended_max_height_mm": 228.6,  # 9.0 in (Research Skills reference)
            "min_font_pt": 6.0,
            "panel_label_case": "upper",
            "panel_label_pt": 9.0,
            "panel_label_mm": 3.18,  # 9 pt bold uppercase
            "title_mm": 2.47,        # 7 pt
            "default_palette": "okabe_ito_on_white",
            "font_sans_journal": ["Helvetica", "Arial", "Liberation Sans", "DejaVu Sans"],
            "font_sans_reproducible": ["DejaVu Sans", "Helvetica", "Arial"],
            "kdense_style": "science",
            "accessed": sci.get("accessed", "2026-07-23"),
            "source_status": sci.get("source_status", "historical-live-access-blocked"),
            "sources": sci.get("sources", []),
            "notice": notice,
        },
        "cell": {
            "label": cel.get("label", "Cell Press"),
            "journal_font_key": "cell",
            "widths_mm": {
                "single": float(cel.get("widths_mm", {}).get("single", 85.0)),
                "one-and-half": float(cel.get("widths_mm", {}).get("one-and-half", 114.0)),
                "double": float(cel.get("widths_mm", {}).get("full", 174.0)),
                "full": float(cel.get("widths_mm", {}).get("full", 174.0)),
            },
            "max_height_mm": cel.get("max_height_mm"),
            "recommended_max_height_mm": float(cel.get("recommended_max_height_mm", 200.0)),
            "min_font_pt": 6.0,
            "panel_label_case": "upper",
            "panel_label_pt": 8.0,
            "panel_label_mm": 2.82,  # 8 pt bold uppercase (Cell Press capital labels)
            "title_mm": 2.65,        # 7.5 pt
            "default_palette": "tol_muted",
            "font_sans_journal": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
            "font_sans_reproducible": ["DejaVu Sans", "Arial", "Helvetica"],
            "kdense_style": "cell",
            "accessed": cel.get("accessed", accessed_default),
            "source_status": cel.get("source_status", "reviewed"),
            "sources": cel.get("sources", []),
            "notice": notice,
        },
        "pnas": {
            "label": "PNAS",
            "journal_font_key": "pnas",
            "widths_mm": {
                "single": 87.0,
                "one-and-half": 114.0,
                "double": 178.0,
                "full": 178.0,
            },
            "max_height_mm": 228.6,
            "recommended_max_height_mm": None,
            "min_font_pt": 6.0,
            "panel_label_case": "lower",
            "panel_label_pt": 8.0,
            "panel_label_mm": 2.82,
            "title_mm": 2.65,
            "default_palette": "okabe_ito_on_white",
            "font_sans_journal": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
            "font_sans_reproducible": ["DejaVu Sans", "Arial", "Helvetica"],
            "kdense_style": "default",
            "accessed": accessed_default,
            "source_status": "secondary-reference",
            "sources": ["https://www.pnas.org/author-center/submitting-your-manuscript"],
            "notice": notice,
        },
    }


JOURNAL_SPECS: dict[str, dict[str, Any]] = _build_journal_specs()
JOURNAL_CHOICES: tuple[str, ...] = tuple(JOURNAL_SPECS.keys())


def get_journal_spec(journal: str = "personal") -> dict[str, Any]:
    key = (journal or "personal").strip().lower()
    if key not in JOURNAL_SPECS:
        raise ValueError(f"unknown journal {journal!r}; available: {', '.join(JOURNAL_CHOICES)}")
    return dict(JOURNAL_SPECS[key])


def resolve_width_mm(
    journal: str = "personal",
    column: str | float | int | None = None,
    *,
    default_column: str = "full",
) -> float:
    """Resolve a named column width ('single', 'one-and-half', 'double', 'full')
    or explicit millimetre float for the given journal."""
    spec = get_journal_spec(journal)
    if column is None:
        return float(spec["widths_mm"][default_column])
    if isinstance(column, (int, float)):
        val = float(column)
        if val <= 0:
            raise ValueError("width_mm must be positive")
        return val
    text = str(column).strip().lower()
    if text in spec["widths_mm"]:
        return float(spec["widths_mm"][text])
    try:
        val = float(text)
    except ValueError as exc:
        raise ValueError(
            f"unknown column width {column!r} for {journal}; "
            f"choose one of {', '.join(spec['widths_mm'])} or a positive mm number"
        ) from exc
    if val <= 0:
        raise ValueError("width_mm must be positive")
    return val


def panel_label_for(index: int, journal: str = "personal") -> str:
    """Return 'a', 'b', ... (Nature/PNAS/personal) or 'A', 'B', ... (Science/Cell)."""
    spec = get_journal_spec(journal)
    base = ord("A") if spec["panel_label_case"] == "upper" else ord("a")
    return chr(base + index)


def matplotlib_rc(
    journal: str = "personal",
    *,
    palette: str | None = None,
    font_mode: str = "reproducible",
    lang: str = "en",
) -> dict[str, Any]:
    """Return Matplotlib rcParams dictionary derived from vendored K-Dense presets.

    font_mode:
      - 'reproducible' (default): DejaVu Sans first (identical metrics on Windows/Linux).
      - 'journal': Arial/Helvetica first (target journal submission typography).
    """
    spec = get_journal_spec(journal)
    if font_mode not in ("reproducible", "journal"):
        raise ValueError(f"unknown font_mode {font_mode!r}; choose 'reproducible' or 'journal'")
    kd = kdense_style_presets()
    pal_name = palette or spec["default_palette"]
    # K-Dense get_style validates rcParam keys; pass okabe_ito_on_white and replace colors below
    base = kd.get_style(spec["kdense_style"], palette_name="okabe_ito_on_white")
    base.pop("_palette_colors", None)

    fonts = list(spec["font_sans_journal"] if font_mode == "journal" else spec["font_sans_reproducible"])
    if lang == "zh":
        for f in CJK_FONT_FALLBACK:
            if f not in fonts:
                fonts.append(f)

    ink = PERSONAL_COLORS["ink"] if journal in ("personal", "nature") else "#1A1A1A"
    base.update({
        "font.sans-serif": fonts,
        "text.parse_math": False,
        "text.usetex": False,
        "axes.unicode_minus": False,
        "axes.titleweight": "bold",
        "axes.titlesize": max(float(base.get("axes.titlesize", 7)), spec["panel_label_pt"]),
        "axes.edgecolor": ink,
        "text.color": ink,
        "axes.labelcolor": ink,
        "xtick.color": ink,
        "ytick.color": ink,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "_palette_name": pal_name,
        "_palette_colors": get_palette(pal_name),
    })
    return base


def check_svg_against_journal(
    width_mm: float | None,
    height_mm: float | None,
    journal: str = "nature",
    *,
    tolerance_mm: float = 1.0,
) -> dict[str, Any]:
    """Screen SVG physical canvas dimensions against a journal planning snapshot."""
    spec = get_journal_spec(journal)
    widths = spec["widths_mm"]
    max_width = max(widths.values())
    max_height = spec.get("max_height_mm")
    rec_height = spec.get("recommended_max_height_mm")

    issues: list[dict[str, Any]] = []
    matched_column = None
    if width_mm is not None:
        for col_name, target in widths.items():
            if abs(width_mm - target) <= tolerance_mm:
                matched_column = col_name
                break
        if width_mm > max_width + tolerance_mm:
            issues.append({
                "code": "journal_width_exceeded",
                "severity": "warning",
                "actual_mm": round(width_mm, 3),
                "max_mm": max_width,
                "message": (
                    f"Canvas width {width_mm:.2f} mm exceeds {spec['label']} full width "
                    f"({max_width:g} mm, tolerance {tolerance_mm:g} mm)."
                ),
            })
    if height_mm is not None:
        if max_height is not None and height_mm > max_height + tolerance_mm:
            issues.append({
                "code": "journal_height_exceeded",
                "severity": "warning",
                "actual_mm": round(height_mm, 3),
                "max_mm": max_height,
                "message": (
                    f"Canvas height {height_mm:.2f} mm exceeds {spec['label']} maximum height "
                    f"({max_height:g} mm)."
                ),
            })
        elif rec_height is not None and height_mm > rec_height + tolerance_mm:
            issues.append({
                "code": "journal_height_recommended_exceeded",
                "severity": "info",
                "actual_mm": round(height_mm, 3),
                "recommended_max_mm": rec_height,
                "message": (
                    f"Canvas height {height_mm:.2f} mm exceeds {spec['label']} recommended height "
                    f"({rec_height:g} mm)."
                ),
            })

    return {
        "journal": journal,
        "label": spec["label"],
        "accessed": spec["accessed"],
        "source_status": spec["source_status"],
        "widths_mm": widths,
        "matched_column": matched_column,
        "max_width_mm": max_width,
        "max_height_mm": max_height,
        "recommended_max_height_mm": rec_height,
        "min_font_pt": spec["min_font_pt"],
        "panel_label_case": spec["panel_label_case"],
        "issues": issues,
        "notice": spec["notice"],
    }


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect unified journal presets and audit palettes.")
    parser.add_argument("--list", action="store_true", help="list journals and palettes")
    parser.add_argument("--show", metavar="JOURNAL", help="show one journal specification as JSON")
    parser.add_argument("--audit-palette", metavar="PALETTE", help="run WCAG + grayscale audit on a named palette")
    parser.add_argument("--role", default="graphical", choices=["graphical", "large-text", "normal-text", "enhanced-text"])
    args = parser.parse_args(argv)

    if args.list:
        print(json.dumps({
            "journals": list(JOURNAL_CHOICES),
            "palettes": sorted(available_palettes().keys()),
        }, indent=2, ensure_ascii=False))
        return 0
    if args.show:
        print(json.dumps(get_journal_spec(args.show), indent=2, ensure_ascii=False))
        return 0
    if args.audit_palette:
        colors = get_palette(args.audit_palette)
        report = audit_palette_accessibility(colors, role=args.role, name=args.audit_palette)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
