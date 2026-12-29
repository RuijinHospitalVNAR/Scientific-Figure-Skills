"""Biomedical schematic component library for nature_svg.Figure (P2).

Provides 16 reusable, zero-dependency, pure-SVG biomedical primitives styled in
the approved low-saturation Nature vector language (see references/visual-spec.md
and references/scientific-grammar.md). All text remains editable <text>, every
component wraps its elements in a uniquely named <g id="...">, and anchor points
are returned so connectors and docked complexes align cleanly under qa_svg.py.

Usage:
    from nature_svg import Figure
    fig = Figure.from_journal("GPCR signaling schematic", journal="nature", column="full")
    mem = fig.bio.lipid_bilayer(80, 460, 720, gap=(300, 520), labels=("Extracellular", "Intracellular"))
    gpcr = fig.bio.gpcr_7tm(305, 395, width=210, height=160, highlight_tm=6)
    fig.bio.nanobody(gpcr["pocket"][0], gpcr["pocket"][1] - 60, orientation="down", label="VNAR")
    fig.bio.g_protein_trimer(gpcr["cyto"][0], gpcr["cyto"][1] + 58)

CLI:
    python -B bio_primitives.py --list
    python -B bio_primitives.py --demo OUT_DIR
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from nature_svg import COLORS, Figure, color  # noqa: E402


def _pale(name: str) -> str:
    key = f"{name}_light"
    if key in COLORS:
        return COLORS[key]
    return "#F4F7FA"


def _stroke(name: str) -> str:
    return color(name)


def _norm_color_pair(c: str) -> tuple[str, str]:
    """Return (fill_hex, stroke_hex) for a named palette color or raw CSS color."""
    if c in COLORS:
        return (_pale(c), COLORS[c])
    return ("#F4F7FA", c)


# ---------------------------------------------------------------------------
# Family A: Membranes & Cellular Compartments
# ---------------------------------------------------------------------------

def lipid_bilayer(fig: Figure, x: float, y: float, width: float, height: float = 76,
                  pitch: float = 18, curve: float = 0.0, gap: tuple[float, float] | None = None,
                  color_name: str = "membrane", labels: tuple[str, str] | None = None,
                  label_size: float = 18, name: str = "membrane") -> dict:
    """Draw a restrained phospholipid bilayer with optional transmembrane gap and curvature.

    y is the vertical center of the bilayer; total span is [y - height/2, y + height/2].
    gap=(gx1, gx2) omits lipids inside [gx1, gx2] in canvas x-coordinates.
    """
    if width <= 0 or height <= 0 or pitch <= 0:
        raise ValueError("lipid_bilayer dimensions and pitch must be positive")
    gid = fig._unique_id(name)
    head_r = max(3.5, min(7.0, pitch * 0.28))
    tail_len = max(6.0, height * 0.5 - head_r * 1.45)
    sw = max(1.1, head_r * 0.26)
    col = _stroke(color_name)
    n = max(2, int(width // pitch))
    step = width / n

    def _y_offset(px: float) -> float:
        if not curve:
            return 0.0
        u = ((px - x) / width - 0.5) * 2.0
        return curve * (1.0 - u * u)

    with fig.group(gid):
        for i in range(n + 1):
            cx = x + i * step
            if gap and (gap[0] <= cx <= gap[1]):
                continue
            yc = y + _y_offset(cx)
            y_top_head = yc - height * 0.5 + head_r
            y_bot_head = yc + height * 0.5 - head_r
            dx_t = head_r * 0.44
            # Upper leaflet paired subtly angled tails + head
            fig.path(
                f"M{cx - dx_t:.2f} {y_top_head + head_r * 0.85:.2f} "
                f"q {-dx_t * 0.45:.2f} {tail_len * 0.5:.2f} {0.0:.2f} {tail_len:.2f}",
                stroke=col, sw=sw,
            )
            fig.path(
                f"M{cx + dx_t:.2f} {y_top_head + head_r * 0.85:.2f} "
                f"q {dx_t * 0.45:.2f} {tail_len * 0.5:.2f} {0.0:.2f} {tail_len:.2f}",
                stroke=col, sw=sw,
            )
            fig.circle(round(cx, 2), round(y_top_head, 2), round(head_r, 2),
                       fill="#EAF0F5", stroke=col, sw=sw)
            # Lower leaflet paired tails + head
            fig.path(
                f"M{cx - dx_t:.2f} {y_bot_head - head_r * 0.85:.2f} "
                f"q {-dx_t * 0.45:.2f} {-tail_len * 0.5:.2f} {0.0:.2f} {-tail_len:.2f}",
                stroke=col, sw=sw,
            )
            fig.path(
                f"M{cx + dx_t:.2f} {y_bot_head - head_r * 0.85:.2f} "
                f"q {dx_t * 0.45:.2f} {-tail_len * 0.5:.2f} {0.0:.2f} {-tail_len:.2f}",
                stroke=col, sw=sw,
            )
            fig.circle(round(cx, 2), round(y_bot_head, 2), round(head_r, 2),
                       fill="#EAF0F5", stroke=col, sw=sw)

        if labels:
            top_lbl, bot_lbl = labels
            lx = x + width
            if top_lbl:
                fig.text(round(lx, 2), round(y - height * 0.5 - label_size * 0.6, 2),
                         top_lbl, size=label_size, weight=500, fill="muted", anchor="end")
            if bot_lbl:
                fig.text(round(lx, 2), round(y + height * 0.5 + label_size * 1.25, 2),
                         bot_lbl, size=label_size, weight=500, fill="muted", anchor="end")

    return {"id": gid, "bbox": (x, y - height * 0.5, width, height), "center_y": y}


def cell(fig: Figure, cx: float, cy: float, rx: float = 82, ry: float = 58,
         color_name: str = "blue", nucleus: bool = True, label: str | None = None,
         sublabel: str | None = None, label_size: float = 20, name: str = "cell") -> dict:
    """Draw a low-saturation eukaryotic cell with double-contour membrane and optional nucleus."""
    if rx <= 0 or ry <= 0:
        raise ValueError("cell radii must be positive")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    with fig.group(gid):
        fig.ellipse(cx, cy, rx, ry, fill=fill_c, stroke=stroke_c, sw=2.0)
        fig.ellipse(cx, cy, round(rx * 0.93, 2), round(ry * 0.91, 2),
                    fill="none", stroke=stroke_c, sw=0.8, stroke_opacity="0.45")
        if nucleus:
            nx, ny = cx - rx * 0.08, cy + ry * 0.04
            nrx, nry = rx * 0.40, ry * 0.42
            fig.ellipse(round(nx, 2), round(ny, 2), round(nrx, 2), round(nry, 2),
                        fill="#FFFFFF", stroke=stroke_c, sw=1.5)
            fig.ellipse(round(nx, 2), round(ny, 2), round(nrx * 0.86, 2), round(nry * 0.86, 2),
                        fill=fill_c, stroke="none", fill_opacity="0.55")
            fig.circle(round(nx + nrx * 0.22, 2), round(ny - nry * 0.12, 2),
                       round(min(nrx, nry) * 0.24, 2), fill=stroke_c, fill_opacity="0.55")
        if label:
            fig.text(round(cx, 2), round(cy + ry + label_size * 1.3, 2), label,
                     size=label_size, weight=600, fill="ink", anchor="middle")
            if sublabel:
                fig.text(round(cx, 2), round(cy + ry + label_size * 2.45, 2), sublabel,
                         size=round(label_size * 0.84, 1), weight=400, fill="muted", anchor="middle")
    return {"id": gid, "bbox": (cx - rx, cy - ry, rx * 2, ry * 2), "center": (cx, cy)}


def vesicle(fig: Figure, cx: float, cy: float, r: float = 36, color_name: str = "teal",
            cargo: int = 3, label: str | None = None, label_size: float = 18,
            name: str = "vesicle") -> dict:
    """Draw a lipid nanovesicle / endosome / LNP with outer head-group ring and schematic cargo."""
    if r <= 0:
        raise ValueError("vesicle radius must be positive")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    n_heads = max(12, int(round(2 * math.pi * r / 11.5)))
    hr = max(2.2, min(4.0, r * 0.085))
    with fig.group(gid):
        fig.circle(cx, cy, r, fill=fill_c, stroke=stroke_c, sw=1.4)
        fig.circle(cx, cy, round(r - hr * 2.1, 2), fill="#FFFFFF", stroke=stroke_c,
                   sw=0.9, stroke_opacity="0.55")
        for i in range(n_heads):
            ang = 2 * math.pi * i / n_heads
            hx = cx + (r - hr * 0.3) * math.cos(ang)
            hy = cy + (r - hr * 0.3) * math.sin(ang)
            fig.circle(round(hx, 2), round(hy, 2), round(hr, 2), fill="#FFFFFF", stroke=stroke_c, sw=0.9)
        if cargo > 0:
            inner_r = max(3.0, (r - hr * 2.5) * 0.42)
            dot_r = max(2.5, min(5.0, r * 0.12))
            for k in range(cargo):
                ang = 2 * math.pi * k / cargo - math.pi / 2
                dx = cx + (0.0 if cargo == 1 else inner_r * math.cos(ang))
                dy = cy + (0.0 if cargo == 1 else inner_r * math.sin(ang))
                fig.circle(round(dx, 2), round(dy, 2), round(dot_r, 2),
                           fill="orange", stroke="#FFFFFF", sw=0.8)
        if label:
            fig.text(round(cx, 2), round(cy + r + label_size * 1.3, 2), label,
                     size=label_size, weight=600, fill="ink", anchor="middle")
    return {"id": gid, "bbox": (cx - r, cy - r, r * 2, r * 2), "center": (cx, cy)}


# ---------------------------------------------------------------------------
# Family B: Proteins, Receptors & Immunoglobulins
# ---------------------------------------------------------------------------

def gpcr_7tm(fig: Figure, x: float, y: float, width: float = 210, height: float = 152,
             color_name: str = "blue", highlight_tm: int | None = None,
             highlight_color: str = "orange", loops: bool = True,
             label: str | None = None, label_size: float = 20,
             name: str = "gpcr-7tm") -> dict:
    """Draw a 7-transmembrane GPCR cartoon with helical striations and ECL/ICL loops.

    Honors scientific-grammar.md: always 7 TM helices, clear extracellular (top) and
    intracellular (bottom) polarity. Optional highlight_tm (1..7, e.g. 6 for TM6)
    colors one helix in highlight_color without implying active displacement unless labeled.
    """
    if width <= 0 or height <= 0:
        raise ValueError("gpcr_7tm width and height must be positive")
    if highlight_tm is not None and not (1 <= int(highlight_tm) <= 7):
        raise ValueError("highlight_tm must be an integer between 1 and 7")
    gid = fig._unique_id(name)
    fill_base, stroke_base = _norm_color_pair(color_name)
    fill_hi, stroke_hi = _norm_color_pair(highlight_color)

    n_tm = 7
    gap_ratio = 0.24
    w_tm = width / (n_tm + (n_tm - 1) * gap_ratio)
    pitch = w_tm * (1.0 + gap_ratio)
    # Gentle natural vertical stagger across TM1..TM7
    y_stagger = (-0.04, 0.01, -0.025, 0.02, -0.03, 0.005, -0.015)
    h_tm = height * 0.84
    rx_tm = w_tm * 0.44
    sw = max(1.3, w_tm * 0.07)

    helices = []
    with fig.group(gid):
        # Connecting extracellular (top) and intracellular (bottom) loops behind helices
        if loops:
            for i in range(n_tm - 1):
                cx1 = x + i * pitch + w_tm * 0.5
                cx2 = x + (i + 1) * pitch + w_tm * 0.5
                y1_top = y + (0.08 + y_stagger[i]) * height
                y2_top = y + (0.08 + y_stagger[i + 1]) * height
                y1_bot = y1_top + h_tm
                y2_bot = y2_top + h_tm
                if i % 2 == 0:
                    # Intracellular loop (ICL)
                    ym = max(y1_bot, y2_bot) + height * 0.11
                    fig.path(f"M{cx1:.2f} {y1_bot - 2:.2f} Q{(cx1 + cx2) / 2:.2f} {ym:.2f} {cx2:.2f} {y2_bot - 2:.2f}",
                             stroke=stroke_base, sw=sw * 1.05)
                else:
                    # Extracellular loop (ECL)
                    ym = min(y1_top, y2_top) - height * 0.11
                    fig.path(f"M{cx1:.2f} {y1_top + 2:.2f} Q{(cx1 + cx2) / 2:.2f} {ym:.2f} {cx2:.2f} {y2_top + 2:.2f}",
                             stroke=stroke_base, sw=sw * 1.05)

        for i in range(n_tm):
            hx = x + i * pitch
            hy = y + (0.08 + y_stagger[i]) * height
            is_hi = (highlight_tm is not None and i + 1 == int(highlight_tm))
            fc = fill_hi if is_hi else fill_base
            sc = stroke_hi if is_hi else stroke_base
            fig.rect(round(hx, 2), round(hy, 2), round(w_tm, 2), round(h_tm, 2),
                     fill=fc, stroke=sc, rx=round(rx_tm, 2), sw=sw)
            # Subtle helical ribbon striations matching style-reference.png
            n_turns = 5
            for t in range(n_turns):
                ty = hy + h_tm * (0.16 + t * 0.165)
                fig.path(
                    f"M{hx + sw * 0.8:.2f} {ty:.2f} "
                    f"Q{hx + w_tm * 0.5:.2f} {ty + h_tm * 0.055:.2f} {hx + w_tm - sw * 0.8:.2f} {ty - h_tm * 0.025:.2f}",
                    stroke=sc, sw=max(0.85, sw * 0.58), stroke_opacity="0.65",
                )
            helices.append({"tm": i + 1, "cx": round(hx + w_tm * 0.5, 2),
                            "top_y": round(hy, 2), "bottom_y": round(hy + h_tm, 2)})

        if label:
            fig.text(round(x + width * 0.5, 2), round(y + height + label_size * 1.35, 2),
                     label, size=label_size, weight=600, fill="ink", anchor="middle")

    pocket = (round(x + width * 0.48, 2), round(y + height * 0.06, 2))
    cyto = (round(x + width * 0.50, 2), round(y + height * 0.96, 2))
    return {"id": gid, "bbox": (x, y, width, height), "pocket": pocket, "cyto": cyto, "helices": helices}


def nanobody(fig: Figure, cx: float, cy: float, width: float = 76, height: float = 96,
             color_name: str = "purple", cdr_color: str = "orange",
             orientation: str = "down", label: str | None = None,
             label_size: float = 19, name: str = "nanobody") -> dict:
    """Draw a single immunoglobulin-like domain (VHH / VNAR) with beta-sheet arrows and CDR3 loop.

    Honors scientific-grammar.md & R3 §4: single Ig-like barrel (NOT a Y-shaped IgG),
    two pale back strands + two solid front strands, prominent CDR3 binding loop.
    """
    if width <= 0 or height <= 0:
        raise ValueError("nanobody dimensions must be positive")
    rot_map = {"down": 0, "left": 90, "up": 180, "right": 270}
    if orientation not in rot_map:
        raise ValueError(f"orientation must be one of {list(rot_map)}")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    cdr_stroke = _stroke(cdr_color)
    cdr_fill = _pale(cdr_color)

    bw, bh = width, height * 0.78
    x0, y0 = cx - bw * 0.5, cy - height * 0.5
    rot = rot_map[orientation]
    transform = f"rotate({rot} {cx:.2f} {cy:.2f})" if rot else None
    sw = max(1.4, width * 0.028)

    with fig.group(gid):
        with fig.group(f"{gid}-body", transform=transform):
            # Barrel outline
            fig.rect(round(x0, 2), round(y0, 2), round(bw, 2), round(bh, 2),
                     fill=fill_c, stroke=stroke_c, rx=round(bw * 0.24, 2), sw=sw)
            # Back beta-sheet (2 pale strands pointing up)
            for fx in (0.32, 0.62):
                sx = x0 + bw * fx
                sw_s = bw * 0.14
                sh_s = bh * 0.44
                sy = y0 + bh * 0.34
                head_h = bh * 0.13
                fig.rect(round(sx - sw_s * 0.5, 2), round(sy, 2), round(sw_s, 2), round(sh_s, 2),
                         fill="#FFFFFF", stroke=stroke_c, rx=1.5, sw=sw * 0.55, fill_opacity="0.72")
                fig.polygon([(sx - sw_s * 0.65, sy + 1), (sx, sy - head_h), (sx + sw_s * 0.65, sy + 1)],
                            fill=fill_c, stroke=stroke_c, sw=sw * 0.5)
            # Front beta-sheet (2 solid strands pointing down toward paratope)
            for fx in (0.28, 0.72):
                sx = x0 + bw * fx
                sw_s = bw * 0.15
                sh_s = bh * 0.46
                sy = y0 + bh * 0.18
                head_h = bh * 0.14
                fig.rect(round(sx - sw_s * 0.5, 2), round(sy, 2), round(sw_s, 2), round(sh_s, 2),
                         fill=stroke_c, stroke=stroke_c, rx=1.5, sw=sw * 0.45)
                fig.polygon([(sx - sw_s * 0.72, sy + sh_s - 1),
                             (sx, sy + sh_s + head_h),
                             (sx + sw_s * 0.72, sy + sh_s - 1)],
                            fill=stroke_c, stroke=stroke_c, sw=sw * 0.4)
            # Prominent CDR3 binding loop at the paratope tip
            loop_y = y0 + bh
            loop_d = height * 0.22
            fig.path(
                f"M{x0 + bw * 0.28:.2f} {loop_y - 2:.2f} "
                f"C{x0 + bw * 0.24:.2f} {loop_y + loop_d * 1.15:.2f} "
                f"{x0 + bw * 0.76:.2f} {loop_y + loop_d * 1.15:.2f} "
                f"{x0 + bw * 0.72:.2f} {loop_y - 2:.2f}",
                stroke=cdr_stroke, fill=cdr_fill, sw=sw * 1.15,
            )

        if label:
            if orientation == "up":
                ly = cy + height * 0.5 + label_size * 1.3
            else:
                ly = cy - height * 0.5 - label_size * 0.55
            fig.text(round(cx, 2), round(ly, 2), label,
                     size=label_size, weight=600, fill=stroke_c, anchor="middle")

    para_map = {
        "down": (cx, cy + height * 0.5),
        "up": (cx, cy - height * 0.5),
        "left": (cx - height * 0.5, cy),
        "right": (cx + height * 0.5, cy),
    }
    return {"id": gid, "bbox": (cx - width * 0.5, cy - height * 0.5, width, height),
            "paratope": tuple(round(v, 2) for v in para_map[orientation])}


def antibody_igg(fig: Figure, cx: float, cy: float, size: float = 104,
                 color_name: str = "blue", accent: str = "orange",
                 angle: float = 0.0, label: str | None = None,
                 label_size: float = 19, name: str = "antibody-igg") -> dict:
    """Draw a restrained Y-shaped full IgG (Fc stem + 2 Fab heavy/light arms + paratope tips)."""
    if size <= 0:
        raise ValueError("antibody_igg size must be positive")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    acc_fill, acc_stroke = _norm_color_pair(accent)
    bar_w = size * 0.115
    stem_h = size * 0.44
    arm_h = size * 0.44
    sw = max(1.3, size * 0.017)
    rx = bar_w * 0.45
    hinge_y = cy + size * 0.04
    transform = f"rotate({angle:.2f} {cx:.2f} {cy:.2f})" if angle else None

    with fig.group(gid):
        with fig.group(f"{gid}-body", transform=transform):
            # Fc stem (two parallel heavy chains + disulfide hinge lines)
            for sgn in (-1, 1):
                sx = cx + sgn * (bar_w * 0.68) - bar_w * 0.5
                fig.rect(round(sx, 2), round(hinge_y, 2), round(bar_w, 2), round(stem_h, 2),
                         fill=fill_c, stroke=stroke_c, rx=round(rx, 2), sw=sw)
            for dy in (0.14, 0.28):
                fig.line(round(cx - bar_w * 0.18, 2), round(hinge_y + stem_h * dy, 2),
                         round(cx + bar_w * 0.18, 2), round(hinge_y + stem_h * dy, 2),
                         stroke=stroke_c, sw=sw * 0.9)
            # Two Fab arms (heavy chain inner + light chain outer + paratope tip)
            for sgn in (-1, 1):
                arm_rot = sgn * 36.0
                hx = cx + sgn * (bar_w * 0.68)
                with fig.group(f"{gid}-fab-{'L' if sgn < 0 else 'R'}",
                               transform=f"translate({hx:.2f} {hinge_y:.2f}) rotate({arm_rot:.2f})"):
                    # Heavy chain Fab segment
                    fig.rect(round(-bar_w * 0.5, 2), round(-arm_h, 2), round(bar_w, 2), round(arm_h, 2),
                             fill=fill_c, stroke=stroke_c, rx=round(rx, 2), sw=sw)
                    # Light chain segment parallel outside
                    lx = sgn * (bar_w * 1.18) - bar_w * 0.5
                    fig.rect(round(lx, 2), round(-arm_h, 2), round(bar_w * 0.92, 2), round(arm_h * 0.72, 2),
                             fill="#FFFFFF", stroke=stroke_c, rx=round(rx, 2), sw=sw)
                    # Antigen-binding paratope cap (VH + VL tip)
                    tip_x = min(-bar_w * 0.5, lx)
                    tip_w = max(bar_w * 0.5, lx + bar_w * 0.92) - tip_x
                    fig.rect(round(tip_x, 2), round(-arm_h - bar_w * 0.35, 2),
                             round(tip_w, 2), round(bar_w * 0.68, 2),
                             fill=acc_fill, stroke=acc_stroke, rx=round(rx, 2), sw=sw)

        if label:
            fig.text(round(cx, 2), round(cy + size * 0.5 + label_size * 1.35, 2),
                     label, size=label_size, weight=600, fill="ink", anchor="middle")

    spread = arm_h * math.sin(math.radians(36.0)) + bar_w
    top_y = hinge_y - arm_h * math.cos(math.radians(36.0))
    return {
        "id": gid,
        "bbox": (cx - size * 0.5, cy - size * 0.5, size, size),
        "paratopes": [(round(cx - spread, 2), round(top_y, 2)), (round(cx + spread, 2), round(top_y, 2))],
        "fc": (round(cx, 2), round(hinge_y + stem_h, 2)),
    }


def g_protein_trimer(fig: Figure, cx: float, cy: float, scale: float = 1.0,
                     alpha_label: str = "Gαs", beta_label: str = "Gβ", gamma_label: str = "Gγ",
                     name: str = "g-protein-trimer") -> dict:
    """Draw cytoplasmic heterotrimeric G protein (Gα, Gβ propeller, Gγ ribbon) matching style-reference.png."""
    if scale <= 0:
        raise ValueError("scale must be positive")
    gid = fig._unique_id(name)
    s = float(scale)
    sw = 1.8 * s
    a_fill, a_stroke = _norm_color_pair("blue")
    b_fill, b_stroke = _norm_color_pair("teal")
    g_fill, g_stroke = _norm_color_pair("orange")

    with fig.group(gid):
        # G-alpha bilobed organic domain (left-center)
        ax_c, ay_c = cx - 28 * s, cy + 2 * s
        a_path = (
            f"M{ax_c - 42 * s:.2f} {ay_c - 6 * s:.2f} "
            f"C{ax_c - 46 * s:.2f} {ay_c - 34 * s:.2f} {ax_c - 8 * s:.2f} {ay_c - 42 * s:.2f} {ax_c + 18 * s:.2f} {ay_c - 30 * s:.2f} "
            f"C{ax_c + 46 * s:.2f} {ay_c - 18 * s:.2f} {ax_c + 48 * s:.2f} {ay_c + 18 * s:.2f} {ax_c + 26 * s:.2f} {ay_c + 30 * s:.2f} "
            f"C{ax_c + 4 * s:.2f} {ay_c + 40 * s:.2f} {ax_c - 38 * s:.2f} {ay_c + 28 * s:.2f} {ax_c - 42 * s:.2f} {ay_c - 6 * s:.2f} Z"
        )
        fig.path(a_path, stroke=a_stroke, fill=a_fill, sw=sw)
        # Subtle internal helical-domain groove
        fig.path(
            f"M{ax_c - 18 * s:.2f} {ay_c - 22 * s:.2f} "
            f"Q{ax_c - 2 * s:.2f} {ay_c - 10 * s:.2f} {ax_c + 20 * s:.2f} {ay_c - 16 * s:.2f}",
            stroke=a_stroke, sw=sw * 0.65, stroke_opacity="0.65",
        )
        fig.text(round(ax_c, 2), round(ay_c + 8 * s, 2), alpha_label,
                 size=round(max(16.0, 18.5 * s), 1), weight=600, fill=a_stroke, anchor="middle")

        # G-beta 7-blade beta-propeller rosette as a single smooth closed scalloped path
        bx_c, by_c = cx + 44 * s, cy + 12 * s
        r_in, r_out = 22.0 * s, 31.5 * s
        pts_prop = []
        n_blades = 7
        for k in range(n_blades):
            a0 = 2 * math.pi * k / n_blades - math.pi / 2
            a_mid = a0 + math.pi / n_blades
            a1 = 2 * math.pi * (k + 1) / n_blades - math.pi / 2
            p0 = (bx_c + r_in * math.cos(a0), by_c + r_in * math.sin(a0))
            pc = (bx_c + r_out * 1.18 * math.cos(a_mid), by_c + r_out * 1.18 * math.sin(a_mid))
            p1 = (bx_c + r_in * math.cos(a1), by_c + r_in * math.sin(a1))
            if k == 0:
                pts_prop.append(f"M{p0[0]:.2f} {p0[1]:.2f}")
            pts_prop.append(f"Q{pc[0]:.2f} {pc[1]:.2f} {p1[0]:.2f} {p1[1]:.2f}")
        pts_prop.append("Z")
        fig.path(" ".join(pts_prop), stroke=b_stroke, fill=b_fill, sw=sw * 0.85)
        fig.text(round(bx_c, 2), round(by_c + 6 * s, 2), beta_label,
                 size=round(max(16.0, 19.0 * s), 1), weight=600, fill=b_stroke, anchor="middle")

        # G-gamma curved ribbon tail wrapping below G-beta
        gx0, gy0 = bx_c + 18 * s, by_c + 22 * s
        g_path = (
            f"M{gx0:.2f} {gy0:.2f} "
            f"Q{gx0 + 18 * s:.2f} {gy0 + 16 * s:.2f} {gx0 + 34 * s:.2f} {gy0 + 26 * s:.2f} "
            f"L{gx0 + 25 * s:.2f} {gy0 + 36 * s:.2f} "
            f"Q{gx0 + 10 * s:.2f} {gy0 + 25 * s:.2f} {gx0 - 4 * s:.2f} {gy0 + 10 * s:.2f} Z"
        )
        fig.path(g_path, stroke=g_stroke, fill=g_fill, sw=sw * 0.85)
        fig.text(round(gx0 + 38 * s, 2), round(gy0 + 46 * s, 2), gamma_label,
                 size=round(max(16.0, 19.0 * s), 1), weight=600, fill=g_stroke, anchor="start")

    return {"id": gid, "bbox": (cx - 72 * s, cy - 38 * s, 165 * s, 108 * s),
            "dock": (round(cx - 10 * s, 2), round(cy - 36 * s, 2))}


def receptor_rtk(fig: Figure, cx: float, y_membrane: float, width: float = 112, height: float = 168,
                 color_name: str = "teal", dimer: bool = True, phosphorylated: bool = False,
                 label: str | None = None, label_size: float = 19,
                 name: str = "rtk") -> dict:
    """Draw a single-pass transmembrane receptor / RTK (monomer or ligand-bridged dimer)."""
    if width <= 0 or height <= 0:
        raise ValueError("receptor_rtk dimensions must be positive")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    p_fill, p_stroke = _norm_color_pair("orange")
    sw = max(1.4, width * 0.017)
    offsets = (-width * 0.22, width * 0.22) if dimer else (0.0,)
    top_y = y_membrane - height * 0.5
    bot_y = y_membrane + height * 0.5
    with fig.group(gid):
        for idx, dx in enumerate(offsets):
            ux = cx + dx
            # TM single-pass helix stem
            fig.rect(round(ux - 5.5, 2), round(y_membrane - height * 0.26, 2), 11.0, round(height * 0.52, 2),
                     fill=fill_c, stroke=stroke_c, rx=5.0, sw=sw)
            # Extracellular ligand-binding lobe
            fig.ellipse(round(ux, 2), round(top_y + height * 0.16, 2),
                        round(width * 0.17, 2), round(height * 0.14, 2),
                        fill=fill_c, stroke=stroke_c, sw=sw)
            # Intracellular kinase domain
            ky = bot_y - height * 0.15
            fig.ellipse(round(ux, 2), round(ky, 2),
                        round(width * 0.16, 2), round(height * 0.13, 2),
                        fill=fill_c, stroke=stroke_c, sw=sw)
            if phosphorylated:
                px = ux + (width * 0.27 if (idx == len(offsets) - 1) else -width * 0.27)
                pr = max(11.0, height * 0.072)
                fig.circle(round(px, 2), round(ky, 2), round(pr, 2), fill=p_fill, stroke=p_stroke, sw=sw * 0.9)
                fig.text(round(px, 2), round(ky + pr * 0.42, 2), "P",
                         size=round(max(16.0, pr * 1.25), 1), weight=700, fill=p_stroke, anchor="middle")
        if label:
            fig.text(round(cx, 2), round(bot_y + label_size * 1.35, 2), label,
                     size=label_size, weight=600, fill="ink", anchor="middle")
    return {"id": gid, "bbox": (cx - width * 0.5, top_y, width, height),
            "ligand_site": (round(cx, 2), round(top_y + height * 0.08, 2)),
            "kinase": (round(cx, 2), round(bot_y - height * 0.04, 2))}


def protein_complex(fig: Figure, cx: float, cy: float, domains: list[dict],
                    contacts: list[tuple[int, int]] | None = None,
                    label: str | None = None, label_size: float = 19,
                    name: str = "protein-complex") -> dict:
    """Draw a multi-domain protein or antigen-binder complex from domain specs.

    Each domain dict: {"dx": float, "dy": float, "rx": float, "ry": float,
                       "color": "blue", "label": "Domain A"}
    Optional contacts=[(i, j), ...] draws dashed schematic interface lines between
    domain edges (never cutting across domain labels).
    """
    if not domains:
        raise ValueError("protein_complex requires at least one domain")
    gid = fig._unique_id(name)
    xs, ys = [], []
    with fig.group(gid):
        for d in domains:
            px = cx + float(d.get("dx", 0))
            py = cy + float(d.get("dy", 0))
            rx = float(d.get("rx", 36))
            ry = float(d.get("ry", 28))
            fc, sc = _norm_color_pair(d.get("color", "blue"))
            fig.ellipse(round(px, 2), round(py, 2), round(rx, 2), round(ry, 2),
                        fill=fc, stroke=sc, sw=1.8)
            xs.extend([px - rx, px + rx])
            ys.extend([py - ry, py + ry])
        if contacts:
            for i, j in contacts:
                d1, d2 = domains[i], domains[j]
                x1, y1 = cx + float(d1.get("dx", 0)), cy + float(d1.get("dy", 0))
                x2, y2 = cx + float(d2.get("dx", 0)), cy + float(d2.get("dy", 0))
                ang = math.atan2(y2 - y1, x2 - x1)
                e1x = x1 + float(d1.get("rx", 36)) * math.cos(ang)
                e1y = y1 + float(d1.get("ry", 28)) * math.sin(ang)
                e2x = x2 - float(d2.get("rx", 36)) * math.cos(ang)
                e2y = y2 - float(d2.get("ry", 28)) * math.sin(ang)
                # Draw subtle parallel schematic contact dashes across the interface
                nx, ny = -math.sin(ang), math.cos(ang)
                for off in (-7.0, 0.0, 7.0):
                    fig.line(round(e1x + nx * off, 2), round(e1y + ny * off, 2),
                             round(e2x + nx * off, 2), round(e2y + ny * off, 2),
                             stroke="orange", sw=1.8, stroke_dasharray="4 3")
        for d in domains:
            lbl = d.get("label")
            if lbl:
                px = cx + float(d.get("dx", 0))
                py = cy + float(d.get("dy", 0))
                sc = _stroke(d.get("color", "blue"))
                fig.text(round(px, 2), round(py + 6, 2), lbl,
                         size=round(float(d.get("size", 17)), 1), weight=600, fill=sc, anchor="middle")
        max_y = max(ys)
        if label:
            fig.text(round(cx, 2), round(max_y + label_size * 1.35, 2), label,
                     size=label_size, weight=600, fill="ink", anchor="middle")
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    return {"id": gid, "bbox": (min_x, min_y, max_x - min_x, max_y - min_y)}


# ---------------------------------------------------------------------------
# Family C: Nucleic Acids & Gene Regulation
# ---------------------------------------------------------------------------

def dna_helix(fig: Figure, x: float, y: float, length: float = 240, amplitude: float = 15,
              turns: float = 3.0, color_a: str = "blue", color_b: str = "teal",
              horizontal: bool = True, label: str | None = None,
              label_size: float = 18, name: str = "dna-helix") -> dict:
    """Draw a clean vector DNA double helix with sinusoidal backbones and base-pair rungs."""
    if length <= 0 or amplitude <= 0 or turns <= 0:
        raise ValueError("dna_helix length, amplitude and turns must be positive")
    gid = fig._unique_id(name)
    steps = max(24, int(turns * 24))
    pts_a, pts_b = [], []
    for k in range(steps + 1):
        t = k / steps
        ang = 2 * math.pi * turns * t
        s_pos = t * length
        off = amplitude * math.sin(ang)
        if horizontal:
            pts_a.append((x + s_pos, y + off))
            pts_b.append((x + s_pos, y - off))
        else:
            pts_a.append((x + off, y + s_pos))
            pts_b.append((x - off, y + s_pos))

    with fig.group(gid):
        # Base-pair rungs behind backbones
        rung_step = max(2, steps // int(max(6, turns * 6)))
        for k in range(1, steps, rung_step):
            ax, ay = pts_a[k]
            bx, by = pts_b[k]
            if math.hypot(ax - bx, ay - by) >= amplitude * 0.45:
                fig.line(round(ax, 2), round(ay, 2), round(bx, 2), round(by, 2),
                         stroke="line", sw=1.6)
        fig.polyline(pts_a, stroke=color_a, sw=2.3)
        fig.polyline(pts_b, stroke=color_b, sw=2.3)
        if label:
            lx = x + length * 0.5 if horizontal else x
            ly = (y + amplitude + label_size * 1.35) if horizontal else (y + length + label_size * 1.35)
            fig.text(round(lx, 2), round(ly, 2), label,
                     size=label_size, weight=600, fill="ink", anchor="middle")

    bbox = (x, y - amplitude, length, amplitude * 2) if horizontal else (x - amplitude, y, amplitude * 2, length)
    return {"id": gid, "bbox": bbox}


def rna_strand(fig: Figure, x: float, y: float, length: float = 200, amplitude: float = 10,
               waves: float = 3.5, color_name: str = "purple", cap: bool = True,
               poly_a: bool = False, label: str | None = None,
               label_size: float = 18, name: str = "rna-strand") -> dict:
    """Draw a single-stranded RNA / sequence wave with nucleotide ticks."""
    if length <= 0:
        raise ValueError("rna_strand length must be positive")
    gid = fig._unique_id(name)
    sc = _stroke(color_name)
    steps = max(24, int(waves * 16))
    pts = [(x + (k / steps) * length, y + amplitude * math.sin(2 * math.pi * waves * (k / steps)))
           for k in range(steps + 1)]
    with fig.group(gid):
        tick_step = max(2, steps // 16)
        for k in range(2, steps - 1, tick_step):
            px, py = pts[k]
            fig.line(round(px, 2), round(py, 2), round(px, 2), round(py + 7.5, 2),
                     stroke=sc, sw=1.3, stroke_opacity="0.72")
        fig.polyline(pts, stroke=sc, sw=2.2)
        if cap:
            fig.circle(round(pts[0][0], 2), round(pts[0][1], 2), 5.2,
                       fill=_pale("orange"), stroke="orange", sw=1.5)
        if poly_a:
            fig.text(round(pts[-1][0] + 6, 2), round(pts[-1][1] + 5, 2), "AAAAA",
                     size=round(max(16.0, label_size * 0.88), 1), weight=600, fill="muted", anchor="start")
        if label:
            fig.text(round(x + length * 0.5, 2), round(y + amplitude + label_size * 1.45, 2),
                     label, size=label_size, weight=600, fill=sc, anchor="middle")
    return {"id": gid, "bbox": (x, y - amplitude, length, amplitude * 2)}


def gene_locus(fig: Figure, x: float, y: float, width: float = 260,
               exons: list[tuple[float, float]] | None = None,
               promoter: bool = True, color_name: str = "blue",
               label: str | None = None, label_size: float = 18,
               name: str = "gene-locus") -> dict:
    """Draw a genomic exon-intron locus schematic with optional TSS promoter arrow.

    exons is a list of (start_frac, end_frac) pairs in [0, 1].
    """
    if width <= 0:
        raise ValueError("gene_locus width must be positive")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    exon_list = exons or [(0.12, 0.28), (0.42, 0.62), (0.76, 0.92)]
    ex_h = 20.0
    with fig.group(gid):
        fig.line(round(x, 2), round(y, 2), round(x + width, 2), round(y, 2), stroke="ink", sw=2.0)
        if promoter:
            px = x + width * exon_list[0][0]
            fig.orthogonal_arrow([(px, y - ex_h * 0.5), (px, y - ex_h * 1.45), (px + 26, y - ex_h * 1.45)],
                                 stroke=stroke_c, sw=1.8, head=7, radius=4, name=f"{gid}-tss")
        for s_f, e_f in exon_list:
            ex_x = x + width * s_f
            ex_w = max(8.0, width * (e_f - s_f))
            fig.rect(round(ex_x, 2), round(y - ex_h * 0.5, 2), round(ex_w, 2), ex_h,
                     fill=fill_c, stroke=stroke_c, rx=3.5, sw=1.7)
        if label:
            fig.text(round(x + width * 0.5, 2), round(y + ex_h * 0.5 + label_size * 1.35, 2),
                     label, size=label_size, weight=600, fill="ink", anchor="middle")
    return {"id": gid, "bbox": (x, y - ex_h * 1.5, width, ex_h * 2.5)}


# ---------------------------------------------------------------------------
# Family D: Wet-Lab Assays, Pipelines & Schematic Mini-Plots
# ---------------------------------------------------------------------------

def multiwell_plate(fig: Figure, x: float, y: float, width: float = 190, height: float = 112,
                    rows: int = 4, cols: int = 6, color_name: str = "blue",
                    accent: str = "orange", label: str | None = None,
                    label_size: float = 18, name: str = "assay-plate") -> dict:
    """Draw a clean microtiter assay plate schematic matching style-reference.png panel 5."""
    if width <= 0 or height <= 0 or rows < 1 or cols < 1:
        raise ValueError("multiwell_plate dimensions and rows/cols must be positive")
    gid = fig._unique_id(name)
    well_tones = ["#E8E2F0", "#DCE7EF", "#D9EBE6", _pale(accent), "#EAF0F5"]
    pad_x, pad_y = width * 0.08, height * 0.12
    step_x = (width - pad_x * 2) / max(1, cols - 1) if cols > 1 else 0
    step_y = (height - pad_y * 2) / max(1, rows - 1) if rows > 1 else 0
    r_well = min((width - pad_x * 2) / (cols * 2.65), (height - pad_y * 2) / (rows * 2.65))
    with fig.group(gid):
        fig.rect(round(x, 2), round(y, 2), round(width, 2), round(height, 2),
                 fill="#FFFFFF", stroke=_stroke(color_name), rx=10, sw=1.8)
        for r in range(rows):
            for c in range(cols):
                wx = x + pad_x + (c * step_x if cols > 1 else (width - pad_x * 2) * 0.5)
                wy = y + pad_y + (r * step_y if rows > 1 else (height - pad_y * 2) * 0.5)
                tone = well_tones[(c + r) % len(well_tones)]
                fig.circle(round(wx, 2), round(wy, 2), round(r_well, 2),
                           fill=tone, stroke="line", sw=0.9)
        if label:
            fig.text(round(x + width * 0.5, 2), round(y + height + label_size * 1.35, 2),
                     label, size=label_size, weight=500, fill="muted", anchor="middle")
    return {"id": gid, "bbox": (x, y, width, height)}


def funnel_counts(fig: Figure, x: float, y: float, width: float = 480,
                  stages: list[tuple[str, str]] | None = None,
                  color_name: str = "blue", title: str | None = None,
                  num_size: float = 24, sub_size: float = 17,
                  name: str = "screening-funnel") -> dict:
    """Draw a campaign/triage count progression card (e.g. 1,600 Designed -> 46 Triage -> 23 Pass)."""
    stage_list = stages or [("1,600", "Designed"), ("46", "Triage"), ("31", "Binary"), ("23", "Pass")]
    if len(stage_list) < 2:
        raise ValueError("funnel_counts requires at least 2 stages")
    gid = fig._unique_id(name)
    frame_id = fig._unique_id(f"{gid}-frame")
    sc = _stroke(color_name)
    h = (num_size + sub_size) * 2.25 + (30 if title else 12)
    with fig.group(gid):
        fig.rect(round(x, 2), round(y, 2), round(width, 2), round(h, 2),
                 fill="#FFFFFF", stroke="line", rx=12, sw=1.4, id=frame_id, **{"data-panel-frame": "1"})
        top_offset = 32 if title else 12
        if title:
            fig.text(round(x + 18, 2), round(y + 26, 2), title,
                     size=round(sub_size * 1.05, 1), weight=700, fill=sc, data_container=frame_id)
        n = len(stage_list)
        col_w = (width - 28) / n
        num_y = y + top_offset + num_size * 1.25
        sub_y = num_y + sub_size * 1.5
        for i, (num_txt, sub_txt) in enumerate(stage_list):
            cx_i = x + 14 + col_w * (i + 0.5)
            fig.text(round(cx_i, 2), round(num_y, 2), num_txt,
                     size=num_size, weight=700, fill=sc, anchor="middle", data_container=frame_id)
            fig.text(round(cx_i, 2), round(sub_y, 2), sub_txt,
                     size=sub_size, weight=400, fill="muted", anchor="middle", data_container=frame_id)
            if i < n - 1:
                ax1 = x + 14 + col_w * (i + 0.84)
                ax2 = x + 14 + col_w * (i + 1.16)
                fig.arrow(round(ax1, 2), round(num_y - num_size * 0.3, 2),
                          round(ax2, 2), round(num_y - num_size * 0.3, 2),
                          stroke="muted", sw=1.5, head=6, name=f"{gid}-step-{i + 1}")
    return {"id": gid, "bbox": (x, y, width, h)}


def checklist(fig: Figure, x: float, y: float, items: list[str],
              color_name: str = "teal", size: float = 19, row_gap: float = 34,
              title: str | None = None, name: str = "checklist") -> dict:
    """Draw a vertical QC/criteria checklist with circular checkmarks matching style-reference.png."""
    if not items:
        raise ValueError("checklist requires at least one item")
    gid = fig._unique_id(name)
    fill_c, stroke_c = _norm_color_pair(color_name)
    r = max(8.0, size * 0.52)
    cur_y = y
    with fig.group(gid):
        if title:
            fig.text(round(x, 2), round(cur_y, 2), title, size=round(size * 1.12, 1), weight=700, fill="ink")
            cur_y += row_gap * 1.05
        for idx, item in enumerate(items):
            cy = cur_y + idx * row_gap
            cx = x + r
            fig.circle(round(cx, 2), round(cy - size * 0.28, 2), round(r, 2),
                       fill=fill_c, stroke="none")
            # Crisp checkmark inside circle
            fig.polyline([
                (cx - r * 0.42, cy - size * 0.28),
                (cx - r * 0.10, cy - size * 0.28 + r * 0.34),
                (cx + r * 0.44, cy - size * 0.28 - r * 0.34),
            ], stroke=stroke_c, sw=max(1.5, r * 0.2))
            fig.text(round(x + r * 2 + 12, 2), round(cy, 2), item,
                     size=size, weight=500, fill="ink")
    total_h = (cur_y - y) + len(items) * row_gap
    return {"id": gid, "bbox": (x, y - size, 240, total_h)}


def schematic_curve_box(fig: Figure, x: float, y: float, width: float = 260, height: float = 178,
                        curves: list[dict] | None = None,
                        x_label: str = "Concentration (log)", y_label: str = "Response",
                        schematic_note: str = "Illustrative (schematic)",
                        name: str = "schematic-curve") -> dict:
    """Draw an explicitly labeled illustrative dose-response/kinetics mini-schematic.

    Enforces scientific-grammar.md: schematic_note is required and non-empty so
    illustrative curves are never mistaken for measured experimental plots.
    """
    if not schematic_note or not str(schematic_note).strip():
        raise ValueError("schematic_curve_box requires a non-empty schematic_note (never hide schematic status)")
    gid = fig._unique_id(name)
    curve_specs = curves or [
        {"color": "purple", "ymax": 0.86, "mid": 0.46, "slope": 10.0},
        {"color": "orange", "ymax": 0.46, "mid": 0.56, "slope": 9.0},
    ]
    ox, oy = x + 16, y + height - 30
    ax_w, ax_h = width - 28, max(44.0, height - 86)
    with fig.group(gid):
        fig.text(round(x + width * 0.5, 2), round(y + 16, 2), schematic_note,
                 size=16, weight=500, fill="muted", anchor="middle")
        # Axes (L-frame with small arrowheads)
        fig.arrow(ox, oy, ox, oy - ax_h, stroke="muted", sw=1.6, head=6, name=f"{gid}-yaxis")
        fig.arrow(ox, oy, ox + ax_w, oy, stroke="muted", sw=1.6, head=6, name=f"{gid}-xaxis")
        # Dashed baseline
        fig.line(round(ox + 2, 2), round(oy - ax_h * 0.12, 2),
                 round(ox + ax_w - 4, 2), round(oy - ax_h * 0.12, 2),
                 stroke="slate", sw=1.3, stroke_dasharray="5 5")
        for spec in curve_specs:
            c = spec.get("color", "purple")
            ymax = float(spec.get("ymax", 0.8))
            mid = float(spec.get("mid", 0.5))
            slope = float(spec.get("slope", 10.0))
            pts = []
            for k in range(36):
                u = k / 35.0
                val = 0.12 + (ymax - 0.12) / (1.0 + math.exp(-slope * (u - mid)))
                pts.append((ox + 4 + u * (ax_w - 12), oy - val * ax_h))
            fig.polyline(pts, stroke=c, sw=2.3)
        fig.text(round(ox, 2), round(oy - ax_h - 8, 2), y_label, size=16, weight=600, fill="ink", anchor="start")
        fig.text(round(ox + ax_w * 0.5, 2), round(oy + 24, 2), x_label,
                 size=16, weight=500, fill="muted", anchor="middle")
    return {"id": gid, "bbox": (x, y, width, height)}


# ---------------------------------------------------------------------------
# Bound accessor for Figure.bio + Component Registry & Catalog Demo
# ---------------------------------------------------------------------------

CATALOG = {
    "lipid_bilayer": ("membrane", "Phospholipid bilayer with optional transmembrane gap, curvature & polarity labels"),
    "cell": ("membrane", "Low-saturation eukaryotic cell with double membrane & nucleus"),
    "vesicle": ("membrane", "Lipid nanovesicle / endosome / LNP with optional cargo"),
    "gpcr_7tm": ("protein", "7-transmembrane GPCR cartoon with helical striations, ECL/ICL loops & TM highlight"),
    "nanobody": ("protein", "Single-domain VHH/VNAR immunoglobulin fold with beta-strands & CDR3 loop"),
    "antibody_igg": ("protein", "Y-shaped full IgG with Fc stem, heavy/light Fab arms & paratope tips"),
    "g_protein_trimer": ("protein", "Cytoplasmic G-protein heterotrimer (Gα, Gβ propeller, Gγ ribbon)"),
    "receptor_rtk": ("protein", "Single-pass transmembrane receptor / RTK monomer or dimer with optional P sites"),
    "protein_complex": ("protein", "Multi-domain globular protein assembly with optional dashed schematic contacts"),
    "dna_helix": ("nucleic", "Vector DNA double helix with sinusoidal backbones & base-pair rungs"),
    "rna_strand": ("nucleic", "Single-stranded RNA / sequence wave with 5' cap & optional poly-A tail"),
    "gene_locus": ("nucleic", "Genomic exon-intron locus with TSS promoter arrow"),
    "multiwell_plate": ("assay", "Microtiter assay plate schematic with soft-tinted wells"),
    "funnel_counts": ("assay", "Screening/triage campaign count progression card"),
    "checklist": ("assay", "Quality-control / criteria checklist with circular checkmarks"),
    "schematic_curve_box": ("assay", "Explicitly labeled illustrative dose-response / kinetics mini-schematic"),
}


class BioKit:
    """Bound biomedical primitive helper accessed via `fig.bio.<component>(...)`."""

    def __init__(self, fig: Figure):
        self._fig = fig

    def lipid_bilayer(self, *args, **kwargs):
        return lipid_bilayer(self._fig, *args, **kwargs)

    def cell(self, *args, **kwargs):
        return cell(self._fig, *args, **kwargs)

    def vesicle(self, *args, **kwargs):
        return vesicle(self._fig, *args, **kwargs)

    def gpcr_7tm(self, *args, **kwargs):
        return gpcr_7tm(self._fig, *args, **kwargs)

    def nanobody(self, *args, **kwargs):
        return nanobody(self._fig, *args, **kwargs)

    def antibody_igg(self, *args, **kwargs):
        return antibody_igg(self._fig, *args, **kwargs)

    def g_protein_trimer(self, *args, **kwargs):
        return g_protein_trimer(self._fig, *args, **kwargs)

    def receptor_rtk(self, *args, **kwargs):
        return receptor_rtk(self._fig, *args, **kwargs)

    def protein_complex(self, *args, **kwargs):
        return protein_complex(self._fig, *args, **kwargs)

    def dna_helix(self, *args, **kwargs):
        return dna_helix(self._fig, *args, **kwargs)

    def rna_strand(self, *args, **kwargs):
        return rna_strand(self._fig, *args, **kwargs)

    def gene_locus(self, *args, **kwargs):
        return gene_locus(self._fig, *args, **kwargs)

    def multiwell_plate(self, *args, **kwargs):
        return multiwell_plate(self._fig, *args, **kwargs)

    def funnel_counts(self, *args, **kwargs):
        return funnel_counts(self._fig, *args, **kwargs)

    def checklist(self, *args, **kwargs):
        return checklist(self._fig, *args, **kwargs)

    def schematic_curve_box(self, *args, **kwargs):
        return schematic_curve_box(self._fig, *args, **kwargs)


def build_catalog_demo(out_dir: Path, journal: str = "nature") -> Path:
    """Render a clean 16-component visual showcase SVG verified under qa_svg.py."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig = Figure.from_journal("Biomedical SVG Component Catalog (P2)", journal=journal,
                              column="full", aspect=0.75, logical_width=1600)
    fig.text(46, 56, "Biomedical SVG Component Library (P2 · Schematic)", size=36, weight=700)
    fig.text(46, 92, "Low-saturation editable vector primitives · real <text> · qa_svg.py compatible",
             size=20, fill="muted")

    # Row 1: GPCR-VNAR-Gs membrane scene + IgG + RTK
    fig.card(44, 118, 620, 476, "1", "GPCR–VNAR–Gs assembly", "7TM receptor + nanobody + trimer (schematic)", color="blue")
    fig.bio.lipid_bilayer(76, 392, 556, height=74, pitch=18, gap=(225, 455),
                          labels=("Extracellular", "Intracellular"), label_size=17)
    gpcr = fig.bio.gpcr_7tm(235, 322, width=210, height=144, color_name="blue", highlight_tm=6)
    nb = fig.bio.nanobody(gpcr["pocket"][0], gpcr["pocket"][1] - 42, width=66, height=78,
                          color_name="purple", orientation="down")
    fig.callout(492, 286, nb["paratope"][0] + 24, nb["paratope"][1] - 30,
                "VNAR / VHH", "single Ig domain", color="purple", align="left", size=19)
    fig.bio.g_protein_trimer(gpcr["cyto"][0] - 8, gpcr["cyto"][1] + 46, scale=0.84)

    fig.card(688, 118, 420, 476, "2", "Receptors & antibodies", "IgG vs RTK dimer", color="teal")
    fig.bio.antibody_igg(804, 362, size=110, color_name="blue", accent="orange", label="Full IgG", label_size=18)
    fig.bio.lipid_bilayer(914, 362, 174, height=62, pitch=18, gap=(950, 1052), name="rtk-membrane")
    fig.bio.receptor_rtk(1000, 362, width=106, height=156, color_name="teal", dimer=True,
                         phosphorylated=True, label="RTK dimer", label_size=18)

    fig.card(1132, 118, 424, 476, "3", "Cells & complexes", "Compartments + domains", color="purple")
    fig.bio.cell(1248, 336, rx=74, ry=52, color_name="blue", label="Target cell", label_size=18)
    fig.bio.vesicle(1450, 336, r=42, color_name="teal", cargo=4, label="LNP / vesicle", label_size=18)
    fig.bio.protein_complex(1344, 494, [
        {"dx": -56, "dy": 0, "rx": 46, "ry": 26, "color": "blue", "label": "Antigen", "size": 17},
        {"dx": 56, "dy": 0, "rx": 42, "ry": 24, "color": "purple", "label": "Binder", "size": 17},
    ], contacts=[(0, 1)], name="complex-demo")

    # Row 2: Nucleic acids + Assays & Workflows
    fig.card(44, 622, 520, 502, "4", "Nucleic acids & loci", "DNA, RNA and gene structure", color="blue")
    fig.bio.dna_helix(82, 790, length=216, amplitude=15, turns=3.0, label="dsDNA", label_size=18)
    fig.bio.rna_strand(326, 790, length=134, cap=True, poly_a=True, label="mRNA", label_size=18)
    fig.bio.gene_locus(82, 932, width=416, label="Gene locus (TSS + exons)", label_size=18)
    fig.badge(82, 1024, "Editable SVG <text>", color="teal", size=17, filled=True)
    fig.badge(312, 1024, "Schematic only", color="orange", size=17, filled=False)

    fig.card(588, 622, 968, 502, "5", "Assays, QC & connectors", "Plates, funnels, checklists and schematic curves", color="orange")
    fig.bio.multiwell_plate(624, 762, width=210, height=114, label="96-well assay", label_size=18)
    fig.bio.checklist(874, 774, ["Sequence integrity", "Structure fold", "Interface geometry", "QC verified"],
                      size=18, row_gap=32, title="QC checklist")
    fig.bio.schematic_curve_box(1224, 746, width=294, height=180,
                                x_label="Concentration (log)", y_label="Signal",
                                schematic_note="Illustrative curves (schematic)")
    fig.bio.funnel_counts(624, 956, width=540,
                          stages=[("1,600", "Designed"), ("46", "Triage"), ("31", "Binary"), ("23", "Pass")],
                          title="Example campaign funnel")
    # Demonstrate curved & inhibitory connectors pointing accurately to badge edges
    bw1, bh1 = fig.badge(1220, 996, "Activation", color="teal", size=17, filled=True, name="node-act")
    bw2, bh2 = fig.badge(1408, 996, "Blockade", color="orange", size=17, filled=True, name="node-blk")
    fig.curved_arrow(1220 + bw1 * 0.5, 996, 1408 + bw2 * 0.5, 996, bend=-0.30,
                     stroke="teal", sw=2.0, head=7, target="node-blk-frame")
    fig.inhibitory_arrow(1408, 996 + bh2 * 0.5, 1220 + bw1, 996 + bh1 * 0.5,
                         stroke="orange", sw=2.0, bar=12, target="node-act-frame")

    # Feedback orthogonal arrow connecting card 5 back to card 1
    fig.orthogonal_arrow([(1072, 622), (1072, 608), (354, 608), (354, 594)],
                         stroke="purple", sw=1.8, head=7, dashed=True, radius=6,
                         target="panel-1-frame", name="feedback-loop")

    fig.text(46, 1166, "All cartoons and curves are illustrative schematics (not measured coordinates or data).",
             size=18, fill="muted")
    return fig.save(out_dir / "bio_primitives_catalog.svg")


def main():
    parser = argparse.ArgumentParser(description="Biomedical schematic component library for nature_svg.Figure.")
    parser.add_argument("--list", action="store_true", help="list all available biomedical SVG components as JSON")
    parser.add_argument("--demo", type=Path, default=None, help="render the full 16-component showcase SVG into DIR")
    parser.add_argument("--journal", default="nature", choices=["personal", "nature", "science", "cell", "pnas"])
    args = parser.parse_args()

    if args.list:
        print(json.dumps({"count": len(CATALOG), "components": {k: {"family": v[0], "description": v[1]} for k, v in CATALOG.items()}},
                         ensure_ascii=False, indent=2))
        return 0
    if args.demo:
        svg = build_catalog_demo(args.demo, journal=args.journal)
        print(json.dumps({"status": "ok", "svg": str(svg)}, ensure_ascii=True))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
