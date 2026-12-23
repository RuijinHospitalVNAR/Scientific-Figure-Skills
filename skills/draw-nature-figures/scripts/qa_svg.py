"""Geometry and structure QA for editable SVG figures.

    python qa_svg.py INPUT.svg --json
    python qa_svg.py INPUT.svg --json --tolerance-mm 0.6 --fix FIXED.svg

stdout carries only the report (JSON with --json, text otherwise); logs go to stderr.
Exit 0: no definite error (warnings/info allowed). Exit 1: definite error. Exit 2: could not run.

Measurement engines: --engine auto picks fonttools (installed fonts, per-glyph
fallback for CJK/Greek) when available, otherwise an approximate table that is
reported as incomplete. --engine inkscape measures rendered bounding boxes with
Inkscape --query-all after calibrating units with a translated rectangle.

Authoring contract understood by the checker (all optional):
  data-container="ID"   the text must stay inside that object
  data-target="ID"      the arrow group points at that object
  data-tip="x,y"        arrow tip in the group's own user space
  data-qa-ignore="code ..."  skip listed checks for the element and its children
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
UNIT_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6,
           "px": 25.4 / 96, "q": 25.4 / 40}
PX_MM = UNIT_MM["px"]
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
NON_RENDERED = {"defs", "symbol", "clipPath", "mask", "marker", "pattern",
                "linearGradient", "radialGradient", "filter", "style", "title",
                "desc", "metadata", "foreignObject", "script", "animate",
                "animateTransform", "set", "view", "cursor", "font", "hatch"}
SHAPES = {"rect", "circle", "ellipse", "line", "polygon", "polyline", "path"}
INHERITED = ("font-family", "font-size", "font-weight", "font-style",
             "text-anchor", "letter-spacing", "visibility")
LENGTH_RE = re.compile(r"^\s*(-?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*(mm|cm|in|pt|pc|px|q|em|%)?\s*$")
TRANSFORM_RE = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
PATH_RE = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|(-?\d*\.?\d+(?:[eE][-+]?\d+)?)")
URL_RE = re.compile(r"url\(\s*['\"]?#([^'\"\s)]+)['\"]?\s*\)")


def log(*parts):
    print(*parts, file=sys.stderr)


def local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def parse_length(value, mm_per_unit=PX_MM, parent_size=None):
    """Length in user units, or None when unknown. Physical units use the root scale."""
    if value is None:
        return None
    m = LENGTH_RE.match(str(value))
    if not m:
        return None
    num, unit = float(m.group(1)), m.group(2)
    if unit in (None, "px"):
        return num
    if unit in UNIT_MM:
        return num * UNIT_MM[unit] / mm_per_unit
    if unit == "em" and parent_size:
        return num * parent_size
    if unit == "%" and parent_size:
        return num * parent_size / 100.0
    return None


def parse_viewbox(text):
    try:
        values = [float(v) for v in re.split(r"[,\s]+", text.strip()) if v]
        if len(values) == 4 and all(math.isfinite(v) for v in values) and values[2] > 0 and values[3] > 0:
            return values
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


def axis_aligned(m):
    return abs(m[1]) < 1e-9 and abs(m[2]) < 1e-9


def parse_transform(text):
    matrix = IDENTITY
    if not text:
        return matrix
    for name, args in TRANSFORM_RE.findall(text):
        nums = []
        for token in re.split(r"[,\s]+", args.strip()):
            if token:
                try:
                    nums.append(float(token))
                except ValueError:
                    nums = []
                    break
        if not nums:
            continue
        if name == "matrix" and len(nums) == 6:
            part = tuple(nums)
        elif name == "translate":
            part = (1, 0, 0, 1, nums[0], nums[1] if len(nums) > 1 else 0)
        elif name == "scale":
            part = (nums[0], 0, 0, nums[1] if len(nums) > 1 else nums[0], 0, 0)
        elif name == "rotate":
            angle = math.radians(nums[0])
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            rotation = (cos_a, sin_a, -sin_a, cos_a, 0, 0)
            if len(nums) == 3:
                cx, cy = nums[1], nums[2]
                part = compose(compose((1, 0, 0, 1, cx, cy), rotation), (1, 0, 0, 1, -cx, -cy))
            else:
                part = rotation
        elif name == "skewX":
            part = (1, 0, math.tan(math.radians(nums[0])), 1, 0, 0)
        elif name == "skewY":
            part = (1, math.tan(math.radians(nums[0])), 0, 1, 0, 0)
        else:
            continue
        matrix = compose(matrix, part)
    return matrix


def transform_bbox(matrix, box):
    x0, y0, x1, y1 = box
    points = [apply(matrix, x, y) for x in (x0, x1) for y in (y0, y1)]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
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


def parse_style(text):
    out = {}
    for decl in (text or "").split(";"):
        if ":" in decl:
            key, value = decl.split(":", 1)
            out[key.strip().lower()] = value.strip()
    return out


def path_bbox(d):
    """Bounding box of all path coordinates (control points included, arc bulge ignored)."""
    if not d:
        return None
    tokens = [(c or None, n or None) for c, n in PATH_RE.findall(d)]
    xs, ys = [], []
    index = 0
    current = (0.0, 0.0)
    start = (0.0, 0.0)
    command = None
    while index < len(tokens):
        letter, _ = tokens[index]
        if letter:
            command = letter
            index += 1
        if command is None:
            break
        upper = command.upper()
        if upper == "Z":
            current = start
            continue

        def num():
            nonlocal index
            value = float(tokens[index][1])
            index += 1
            return value

        try:
            if upper in ("M", "L"):
                x, y = num(), num()
                if command.islower():
                    x += current[0]
                    y += current[1]
                current = (x, y)
                xs.append(x)
                ys.append(y)
                if upper == "M":
                    start = current
                    command = "l" if command.islower() else "L"
            elif upper == "H":
                x = num()
                x = current[0] + x if command.islower() else x
                current = (x, current[1])
                xs.append(current[0])
                ys.append(current[1])
            elif upper == "V":
                y = num()
                y = current[1] + y if command.islower() else y
                current = (current[0], y)
                xs.append(current[0])
                ys.append(current[1])
            elif upper in ("C", "S", "Q", "T"):
                count = {"C": 3, "S": 2, "Q": 2, "T": 1}[upper]
                for _ in range(count):
                    x, y = num(), num()
                    if command.islower():
                        x += current[0]
                        y += current[1]
                    xs.append(x)
                    ys.append(y)
                current = (x, y)
            elif upper == "A":
                values = [num() for _ in range(7)]
                x, y = values[5], values[6]
                if command.islower():
                    x += current[0]
                    y += current[1]
                current = (x, y)
                xs.append(x)
                ys.append(y)
            else:
                break
        except (IndexError, ValueError):
            break
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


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
            return (cx - r, cy - r, cx + r, cy + r)
        if tag == "ellipse":
            cx, cy = float(attrib.get("cx", 0)), float(attrib.get("cy", 0))
            rx, ry = float(attrib.get("rx")), float(attrib.get("ry"))
            return (cx - rx, cy - ry, cx + rx, cy + ry)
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


# ---------------------------------------------------------------- text engines

class Unavailable(Exception):
    pass


class FontToolsEngine:
    """Advance-width measurement with real font metrics and per-glyph fallback."""
    name = "fonttools"

    FALLBACK_FAMILIES = ["Arial", "DejaVu Sans", "Microsoft YaHei", "Noto Sans SC",
                         "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB",
                         "Source Han Sans SC", "SimHei", "WenQuanYi Micro Hei"]
    COMMON = {
        "arial": ("arial.ttf", "arialbd.ttf"), "helvetica": ("arial.ttf", "arialbd.ttf"),
        "dejavu sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        "liberation sans": ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
        "microsoft yahei": ("msyh.ttc", "msyhbd.ttc"), "simhei": ("simhei.ttf", "simhei.ttf"),
        "noto sans sc": ("NotoSansSC-VF.ttf", "NotoSansSC-VF.ttf"),
        "noto sans cjk sc": ("NotoSansCJK-Regular.ttc", "NotoSansCJK-Bold.ttc"),
        "source han sans sc": ("SourceHanSansSC-Regular.otf", "SourceHanSansSC-Bold.otf"),
    }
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
        if self._fm is not None:
            try:
                from matplotlib.font_manager import FontProperties, findfont
                w = {"normal": "normal", "bold": "bold"}.get(weight.lower(), weight.lower())
                if w.isdigit():
                    w = "bold" if int(w) >= 600 else "normal"
                props = FontProperties(family=[family], weight=w, style="italic" if style == "italic" else "normal")
                return findfont(props, fallback_to_default=False)
            except Exception:
                return None
        regular, bold = self.COMMON.get(family.lower(), (None, None))
        name = bold if weight.lower() in ("bold", "600", "700", "800", "900") and bold else regular
        if not name:
            return None
        for directory in self.FONT_DIRS:
            candidate = Path(directory) / name
            if candidate.is_file():
                return str(candidate)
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
            self.cache[path] = (cmap, hmtx, upem, ascent, descent)
        return self.cache[path]

    def measure(self, text, families, size, weight, style):
        paths = []
        families = list(families) or ["sans-serif"]
        for index, family in enumerate(families + self.FALLBACK_FAMILIES):
            path = self._path_for(family, weight, style)
            if path and path not in paths:
                paths.append(path)
            elif not path and index == 0 and families[0] not in ("sans-serif", "serif", "monospace"):
                # only the designer's first choice matters: later families are ordinary CSS fallbacks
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
                cmap, hmtx, upem, _, _ = self._load(path)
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
                width += 0.5 * size
        self.missing_glyphs += missing
        cmap, hmtx, upem, ascent, descent = self._load(primary)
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
        return {}


class InkscapeEngine:
    """Rendered bounding boxes from `inkscape --query-all`, calibrated against a translated rect."""
    name = "inkscape"

    def __init__(self, executable, units, fallback):
        self.executable = executable
        self.units = units
        self.fallback = fallback
        self.boxes = {}
        self.calibration = None
        self.scale = None
        self.fonts_used = []
        self.substituted = []
        self.unresolved = []
        self.missing_glyphs = 0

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

    def calibrate(self):
        """Query a translated known rect (100 mm over 400 units) and confirm Inkscape's px convention."""
        with tempfile.TemporaryDirectory() as tmp:
            cal = Path(tmp) / "cal.svg"
            cal.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" '
                           'viewBox="0 0 400 160"><rect id="cal" transform="translate(10 20)" '
                           'x="0" y="0" width="50" height="20" fill="#000"/></svg>', encoding="utf-8")
            boxes = self._query(cal)
        measured = boxes.get("cal")
        if not measured:
            self.calibration = {"pass": False, "reason": "Inkscape returned no calibration box"}
            return False
        cal_px_per_unit = (100.0 / 400.0) / PX_MM
        expected = tuple(v * cal_px_per_unit for v in (10, 20, 50, 20))
        ok = all(abs(m - e) <= 0.25 for m, e in zip(measured, expected))
        self.calibration = {"expected_px": [round(v, 4) for v in expected],
                            "measured_px": [round(v, 4) for v in measured], "pass": ok}
        # px -> user units for the *input* document
        self.scale = PX_MM / self.units.mm_per_unit[0]
        return ok

    def load(self, svg_path):
        self.boxes = self._query(svg_path)

    def rendered(self, element_id):
        """Ink bounding box in root user units, or None when the id was not reported."""
        box = self.boxes.get(element_id)
        if box is None or self.scale is None:
            return None
        x, y, w, h = box
        return (x * self.scale, y * self.scale, (x + w) * self.scale, (y + h) * self.scale)

    def measure(self, text, families, size, weight, style):
        self.fonts_used = self.fallback.fonts_used
        self.substituted = self.fallback.substituted
        self.unresolved = self.fallback.unresolved
        self.missing_glyphs = self.fallback.missing_glyphs
        return self.fallback.measure(text, families, size, weight, style)

    def summary(self):
        return {"calibration": self.calibration, "fonts": self.fonts_used,
                "substituted_glyphs": "".join(sorted(set(self.substituted)))[:40],
                "missing_glyphs": self.missing_glyphs, "unresolved_families": self.unresolved,
                "note": "text with an id uses Inkscape ink bounds; other text uses font metrics"}


def find_inkscape():
    found = shutil.which("inkscape")
    if found:
        return found
    candidates = [r"C:\Program Files\Inkscape\bin\inkscape.exe",
                  r"C:\Program Files (x86)\Inkscape\bin\inkscape.exe",
                  "/Applications/Inkscape.app/Contents/MacOS/inkscape",
                  "/usr/bin/inkscape", "/usr/local/bin/inkscape", "/opt/homebrew/bin/inkscape"]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return None


# ---------------------------------------------------------------- document walk

class Units:
    """Root user space in millimetres. Without a viewBox one user unit is one CSS px."""
    def __init__(self, root):
        self.viewbox = parse_viewbox(root.get("viewBox", ""))
        width = parse_length(root.get("width"))
        height = parse_length(root.get("height"))
        if self.viewbox is None:
            self.canvas = (0.0, 0.0, width or 400.0, height or 300.0)
            self.mm_per_unit = (PX_MM, PX_MM)
        else:
            w_mm = width * PX_MM if width else self.viewbox[2] * PX_MM
            h_mm = height * PX_MM if height else self.viewbox[3] * PX_MM
            self.canvas = tuple(self.viewbox)
            self.mm_per_unit = (w_mm / self.viewbox[2], h_mm / self.viewbox[3])
        self.width_mm = self.canvas[2] * self.mm_per_unit[0]
        self.height_mm = self.canvas[3] * self.mm_per_unit[1]

    def to_mm(self, box):
        vx, vy = self.canvas[0], self.canvas[1]
        sx, sy = self.mm_per_unit
        return [(box[0] - vx) * sx, (box[1] - vy) * sy, (box[2] - vx) * sx, (box[3] - vy) * sy]

    def point_mm(self, x, y):
        sx, sy = self.mm_per_unit
        return [round((x - self.canvas[0]) * sx, 3), round((y - self.canvas[1]) * sy, 3)]


class Document:
    def __init__(self, root, engine):
        self.root = root
        self.engine = engine
        self.units = Units(root)
        self.objects = []      # rendered leaf objects (text, shapes)
        self.groups = {}       # element id -> element for id lookup
        self.dup_ids = []
        self.all_ids = set()
        self.url_refs = []     # (element, referenced id, attribute)
        self.scripts = []
        self.external = []
        self.images = []
        self.text_count = 0
        self.counter = 0
        self.clip_paths = {}
        self.matrices = {}     # every rendered element -> accumulated matrix (root user units)
        self.ignores = {}      # every rendered element -> inherited data-qa-ignore codes
        self.parents = {child: parent for parent in root.iter() for child in parent}
        for el in root.iter():
            tag = local(el.tag)
            ident = el.attrib.get("id")
            if ident:
                if ident in self.all_ids:
                    self.dup_ids.append(ident)
                else:
                    self.all_ids.add(ident)
                    self.groups[ident] = el
            if tag == "clipPath":
                self.clip_paths[ident] = el
            if tag == "script":
                self.scripts.append(ident)
            for key, value in el.attrib.items():
                if key.split("}")[-1] == "href" or key.endswith("link:href"):
                    if value.startswith("#"):
                        self.url_refs.append((el, value[1:], key))
                    elif re.match(r"^\s*(https?:)?//", value):
                        self.external.append((el, value, key))
                for ref in URL_RE.findall(value):
                    self.url_refs.append((el, ref, key))
        self.walk(root, IDENTITY, {}, [], None, is_root=True)

    def label(self, el):
        ident = el.attrib.get("id")
        if ident:
            return ident
        self.counter += 1
        return f"{local(el.tag)}#{self.counter}"

    def resolve_clip(self, el, matrix, inherited):
        """Return inherited clip rectangles plus a rect-based clip-path in final units."""
        clips = list(inherited)
        ref = URL_RE.findall(el.attrib.get("clip-path", "") or "")
        if not ref:
            return clips
        clip = self.clip_paths.get(ref[0])
        if clip is None or clip.attrib.get("clipPathUnits", "userSpaceOnUse") != "userSpaceOnUse":
            return clips
        boxes = []
        for child in clip:
            tag = local(child.tag)
            if tag == "use":
                continue
            box = shape_bbox(tag, child.attrib)
            if box:
                child_matrix = compose(matrix, compose(parse_transform(clip.attrib.get("transform")),
                                                       parse_transform(child.attrib.get("transform"))))
                boxes.append(transform_bbox(child_matrix, box))
        if boxes:
            clips.append(union(boxes))
        return clips

    def walk(self, el, matrix, state, clips, ignore, is_root=False):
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
        ignore = [c for c in (attrib.get("data-qa-ignore", "") or "").split()] + list(ignore or [])
        if is_root:
            self.units = Units(el)
            canvas = self.units.canvas
        elif tag == "svg":
            canvas = self.units.canvas
            vb = parse_viewbox(attrib.get("viewBox", ""))
            sx, sy = self.units.mm_per_unit
            x = parse_length(attrib.get("x"), sx) or 0.0
            y = parse_length(attrib.get("y"), sy) or 0.0
            w = parse_length(attrib.get("width"), sx) or (vb[2] if vb else 1.0)
            h = parse_length(attrib.get("height"), sy) or (vb[3] if vb else 1.0)
            if vb:
                matrix = compose(matrix, (w / vb[2], 0, 0, h / vb[3], x - vb[0] * w / vb[2], y - vb[1] * h / vb[3]))
            else:
                matrix = compose(matrix, (1, 0, 0, 1, x, y))
            clips = clips + [transform_bbox(matrix, (0, 0, w, h))]
            canvas = (0.0, 0.0, w, h)
        else:
            matrix = compose(matrix, parse_transform(attrib.get("transform")))
            canvas = self.units.canvas
        clips = self.resolve_clip(el, matrix, clips)
        self.matrices[el] = matrix
        self.ignores[el] = ignore

        if tag == "text":
            self.add_text(el, matrix, style, clips, ignore)
            return
        if tag in SHAPES:
            box = shape_bbox(tag, attrib)
            if box:
                final = transform_bbox(matrix, box)
                self.objects.append({"kind": "shape", "tag": tag, "el": el, "id": self.label(el),
                                     "local": box, "box": final, "matrix": matrix, "clips": clips,
                                     "ignore": ignore, "style": style})
            return
        if tag == "image":
            self.images.append(el)
            return
        if tag == "use":
            return
        for child in el:
            self.walk(child, matrix, style, clips, ignore)

    def text_runs(self, el, style):
        """Measured runs: a new run starts at each explicit x (text or tspan); tails continue."""
        runs = []
        parent_size = style.get("_font_size", 16.0)

        def push(node, text, explicit):
            if not text:
                return
            merged = dict(style)
            if node is not el:
                merged.update(parse_style(node.attrib.get("style")))
                for key in INHERITED:
                    if key in node.attrib:
                        merged[key] = node.attrib[key]
            size_value = parse_length(merged.get("font-size", ""), self.units.mm_per_unit[0], parent_size)
            size = size_value if size_value else parent_size
            merged["_font_size"] = size
            new_x = new_y = None
            if explicit:
                x_attr, y_attr = node.attrib.get("x"), node.attrib.get("y")
                if x_attr:
                    new_x = parse_length(x_attr.split()[0], self.units.mm_per_unit[0], size)
                if y_attr:
                    new_y = parse_length(y_attr.split()[0], self.units.mm_per_unit[1], size)
            families = [f.strip().strip("'\"") for f in re.split(r",", merged.get("font-family", "sans-serif")) if f.strip()]
            runs.append({"text": text, "x": new_x, "y": new_y, "size": size,
                         "anchor": merged.get("text-anchor", "start").strip(), "families": families,
                         "weight": merged.get("font-weight", "normal"), "style": merged.get("font-style", "normal"),
                         "spacing": parse_length(merged.get("letter-spacing", ""), self.units.mm_per_unit[0], size) or 0.0})

        push(el, el.text, True)
        for child in el:
            if local(child.tag) != "tspan":
                continue
            push(child, child.text, True)
            push(el, child.tail, False)
        return runs

    def add_text(self, el, matrix, style, clips, ignore):
        runs = self.text_runs(el, style)
        if not runs:
            return
        cursor = baseline = None
        boxes = []
        full_text = ""
        missing = 0
        for run in runs:
            text = run["text"]
            metrics = self.engine.measure(text, run["families"], run["size"], run["weight"], run["style"])
            missing += metrics["missing"]
            width = metrics["width"] + run["spacing"] * max(len(text) - 1, 0)
            if run["x"] is not None:
                cursor = run["x"]
            if cursor is None:
                cursor = 0.0
            if run["y"] is not None:
                baseline = run["y"]
            if baseline is None:
                baseline = 0.0
            start = cursor
            if run["anchor"] == "middle":
                start = cursor - width / 2
            elif run["anchor"] == "end":
                start = cursor - width
            boxes.append((start, baseline - metrics["ascent"], start + width, baseline + metrics["descent"]))
            full_text += text
            cursor = start + width
        if not full_text.strip():
            return
        self.text_count += 1
        local_box = union(boxes)
        rendered = None
        if hasattr(self.engine, "rendered") and el.attrib.get("id") not in self.dup_ids:
            rendered = self.engine.rendered(el.attrib.get("id"))
        final = rendered or transform_bbox(matrix, local_box)
        self.objects.append({"kind": "text", "tag": "text", "el": el, "id": self.label(el), "text": full_text,
                             "local": local_box, "box": final, "matrix": matrix, "clips": clips,
                             "ignore": ignore, "style": style, "missing": missing, "rendered": rendered,
                             "font_size": runs[0]["size"]})

    def visible_box(self, obj):
        box = obj["box"]
        for clip in obj["clips"]:
            box = intersect(box, clip)
            if box is None:
                return None
        return box

    def subtree_box(self, el):
        """Final bbox of a rendered subtree (all measured descendants of el, el included)."""
        boxes = []
        for obj in self.objects:
            node = obj["el"]
            while node is not None:
                if node is el:
                    boxes.append(obj["box"])
                    break
                node = self.parents.get(node)
        return union(boxes)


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


def run_checks(doc, tolerance_mm, allow_raster):
    units = doc.units
    tol = tolerance_mm / units.mm_per_unit[0]
    findings = []
    texts = [o for o in doc.objects if o["kind"] == "text"]
    by_el = {o["el"]: o for o in doc.objects}

    # structure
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
    for el in doc.scripts:
        findings.append(finding("script_element", [el] if el else [], "error", "Script element is not allowed in editable figures"))
    for el, value, key in doc.external:
        ident = el.attrib.get("id")
        findings.append(finding("external_link", [ident] if ident else [], "warning",
                                f"External reference in {key}: {value[:60]}"))
    for el, ref, key in doc.url_refs:
        if ref not in doc.all_ids:
            ident = el.attrib.get("id")
            findings.append(finding("unresolved_url_ref", [ident] if ident else [], "warning",
                                    f"{key} references missing id '{ref}'", missing_id=ref))

    # geometry
    for i, a in enumerate(texts):
        if "outside_canvas" in a["ignore"]:
            continue
        box = doc.visible_box(a)
        if box is None:
            continue
        cx0, cy0, cx1, cy1 = units.canvas
        dx0, dy0, dx1, dy1 = cx0 - box[0], cy0 - box[1], box[2] - cx1, box[3] - cy1
        if max(dx0, dy0, dx1, dy1) > tol:
            side = max((dx0, "left"), (dy0, "top"), (dx1, "right"), (dy1, "bottom"))[1]
            findings.append(finding("outside_canvas", [a["id"]], "error",
                                    f"Text '{a['text'][:30]}' extends beyond the {side} edge of the canvas",
                                    bbox_mm=mm_box(units, box),
                                    overflow_mm=round(max(dx0, dy0, dx1, dy1) * units.mm_per_unit[0], 3),
                                    suggestion="Move the text or its group inside the viewBox, or enlarge the canvas."))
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
    for t in texts:
        container_id = t["el"].attrib.get("data-container")
        if not container_id:
            continue
        container = doc.groups.get(container_id)
        if container is None:
            findings.append(finding("missing_container", [t["id"]], "warning",
                                    f"data-container references missing id '{container_id}'"))
            continue
        if local(container.tag) in SHAPES:
            cobj = by_el.get(container)
            cbox = cobj["box"] if cobj else None
        else:
            cbox = doc.subtree_box(container)
        if cbox is None:
            continue
        if "overflow" in t["ignore"]:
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
    linked = [el for el in root_iter(doc) if el.attrib.get("data-target") or el.attrib.get("data-tip")]
    for el in linked:
        matrix = doc.matrices.get(el)
        if matrix is None:
            continue
        label = el.attrib.get("id") or f"{local(el.tag)}#?"
        ignore = doc.ignores.get(el, [])
        if "arrow_gap" in ignore:
            continue
        target_id = el.attrib.get("data-target")
        if not target_id:
            findings.append(finding("arrow_no_target", [label], "info",
                                    "Arrow-like group has no data-target; review the connector endpoint manually."))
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
        if tip_local is None:
            tip_local = infer_tip(el, doc)
        if tip_local is None:
            findings.append(finding("arrow_unresolved", [label, target_id], "info",
                                    "Arrow tip could not be determined; add data-tip=\"x,y\" in the group's user space."))
            continue
        tip = apply(matrix, *tip_local)
        if local(target.tag) in SHAPES:
            tobj = by_el.get(target)
            tbox = tobj["box"] if tobj else None
        else:
            tbox = doc.subtree_box(target)
        if tbox is None:
            continue
        gap = math.hypot(max(tbox[0] - tip[0], 0, tip[0] - tbox[2]), max(tbox[1] - tip[1], 0, tip[1] - tbox[3]))
        gap_mm = gap * units.mm_per_unit[0]
        inside = tbox[0] + tol < tip[0] < tbox[2] - tol and tbox[1] + tol < tip[1] < tbox[3] - tol
        if gap_mm > tolerance_mm:
            findings.append(finding("arrow_gap", [label, target_id], "error",
                                    f"Arrow tip is {gap_mm:.2f} mm away from the boundary of '{target_id}'",
                                    bbox_mm={"tip": units.point_mm(*tip), "target": mm_box(units, tbox)},
                                    gap_mm=round(gap_mm, 3),
                                    suggestion="Extend or reroute the connector so the tip touches the target edge; keep its meaning."))
        elif inside:
            findings.append(finding("arrow_inside_target", [label, target_id], "info",
                                    "Arrow tip lies inside the target rather than on its edge"))
    return findings


def root_iter(doc):
    yield from doc.root.iter()


def infer_tip(el, doc):
    """Tip from an arrowhead polygon (vertex farthest from its centroid) or a marker-end line."""
    polygons = [c for c in el.iter() if local(c.tag) == "polygon"]
    for poly in polygons:
        nums = [float(v) for v in re.split(r"[,\s]+", poly.attrib.get("points", "").strip()) if v]
        pts = list(zip(nums[0::2], nums[1::2]))
        if len(pts) < 3:
            continue
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        tip = max(pts, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
        matrix = doc.matrices.get(poly)
        if matrix is not None:
            return apply(matrix, *tip)
        return apply(parse_transform(poly.attrib.get("transform")), *tip)
    for line in [c for c in el.iter() if local(c.tag) == "line"]:
        if line.attrib.get("marker-end"):
            return apply(parse_transform(line.attrib.get("transform")),
                         float(line.attrib.get("x2", 0)), float(line.attrib.get("y2", 0)))
    return None


# ------------------------------------------------------------------------ fix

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
    el.set(key, " ".join(f"{v:.3f}".rstrip("0").rstrip(".") for v in nums))
    return True


def local_delta(matrix, dx, dy):
    """Convert a root-space shift into the element's own user space (axis-aligned only)."""
    if not axis_aligned(matrix):
        return None
    return (dx / matrix[0] if matrix[0] else None, dy / matrix[3] if matrix[3] else None)


def move_into(doc, obj, canvas, margin, note):
    """Shift a text (or its nearest translate-only group) so its bbox stays inside the canvas."""
    el = obj["el"]
    box = obj["box"]
    dx = (canvas[2] - margin) - box[2] if box[2] > canvas[2] - margin else (canvas[0] + margin) - box[0] if box[0] < canvas[0] + margin else 0.0
    dy = (canvas[3] - margin) - box[3] if box[3] > canvas[3] - margin else (canvas[1] + margin) - box[1] if box[1] < canvas[1] + margin else 0.0
    target_el, target_matrix = el, obj["matrix"]
    if "transform" not in el.attrib:
        node = doc.parents.get(el)
        while node is not None and local(node.tag) != "svg":
            if "transform" in node.attrib and axis_aligned(parse_transform(node.attrib["transform"])):
                target_el, target_matrix = node, parse_transform(node.attrib["transform"])
                break
            node = doc.parents.get(node)
    delta = local_delta(target_matrix, dx, dy)
    if delta is None or None in delta:
        return {"applied": False, "reason": "rotated or degenerate transform; edit manually"}
    if target_el is el:
        shift_attr(el, "x", delta[0])
        shift_attr(el, "y", delta[1])
        change = f"{note}: moved x/y by {delta[0]:.2f},{delta[1]:.2f} user units"
    else:
        current = parse_transform(target_el.attrib["transform"])
        e = current[4] + delta[0]
        f = current[5] + delta[1]
        target_el.set("transform", f"translate({e:.3f} {f:.3f})")
        change = f"{note}: group '{target_el.attrib.get('id', '?')}' translate -> {e:.2f} {f:.2f}"
    return {"applied": True, "change": change}


def apply_fixes(doc, findings, tolerance_mm):
    """Deterministic local fixes for spacing/overflow/connector defects. Never removes content."""
    units = doc.units
    tol = tolerance_mm / units.mm_per_unit[0]
    by_id = {}
    for obj in doc.objects:
        by_id.setdefault(obj["id"], obj)
    results = []
    for f in findings:
        code, ids = f["code"], f["ids"]
        result = {"code": code, "ids": ids, "applied": False}
        if code == "text_overlap" and len(ids) == 2 and ids[0] in by_id and ids[1] in by_id:
            a, b = by_id[ids[0]], by_id[ids[1]]
            gap = max(tol, 0.25 * a.get("font_size", 16) * a["matrix"][0])
            delta = local_delta(b["matrix"], (a["box"][2] + gap) - b["box"][0], 0)
            if delta and delta[0] is not None and b["el"].attrib.get("x"):
                shift_attr(b["el"], "x", delta[0])
                result.update(applied=True, change=f"moved '{ids[1]}' x by {delta[0]:.2f} user units")
            else:
                result["reason"] = "text has no explicit x (tspan layout); edit manually"
        elif code == "outside_canvas" and ids and ids[0] in by_id:
            obj = by_id[ids[0]]
            result.update(move_into(doc, obj, units.canvas, tol, "outside_canvas"))
        elif code == "overflow" and len(ids) == 2 and ids[1] in by_id:
            t = by_id[ids[1]]
            container = doc.groups.get(ids[0])
            cbox = doc.subtree_box(container) if container is not None else None
            if cbox is None:
                result["reason"] = "container not measurable"
            elif t["box"][2] - t["box"][0] > (cbox[2] - cbox[0]) - 2 * tol:
                result["reason"] = "label wider than container; wrap or shorten it instead of shrinking"
            else:
                dx = (cbox[2] - tol) - t["box"][2] if t["box"][2] > cbox[2] - tol else (cbox[0] + tol) - t["box"][0] if t["box"][0] < cbox[0] + tol else 0.0
                dy = (cbox[3] - tol) - t["box"][3] if t["box"][3] > cbox[3] - tol else (cbox[1] + tol) - t["box"][1] if t["box"][1] < cbox[1] + tol else 0.0
                delta = local_delta(t["matrix"], dx, dy)
                if delta and None not in delta and t["el"].attrib.get("x"):
                    shift_attr(t["el"], "x", delta[0])
                    shift_attr(t["el"], "y", delta[1])
                    result.update(applied=True, change=f"moved '{ids[1]}' by {delta[0]:.2f},{delta[1]:.2f} user units to fit '{ids[0]}'")
                else:
                    result["reason"] = "rotated transform or no explicit x/y; edit manually"
        elif code == "arrow_gap" and len(ids) == 2:
            link, target = doc.groups.get(ids[0]), doc.groups.get(ids[1])
            lmatrix = doc.matrices.get(link) if link is not None else None
            tbox = doc.subtree_box(target) if target is not None else None
            tip_attr = link.attrib.get("data-tip", "") if link is not None else ""
            if link is None or lmatrix is None or tbox is None:
                result["reason"] = "link or target not measurable"
            elif not tip_attr:
                result["reason"] = "no data-tip; edit the connector manually"
            elif not axis_aligned(lmatrix):
                result["reason"] = "connector group is rotated; edit manually"
            else:
                tx, ty = [float(v) for v in re.split(r"[,\s]+", tip_attr.strip()) if v][:2]
                tip = apply(lmatrix, tx, ty)
                lines = [c for c in link.iter() if local(c.tag) == "line"]
                start = apply(lmatrix, float(lines[0].attrib.get("x1", 0)), float(lines[0].attrib.get("y1", 0))) if lines else None
                new_tip = ray_box_entry(start, tip, tbox) if start else None
                if new_tip is None:
                    result["reason"] = "connector does not point at the target; reroute manually"
                else:
                    delta = local_delta(lmatrix, new_tip[0] - tip[0], new_tip[1] - tip[1])
                    for line in lines:
                        shift_attr(line, "x2", delta[0])
                        shift_attr(line, "y2", delta[1])
                    for poly in [c for c in link.iter() if local(c.tag) == "polygon"]:
                        nums = [float(v) for v in re.split(r"[,\s]+", poly.attrib.get("points", "").strip()) if v]
                        nums[0::2] = [v + delta[0] for v in nums[0::2]]
                        nums[1::2] = [v + delta[1] for v in nums[1::2]]
                        poly.set("points", ",".join(f"{x:.3f},{y:.3f}" for x, y in zip(nums[0::2], nums[1::2])))
                    link.set("data-tip", f"{tx + delta[0]:.3f},{ty + delta[1]:.3f}")
                    result.update(applied=True, change=f"extended connector '{ids[0]}' to the edge of '{ids[1]}'")
        else:
            result["reason"] = "no automatic fix for this code"
        results.append(result)
    return results


def ray_box_entry(origin, tip, box):
    """Point where the ray origin->tip first enters the box, or None."""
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
        log("[qa_svg] Inkscape calibration failed; using fonttools measurement")
        return base, {"name": "fonttools", "complete": True, "calibration": engine.calibration}
    engine.load(path)
    return engine, {"name": "inkscape", "complete": True, "calibration": engine.calibration}


def main():
    parser = argparse.ArgumentParser(description="Geometry and structure QA for editable SVG.")
    parser.add_argument("svg", type=Path)
    parser.add_argument("--json", action="store_true", help="write the report as JSON to stdout")
    parser.add_argument("--engine", default="auto", choices=["auto", "fonttools", "inkscape", "approximate"])
    parser.add_argument("--tolerance-mm", type=float, default=0.6, help="geometric tolerance in millimetres")
    parser.add_argument("--allow-raster", action="store_true")
    parser.add_argument("--fix", type=Path, help="write a copy with deterministic fixes applied; never touches the input")
    args = parser.parse_args()

    if not args.svg.is_file():
        log(f"[qa_svg] file missing: {args.svg}")
        return 2
    try:
        tree = ET.parse(args.svg)
    except (OSError, ET.ParseError) as exc:
        log(f"[qa_svg] cannot parse: {exc}")
        return 2
    root = tree.getroot()
    try:
        engine, engine_info = build_engine(args.engine, args.svg, Units(root), root)
        doc = Document(root, engine)
    except Unavailable as exc:
        log(f"[qa_svg] {exc}")
        return 2
    engine_info.update(engine.summary())
    if engine.substituted:
        engine_info["note"] = "some glyphs were measured with a fallback font; verify rendering"

    findings = run_checks(doc, args.tolerance_mm, args.allow_raster)
    if engine.unresolved:
        findings.append(finding("font_unresolved", [], "warning",
                                "Font families not found on this system; a fallback was used for measurement: "
                                + ", ".join(engine.unresolved)))
    if not engine_info["complete"]:
        for f in findings:
            if f["code"] in ("text_overlap", "outside_canvas", "overflow", "arrow_gap") and f["severity"] == "error":
                f["severity"] = "warning"
                f["message"] += " (approximate measurement)"
        findings.append(finding("measurement_incomplete", [], "warning",
                                "Text bounds were estimated, not measured: " + engine_info.get("reason", "")))
    counts = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        counts[f["severity"]] += 1

    legacy = None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from check_svg import inspect_svg
        legacy = inspect_svg(args.svg, args.allow_raster)
    except Exception as exc:  # legacy checker is optional
        legacy = {"unavailable": str(exc)}

    report = {
        "file": str(args.svg),
        "engine": engine_info,
        "canvas": {"viewBox": list(doc.units.canvas), "width_mm": round(doc.units.width_mm, 3),
                   "height_mm": round(doc.units.height_mm, 3),
                   "mm_per_unit": [round(v, 5) for v in doc.units.mm_per_unit]},
        "tolerance_mm": args.tolerance_mm,
        "summary": {"editable_text_objects": doc.text_count, "raster_images": len(doc.images),
                    "named_objects": len(doc.all_ids), "errors": counts["error"],
                    "warnings": counts["warning"], "infos": counts["info"]},
        "findings": findings,
        "legacy": legacy,
    }
    if args.fix:
        report["fixes"] = apply_fixes(doc, findings, args.tolerance_mm)
        ET.register_namespace("", SVG_NS)
        ET.register_namespace("xlink", XLINK_NS)
        args.fix.parent.mkdir(parents=True, exist_ok=True)
        args.fix.write_text(ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{args.svg}: {counts['error']} error(s), {counts['warning']} warning(s), {counts['info']} info; engine={engine_info['name']}")
        for f in findings:
            print(f"  [{f['severity']}] {f['code']}  ids={','.join(f['ids']) or '-'}  {f['message']}")
        for fix in report.get("fixes", []):
            print(f"  fix {fix['code']}: {'applied' if fix['applied'] else 'not applied'} {fix.get('change', fix.get('reason', ''))}")
    if counts["error"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
