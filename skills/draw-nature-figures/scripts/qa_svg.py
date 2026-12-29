"""Geometry and structure QA for editable Nature-style SVG.

    python qa_svg.py INPUT.svg --json
    python qa_svg.py INPUT.svg --json --tolerance-mm 0.6 --fix FIXED.svg

stdout carries only the report (JSON with --json, text otherwise); logs go to stderr.
Exit 0: no definite error. Exit 1: definite error. Exit 2: could not run (including
--fix targeting the input file itself, or explicit engine unavailable). When --json is
given, even exit 2 prints a structured JSON error object.

Geometry reuse (see THIRD_PARTY_NOTICES.md at skill root):
- `svgelements` 1.9.6 (MIT, vendored in scripts/_vendor): path/arc/curve exact bounding
  boxes, SVG matrix parsing/inversion, outline sampling.
- Research Skills `validate_fonts.py` (BSD-3-Clause, vendored as rs_validate_fonts):
  journal minimum physical font-size cross-check (lxml or stdlib ElementTree).
- Research Skills palette compliance (BSD-3-Clause, vendored as rs_palette):
  hex palette allow-list audit against the personal Nature palette.

Retained local modules (open-source implementations do not cover these contracts):
- FontToolsEngine: per-glyph multi-family fallback metrics (Latin + CJK + Greek in one
  string) and explicit primary-font unresolved tracking.
- `--fix`: transactional local text/arrow repair preserving transforms and sibling
  objects, never overwriting the input, re-verified after each move.
- Check codes and data-* authoring contract required by the fixed benchmark.

Authoring contract (all optional):
  data-container="ID"   the text must stay inside that object's independent frame
  data-target="ID"      the arrow group points at that object
  data-tip="x,y"        arrow tip in the group's own user space
  data-qa-arrow="1"     marks an arrow group even without data-target
  data-qa-ignore="code ..."  skip listed checks for this element and its children
  data-qa-lock="1"      region that automatic text fixes must not overlap
"""
import argparse
from collections import Counter
import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent
VENDOR_DIR = SCRIPT_DIR / "_vendor"
if str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

try:
    import svgelements as se
except ImportError:  # pragma: no cover - vendored package is shipped with the skill
    se = None
try:
    import rs_validate_fonts
except ImportError:  # pragma: no cover
    rs_validate_fonts = None
try:
    import rs_palette
except ImportError:  # pragma: no cover
    rs_palette = None
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
try:
    import journal_presets
except ImportError:  # pragma: no cover
    journal_presets = None

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)
UNIT_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6,
           "px": 25.4 / 96, "q": 25.4 / 40}
PX_MM = UNIT_MM["px"]
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
NON_RENDERED = {"defs", "symbol", "clipPath", "mask", "marker", "pattern",
                "linearGradient", "radialGradient", "filter", "style", "title",
                "desc", "metadata", "foreignObject", "script", "animate",
                "animateTransform", "animateMotion", "set", "view", "cursor", "font", "hatch"}
SHAPES = {"rect", "circle", "ellipse", "line", "polygon", "polyline", "path"}
INHERITED = ("font-family", "font-size", "font-weight", "font-style",
             "text-anchor", "letter-spacing", "visibility", "dominant-baseline")
LENGTH_RE = re.compile(r"^\s*(-?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*(mm|cm|in|pt|pc|px|q|em|%)?\s*$")
URL_RE = re.compile(r"url\(\s*['\"]?#([^'\"\s)]+)['\"]?\s*\)")

PERSONAL_PALETTE = (
    journal_presets.get_palette_allowlist("personal")
    if journal_presets is not None
    else [
        "#527FA2", "#7C6BA3", "#58948D", "#C99455", "#223245", "#657487", "#D8DFE7",
        "#DCE7EF", "#E8E2F0", "#D9EBE6", "#F2E5D6", "#A4AFBB", "#A7BAC8", "#FFFFFF", "#000000",
    ]
)


def log(*parts):
    print(*parts, file=sys.stderr)


def local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def parse_length(value, mm_per_unit=PX_MM, parent_size=None):
    """Length in user units, or None when unknown. Physical units use the root scale."""
    if value is None:
        return None
    m = LENGTH_RE.match(str(value).strip())
    if not m:
        return None
    num, unit = float(m.group(1)), m.group(2)
    if unit in (None, "px"):
        return num
    if unit in UNIT_MM:
        return num * UNIT_MM[unit] / mm_per_unit if mm_per_unit else None
    if unit == "em" and parent_size:
        return num * parent_size
    if unit == "%" and parent_size is not None:
        return num * parent_size / 100.0
    return None


def parse_viewbox(text):
    try:
        values = [float(v) for v in re.split(r"[,\s]+", text.strip()) if v]
        if len(values) == 4 and all(math.isfinite(v) for v in values) and values[2] > 0 and values[3] > 0:
            return tuple(values)
    except (ValueError, AttributeError):
        pass
    return None


def compose(outer, inner):
    """Matrix product: apply inner first, then outer (SVG row-vector convention)."""
    a1, b1, c1, d1, e1, f1 = outer
    a2, b2, c2, d2, e2, f2 = inner
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def invert_matrix(m):
    """Inverse of an affine row-vector matrix tuple; None when singular."""
    a, b, c, d, e, f = m
    det = a * d - b * c
    if abs(det) < 1e-15:
        return None
    ia, ib, ic, id_ = d / det, -b / det, -c / det, a / det
    ie = -(ia * e + ic * f)
    if_ = -(ib * e + id_ * f)
    return (ia, ib, ic, id_, ie, if_)


def linear_delta_inverse(m, dx, dy):
    """Map a root-space translation vector into element-local coordinates via inverse linear part."""
    a, b, c, d = m[0], m[1], m[2], m[3]
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    return ((d * dx - c * dy) / det, (-b * dx + a * dy) / det)


def axis_aligned(m):
    return abs(m[1]) < 1e-9 and abs(m[2]) < 1e-9


def parse_transform(text):
    if not text or not text.strip():
        return IDENTITY
    if se is not None:
        try:
            m = se.Matrix(text)
            out = (float(m.a), float(m.b), float(m.c), float(m.d), float(m.e), float(m.f))
            if all(math.isfinite(v) for v in out):
                return tuple(0.0 if abs(v) < 1e-15 else v for v in out)
        except Exception:
            pass
    # conservative fallback if svgelements cannot parse a token
    matrix = IDENTITY
    for name, args in re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", text):
        try:
            nums = [float(t) for t in re.split(r"[,\s]+", args.strip()) if t]
        except ValueError:
            continue
        if name == "matrix" and len(nums) == 6:
            part = tuple(nums)
        elif name == "translate" and nums:
            part = (1, 0, 0, 1, nums[0], nums[1] if len(nums) > 1 else 0)
        elif name == "scale" and nums:
            part = (nums[0], 0, 0, nums[1] if len(nums) > 1 else nums[0], 0, 0)
        elif name == "rotate" and nums:
            r = math.radians(nums[0])
            rot = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
            part = compose(compose((1, 0, 0, 1, nums[1], nums[2]), rot), (1, 0, 0, 1, -nums[1], -nums[2])) if len(nums) == 3 else rot
        elif name == "skewX" and nums:
            part = (1, 0, math.tan(math.radians(nums[0])), 1, 0, 0)
        elif name == "skewY" and nums:
            part = (1, math.tan(math.radians(nums[0])), 0, 1, 0, 0)
        else:
            continue
        matrix = compose(matrix, part)
    return matrix


def transform_bbox(matrix, box):
    x0, y0, x1, y1 = box
    pts = [apply(matrix, x, y) for x in (x0, x1) for y in (y0, y1)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def intersect(a, b):
    if a is None or b is None:
        return None
    box = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    return box


def contains_box(outer, inner, tol=0.0):
    return bool(outer and inner and inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
                and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def parse_style(text):
    out = {}
    for decl in (text or "").split(";"):
        if ":" in decl:
            key, value = decl.split(":", 1)
            out[key.strip().lower()] = value.strip()
    return out


_ST_TOKEN_RE = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|(-?\d*\.?\d+(?:[eE][-+]?\d+)?)")


def _expand_smooth_commands(d):
    """Rewrite S/s and T/t as explicit C/Q with reflected control points.

    svgelements 1.9.6 mishandles reflected control points across chained smooth
    commands (measured error up to 3.7 user units vs dense-sampled ground truth,
    see bench/r1/survey/runs/geom_exact_verification.json); expanding them here
    keeps a single geometry backend while staying exact.
    """
    tokens = [(c or None, n or None) for c, n in _ST_TOKEN_RE.findall(d)]
    out = []
    i, n = 0, len(tokens)
    cmd = None
    cx = cy = 0.0
    start_x = start_y = 0.0
    prev_c2x = prev_c2y = None   # last cubic second control (absolute)
    prev_qx = prev_qy = None     # last quadratic control (absolute)

    def take(k):
        nonlocal i
        vals = []
        while len(vals) < k and i < n and tokens[i][1] is not None:
            vals.append(float(tokens[i][1]))
            i += 1
        return vals

    while i < n:
        letter, _ = tokens[i]
        if letter:
            cmd = letter
            i += 1
            if cmd in "Zz":
                out.append("Z")
                cx, cy = start_x, start_y
                prev_c2x = prev_qx = None
                continue
        if cmd is None:
            break
        rel = cmd.islower()
        up = cmd.upper()
        if up == "M":
            v = take(2)
            if len(v) < 2:
                break
            x, y = (cx + v[0], cy + v[1]) if rel else (v[0], v[1])
            out.append(f"M{x:g} {y:g}")
            cx, cy, start_x, start_y = x, y, x, y
            cmd = "l" if rel else "L"
            prev_c2x = prev_qx = None
        elif up in ("L", "H", "V"):
            if up == "H":
                v = take(1)
                if not v:
                    break
                x = cx + v[0] if rel else v[0]
                out.append(f"L{x:g} {cy:g}")
                cx = x
            elif up == "V":
                v = take(1)
                if not v:
                    break
                y = cy + v[0] if rel else v[0]
                out.append(f"L{cx:g} {y:g}")
                cy = y
            else:
                v = take(2)
                if len(v) < 2:
                    break
                x, y = (cx + v[0], cy + v[1]) if rel else (v[0], v[1])
                out.append(f"L{x:g} {y:g}")
                cx, cy = x, y
            prev_c2x = prev_qx = None
        elif up == "C":
            v = take(6)
            if len(v) < 6:
                break
            pts = []
            for k in range(0, 6, 2):
                x, y = (cx + v[k], cy + v[k + 1]) if rel else (v[k], v[k + 1])
                pts.append((x, y))
            out.append("C" + " ".join(f"{x:g} {y:g}" for x, y in pts))
            cx, cy = pts[2]
            prev_c2x, prev_c2y = pts[1]
            prev_qx = None
        elif up == "Q":
            v = take(4)
            if len(v) < 4:
                break
            qx, qy = (cx + v[0], cy + v[1]) if rel else (v[0], v[1])
            x, y = (cx + v[2], cy + v[3]) if rel else (v[2], v[3])
            out.append(f"Q{qx:g} {qy:g} {x:g} {y:g}")
            cx, cy = x, y
            prev_qx, prev_qy = qx, qy
            prev_c2x = None
        elif up == "S":
            v = take(4)
            if len(v) < 4:
                break
            x2, y2 = (cx + v[0], cy + v[1]) if rel else (v[0], v[1])
            x, y = (cx + v[2], cy + v[3]) if rel else (v[2], v[3])
            if prev_c2x is None:
                c1x, c1y = cx, cy
            else:
                c1x, c1y = 2 * cx - prev_c2x, 2 * cy - prev_c2y
            out.append(f"C{c1x:g} {c1y:g} {x2:g} {y2:g} {x:g} {y:g}")
            cx, cy = x, y
            prev_c2x, prev_c2y = x2, y2
            prev_qx = None
        elif up == "T":
            v = take(2)
            if len(v) < 2:
                break
            x, y = (cx + v[0], cy + v[1]) if rel else (v[0], v[1])
            if prev_qx is None:
                qx, qy = cx, cy
            else:
                qx, qy = 2 * cx - prev_qx, 2 * cy - prev_qy
            out.append(f"Q{qx:g} {qy:g} {x:g} {y:g}")
            cx, cy = x, y
            prev_qx, prev_qy = qx, qy
            prev_c2x = None
        elif up == "A":
            v = take(7)
            if len(v) < 7:
                break
            x, y = (cx + v[5], cy + v[6]) if rel else (v[5], v[6])
            out.append(f"A{v[0]:g} {v[1]:g} {v[2]:g} {v[3]:g} {v[4]:g} {x:g} {y:g}")
            cx, cy = x, y
            prev_c2x = prev_qx = None
        else:
            break
    return " ".join(out)


def path_bbox(d):
    """Exact path bounding box (arc and Bezier extrema included) via svgelements.

    S/s and T/t smooth commands are expanded to explicit C/Q first (upstream
    reflection bug). Returns None when the path is empty, malformed, or
    svgelements is unavailable (callers must treat None as unmeasured and never
    auto-fix from it).
    """
    if not d or not str(d).strip() or se is None:
        return None
    try:
        b = se.Path(_expand_smooth_commands(d)).bbox()
        if not b or len(b) != 4:
            return None
        vals = tuple(float(v) for v in b)
        return vals if all(math.isfinite(v) for v in vals) else None
    except Exception:
        return None


def path_outline(d, min_samples=128):
    """Sampled outline points of a path in its own user space (None on parse failure)."""
    if not d or se is None:
        return None
    try:
        p = se.Path(_expand_smooth_commands(d))
        n = max(min_samples, 8 * len(list(p)))
        pts = []
        for i in range(n + 1):
            q = p.point(i / n)
            pts.append((float(q.x), float(q.y)))
        return pts
    except Exception:
        return None


def shape_outline_local(tag, attrib):
    """Local outline points for distance-to-boundary queries, plus closed flag."""
    try:
        if tag == "rect":
            x, y = float(attrib.get("x", 0)), float(attrib.get("y", 0))
            w, h = float(attrib.get("width", 0)), float(attrib.get("height", 0))
            if w <= 0 or h <= 0:
                return None, True
            return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], True
        if tag in ("circle", "ellipse"):
            cx, cy = float(attrib.get("cx", 0)), float(attrib.get("cy", 0))
            rx = float(attrib.get("r", attrib.get("rx", 0))) if tag == "circle" else float(attrib.get("rx", 0))
            ry = float(attrib.get("r", attrib.get("ry", 0))) if tag == "circle" else float(attrib.get("ry", 0))
            if rx <= 0 or ry <= 0:
                return None, True
            pts = [(cx + rx * math.cos(2 * math.pi * i / 256), cy + ry * math.sin(2 * math.pi * i / 256)) for i in range(256)]
            pts.append(pts[0])
            return pts, True
        if tag == "line":
            x1, y1, x2, y2 = (float(attrib.get(k, 0)) for k in ("x1", "y1", "x2", "y2"))
            return [(x1, y1), (x2, y2)], False
        if tag in ("polygon", "polyline"):
            nums = [float(v) for v in re.split(r"[,\s]+", attrib.get("points", "").strip()) if v]
            if len(nums) < 4:
                return None, False
            pts = list(zip(nums[0::2], nums[1::2]))
            closed = tag == "polygon"
            if closed:
                pts.append(pts[0])
            return pts, closed
        if tag == "path":
            pts = path_outline(attrib.get("d", ""))
            closed = attrib.get("d", "").strip().upper().endswith("Z")
            return pts, closed
    except (ValueError, TypeError):
        return None, False
    return None, False


def shape_bbox(tag, attrib):
    try:
        if tag == "rect":
            x, y = float(attrib.get("x", 0)), float(attrib.get("y", 0))
            w, h = float(attrib.get("width", 0)), float(attrib.get("height", 0))
            if w <= 0 or h <= 0:
                return None
            return (x, y, x + w, y + h)
        if tag == "circle":
            cx, cy, r = float(attrib.get("cx", 0)), float(attrib.get("cy", 0)), float(attrib.get("r"))
            return (cx - r, cy - r, cx + r, cy + r) if r > 0 else None
        if tag == "ellipse":
            cx, cy = float(attrib.get("cx", 0)), float(attrib.get("cy", 0))
            rx, ry = float(attrib.get("rx")), float(attrib.get("ry"))
            return (cx - rx, cy - ry, cx + rx, cy + ry) if rx > 0 and ry > 0 else None
        if tag == "line":
            x1, y1, x2, y2 = (float(attrib.get(k, 0)) for k in ("x1", "y1", "x2", "y2"))
            return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
        if tag in ("polygon", "polyline"):
            nums = [float(v) for v in re.split(r"[,\s]+", attrib.get("points", "").strip()) if v]
            if len(nums) < 4:
                return None
            xs, ys = nums[0::2], nums[1::2]
            return (min(xs), min(ys), max(xs), max(ys))
        if tag == "path":
            return path_bbox(attrib.get("d", ""))
    except (ValueError, TypeError, KeyError):
        return None
    return None


def point_segment_dist(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-18:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def point_polyline_dist(p, pts, closed=True):
    if not pts or len(pts) < 2:
        return None
    d = min(point_segment_dist(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    return d


def point_in_polygon(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-30) + xi):
            inside = not inside
        j = i
    return inside


def segment_intersection(a, b, c, d):
    """Intersection point of segments ab and cd, or None."""
    ax, ay = a
    bx, by = b
    cx, cy = c
    dx, dy = d
    r_x, r_y = bx - ax, by - ay
    s_x, s_y = dx - cx, dy - cy
    den = r_x * s_y - r_y * s_x
    if abs(den) < 1e-14:
        return None
    t = ((cx - ax) * s_y - (cy - ay) * s_x) / den
    u = ((cx - ax) * r_y - (cy - ay) * r_x) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return (ax + t * r_x, ay + t * r_y, t)
    return None


def ray_polyline_first_hit(origin, direction_pt, pts, closed=True, after_t=1.0):
    """First intersection of ray origin + t*(direction_pt-origin) with outline for t >= after_t*0.5."""
    if not pts or len(pts) < 2:
        return None
    ox, oy = origin
    dx, dy = direction_pt[0] - ox, direction_pt[1] - oy
    if abs(dx) + abs(dy) < 1e-12:
        return None
    far = (ox + dx * 100.0, oy + dy * 100.0)
    best = None
    for i in range(len(pts) - 1):
        hit = segment_intersection((ox, oy), far, pts[i], pts[i + 1])
        if hit and hit[2] * 100.0 >= after_t - 1e-6:
            t_abs = hit[2] * 100.0
            if best is None or t_abs < best[0]:
                best = (t_abs, (hit[0], hit[1]))
    return best[1] if best else None


# ---------------------------------------------------------------- text engines

class Unavailable(Exception):
    pass


class FontToolsEngine:
    """Advance-width measurement with real font metrics and per-glyph fallback."""
    name = "fonttools"

    FALLBACK_FAMILIES = ["Arial", "DejaVu Sans", "Liberation Sans", "Microsoft YaHei", "Noto Sans SC",
                         "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB",
                         "Source Han Sans SC", "SimHei", "WenQuanYi Micro Hei"]
    FONT_DIRS = [r"C:\Windows\Fonts", "/Library/Fonts", "/System/Library/Fonts",
                 "/usr/share/fonts", "/usr/local/share/fonts",
                 str(Path.home() / ".fonts"), str(Path.home() / ".local/share/fonts")]

    def __init__(self):
        try:
            from fontTools.ttLib import TTFont
        except ImportError as exc:
            raise Unavailable("fontTools is not installed") from exc
        self._ttfont = TTFont
        try:
            from matplotlib import font_manager
            self._fm = font_manager
            import logging
            logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
        except ImportError:
            self._fm = None
        self.cache = {}
        self.font_paths = []
        self.fonts_used = []
        self.unresolved = []
        self.substituted = []
        self.missing_glyphs = 0

    def _path_for(self, family, weight, style):
        if family in ("sans-serif", "serif", "monospace"):
            generic_map = {"sans-serif": "DejaVu Sans", "serif": "DejaVu Serif", "monospace": "DejaVu Sans Mono"}
            family = generic_map.get(family, family)
        if self._fm is not None:
            try:
                from matplotlib.font_manager import FontProperties, findfont
                w = weight.lower()
                props = FontProperties(family=[family], weight=w, style="italic" if style == "italic" else "normal")
                return findfont(props, fallback_to_default=False)
            except Exception:
                pass
        # direct file-name lookup (portable across fontconfig differences)
        low = family.lower()
        names = []
        if low in ("arial", "helvetica", "liberation sans", "dejavu sans"):
            names = ["arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "LiberationSans.ttf"]
        elif "cjk" in low or "yahei" in low or "noto sans sc" in low or "source han" in low:
            names = ["msyh.ttc", "NotoSansSC-VF.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf", "wqy-microhei.ttc"]
        for name in names:
            for directory in self.FONT_DIRS:
                candidate = Path(directory) / name
                if candidate.is_file():
                    return str(candidate)
                # Debian/Ubuntu truetype subdirs
                for sub in ("truetype/dejavu", "truetype/liberation", "truetype/liberation2", "opentype/noto", "truetype/wqy"):
                    cand2 = Path(directory) / sub / name
                    if cand2.is_file():
                        return str(cand2)
        return None

    def _load(self, path):
        if path not in self.cache:
            try:
                font = self._ttfont(path, fontNumber=0, lazy=True)
            except Exception:
                font = self._ttfont(path, lazy=True)
            cmap = font.getBestCmap() or {}
            hmtx = font["hmtx"]
            upem = font["head"].unitsPerEm
            os2 = font["OS/2"] if "OS/2" in font else None
            hhea = font["hhea"]
            if os2 is not None and os2.sTypoAscender > 0 and os2.sTypoDescender < 0 and \
                    (os2.sTypoAscender - os2.sTypoDescender) >= upem * 0.9:
                ascent, descent = os2.sTypoAscender, os2.sTypoDescender
            else:
                ascent, descent = hhea.ascent, hhea.descent
            notdef_adv = hmtx[".notdef"][0] if ".notdef" in hmtx.metrics else upem * 0.6
            self.cache[path] = (cmap, hmtx, upem, ascent, descent, notdef_adv)
        return self.cache[path]

    def measure(self, text, families, size, weight, style):
        paths = []
        families = list(families) or ["sans-serif"]
        for index, family in enumerate(families + self.FALLBACK_FAMILIES):
            path = self._path_for(family, weight, style)
            if path and path not in paths:
                paths.append(path)
            elif not path and index == 0 and families[0] not in ("sans-serif", "serif", "monospace"):
                if families[0] not in self.unresolved:
                    self.unresolved.append(families[0])
        if not paths:
            if self._fm is not None:
                paths.append(self._fm.findfont())
            else:
                raise Unavailable("no font file could be resolved")
        width = 0.0
        missing = 0
        primary = paths[0]
        for char in text:
            code = ord(char)
            resolved = None
            for path in paths:
                cmap, hmtx, upem, _, _, _ = self._load(path)
                glyph = cmap.get(code)
                if glyph is not None:
                    width += hmtx[glyph][0] * size / upem
                    if path not in self.font_paths:
                        self.font_paths.append(path)
                        self.fonts_used.append(Path(path).name)
                    if path != primary:
                        self.substituted.append(char)
                    resolved = glyph
                    break
            if resolved is None:
                missing += 1
                # Missing glyph advance estimate: CJK/fullwidth are square (1 em), other glyphs use .notdef.
                if code >= 0x2E80 or 0xFF00 <= code <= 0xFFEF:
                    width += 1.0 * size
                else:
                    _, _, upem, _, _, notdef_adv = self._load(primary)
                    width += (notdef_adv / upem or 0.6) * size
        self.missing_glyphs += missing
        cmap, hmtx, upem, ascent, descent, _ = self._load(primary)
        return {"width": width, "ascent": ascent * size / upem, "descent": -descent * size / upem,
                "missing": missing}

    def summary(self):
        return {"fonts": self.fonts_used, "substituted_glyphs": "".join(sorted(set(self.substituted)))[:40],
                "missing_glyphs": self.missing_glyphs, "unresolved_families": self.unresolved}


class ApproxEngine:
    """Character-class estimate. Always reported as incomplete."""
    name = "approximate"
    NARROW = set("iljtfrI.,:;'!|()[]/\\ ")
    WIDE = set("mwMW@")

    def __init__(self):
        self.fonts_used = []
        self.substituted = []
        self.unresolved = []
        self.missing_glyphs = 0

    def measure(self, text, families, size, weight, style):
        width = 0.0
        for char in text:
            code = ord(char)
            if char in self.NARROW:
                factor = 0.3
            elif char in self.WIDE:
                factor = 0.85
            elif 0x2E80 <= code <= 0x9FFF or 0xAC00 <= code <= 0xD7AF or 0xF900 <= code <= 0xFAFF or code > 0xFF00:
                factor = 1.0
            elif char.isupper():
                factor = 0.68
            else:
                factor = 0.56
            width += factor * size
        return {"width": width, "ascent": 0.76 * size, "descent": 0.24 * size, "missing": 0}

    def summary(self):
        return {"fonts": [], "substituted_glyphs": "", "missing_glyphs": 0, "unresolved_families": []}


def viewport_map(x, y, w, h, vb, par="xMidYMid meet"):
    """SVG preserveAspectRatio mapping from viewBox vb=(vx,vy,vw,vh) into viewport (x,y,w,h)."""
    vx, vy, vw, vh = vb
    p = (par or "xMidYMid meet").strip()
    if p == "none":
        sx, sy = w / vw, h / vh
        tx, ty = x - vx * sx, y - vy * sy
        return (sx, 0.0, 0.0, sy, tx, ty)
    parts = p.split()
    align = parts[0]
    mode = parts[1] if len(parts) > 1 else "meet"
    if align not in ("xMinYMin", "xMidYMin", "xMaxYMin", "xMinYMid", "xMidYMid", "xMaxYMid", "xMinYMax", "xMidYMax", "xMaxYMax") or mode not in ("meet", "slice"):
        return None
    s = min(w / vw, h / vh) if mode == "meet" else max(w / vw, h / vh)
    ox = 0.0 if align.startswith("xMin") else (0.5 * (w - vw * s) if align.startswith("xMid") else (w - vw * s))
    oy = 0.0 if "YMin" in align else (0.5 * (h - vh * s) if "YMid" in align else (h - vh * s))
    return (s, 0.0, 0.0, s, x + ox - vx * s, y + oy - vy * s)


class InkscapeEngine:
    """Rendered bounding boxes from `inkscape --query-all`, mapped back via full inverse page matrix."""
    name = "inkscape"

    def __init__(self, executable, units, fallback):
        self.executable = executable
        self.units = units
        self.fallback = fallback
        self.boxes = {}          # original id -> root user-space box (for rendered(id) compatibility)
        self.el_boxes = {}       # element object -> root user-space box
        self.calibration = None
        self.inverse_page = None  # page CSS px -> root user units matrix tuple
        self.fonts_used = []
        self.substituted = []
        self.unresolved = []
        self.missing_glyphs = 0
        self.ok = False

    def _query(self, svg_path):
        proc = subprocess.run([self.executable, str(svg_path), "--query-all"],
                              capture_output=True, text=True, timeout=120)
        boxes = {}
        for line in proc.stdout.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 5:
                try:
                    boxes[parts[0]] = tuple(float(v) for v in parts[1:])
                except ValueError:
                    continue
        return boxes

    @staticmethod
    def _forward_for(u):
        """Matrix tuple mapping root user units -> page CSS px (preserveAspectRatio honoured)."""
        w_px = u.width_mm / PX_MM
        h_px = u.height_mm / PX_MM
        vb = u.viewbox or (u.canvas[0], u.canvas[1], u.canvas[2] - u.canvas[0], u.canvas[3] - u.canvas[1])
        return viewport_map(0.0, 0.0, w_px, h_px, vb, getattr(u, "preserve_aspect_ratio", "xMidYMid meet"))

    def calibrate(self):
        """Query a non-zero-origin viewBox with a translated rect and confirm page->user mapping.

        `--query-all` reports (x, y, width, height) in page CSS px; the expectation is
        built in the same format via the full forward page matrix (viewBox origin and
        letterbox included), so a wrong inverse mapping cannot pass by accident.
        """
        u_cal = Units(ET.fromstring(f'<svg xmlns="{SVG_NS}" width="100mm" height="40mm" viewBox="100 50 400 160"/>'))
        fwd = self._forward_for(u_cal)
        x0_px, y0_px = apply(fwd, 10, 20)          # rect corner after translate(10 20)
        x1_px, y1_px = apply(fwd, 60, 40)
        exp_box = (x0_px, y0_px, x1_px - x0_px, y1_px - y0_px)  # (x, y, w, h) like --query-all
        with tempfile.TemporaryDirectory() as tmp:
            cal = Path(tmp) / "cal.svg"
            cal.write_text(f'<svg xmlns="{SVG_NS}" width="100mm" height="40mm" viewBox="100 50 400 160">'
                           '<rect id="cal" transform="translate(10 20)" x="0" y="0" width="50" height="20" fill="#000"/></svg>', encoding="utf-8")
            boxes = self._query(cal)
        measured = boxes.get("cal")
        ok = bool(measured) and all(abs(m - e) <= 0.5 for m, e in zip(measured, exp_box))
        self.calibration = {"format": "x_y_w_h_page_px", "expected_px": [round(v, 4) for v in exp_box],
                            "measured_px": [round(v, 4) for v in measured] if measured else None,
                            "pass": bool(ok)}
        return bool(ok)

    def load(self, svg_path, root=None):
        """Query rendered boxes; assigns temporary unique ids on <text> for complete 1:1 mapping."""
        fwd_page = self._forward_for(self.units)
        self.inverse_page = invert_matrix(fwd_page)
        if self.inverse_page is None:
            self.ok = False
            return False
        self.boxes = {}
        self._by_element = {}
        orig_texts = [e for e in root.iter() if local(e.tag) == "text"] if root is not None else []
        dup_orig = {k for k, v in Counter(e.get("id") for e in orig_texts if e.get("id")).items() if v > 1}
        tmp_path = None
        try:
            if root is not None:
                tmp_root = copy.deepcopy(root)
                tmp_texts = [e for e in tmp_root.iter() if local(e.tag) == "text"]
                for i, t_el in enumerate(tmp_texts):
                    t_el.set("id", f"__qa_text_{i}")
                with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False, encoding="utf-8") as fh:
                    tmp_path = Path(fh.name)
                tmp_path.write_text(ET.tostring(tmp_root, encoding="unicode"), encoding="utf-8")
                raw_boxes = self._query(tmp_path)
            else:
                raw_boxes = self._query(svg_path)
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
        for i, o_el in enumerate(orig_texts):
            raw = raw_boxes.get(f"__qa_text_{i}")
            if raw is not None:
                mapped = self._px_box_to_user(raw)
                self._by_element[id(o_el)] = mapped
                oid = o_el.get("id")
                if oid and oid not in dup_orig:
                    self.boxes[oid] = mapped
        self.ok = True
        return True

    def _px_box_to_user(self, box):
        x, y, w, h = box
        pts = [apply(self.inverse_page, x, y), apply(self.inverse_page, x + w, y),
               apply(self.inverse_page, x, y + h), apply(self.inverse_page, x + w, y + h)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def rendered(self, element_id):
        return self.boxes.get(element_id)

    def box_for(self, el):
        return getattr(self, "_by_element", {}).get(id(el))

    def measure(self, text, families, size, weight, style):
        m = self.fallback.measure(text, families, size, weight, style)
        self.fonts_used = self.fallback.fonts_used
        self.substituted = self.fallback.substituted
        self.unresolved = self.fallback.unresolved
        self.missing_glyphs = self.fallback.missing_glyphs
        return m

    def summary(self):
        return {"calibration": self.calibration, "fonts": self.fonts_used,
                "substituted_glyphs": "".join(sorted(set(self.substituted)))[:40],
                "missing_glyphs": self.missing_glyphs, "unresolved_families": self.unresolved,
                "note": "rendered text ink boxes mapped via full inverse page matrix (viewBox origin and letterbox honoured)"}


def find_inkscape():
    found = shutil.which("inkscape")
    if found:
        return found
    candidates = [r"C:\Program Files\Inkscape\bin\inkscape.exe",
                  r"C:\Program Files (x86)\Inkscape\bin\inkscape.exe",
                  "/Applications/Inkscape.app/Contents/MacOS/inkscape",
                  "/usr/bin/inkscape", "/usr/local/bin/inkscape", "/opt/homebrew/bin/inkscape"]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None

# ---------------------------------------------------------------- document walk

class Units:
    """Root user space and physical millimetre mapping. viewBox=(vx,vy,vw,vh) != canvas bounds."""

    def __init__(self, root):
        self.viewbox = parse_viewbox(root.get("viewBox", ""))
        self.preserve_aspect_ratio = root.get("preserveAspectRatio", "xMidYMid meet")
        width = parse_length(root.get("width"))
        height = parse_length(root.get("height"))
        self.has_physical_size = width is not None and height is not None
        if self.viewbox is None:
            w = width if width is not None else 400.0
            h = height if height is not None else 300.0
            self.canvas = (0.0, 0.0, w, h)  # (x0, y0, x1, y1) in user units
            self.mm_per_unit = (PX_MM, PX_MM)
            self.width_mm = w * PX_MM
            self.height_mm = h * PX_MM
        else:
            vx, vy, vw, vh = self.viewbox
            w_mm = width * PX_MM if width else vw * PX_MM
            h_mm = height * PX_MM if height else vh * PX_MM
            self.canvas = (vx, vy, vx + vw, vy + vh)
            self.mm_per_unit = (w_mm / vw, h_mm / vh)
            self.width_mm = w_mm
            self.height_mm = h_mm

    def to_mm(self, box):
        vx, vy = self.canvas[0], self.canvas[1]
        sx, sy = self.mm_per_unit
        return [(box[0] - vx) * sx, (box[1] - vy) * sy, (box[2] - vx) * sx, (box[3] - vy) * sy]

    def point_mm(self, x, y):
        sx, sy = self.mm_per_unit
        return [round((x - self.canvas[0]) * sx, 3), round((y - self.canvas[1]) * sy, 3)]

    def point_mm_exact(self, x, y):
        sx, sy = self.mm_per_unit
        return ((x - self.canvas[0]) * sx, (y - self.canvas[1]) * sy)


class Document:
    def __init__(self, root, engine):
        self.root = root
        self.engine = engine
        self.units = Units(root)
        self.objects = []
        self.groups = {}
        self.dup_ids = []
        self.all_ids = set()
        self.url_refs = []
        self.scripts = []
        self.external = []
        self.images = []
        self.text_count = 0
        self.counter = 0
        self.use_count = 0
        self.clip_paths = {}
        self.matrices = {}
        self.ignores = {}
        self.parents = {child: parent for parent in root.iter() for child in parent}
        self.unsupported = []       # unsupported/unmeasured features: reported, auto-fix disabled for them
        self.ignored_objects = []   # objects subject to data-qa-ignore (local or inherited), with origin
        self._label_cache = {}
        self.container_viewports = {}  # nested <svg> element -> viewport rect in root user units
        for el in root.iter():
            tag = local(el.tag)
            ident = el.attrib.get("id")
            if ident:
                if ident in self.all_ids:
                    self.dup_ids.append(ident)
                else:
                    self.all_ids.add(ident)
                    self.groups[ident] = el
            if tag == "clipPath" and ident:
                self.clip_paths[ident] = el
            if tag == "script":
                self.scripts.append(ident or "script")
            if tag == "use":
                self.use_count += 1
            for key, value in el.attrib.items():
                kl = key.split("}")[-1]
                if kl == "href":
                    if value.startswith("#"):
                        self.url_refs.append((el, value[1:], key))
                    elif value and not value.startswith("data:"):
                        self.external.append((el, value, key))
                for ref in URL_RE.findall(value):
                    self.url_refs.append((el, ref, key))
        self.walk(root, IDENTITY, {}, [], None, is_root=True)

    def label(self, el):
        if el in self._label_cache:
            return self._label_cache[el]
        ident = el.attrib.get("id")
        if ident:
            self._label_cache[el] = ident
            return ident
        self.counter += 1
        base = f"{local(el.tag)}#{self.counter}"
        while base in self.all_ids or base in self._label_cache.values():
            self.counter += 1
            base = f"{local(el.tag)}#{self.counter}"
        self._label_cache[el] = base
        return base

    def object_label(self, el):
        for o in self.objects:
            if o["el"] is el:
                return o["id"]
        ident = el.attrib.get("id") if el is not None else None
        return ident or (local(el.tag) if el is not None else "?")

    def record_unsupported(self, feature, detail, el):
        self.unsupported.append({"feature": feature, "detail": detail, "id": self.label(el)})

    def resolve_clip(self, el, matrix, inherited, elem_local_box=None):
        clips = list(inherited)
        ref = URL_RE.findall(el.attrib.get("clip-path", "") or "")
        if not ref:
            return clips
        clip = self.clip_paths.get(ref[0])
        if clip is None:
            return clips
        units_mode = clip.attrib.get("clipPathUnits", "userSpaceOnUse")
        if units_mode not in ("userSpaceOnUse", "objectBoundingBox"):
            self.record_unsupported("clipPathUnits", f"unsupported clipPathUnits={units_mode}; clip not applied in model", el)
            return clips
        clip_transform = parse_transform(clip.attrib.get("transform"))
        boxes = []

        def collect_clip_shape(node, local_matrix):
            tag = local(node.tag)
            if tag in NON_RENDERED:
                return
            m = compose(local_matrix, parse_transform(node.attrib.get("transform")))
            if tag in SHAPES:
                box = shape_bbox(tag, node.attrib)
                if box:
                    if units_mode == "objectBoundingBox":
                        if elem_local_box is None:
                            self.record_unsupported("clipPathUnits", "objectBoundingBox clip on non-shape container not modelled", el)
                            return
                        ex0, ey0, ex1, ey1 = elem_local_box
                        box = (ex0 + box[0] * (ex1 - ex0), ey0 + box[1] * (ey1 - ey0),
                               ex0 + box[2] * (ex1 - ex0), ey0 + box[3] * (ey1 - ey0))
                    full_m = m if units_mode == "userSpaceOnUse" else compose(m, compose(matrix, IDENTITY))
                    if units_mode == "objectBoundingBox":
                        # box is already in element local units; apply element's own matrix
                        boxes.append(transform_bbox(matrix, box))
                    else:
                        boxes.append(transform_bbox(compose(matrix, compose(clip_transform, m)), box))
                return
            if tag == "use":
                self.record_unsupported("clipPath use", "<use> inside clipPath not modelled; clip skipped", el)
                return
            for ch in node:
                collect_clip_shape(ch, m)

        base_m = IDENTITY if units_mode == "userSpaceOnUse" else matrix
        for child in clip:
            if local(child.tag) == "g":
                g_m = compose(parse_transform(clip.attrib.get("transform")), parse_transform(child.attrib.get("transform")))
                for sub in child:
                    tag = local(sub.tag)
                    if tag in SHAPES:
                        box = shape_bbox(tag, sub.attrib)
                        if box:
                            m_sub = compose(g_m, parse_transform(sub.attrib.get("transform")))
                            boxes.append(transform_bbox(compose(matrix, m_sub) if units_mode == "userSpaceOnUse" else matrix, box))
            else:
                tag = local(child.tag)
                if tag in SHAPES:
                    box = shape_bbox(tag, child.attrib)
                    if box:
                        if units_mode == "objectBoundingBox":
                            if elem_local_box is None:
                                self.record_unsupported("clipPathUnits", "objectBoundingBox clip on non-shape container not modelled", el)
                                continue
                            ex0, ey0, ex1, ey1 = elem_local_box
                            box = (ex0 + box[0] * (ex1 - ex0), ey0 + box[1] * (ey1 - ey0),
                                   ex0 + box[2] * (ex1 - ex0), ey0 + box[3] * (ey1 - ey0))
                            m_c = compose(matrix, compose(clip_transform, parse_transform(child.attrib.get("transform"))))
                        else:
                            m_c = compose(matrix, compose(clip_transform, parse_transform(child.attrib.get("transform"))))
                        boxes.append(transform_bbox(m_c, box))
                elif tag == "use":
                    self.record_unsupported("clipPath use", "<use> inside clipPath not modelled; clip skipped", el)
                else:
                    self.record_unsupported("clipPath child", f"unsupported clip child <{tag}>; clip partially modelled", el)
        if boxes:
            clips.append(union(boxes))
        return clips

    def walk(self, el, matrix, state, clips, ignore, is_root=False, ignore_origin=None):
        tag = local(el.tag)
        if tag in NON_RENDERED:
            return
        attrib = el.attrib
        style = dict(state)
        style.update(parse_style(attrib.get("style")))
        for key in INHERITED + ("display",):
            if key in attrib:
                style[key] = attrib[key]
        if style.get("display", "").strip() == "none" or style.get("visibility", "").strip() in ("hidden", "collapse"):
            return

        local_ignores = [c for c in (attrib.get("data-qa-ignore", "") or "").split()]
        inherited_ignores = list(ignore or [])
        merged_ignore = sorted(set(local_ignores) | set(inherited_ignores))
        next_origin = el if local_ignores else ignore_origin

        if is_root:
            self.units = Units(el)
            next_matrix = IDENTITY
            next_clips = list(clips)
            next_style = style
            if tag != "svg":
                self.record_unsupported("root", "root element is not <svg>", el)
        elif tag == "svg":
            # Nested viewport: clip rectangle is defined in the PARENT user space before viewBox mapping.
            pu_mm_x = max(1e-9, math.hypot(matrix[0], matrix[1]) * self.units.mm_per_unit[0])
            pu_mm_y = max(1e-9, math.hypot(matrix[2], matrix[3]) * self.units.mm_per_unit[1])
            root_vw = self.units.canvas[2] - self.units.canvas[0]
            root_vh = self.units.canvas[3] - self.units.canvas[1]
            x = parse_length(attrib.get("x"), pu_mm_x, root_vw)
            y = parse_length(attrib.get("y"), pu_mm_y, root_vh)
            w = parse_length(attrib.get("width"), pu_mm_x, root_vw)
            h = parse_length(attrib.get("height"), pu_mm_y, root_vh)
            x = x if x is not None else 0.0
            y = y if y is not None else 0.0
            w = w if w is not None else root_vw
            h = h if h is not None else root_vh
            vb = parse_viewbox(attrib.get("viewBox", "")) if attrib.get("viewBox") else None
            if w <= 0 or h <= 0:
                self.record_unsupported("nested viewport", f"non-positive nested viewport {w}x{h}", el)
                return
            viewport_box_parent = (x, y, x + w, y + h)
            clip_root = transform_bbox(matrix, viewport_box_parent)
            self.container_viewports[el] = clip_root
            next_clips = list(clips) + [clip_root]
            if vb:
                vb_m = viewport_map(x, y, w, h, vb, attrib.get("preserveAspectRatio", "xMidYMid meet"))
                if vb_m is None:
                    self.record_unsupported("preserveAspectRatio", f"unsupported value {attrib.get('preserveAspectRatio')!r}; uniform meet assumed", el)
                    vb_m = viewport_map(x, y, w, h, vb, "xMidYMid meet")
                m_vb = compose(matrix, vb_m)
                # transform attribute on nested <svg> (rare) applies in parent space before viewport placement
                next_matrix = compose(matrix, compose(parse_transform(attrib.get("transform")), vb_m)) if attrib.get("transform") else m_vb
            else:
                next_matrix = compose(matrix, compose(parse_transform(attrib.get("transform")), (1, 0, 0, 1, x, y)))
            next_clips = self.resolve_clip(el, next_matrix, next_clips, (0.0, 0.0, w, h))
            next_style = style
        else:
            next_matrix = compose(matrix, parse_transform(attrib.get("transform")))
            next_clips = self.resolve_clip(el, next_matrix, clips, shape_bbox(tag, attrib) if tag in SHAPES else None)
            next_style = style

        self.matrices[el] = next_matrix
        self.ignores[el] = merged_ignore

        if tag == "text":
            self.add_text(el, next_matrix, next_style, next_clips, merged_ignore, inherited_ignores, local_ignores, ignore_origin if not local_ignores else el)
            return
        if tag in SHAPES:
            box = shape_bbox(tag, attrib)
            if box:
                final = transform_bbox(next_matrix, box)
                st_fill = next_style.get("fill", attrib.get("fill", "black"))
                has_fill = st_fill not in ("none", None)
                outline, closed = shape_outline_local(tag, attrib)
                obj = {"kind": "shape", "tag": tag, "el": el, "id": self.label(el),
                       "local": box, "box": final, "matrix": next_matrix, "clips": next_clips,
                       "ignore": merged_ignore, "inherited_ignore": inherited_ignores,
                       "style": next_style, "closed": closed, "has_fill": has_fill}
                self.objects.append(obj)
                self._record_ignore(obj, local_ignores, inherited_ignores, ignore_origin)
            elif tag == "path" and attrib.get("d"):
                self.record_unsupported("path_bbox", "path data could not be parsed; geometry unmeasured", el)
            return
        if tag == "image":
            self.images.append(el)
            return

        for child in el:
            self.walk(child, next_matrix, next_style, next_clips, merged_ignore, is_root=False, ignore_origin=(el if local_ignores else ignore_origin))

    def _record_ignore(self, obj, local_ignores, inherited_ignores, origin_el):
        if not obj["ignore"]:
            return
        self.ignored_objects.append({
            "id": obj["id"], "codes": list(obj["ignore"]),
            "local_codes": list(local_ignores), "inherited_codes": list(inherited_ignores),
            "origin_id": self.object_label(origin_el) if origin_el is not None else obj["id"],
            "reason": obj["el"].attrib.get("data-qa-ignore", "") if local_ignores else "inherited from ancestor data-qa-ignore",
        })

    @staticmethod
    def _first_num(value, mm_per_unit=PX_MM, parent_size=None):
        if not value:
            return None
        first = re.split(r"[,\s]+", str(value).strip())[0]
        return parse_length(first, mm_per_unit, parent_size)

    def _segments(self, el, base_style):
        """Flatten <text>/<tspan> text, tails and styles in document order into measured segments."""
        sx = self.units.mm_per_unit[0]
        sy = self.units.mm_per_unit[1]
        segments = []
        flags = {"multi_pos": False, "unsupported_child": False}

        def style_for(node, parent_st, parent_size):
            st = dict(parent_st)
            st.update(parse_style(node.attrib.get("style")))
            for key in INHERITED + ("baseline-shift",):
                if key in node.attrib:
                    st[key] = node.attrib[key]
            sz = parse_length(st.get("font-size", ""), sx, parent_size)
            size = sz if sz else parent_size
            st["_size"] = size
            return st

        def make_seg(st, text, node, has_x, has_y):
            size = st["_size"]
            x_raw, y_raw = node.attrib.get("x") if has_x else None, node.attrib.get("y") if has_y else None
            if x_raw and len(re.split(r"[,\s]+", x_raw.strip())) > 1:
                flags["multi_pos"] = True
            if y_raw and len(re.split(r"[,\s]+", y_raw.strip())) > 1:
                flags["multi_pos"] = True
            dx = self._first_num(node.attrib.get("dx"), sx, size) or 0.0
            dy = self._first_num(node.attrib.get("dy"), sy, size) or 0.0
            bs = st.get("baseline-shift", "")
            boff = 0.0
            if bs and bs != "baseline":
                if bs == "super":
                    boff = -0.35 * size
                elif bs == "sub":
                    boff = 0.2 * size
                else:
                    val = parse_length(bs, sx, size)
                    if val is not None:
                        boff = -val
            families = [f.strip().strip("'\"") for f in re.split(r",", st.get("font-family", "sans-serif")) if f.strip()]
            segments.append({
                "text": text, "x": self._first_num(x_raw, sx, size) if has_x else None,
                "y": self._first_num(y_raw, sy, size) if has_y else None,
                "dx": dx, "dy": dy, "boff": boff,
                "size": size, "anchor": (st.get("text-anchor") or "start").strip(),
                "families": families, "weight": st.get("font-weight", "normal"),
                "style": st.get("font-style", "normal"),
                "spacing": parse_length(st.get("letter-spacing", ""), sx, size) or 0.0,
            })

        def emit(node, parent_st, parent_size, is_root_node=False):
            st = style_for(node, parent_st, parent_size)
            has_x = "x" in node.attrib
            has_y = "y" in node.attrib
            if node.text:
                make_seg(st, node.text, node, has_x, has_y)
            for child in node:
                ctag = local(child.tag)
                if ctag == "tspan":
                    emit(child, st, st["_size"], False)
                else:
                    flags["unsupported_child"] = True
                    self.record_unsupported("text child", f"unsupported child <{ctag}> inside <text>; text position approximate", el)
                    if "".join(child.itertext()):
                        make_seg(st, "".join(child.itertext()), child, False, False)
                if child.tail:
                    make_seg(st, child.tail, el, False, False)

        root_style = style_for(el, base_style, parse_length(base_style.get("font-size", "16"), sx, 16.0) or 16.0)
        emit(el, base_style, parse_length(base_style.get("font-size", "16"), sx, 16.0) or 16.0, True)
        return segments, flags, root_style

    def add_text(self, el, matrix, style, clips, ignore, inherited_ignores, local_ignores, origin_el):
        segments, flags, root_style = self._segments(el, style)
        segments = [s for s in segments if s["text"]]
        if not segments:
            return
        sx, sy = self.units.mm_per_unit
        root_x = self._first_num(el.attrib.get("x"), sx)
        root_y = self._first_num(el.attrib.get("y"), sy)

        # Group into anchor chunks: a chunk starts at first run or a run with explicit x.
        chunks = []
        for seg in segments:
            if not chunks or seg["x"] is not None:
                chunks.append([seg])
            else:
                chunks[-1].append(seg)

        boxes = []
        full_text = ""
        missing = 0
        cursor_after = root_x if root_x is not None else 0.0
        base_after = root_y if root_y is not None else 0.0
        min_pt, max_pt = None, None
        sy_scale = math.hypot(matrix[2], matrix[3])

        for ci, chunk in enumerate(chunks):
            first = chunk[0]
            chunk_x = first["x"] if first["x"] is not None else (root_x if (ci == 0 and root_x is not None) else cursor_after)
            chunk_base = first["y"] if first["y"] is not None else (root_y if (ci == 0 and root_y is not None) else base_after)
            anchor = first["anchor"]

            # Lay out relative positions inside the chunk first, then apply one anchor offset to the whole chunk.
            rel_cursor = 0.0
            rel_base = 0.0
            placements = []
            for ri, seg in enumerate(chunk):
                text = seg["text"]
                metrics = self.engine.measure(text, seg["families"], seg["size"], seg["weight"], seg["style"])
                missing += metrics["missing"]
                width = metrics["width"] + seg["spacing"] * max(len(text) - 1, 0)
                rel_cursor += seg["dx"]
                if ri > 0:
                    rel_base += seg["dy"]
                elif seg["dy"]:
                    rel_base += seg["dy"]
                x0 = rel_cursor
                rel_cursor += width
                placements.append((x0, rel_base, width, seg, metrics))
            total_w = rel_cursor
            if anchor in ("middle", "center"):
                anchor_off = chunk_x - total_w / 2.0
            elif anchor == "end":
                anchor_off = chunk_x - total_w
            else:
                anchor_off = chunk_x
            for x0, b_rel, width, seg, metrics in placements:
                bx0 = anchor_off + x0
                bl = chunk_base + b_rel + seg["boff"]
                boxes.append((bx0, bl - metrics["ascent"], bx0 + width, bl + metrics["descent"]))
                pt = seg["size"] * sy_scale * sy * 72.0 / 25.4
                min_pt = pt if min_pt is None else min(min_pt, pt)
                max_pt = pt if max_pt is None else max(max_pt, pt)
            full_text += "".join(seg["text"] for seg in chunk)
            cursor_after = chunk_x + total_w
            base_after = chunk_base + (chunk[-1]["dy"] if chunk[-1]["dy"] else 0.0)

        if not full_text.strip() or not boxes:
            return
        self.text_count += 1
        local_box = union(boxes)
        rendered = None
        orig_id = el.attrib.get("id")
        if hasattr(self.engine, "box_for"):
            if not (orig_id and orig_id in self.dup_ids):
                rendered = self.engine.box_for(el)
        elif hasattr(self.engine, "rendered") and orig_id and orig_id not in self.dup_ids:
            rendered = self.engine.rendered(orig_id)
        final = rendered if rendered is not None else transform_bbox(matrix, local_box)
        obj = {"kind": "text", "tag": "text", "el": el, "id": self.label(el), "text": full_text,
               "local": local_box, "box": final, "matrix": matrix, "clips": clips,
               "ignore": ignore, "inherited_ignore": inherited_ignores, "style": style,
               "missing": missing, "rendered": rendered, "font_size": segments[0]["size"],
               "font_pt_min": min_pt, "font_pt_max": max_pt,
               "measured_incomplete": bool(flags["multi_pos"] or flags["unsupported_child"]),
               "incomplete_reason": "multiple x/y positions or unsupported text child" if (flags["multi_pos"] or flags["unsupported_child"]) else ""}
        self.objects.append(obj)
        self._record_ignore(obj, local_ignores, inherited_ignores, origin_el)

    def visible_box(self, obj):
        box = obj["box"]
        for clip in obj["clips"]:
            box = intersect(box, clip)
            if box is None:
                return None
        return box

    def subtree_box(self, el):
        """Final bbox of rendered descendants of el (excluding el itself if el is a container group)."""
        boxes = []
        for obj in self.objects:
            node = obj["el"]
            while node is not None:
                if node is el:
                    boxes.append(obj["box"])
                    break
                node = self.parents.get(node)
        return union(boxes)

    def independent_container_box(self, container, exclude_text_el=None):
        """Container frame box that does NOT grow by absorbing the tested text itself."""
        if container in self.container_viewports:
            return self.container_viewports[container]
        if local(container.tag) in SHAPES:
            by_el = {o["el"]: o for o in self.objects}
            o = by_el.get(container)
            return o["box"] if o else None
        by_el = {o["el"]: o for o in self.objects}
        # Prefer independent frame rects explicitly marked or named frame/border/background
        frame_candidates = []
        shape_boxes = []
        for o in self.objects:
            if o["kind"] != "shape" or o["el"] is exclude_text_el:
                continue
            node = o["el"]
            inside = False
            while node is not None:
                if node is container:
                    inside = True
                    break
                node = self.parents.get(node)
            if inside:
                shape_boxes.append(o["box"])
                if o["el"].attrib.get("data-panel-frame") or "frame" in (o["el"].attrib.get("id", "").lower()):
                    frame_candidates.append(o["box"])
        if frame_candidates:
            return union(frame_candidates)
        return union(shape_boxes)


# ---------------------------------------------------------------------- checks

def finding(code, ids, severity, message, **extra):
    out = {"code": code, "ids": [str(i) for i in ids], "severity": severity, "message": message}
    out.update(extra)
    return out


def mm_box(units, box):
    if box is None:
        return None
    b = units.to_mm(box)
    return {"x": round(b[0], 3), "y": round(b[1], 3), "w": round(b[2] - b[0], 3), "h": round(b[3] - b[1], 3)}


def is_deep_inside_target(doc, target, tip):
    """True when tip lies strictly inside the local shape interior (not on its edge)."""
    inv = invert_matrix(doc.matrices.get(target, IDENTITY))
    if inv is None:
        return False
    lx, ly = apply(inv, tip[0], tip[1])
    tag = local(target.tag)
    try:
        if tag == "circle":
            cx, cy, r = float(target.attrib.get("cx", 0)), float(target.attrib.get("cy", 0)), float(target.attrib.get("r", 0))
            return r > 0 and math.hypot(lx - cx, ly - cy) < r * 0.98
        if tag == "ellipse":
            cx, cy, rx, ry = float(target.attrib.get("cx", 0)), float(target.attrib.get("cy", 0)), float(target.attrib.get("rx", 0)), float(target.attrib.get("ry", 0))
            return rx > 0 and ry > 0 and math.hypot((lx - cx) / rx, (ly - cy) / ry) < 0.98
        if tag == "rect":
            x, y, w, h = (float(target.attrib.get(k, 0)) for k in ("x", "y", "width", "height"))
            return x + 1e-6 < lx < x + w - 1e-6 and y + 1e-6 < ly < y + h - 1e-6
    except ValueError:
        return False
    return False


def target_boundary_mm(doc, target):
    """Target outline in page millimetres + closed flag (None when unmeasurable)."""
    units = doc.units
    tmat = doc.matrices.get(target)
    if tmat is None:
        return None, True
    tag = local(target.tag)
    if tag in SHAPES:
        pts, closed = shape_outline_local(tag, target.attrib)
        if not pts:
            return None, closed
        mm_pts = []
        for px, py in pts:
            rx, ry = apply(tmat, px, py)
            mm_pts.append(units.point_mm_exact(rx, ry))
        return mm_pts, closed
    box = doc.subtree_box(target)
    if box is None:
        return None, True
    mbx = [units.point_mm_exact(box[0], box[1]), units.point_mm_exact(box[2], box[1]),
           units.point_mm_exact(box[2], box[3]), units.point_mm_exact(box[0], box[3]),
           units.point_mm_exact(box[0], box[1])]
    return mbx, True


def target_interior_contains(doc, target, tip_root):
    tag = local(target.tag)
    tmat = doc.matrices.get(target)
    if tag not in SHAPES or tmat is None:
        box = doc.subtree_box(target)
        return bool(box and box[0] < tip_root[0] < box[2] and box[1] < tip_root[1] < box[3])
    inv = invert_matrix(tmat)
    if inv is None:
        return False
    lx, ly = apply(inv, tip_root[0], tip_root[1])
    return point_in_polygon((lx, ly), shape_outline_local(tag, target.attrib)[0] or [])


def run_checks(doc, tolerance_mm, allow_raster, check_palette=False):
    units = doc.units
    tol = tolerance_mm / units.mm_per_unit[0]  # tolerance in root user units (x scale)
    findings = []
    texts = [o for o in doc.objects if o["kind"] == "text"]
    by_el = {o["el"]: o for o in doc.objects}

    # Structure checks
    if local(doc.root.tag) != "svg":
        findings.append(finding("invalid_root", [], "error", "Root element must be svg"))
    if units.viewbox is None:
        findings.append(finding("invalid_viewbox", [], "error", "A finite positive viewBox is required"))
    for ident in sorted(set(doc.dup_ids)):
        findings.append(finding("duplicate_id", [ident], "error",
                                f"Duplicate object id: {ident}. References and geometry checks use the first occurrence."))
    if doc.text_count == 0:
        findings.append(finding("no_text", [], "error", "No editable text objects found"))
    for el in doc.images:
        ident = el.attrib.get("id")
        if allow_raster:
            findings.append(finding("raster_image", [ident] if ident else [], "info",
                                    "Raster image object present (allowed by flag)"))
        else:
            findings.append(finding("raster_image", [ident] if ident else [], "error",
                                    "Raster image object found; review whether it is intended"))
    for ident in doc.scripts:
        findings.append(finding("script_element", [ident], "error", "Script element is not allowed in editable figures"))
    for el, value, key in doc.external:
        ident = el.attrib.get("id")
        findings.append(finding("external_link", [ident] if ident else [], "warning",
                                f"External reference in {key}: {value[:60]}"))
    for el, ref, key in doc.url_refs:
        if ref not in doc.all_ids:
            ident = el.attrib.get("id")
            findings.append(finding("unresolved_url_ref", [ident] if ident else [], "warning",
                                    f"{key} references missing id '{ref}'", missing_id=ref))

    # Unsupported / unmodelled features are reported explicitly and disable dependent auto-fix.
    if doc.unsupported:
        feats = sorted({u["feature"] for u in doc.unsupported})
        findings.append(finding("unsupported_structure", [u["id"] for u in doc.unsupported][:12], "warning",
                                "Some structures could not be fully modelled (auto-fix disabled for affected objects): " + ", ".join(feats),
                                unsupported=doc.unsupported[:30]))
    if doc.ignored_objects:
        findings.append(finding("qa_ignores_active", [r["id"] for r in doc.ignored_objects][:20], "info",
                                f"{len(doc.ignored_objects)} object(s) exempt one or more checks via data-qa-ignore (see ignored_objects for origin and reason)."))

    # outside_canvas uses the unclipped text box (a clip must not hide a text that spills off the page).
    for a in texts:
        if "outside_canvas" in a["ignore"]:
            continue
        box = a["box"]
        cx0, cy0, cx1, cy1 = units.canvas
        dx0, dy0, dx1, dy1 = cx0 - box[0], cy0 - box[1], box[2] - cx1, box[3] - cy1
        if max(dx0, dy0, dx1, dy1) > tol:
            side = max((dx0, "left"), (dy0, "top"), (dx1, "right"), (dy1, "bottom"))[1]
            findings.append(finding("outside_canvas", [a["id"]], "error",
                                    f"Text '{a['text'][:30]}' extends beyond the {side} edge of the canvas",
                                    bbox_mm=mm_box(units, box),
                                    overflow_mm=round(max(dx0, dy0, dx1, dy1) * units.mm_per_unit[0], 3),
                                    suggestion="Move the text or its group inside the viewBox, or enlarge the canvas."))

    # Report partial or complete clipping of text by explicit clip paths / nested viewports.
    for a in texts:
        if "clipped_text" in a["ignore"] or "clipped_text" in a.get("inherited_ignore", []):
            continue
        if not a["clips"]:
            continue
        vis = doc.visible_box(a)
        raw = a["box"]
        raw_area = max(0.0, (raw[2] - raw[0]) * (raw[3] - raw[1]))
        vis_area = 0.0 if vis is None else max(0.0, (vis[2] - vis[0]) * (vis[3] - vis[1]))
        if raw_area > 0 and vis_area < raw_area - tol * 1e-6:
            lost_w_mm = max(0.0, raw[2] - raw[0] - (vis[2] - vis[0] if vis else 0.0)) * units.mm_per_unit[0]
            lost_h_mm = max(0.0, raw[3] - raw[1] - (vis[3] - vis[1] if vis else 0.0)) * units.mm_per_unit[1]
            if max(lost_w_mm, lost_h_mm) > tolerance_mm:
                findings.append(finding("clipped_text", [a["id"]], "warning",
                                        f"Text '{a['text'][:30]}' is partially or fully clipped by an ancestor clip/viewport",
                                        visible_bbox_mm=mm_box(units, vis), clipped_fraction=round(1.0 - vis_area / raw_area, 3)))

    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            if "text_overlap" in a["ignore"] or "text_overlap" in b["ignore"]:
                continue
            box = intersect(a["box"], b["box"])
            if box is None:
                continue
            ox, oy = box[2] - box[0], box[3] - box[1]
            if ox > tol and oy > tol:
                findings.append(finding("text_overlap", [a["id"], b["id"]], "error",
                                        f"Text '{a['text'][:20]}' overlaps '{b['text'][:20]}'",
                                        bbox_mm=mm_box(units, box),
                                        overlap_mm=[round(ox * units.mm_per_unit[0], 3), round(oy * units.mm_per_unit[1], 3)],
                                        suggestion="Increase spacing, wrap a label, or move the later label with data-qa-ignore for intentional overlap."))

    # Text vs closed filled icon/shape partial collisions (D3 marker covering label letters).
    shapes_for_collision = [
        o for o in doc.objects
        if o["kind"] == "shape" and o["closed"] and o.get("has_fill", True)
        and (o["tag"] in ("circle", "ellipse", "polygon") or (o["tag"] == "rect" and not o["el"].attrib.get("data-panel-frame")))
    ]
    for t in texts:
        if "shape_text_overlap" in t["ignore"]:
            continue
        tb = t["box"]
        for s in shapes_for_collision:
            if "shape_text_overlap" in s["ignore"] or s["el"] is t["el"]:
                continue
            container_id = t["el"].attrib.get("data-container")
            if container_id and (s["el"].get("id") == container_id or s["el"].get("data-panel-frame")):
                continue
            sb = s["box"]
            if contains_box(sb, tb, tol) or contains_box(tb, sb, tol):
                continue  # background / containment or tiny dot inside text area
            inter = intersect(sb, tb)
            if inter is None:
                continue
            ox_mm = (inter[2] - inter[0]) * units.mm_per_unit[0]
            oy_mm = (inter[3] - inter[1]) * units.mm_per_unit[1]
            if ox_mm > tolerance_mm and oy_mm > tolerance_mm:
                # also require the overlap to be a meaningful chunk of the text height (not a decorative baseline graze)
                th_mm = (tb[3] - tb[1]) * units.mm_per_unit[1]
                if th_mm > 0 and oy_mm >= 0.25 * th_mm:
                    findings.append(finding("shape_text_overlap", [s["id"], t["id"]], "warning",
                                            f"Filled shape '{s['id']}' partially overlaps text '{t['text'][:24]}'",
                                            overlap_mm=[round(ox_mm, 3), round(oy_mm, 3)],
                                            suggestion="Separate the icon and label into a horizontal row with reserved spacing."))

    # Overflow against an independent container frame (never absorbed from the text itself).
    for t in texts:
        container_id = t["el"].attrib.get("data-container")
        if not container_id or "overflow" in t["ignore"]:
            continue
        container = doc.groups.get(container_id)
        if container is None:
            findings.append(finding("missing_container", [t["id"]], "warning",
                                    f"data-container references missing id '{container_id}'"))
            continue
        cbox = doc.independent_container_box(container, exclude_text_el=t["el"])
        if cbox is None:
            findings.append(finding("container_unmeasurable", [t["id"], container_id], "warning",
                                    f"Container '{container_id}' has no measurable independent frame; cannot verify containment"))
            continue
        box = t["box"]
        over = (cbox[0] - box[0], cbox[1] - box[1], box[2] - cbox[2], box[3] - cbox[3])
        if max(over) > tol:
            side = max(zip(over, ("left", "top", "right", "bottom")))[1]
            findings.append(finding("overflow", [container_id, t["id"]], "error",
                                    f"Text '{t['text'][:20]}' exceeds container '{container_id}' on the {side}",
                                    bbox_mm=mm_box(units, box), container_mm=mm_box(units, cbox),
                                    exceed_mm=round(max(over) * units.mm_per_unit[0], 3),
                                    suggestion="Move or wrap the label inside the container; do not shrink all text."))

    # Arrows: groups or elements with data-target / data-tip / data-qa-arrow, plus legacy marker-end lines (info only).
    linked = []
    for el in doc.root.iter():
        if local(el.tag) in NON_RENDERED or el not in doc.matrices:
            continue
        if el.attrib.get("data-target") or el.attrib.get("data-tip") or el.attrib.get("data-qa-arrow") or doc.ignores.get(el) and "arrow_gap" in doc.ignores.get(el, []):
            linked.append(el)
    seen_labels = set()
    for el in linked:
        matrix = doc.matrices.get(el)
        label = el.attrib.get("id") or f"{local(el.tag)}#arrow"
        if label in seen_labels:
            continue
        seen_labels.add(label)
        ignore = doc.ignores.get(el, [])
        target_id = el.attrib.get("data-target")
        if not target_id:
            findings.append(finding("arrow_no_target", [label], "info",
                                    "Arrow group has no data-target; target-gap check skipped (manual review)."))
            continue
        target = doc.groups.get(target_id)
        if target is None:
            findings.append(finding("missing_target", [label], "warning",
                                    f"data-target references missing id '{target_id}'"))
            continue
        tip_local = None
        tip_attr = el.attrib.get("data-tip", "")
        if tip_attr:
            try:
                tx, ty = [float(v) for v in re.split(r"[,\s]+", tip_attr.strip()) if v][:2]
                tip_local = (tx, ty)
            except ValueError:
                tip_local = None
        tip_root = apply(matrix, *tip_local) if tip_local is not None else infer_tip_root(el, doc)
        if tip_root is None:
            findings.append(finding("arrow_unresolved", [label, target_id], "info",
                                    "Arrow tip could not be determined; add data-tip=\"x,y\" in the group's user space."))
            continue
        outline_mm, closed = target_boundary_mm(doc, target)
        tip_mm = units.point_mm_exact(*tip_root)
        gap_mm = point_polyline_dist(tip_mm, outline_mm, closed) if outline_mm else None
        if gap_mm is None:
            if "arrow_gap" not in ignore:
                findings.append(finding("arrow_unmeasured", [label, target_id], "warning",
                                        f"Target '{target_id}' boundary could not be measured; auto-fix disabled"))
            continue
        inside = target_interior_contains(doc, target, tip_root)
        if "arrow_gap" in ignore:
            continue
        if not inside and gap_mm > tolerance_mm:
            findings.append(finding("arrow_gap", [label, target_id], "error",
                                    f"Arrow tip is {gap_mm:.2f} mm away from the boundary of '{target_id}'",
                                    bbox_mm={"tip": units.point_mm(*tip_root), "target": mm_box(units, doc.subtree_box(target) or doc.objects[0]["box"])},
                                    gap_mm=round(gap_mm, 3),
                                    suggestion="Extend or reroute the connector so the tip touches the target edge; keep its meaning."))
        elif inside:
            deep = is_deep_inside_target(doc, target, tip_root) and gap_mm > tolerance_mm
            findings.append(finding("arrow_inside_target", [label, target_id], "warning" if deep else "info",
                                    f"Arrow tip lies inside target '{target_id}'" + (f" by {gap_mm:.2f} mm rather than on its edge" if deep else " (near edge)")))
    return findings


def infer_tip_root(el, doc):
    """Tip point in root user units from an arrowhead polygon or marker-end line (using element matrices)."""
    for sub in el.iter():
        if local(sub.tag) == "polygon" and sub in doc.matrices:
            try:
                nums = [float(v) for v in re.split(r"[,\s]+", sub.attrib.get("points", "").strip()) if v]
            except ValueError:
                continue
            pts = list(zip(nums[0::2], nums[1::2]))
            if len(pts) < 3:
                continue
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            tip_l = max(pts, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
            return apply(doc.matrices[sub], *tip_l)
    for sub in el.iter():
        if local(sub.tag) == "line" and sub.attrib.get("marker-end") and sub in doc.matrices:
            return apply(doc.matrices[sub], float(sub.attrib.get("x2", 0)), float(sub.attrib.get("y2", 0)))
    return None


def infer_tip(el, doc):
    """Backward-compatible helper: local tip when possible, else root-space tip from infer_tip_root."""
    root_tip = infer_tip_root(el, doc)
    if root_tip is None:
        return None
    inv = invert_matrix(doc.matrices.get(el, IDENTITY)) or IDENTITY
    return apply(inv, *root_tip)

# ------------------------------------------------------------------------ fix

TEXT_GEOMETRY_CODES = ("text_overlap", "outside_canvas", "overflow", "arrow_gap", "shape_text_overlap")
FIXABLE_CODES = ("text_overlap", "outside_canvas", "overflow", "arrow_gap")


def shift_attr(el, key, delta, index=0):
    values = re.split(r"\s+", (el.attrib.get(key) or "0").strip())
    try:
        nums = [float(v) for v in values if v]
    except ValueError:
        return False
    if not nums:
        nums = [0.0]
    while len(nums) <= index:
        nums.append(nums[-1])
    nums[index] += delta
    fmt = lambda v: f"{v:.4f}".rstrip("0").rstrip(".")
    el.set(key, " ".join(fmt(v) for v in nums))
    return True


def local_delta(matrix, dx, dy):
    """Convert a root-space shift into the element's own user space (full linear inverse)."""
    return linear_delta_inverse(matrix, dx, dy)


def _restore_attr(el, key, old_value):
    if old_value is None:
        el.attrib.pop(key, None)
    else:
        el.set(key, old_value)


def _is_locked(obj):
    v = (obj["el"].attrib.get("data-qa-lock") or "").strip().lower()
    return v in ("1", "true", "yes")


def _text_movable(obj):
    return (obj["kind"] == "text" and not _is_locked(obj) and len(list(obj["el"])) == 0
            and not obj.get("measured_incomplete")
            and not (obj.get("missing", 0) > 0 and not obj.get("rendered")))


def _shift_text_in_memory(obj, dx_root, dy_root):
    """Move a plain <text> by adjusting its own x/y (never touching ancestor transforms)."""
    el = obj["el"]
    delta_l = linear_delta_inverse(obj["matrix"], dx_root, dy_root)
    if delta_l is None:
        return None
    old_x, old_y = el.attrib.get("x"), el.attrib.get("y")
    old_box, old_local = tuple(obj["box"]), tuple(obj["local"])
    shift_attr(el, "x", delta_l[0])
    shift_attr(el, "y", delta_l[1])
    obj["box"] = (old_box[0] + dx_root, old_box[1] + dy_root, old_box[2] + dx_root, old_box[3] + dy_root)
    obj["local"] = (old_local[0] + delta_l[0], old_local[1] + delta_l[1], old_local[2] + delta_l[0], old_local[3] + delta_l[1])
    return lambda: (_restore_attr(el, "x", old_x), _restore_attr(el, "y", old_y),
                    obj.update(box=old_box, local=old_local))


def _box_inside_canvas(units, box, tol):
    c = units.canvas
    return box[0] >= c[0] - tol and box[1] >= c[1] - tol and box[2] <= c[2] + tol and box[3] <= c[3] + tol


def _overlaps_locked_shapes(doc, obj, new_box):
    for s in doc.objects:
        if s is obj or not _is_locked(s):
            continue
        inter = intersect(new_box, s["box"])
        if inter:
            tol = 0.6 / doc.units.mm_per_unit[0]
            if (inter[2] - inter[0]) > tol and (inter[3] - inter[1]) > tol:
                return True
    return False


def _try_move_text_candidate(doc, obj, dx, dy, tolerance_mm, base_error_sigs, extra_check):
    new_box = (obj["box"][0] + dx, obj["box"][1] + dy, obj["box"][2] + dx, obj["box"][3] + dy)
    if not _box_inside_canvas(doc.units, new_box, tolerance_mm / doc.units.mm_per_unit[0]):
        return False
    if _overlaps_locked_shapes(doc, obj, new_box):
        return False
    rollback = _shift_text_in_memory(obj, dx, dy)
    if rollback is None:
        return False
    after = run_checks(doc, tolerance_mm, True)
    after_sigs = {(f["code"], tuple(f["ids"])) for f in after if f["severity"] == "error"}
    new_errors = after_sigs - base_error_sigs
    if not new_errors and extra_check(after):
        return True
    rollback()
    return False


def move_into(doc, obj, canvas, margin, note, tolerance_mm=0.6, base_error_sigs=None):
    """Move a text inside the canvas via its own coordinates; never rewrite ancestor transforms."""
    el = obj["el"]
    if not _text_movable(obj):
        return {"applied": False, "reason": "text has tspan children, is locked, or is not safely measurable; edit manually"}
    if base_error_sigs is None:
        base_error_sigs = {(f["code"], tuple(f["ids"])) for f in run_checks(doc, tolerance_mm, True) if f["severity"] == "error"}
    box = obj["box"]
    dx = (canvas[2] - margin) - box[2] if box[2] > canvas[2] - margin else ((canvas[0] + margin) - box[0] if box[0] < canvas[0] + margin else 0.0)
    dy = (canvas[3] - margin) - box[3] if box[3] > canvas[3] - margin else ((canvas[1] + margin) - box[1] if box[1] < canvas[1] + margin else 0.0)
    label = obj["id"]
    candidates = [(dx, dy)]
    if dx:
        candidates.append((dx, 0.0))
    if dy:
        candidates.append((0.0, dy))
    tol_u = tolerance_mm / doc.units.mm_per_unit[0]
    for cdx, cdy in candidates:
        ok = _try_move_text_candidate(
            doc, obj, cdx, cdy, tolerance_mm, base_error_sigs,
            lambda _after: _box_inside_canvas(doc.units, obj["box"], tol_u) and
            not any(f["code"] == "outside_canvas" and label in f["ids"] for f in _after if f["severity"] == "error"),
        )
        if ok:
            return {"applied": True, "change": f"{note}: moved text '{label}' x/y by {cdx:.2f},{cdy:.2f} user units (group transforms preserved)"}
    return {"applied": False, "reason": f"{note}: no collision-free in-canvas move found; edit manually"}


def apply_fixes(doc, findings, tolerance_mm, complete=True):
    """Deterministic, transactional local fixes. Never removes content or rewrites non-pure group transforms."""
    units = doc.units
    tol = tolerance_mm / units.mm_per_unit[0]
    results = []
    snapshot = [f for f in findings if f["severity"] in ("error", "warning")]
    for f in snapshot:
        code, ids = f["code"], f["ids"]
        result = {"code": code, "ids": ids, "applied": False}
        results.append(result)
        if code not in FIXABLE_CODES:
            result["reason"] = "no automatic fix for this code"
            continue
        if not complete:
            result["reason"] = "measurement incomplete; auto-fix disabled for text-dependent geometry"
            continue
        by_id = {o["id"]: o for o in doc.objects}
        base_error_sigs = {(ff["code"], tuple(ff["ids"])) for ff in run_checks(doc, tolerance_mm, True) if ff["severity"] == "error"}

        if code == "text_overlap" and len(ids) == 2 and ids[0] in by_id and ids[1] in by_id:
            a, b = by_id[ids[0]], by_id[ids[1]]
            mover, other = (b, a) if _text_movable(b) else ((a, b) if _text_movable(a) else (None, None))
            if mover is None:
                result["reason"] = "one or both texts have tspan layout / locks / incomplete metrics; edit manually"
                continue
            gap = max(tol, 0.25 * (mover.get("font_size") or 16) * abs(mover["matrix"][0] or 1))
            mb = mover["box"]
            ob = other["box"]
            pair = {ids[0], ids[1]}
            if mover is b:
                cands = [((ob[2] + gap) - mb[0], 0.0), (0.0, (ob[3] + gap) - mb[1]), ((ob[0] - gap) - mb[2], 0.0)]
            else:
                cands = [((ob[0] - gap) - mb[2], 0.0), (0.0, (ob[3] + gap) - mb[1]), ((ob[2] + gap) - mb[0], 0.0)]
            applied = False
            for dx, dy in cands:
                if _try_move_text_candidate(doc, mover, dx, dy, tolerance_mm, base_error_sigs,
                                            lambda _a, p=pair: not any(ff["code"] == "text_overlap" and set(ff["ids"]) == p for ff in _a)):
                    result.update(applied=True, change=f"moved '{mover['id']}' by ({dx:.2f}, {dy:.2f}) user units to clear overlap; transforms unchanged")
                    applied = True
                    break
            if not applied:
                result["reason"] = "no collision-free local move found; edit manually"

        elif code == "outside_canvas" and ids and ids[0] in by_id:
            result.update(move_into(doc, by_id[ids[0]], units.canvas, tol, "outside_canvas", tolerance_mm, base_error_sigs))

        elif code == "overflow" and len(ids) == 2 and ids[1] in by_id:
            t = by_id[ids[1]]
            container = doc.groups.get(ids[0])
            if not _text_movable(t):
                result["reason"] = "text has tspan layout / lock / incomplete metrics; edit manually"
                continue
            cbox = doc.independent_container_box(container, exclude_text_el=t["el"]) if container is not None else None
            if cbox is None:
                result["reason"] = "independent container frame not measurable"
            elif (t["box"][2] - t["box"][0]) > (cbox[2] - cbox[0]) - 2 * tol or (t["box"][3] - t["box"][1]) > (cbox[3] - cbox[1]) - 2 * tol:
                result["reason"] = "label larger than container; wrap or shorten it instead of shrinking"
            else:
                dx = (cbox[2] - tol) - t["box"][2] if t["box"][2] > cbox[2] - tol else ((cbox[0] + tol) - t["box"][0] if t["box"][0] < cbox[0] + tol else 0.0)
                dy = (cbox[3] - tol) - t["box"][3] if t["box"][3] > cbox[3] - tol else ((cbox[1] + tol) - t["box"][1] if t["box"][1] < cbox[1] + tol else 0.0)
                ok = _try_move_text_candidate(
                    doc, t, dx, dy, tolerance_mm, base_error_sigs,
                    lambda _a, cid=ids[0], tid=ids[1]: not any(ff["code"] == "overflow" and ff["ids"] == [cid, tid] for ff in _a),
                )
                result.update(applied=ok, change=f"moved '{ids[1]}' into '{ids[0]}' without touching transforms" if ok else "no collision-free move inside container; edit manually")
                if not ok:
                    result.pop("change", None)
                    result["reason"] = "no collision-free move inside container; edit manually"

        elif code == "arrow_gap" and len(ids) == 2:
            link, target = doc.groups.get(ids[0]), doc.groups.get(ids[1])
            lmatrix = doc.matrices.get(link) if link is not None else None
            if link is None or lmatrix is None or target is None:
                result["reason"] = "link or target not found/measurable"
                continue
            # A4: refuse complex connectors (multi-line/polyline/path or child-level transforms) -> manual
            lines = [c for c in link.iter() if local(c.tag) == "line"]
            polys = [c for c in link.iter() if local(c.tag) == "polygon"]
            complex_children = [c for c in link.iter() if local(c.tag) in ("polyline", "path")]
            has_child_transform = any(c is not link and c.attrib.get("transform") for c in link.iter())
            if len(lines) != 1 or len(polys) > 1 or complex_children or has_child_transform:
                result["reason"] = "connector has multiple segments, extra shapes, or child transforms; edit manually"
                continue
            tip_attr = link.attrib.get("data-tip", "")
            try:
                tx, ty = [float(v) for v in re.split(r"[,\s]+", tip_attr.strip()) if v][:2] if tip_attr else (None, None)
            except ValueError:
                tx, ty = None, None
            line = lines[0]
            lx1, ly1 = float(line.attrib.get("x1", 0)), float(line.attrib.get("y1", 0))
            lx2, ly2 = float(line.attrib.get("x2", 0)), float(line.attrib.get("y2", 0))
            tip_root = apply(lmatrix, *( (tx, ty) if tx is not None else (lx2, ly2) ))
            origin_root = apply(lmatrix, lx1, ly1)
            # target outline in root user units
            tmat = doc.matrices.get(target)
            tpts, _closed = shape_outline_local(local(target.tag), target.attrib) if local(target.tag) in SHAPES else (None, True)
            if not tpts or tmat is None:
                box = doc.subtree_box(target)
                tpts_root = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]), (box[0], box[1])] if box else None
            else:
                tpts_root = [apply(tmat, px, py) for px, py in tpts]
            new_tip = ray_polyline_first_hit(origin_root, tip_root, tpts_root, closed=True, after_t=0.0) if tpts_root else None
            if new_tip is None:
                result["reason"] = "connector ray does not intersect target outline; reroute manually"
                continue
            dx_root, dy_root = new_tip[0] - tip_root[0], new_tip[1] - tip_root[1]
            if math.hypot(dx_root, dy_root) * units.mm_per_unit[0] < 1e-4:
                result["reason"] = "tip already on target boundary"
                continue
            delta_l = linear_delta_inverse(lmatrix, dx_root, dy_root)
            if delta_l is None:
                result["reason"] = "singular connector transform; edit manually"
                continue
            # Snapshot for rollback
            old_x2, old_y2 = line.attrib.get("x2"), line.attrib.get("y2")
            old_poly_pts = [p.attrib.get("points") for p in polys]
            old_tip_attr = link.attrib.get("data-tip")
            shift_attr(line, "x2", delta_l[0])
            shift_attr(line, "y2", delta_l[1])
            for p in polys:
                nums = [float(v) for v in re.split(r"[,\s]+", (p.attrib.get("points") or "").strip()) if v]
                if len(nums) >= 4:
                    xs = [v + delta_l[0] for v in nums[0::2]]
                    ys = [v + delta_l[1] for v in nums[1::2]]
                    p.set("points", " ".join(f"{x:.3f},{y:.3f}" for x, y in zip(xs, ys)))
            link.set("data-tip", f"{(tx if tx is not None else lx2) + delta_l[0]:.3f},{(ty if ty is not None else ly2) + delta_l[1]:.3f}")
            # Refresh matrices/boxes of link descendants by rebuilding Document geometry from same root
            rebuilt = Document(doc.root, doc.engine)
            after = run_checks(rebuilt, tolerance_mm, True)
            pair = [ids[0], ids[1]]
            ok = not any(ff["code"] == "arrow_gap" and ff["ids"] == pair for ff in after)
            after_sigs = {(ff["code"], tuple(ff["ids"])) for ff in after if ff["severity"] == "error"}
            if not ok or (after_sigs - base_error_sigs):
                _restore_attr(line, "x2", old_x2)
                _restore_attr(line, "y2", old_y2)
                for p, pts_s in zip(polys, old_poly_pts):
                    _restore_attr(p, "points", pts_s)
                _restore_attr(link, "data-tip", old_tip_attr)
                result["reason"] = "connector extension failed verification; rolled back, edit manually"
            else:
                # Adopt rebuilt geometry into doc so subsequent fixes see updated positions
                doc.objects = rebuilt.objects
                doc.matrices = rebuilt.matrices
                doc.ignores = rebuilt.ignores
                result.update(applied=True, change=f"extended connector '{ids[0]}' to the exact boundary of '{ids[1]}' (rigid head shift {delta_l[0]:.2f},{delta_l[1]:.2f} local units)")
    return results


def ray_box_entry(origin, tip, box):
    """Point where the ray origin->tip first enters the box, or None (kept for compatibility)."""
    dx, dy = tip[0] - origin[0], tip[1] - origin[1]
    if dx == 0 and dy == 0:
        return None
    tmin, tmax = -math.inf, math.inf
    for p, d, lo, hi in ((origin[0], dx, box[0], box[2]), (origin[1], dy, box[1], box[3])):
        if abs(d) < 1e-12:
            if p < lo or p > hi:
                return None
        else:
            t1, t2 = (lo - p) / d, (hi - p) / d
            tmin, tmax = max(tmin, min(t1, t2)), min(tmax, max(t1, t2))
    if tmin > tmax or tmax < 0:
        return None
    t = max(tmin, 0.0)
    return (origin[0] + t * dx, origin[1] + t * dy)


# ------------------------------------------------------------------------- CLI

VENDORED_VERSIONS = {
    "svgelements": "1.9.6 (MIT, vendored)",
    "research-skills-validate-fonts": "figures plugin v0.14.2 (BSD-3-Clause, vendored)",
    "research-skills-palette": "figures plugin v0.14.2 (BSD-3-Clause, adapted & vendored)",
    "kdense-scientific-visualization": "cf1d86a1 (MIT, vendored)",
}


def build_engine(choice, path, units, root):
    if choice == "approximate":
        return ApproxEngine(), {"name": "approximate", "complete": False,
                                "reason": "character-class estimate; install fontTools for real metrics"}
    try:
        base = FontToolsEngine()
    except Unavailable as exc:
        if choice == "fonttools":
            raise
        log(f"[qa_svg] {exc}; falling back to approximate measurement")
        return ApproxEngine(), {"name": "approximate", "complete": False, "reason": str(exc)}
    if choice != "inkscape":
        return base, {"name": "fonttools", "complete": True}
    executable = find_inkscape()
    if not executable:
        raise Unavailable("Inkscape not found for --engine inkscape")
    engine = InkscapeEngine(executable, units, base)
    if not engine.calibrate():
        log("[qa_svg] Inkscape calibration failed; using fonttools measurement marked incomplete")
        return base, {"name": "fonttools", "complete": False, "reason": "Inkscape calibration failed; fell back to font metrics marked incomplete",
                      "calibration": engine.calibration}
    if not engine.load(path, root=root):
        return base, {"name": "fonttools", "complete": False, "reason": "Inkscape query failed; fell back to font metrics marked incomplete"}
    return engine, {"name": "inkscape", "complete": True, "calibration": engine.calibration}


def _downgrade_incomplete(findings, complete_all, incomplete_ids):
    incomplete_text = set(incomplete_ids)
    for f in findings:
        if f["code"] in TEXT_GEOMETRY_CODES and f["severity"] == "error":
            affects_incomplete = (not complete_all) or any(i in incomplete_text for i in f["ids"])
            if affects_incomplete:
                f["severity"] = "warning"
                f["message"] += " (measurement incomplete: bounds not fully resolved)"


def _emit(report, as_json, exit_code):
    if as_json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        if "summary" in report:
            counts = report["summary"]
            print(f"{report.get('file')}: {counts.get('errors', 0)} error(s), {counts.get('warnings', 0)} warning(s), "
                  f"{counts.get('infos', 0)} info; engine={report.get('engine', {}).get('name')}")
            for f in report.get("findings", []):
                print(f"  [{f['severity']}] {f['code']}  ids={','.join(f['ids']) or '-'}  {f['message']}")
            for fix in report.get("fixes", []):
                print(f"  fix {fix['code']}: {'applied' if fix['applied'] else 'not applied'} {fix.get('change', fix.get('reason', ''))}")
        else:
            print(f"ERROR: {report.get('error')}", file=sys.stderr)
    return exit_code


def _error_exit(args, message, exit_code=2, extra=None):
    report = {"file": str(args.svg), "error": message, "findings": [finding("qa_unavailable", [], "error", message)],
              "summary": {"errors": 1, "warnings": 0, "infos": 0}}
    if extra:
        report.update(extra)
    return _emit(report, args.json, exit_code)


def main():
    parser = argparse.ArgumentParser(description="Geometry and structure QA for editable SVG.")
    parser.add_argument("svg", type=Path)
    parser.add_argument("--json", action="store_true", help="write the report as JSON to stdout")
    parser.add_argument("--engine", default="auto", choices=["auto", "fonttools", "inkscape", "approximate"])
    parser.add_argument("--tolerance-mm", type=float, default=0.6, help="geometric tolerance in millimetres")
    parser.add_argument("--allow-raster", action="store_true")
    parser.add_argument("--journal", default=None, choices=["personal", "nature", "science", "cell", "pnas"],
                        help="check physical canvas width/height and minimum font size against a journal planning snapshot")
    parser.add_argument("--strict-journal", action="store_true",
                        help="treat journal minimum font-size violations as errors when --journal is specified")
    parser.add_argument("--palette", default="personal",
                        help="palette preset name used by --check-palette (default: personal)")
    parser.add_argument("--check-palette", action="store_true",
                        help="emit warnings for colours outside the selected palette allow-list")
    parser.add_argument("--audit-accessibility", action="store_true",
                        help="run WCAG 2.2 background contrast and CIE L* grayscale separation audit on detected figure colors")
    parser.add_argument("--fix", type=Path, help="write a separate copy with verified local fixes applied; never touches the input")
    args = parser.parse_args()

    if not args.svg.is_file():
        return _error_exit(args, f"file missing: {args.svg}")
    if args.fix is not None:
        try:
            same = args.fix.resolve() == args.svg.resolve() or (args.fix.exists() and os.path.samefile(args.fix, args.svg))
        except OSError:
            same = args.fix.resolve() == args.svg.resolve()
        if same:
            return _error_exit(args, "--fix output must be a different file from the input; input was not modified")
    try:
        tree = ET.parse(args.svg)
    except (OSError, ET.ParseError) as exc:
        return _error_exit(args, f"cannot parse SVG: {exc}")
    root = tree.getroot()
    try:
        engine, engine_info = build_engine(args.engine, args.svg, Units(root), root)
        doc = Document(root, engine)
    except Unavailable as exc:
        return _error_exit(args, str(exc))
    except Exception as exc:
        return _error_exit(args, f"document walk failed: {type(exc).__name__}: {exc}")

    engine_info.update(engine.summary())

    # Missing-glyph recovery via Inkscape rendered boxes for affected texts (A2 / P_cjk_bad).
    base_missing = int(engine_info.get("missing_glyphs") or 0)
    render_resolved = 0
    if base_missing > 0 and engine_info["name"] == "fonttools":
        exe = find_inkscape()
        if exe:
            ie = InkscapeEngine(exe, doc.units, engine)
            try:
                if ie.calibrate() and ie.load(str(args.svg), root=root):
                    for o in doc.objects:
                        if o["kind"] == "text" and o.get("missing", 0) > 0:
                            rb = ie.box_for(o["el"])
                            if rb and (rb[2] - rb[0]) > 0 and (rb[3] - rb[1]) > 0:
                                o["box"] = rb
                                o["rendered"] = rb
                                o["missing_resolved_by_render"] = True
                                render_resolved += 1
                    engine_info["rendered_fallback_texts"] = render_resolved
                    engine_info["rendered_fallback_calibration"] = ie.calibration
            except Exception as exc:
                log(f"[qa_svg] Inkscape missing-glyph fallback skipped: {exc}")

    incomplete_ids = [
        o["id"] for o in doc.objects
        if o["kind"] == "text" and ((o.get("missing", 0) > 0 and not o.get("missing_resolved_by_render")) or o.get("measured_incomplete"))
    ]
    base_complete = bool(engine_info.get("complete", False))
    engine_info["complete"] = bool(base_complete and not incomplete_ids)
    if incomplete_ids and "reason" not in engine_info:
        engine_info["reason"] = "missing glyphs not resolved by renderer or unsupported text positioning on: " + ", ".join(incomplete_ids[:8])
    if base_missing > 0:
        engine_info["missing_glyph_note"] = (
            f"{base_missing} glyph(s) absent from all resolved fonts; {render_resolved} text object(s) re-measured with Inkscape rendered boxes. "
            "FontTools advance widths alone are incomplete when glyphs are missing."
        )

    findings = run_checks(doc, args.tolerance_mm, args.allow_raster)
    if engine_info.get("unresolved_families"):
        findings.append(finding("font_unresolved", [], "warning",
                                "Font families not found on this system; a fallback was used for measurement: "
                                + ", ".join(engine_info["unresolved_families"])))
    if base_missing > 0:
        findings.append(finding("font_missing_glyphs", [], "warning",
                                f"{base_missing} glyph(s) missing from resolved fonts (fallback/substitution or Inkscape rendered measurement applied; verify typography)."))
    if not engine_info["complete"]:
        _downgrade_incomplete(findings, complete_all=False, incomplete_ids=incomplete_ids)
        findings.append(finding("measurement_incomplete", [], "warning",
                                "Text bounds were not fully measured: " + engine_info.get("reason", "incomplete measurement")))
    elif incomplete_ids:
        _downgrade_incomplete(findings, complete_all=False, incomplete_ids=incomplete_ids)

    legacy = None
    try:
        sys.path.insert(0, str(SCRIPT_DIR))
        from check_svg import inspect_svg
        legacy = inspect_svg(args.svg, args.allow_raster)
    except Exception as exc:  # legacy checker is optional
        legacy = {"unavailable": str(exc)}

    # Physical typography report distinguishing body and auxiliary text (E3), plus vendored journal-min check.
    text_sizes = []
    for o in doc.objects:
        if o["kind"] == "text":
            pmin, pmax = o.get("font_pt_min"), o.get("font_pt_max")
            text_sizes.append({"id": o["id"], "text": o["text"][:40],
                               "min_pt": round(pmin, 2) if pmin is not None else None,
                               "max_pt": round(pmax, 2) if pmax is not None else None,
                               "category": "auxiliary" if (pmax is not None and pmax < 7.5) else "body"})
    known_pts = [t["min_pt"] for t in text_sizes if t["min_pt"] is not None]
    journal_font_key = "nature"
    if args.journal and journal_presets is not None:
        journal_font_key = journal_presets.get_journal_spec(args.journal)["journal_font_key"]
    typography = {
        "min_effective_pt": round(min(known_pts), 2) if known_pts else None,
        "body_min_pt": round(min((t["min_pt"] for t in text_sizes if t["category"] == "body" and t["min_pt"] is not None), default=0.0), 2) or None,
        "below_5pt": sum(1 for t in text_sizes if t["min_pt"] is not None and t["min_pt"] < 5.0),
        "below_6pt": sum(1 for t in text_sizes if t["min_pt"] is not None and t["min_pt"] < 6.0),
        "journal_checked": args.journal or "nature",
        "style_target_note": "Journal minimum font sizes come from dated planning snapshots (Nature 5 pt, Science/Cell/PNAS 6 pt); pass --journal to enforce findings.",
        "texts": text_sizes,
    }
    if rs_validate_fonts is not None:
        try:
            typography["journal_minimum_check"] = rs_validate_fonts.validate(args.svg, journal_font_key)
        except Exception as exc:
            typography["journal_minimum_check"] = {"unavailable": str(exc)}

    journal_check = None
    if args.journal and journal_presets is not None:
        journal_check = journal_presets.check_svg_against_journal(
            doc.units.width_mm, doc.units.height_mm, args.journal
        )
        for ji in journal_check.get("issues", []):
            findings.append(finding(ji["code"], [], ji["severity"], ji["message"]))
        jmc = typography.get("journal_minimum_check") or {}
        if jmc.get("issue_count", 0) > 0:
            sev = "error" if args.strict_journal else "warning"
            bad_ids = [item.get("tag_id") for item in jmc.get("issues", []) if item.get("tag_id")][:12]
            findings.append(finding(
                "font_below_journal_min",
                bad_ids,
                sev,
                f"{jmc['issue_count']} text element(s) below {jmc['minimum_pt']} pt minimum for journal '{args.journal}'.",
            ))

    try:
        allowlist = (
            journal_presets.get_palette_allowlist(args.palette)
            if journal_presets is not None
            else PERSONAL_PALETTE
        )
    except ValueError as exc:
        return _error_exit(args, str(exc))
    palette_label = "nature-personal" if args.palette == "personal" else args.palette
    palette_report = rs_palette.palette_compliance(root, palette_label, allowlist) if rs_palette is not None else {"available": False}
    if palette_report.get("distinct_colors_seen", 0) > 32:
        palette_report["continuous_gradient_note"] = (
            "Many distinct hex colors detected (likely continuous colormap/heatmap or colorbar); "
            "review categorical colors separately from continuous colormaps."
        )
    if args.check_palette and palette_report.get("off_palette_count"):
        findings.append(finding("off_palette", [], "warning",
                                f"{palette_report['off_palette_count']} colour(s) fall outside the '{args.palette}' palette allow-list",
                                colors=palette_report["off_palette"][:12]))

    accessibility_report = None
    if args.audit_accessibility and rs_palette is not None and journal_presets is not None:
        seen_hex = sorted(rs_palette._extract_fill_stroke_colors(root))
        accent_colors = []
        for hx in seen_hex:
            if hx in ("#fff", "#ffffff", "#000", "#000000"):
                continue
            try:
                rgb = rs_palette._hex_to_rgb(hx)
            except ValueError:
                continue
            if rs_palette._is_near_gray(rgb):
                continue
            accent_colors.append("#{:02X}{:02X}{:02X}".format(*rgb))
        accessibility_report = journal_presets.audit_palette_accessibility(
            accent_colors, background="#FFFFFF", role="graphical", name=palette_label
        )
        bg_reviews = (accessibility_report.get("contrast_screen") or {}).get("review_count", 0)
        if bg_reviews:
            findings.append(finding(
                "low_contrast_color",
                [],
                "info",
                f"{bg_reviews} non-gray color(s) have WCAG contrast < 3.0 against white; ensure outlines, labels, or darker strokes for legibility.",
            ))

    counts = Counter(f["severity"] for f in findings)

    report = {
        "file": str(args.svg),
        "engine": engine_info,
        "canvas": {"viewBox": list(units_or_canvas_viewbox(doc.units)), "visible_user_rect": list(doc.units.canvas),
                   "width_mm": round(doc.units.width_mm, 3), "height_mm": round(doc.units.height_mm, 3),
                   "mm_per_unit": [round(v, 5) for v in doc.units.mm_per_unit]},
        "tolerance_mm": args.tolerance_mm,
        "summary": {"editable_text_objects": doc.text_count, "raster_images": len(doc.images),
                    "named_objects": len(doc.all_ids), "errors": counts["error"],
                    "warnings": counts["warning"], "infos": counts["info"]},
        "findings": findings,
        "ignored_objects": doc.ignored_objects,
        "unsupported_features": doc.unsupported,
        "typography": typography,
        "palette": palette_report,
        "reused_modules": VENDORED_VERSIONS,
        "legacy": legacy,
    }
    if journal_check is not None:
        report["journal_check"] = journal_check
    if accessibility_report is not None:
        report["accessibility"] = accessibility_report

    if args.fix:
        report["fixes"] = apply_fixes(doc, findings, args.tolerance_mm, complete=engine_info["complete"])
        ET.register_namespace("", SVG_NS)
        ET.register_namespace("xlink", XLINK_NS)
        args.fix.parent.mkdir(parents=True, exist_ok=True)
        args.fix.write_text(ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
        after_findings = run_checks(doc, args.tolerance_mm, args.allow_raster)
        if not engine_info["complete"]:
            for f in after_findings:
                if f["code"] in TEXT_GEOMETRY_CODES and f["severity"] == "error":
                    f["severity"] = "warning"
        after_counts = Counter(f["severity"] for f in after_findings)
        report["after_fix"] = {"errors": after_counts["error"], "warnings": after_counts["warning"],
                               "infos": after_counts["info"], "findings": after_findings}

    exit_code = int(bool(report.get("after_fix", {}).get("errors", 0))) if args.fix else int(bool(counts["error"]))
    return _emit(report, args.json, exit_code)


def units_or_canvas_viewbox(units):
    if units.viewbox is not None:
        return units.viewbox
    return (units.canvas[0], units.canvas[1], units.canvas[2] - units.canvas[0], units.canvas[3] - units.canvas[1])


if __name__ == "__main__":
    sys.exit(main())
