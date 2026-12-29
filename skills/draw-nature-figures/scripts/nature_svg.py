"""Small editable-SVG toolkit for the approved Nature-inspired figure style.

Use Figure(width, height, title, transparent=False). Methods accept logical
canvas units: text, line, path, rect, circle, arrow, card and energy_landscape.
Use `with fig.group("name"):` for named objects. Color arguments accept either
a key from COLORS or an arbitrary CSS color. Save with fig.save(svg_path), then
optionally fig.export(svg_path, formats=("pdf", "png"), png_width=2400).

SVG writing uses only the standard library; export requires Inkscape. Landscape
geometry is illustrative, so label it schematic. This module does not validate
scientific meaning, physical typography or final rendering.
"""

from contextlib import contextmanager
from html import escape
import os
from pathlib import Path
import math
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
try:
    import journal_presets as _jp
    COLORS = dict(_jp.PERSONAL_COLORS)
except ImportError:  # pragma: no cover
    _jp = None
    COLORS = {
        "ink": "#223245", "muted": "#657487", "line": "#D8DFE7",
        "blue": "#527FA2", "blue_light": "#DCE7EF",
        "purple": "#7C6BA3", "purple_light": "#E8E2F0",
        "teal": "#58948D", "teal_light": "#D9EBE6",
        "orange": "#C99455", "orange_light": "#F2E5D6",
        "slate": "#A4AFBB", "membrane": "#A7BAC8",
    }


def find_inkscape():
    """Return the Inkscape executable, probing PATH and common install dirs."""
    found = shutil.which("inkscape")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA")
    candidates = [
        r"C:\Program Files\Inkscape\bin\inkscape.exe",
        r"C:\Program Files (x86)\Inkscape\bin\inkscape.exe",
        os.path.join(local, "Programs", "Inkscape", "bin", "inkscape.exe") if local else "",
        "/Applications/Inkscape.app/Contents/MacOS/inkscape",
        "/usr/bin/inkscape", "/usr/local/bin/inkscape", "/opt/homebrew/bin/inkscape",
        "/var/lib/flatpak/exports/bin/org.inkscape.Inkscape",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def color(value):
    return COLORS.get(value, value)


def attrs(**values):
    return " ".join(
        f'{key.replace("_", "-")}="{escape(str(value), quote=True)}"'
        for key, value in values.items() if value is not None
    )


class Figure:
    def __init__(self, width, height, title, transparent=False, width_mm=None, height_mm=None, font_family=None):
        if width <= 0 or height <= 0:
            raise ValueError("Canvas dimensions must be positive")
        self.width, self.height, self.title = width, height, title
        self.width_mm = width_mm
        self.height_mm = height_mm
        self.font_family = font_family or "Arial, Helvetica, sans-serif"
        self.elements = []
        self._ids = set()
        self._open_groups = 0
        if not transparent:
            self.rect(0, 0, width, height, fill="#FFFFFF")

    @classmethod
    def from_journal(cls, title, journal="nature", column="full", aspect=0.62,
                     logical_width=1600, transparent=False):
        """Create a Figure with explicit physical mm width/height matching a journal preset."""
        if _jp is None:
            raise RuntimeError("journal_presets module is required for Figure.from_journal")
        spec = _jp.get_journal_spec(journal)
        w_mm = _jp.resolve_width_mm(journal, column)
        h_mm = round(w_mm * float(aspect), 3)
        logical_height = round(logical_width * float(aspect), 3)
        fonts = ", ".join(spec["font_sans_journal"] + ["sans-serif"])
        return cls(logical_width, logical_height, title, transparent=transparent,
                   width_mm=w_mm, height_mm=h_mm, font_family=fonts)

    def _unique_id(self, base):
        name, index = base, 2
        while name in self._ids:
            name = f"{base}-{index}"
            index += 1
        self._ids.add(name)
        return name

    def _el(self, tag, **values):
        if values.get("id"):
            self._ids.add(str(values["id"]))
        self.elements.append(f"<{tag} {attrs(**values)}/>")

    @contextmanager
    def group(self, name, transform=None, **extra):
        """Named group; extra attributes are written as-is (e.g. data_target="box")."""
        base = name
        index = 2
        while name in self._ids:
            name = f"{base}-{index}"
            index += 1
        self._ids.add(name)
        self.elements.append(f'<g {attrs(id=name, transform=transform, **extra)}>')
        self._open_groups += 1
        try:
            yield self
        finally:
            self.elements.append("</g>")
            self._open_groups -= 1

    def text(self, x, y, value, size=26, weight=500, fill="ink", anchor="start", **kw):
        self.elements.append(
            f'<text {attrs(x=x, y=y, font_size=size, font_weight=weight, fill=color(fill), text_anchor=anchor, **kw)}>'
            f'{escape(str(value))}</text>'
        )

    def line(self, x1, y1, x2, y2, stroke="line", sw=2, **kw):
        self._el("line", x1=x1, y1=y1, x2=x2, y2=y2,
                 stroke=color(stroke), stroke_width=sw, stroke_linecap="round", **kw)

    def path(self, d, stroke="ink", fill="none", sw=2, **kw):
        self._el("path", d=d, stroke=color(stroke), fill=color(fill),
                 stroke_width=sw, stroke_linecap="round", stroke_linejoin="round", **kw)

    def rect(self, x, y, width, height, fill="none", stroke=None, rx=0, sw=2, **kw):
        self._el("rect", x=x, y=y, width=width, height=height,
                 fill=color(fill), stroke=color(stroke), rx=rx, stroke_width=sw, **kw)

    def circle(self, x, y, radius, fill="blue", stroke=None, sw=2, **kw):
        self._el("circle", cx=x, cy=y, r=radius, fill=color(fill),
                 stroke=color(stroke), stroke_width=sw, **kw)

    def ellipse(self, cx, cy, rx, ry, fill="blue_light", stroke="blue", sw=2, **kw):
        self._el("ellipse", cx=cx, cy=cy, rx=rx, ry=ry, fill=color(fill),
                 stroke=color(stroke), stroke_width=sw, **kw)

    def polygon(self, points, fill="blue_light", stroke="blue", sw=2, **kw):
        pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in points)
        self._el("polygon", points=pts, fill=color(fill), stroke=color(stroke),
                 stroke_width=sw, stroke_linejoin="round", **kw)

    def polyline(self, points, stroke="ink", sw=2, fill="none", **kw):
        pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in points)
        self._el("polyline", points=pts, fill=color(fill), stroke=color(stroke),
                 stroke_width=sw, stroke_linecap="round", stroke_linejoin="round", **kw)

    def arrow(self, x1, y1, x2, y2, stroke="muted", sw=2.5, head=9, dashed=False, target=None, name=None):
        """Straight connector with a triangular head. Every arrow group carries data-tip and
        data-qa-arrow="1" so qa_svg can inspect it; pass target=<object id> (and optionally
        name=<group id>) to enable the target-edge gap check."""
        tip = (round(x2, 3), round(y2, 3))
        gid = name or f"arrow-{len(self._ids)}"
        extra = {"data-tip": f"{tip[0]},{tip[1]}", "data-qa-arrow": "1"}
        if target:
            extra["data-target"] = target
        with self.group(gid, **extra):
            self._arrow_geometry(x1, y1, x2, y2, stroke, sw, head, dashed)

    def _arrowhead(self, x2, y2, angle, stroke, head):
        points = [
            (x2, y2),
            (x2 - head * math.cos(angle) + head * 0.5 * math.sin(angle),
             y2 - head * math.sin(angle) - head * 0.5 * math.cos(angle)),
            (x2 - head * math.cos(angle) - head * 0.5 * math.sin(angle),
             y2 - head * math.sin(angle) + head * 0.5 * math.cos(angle)),
        ]
        self._el("polygon", points=" ".join(f"{x:.3f},{y:.3f}" for x, y in points),
                 fill=color(stroke))

    def _arrow_geometry(self, x1, y1, x2, y2, stroke, sw, head, dashed):
        self.line(x1, y1, x2, y2, stroke, sw,
                  stroke_dasharray="8 7" if dashed else None)
        th = math.atan2(y2-y1, x2-x1)
        self._arrowhead(x2, y2, th, stroke, head)

    def curved_arrow(self, x1, y1, x2, y2, cx=None, cy=None, bend=0.22,
                     stroke="muted", sw=2.5, head=9, dashed=False, target=None, name=None):
        """Smooth quadratic Bezier arrow with exact end-tangent head and QA metadata."""
        if cx is None or cy is None:
            mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            dx, dy = x2 - x1, y2 - y1
            cx = mx - dy * bend
            cy = my + dx * bend
        tip = (round(x2, 3), round(y2, 3))
        gid = name or f"curved-arrow-{len(self._ids)}"
        extra = {"data-tip": f"{tip[0]},{tip[1]}", "data-qa-arrow": "1"}
        if target:
            extra["data-target"] = target
        d = f"M{x1:.3f} {y1:.3f} Q{cx:.3f} {cy:.3f} {x2:.3f} {y2:.3f}"
        with self.group(gid, **extra):
            self.path(d, stroke=stroke, fill="none", sw=sw,
                      stroke_dasharray="8 7" if dashed else None)
            th = math.atan2(y2 - cy, x2 - cx)
            self._arrowhead(x2, y2, th, stroke, head)

    def orthogonal_arrow(self, points, stroke="muted", sw=2.5, head=9, dashed=False,
                         radius=10, target=None, name=None):
        """Multi-segment Manhattan/routed arrow with optional rounded corners and QA metadata."""
        pts = [(float(x), float(y)) for x, y in points]
        if len(pts) < 2:
            raise ValueError("orthogonal_arrow requires at least 2 points")
        x2, y2 = pts[-1]
        x_prev, y_prev = pts[-2]
        tip = (round(x2, 3), round(y2, 3))
        gid = name or f"ortho-arrow-{len(self._ids)}"
        extra = {"data-tip": f"{tip[0]},{tip[1]}", "data-qa-arrow": "1"}
        if target:
            extra["data-target"] = target
        cmds = [f"M{pts[0][0]:.3f} {pts[0][1]:.3f}"]
        for i in range(1, len(pts) - 1):
            p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
            v1x, v1y = p1[0] - p0[0], p1[1] - p0[1]
            v2x, v2y = p2[0] - p1[0], p2[1] - p1[1]
            l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            r = min(float(radius), 0.45 * l1, 0.45 * l2) if (l1 > 0 and l2 > 0 and radius > 0) else 0.0
            if r > 0.5:
                ax, ay = p1[0] - v1x / l1 * r, p1[1] - v1y / l1 * r
                bx, by = p1[0] + v2x / l2 * r, p1[1] + v2y / l2 * r
                cmds.append(f"L{ax:.3f} {ay:.3f} Q{p1[0]:.3f} {p1[1]:.3f} {bx:.3f} {by:.3f}")
            else:
                cmds.append(f"L{p1[0]:.3f} {p1[1]:.3f}")
        cmds.append(f"L{x2:.3f} {y2:.3f}")
        with self.group(gid, **extra):
            self.path(" ".join(cmds), stroke=stroke, fill="none", sw=sw,
                      stroke_dasharray="8 7" if dashed else None)
            th = math.atan2(y2 - y_prev, x2 - x_prev)
            self._arrowhead(x2, y2, th, stroke, head)

    def inhibitory_arrow(self, x1, y1, x2, y2, stroke="orange", sw=2.4, bar=12,
                         dashed=False, target=None, name=None):
        """Biomedical T-bar inhibition/blockade connector (—|) with QA metadata."""
        tip = (round(x2, 3), round(y2, 3))
        gid = name or f"inhibit-{len(self._ids)}"
        extra = {"data-tip": f"{tip[0]},{tip[1]}", "data-qa-arrow": "1"}
        if target:
            extra["data-target"] = target
        th = math.atan2(y2 - y1, x2 - x1)
        px, py = -math.sin(th) * (bar * 0.5), math.cos(th) * (bar * 0.5)
        with self.group(gid, **extra):
            self.line(x1, y1, x2, y2, stroke, sw,
                      stroke_dasharray="8 7" if dashed else None)
            self.line(x2 - px, y2 - py, x2 + px, y2 + py, stroke, sw * 1.15)

    @staticmethod
    def _estimate_width(s, size):
        return sum(size * (0.92 if ord(c) > 0x2E80 else (0.30 if c in " il.,:;|'!" else 0.56)) for c in str(s))

    def multiline_text(self, x, y, text, max_width, size=22, line_height=1.35,
                       weight=400, fill="ink", anchor="start", data_container=None, **kw):
        """Draw word-wrapped text lines and return total block height in logical units."""
        lines = self._wrap_lines(text, max(20, max_width), size) or [""]
        step = size * line_height
        for i, line in enumerate(lines):
            self.text(x, y + i * step, line, size=size, weight=weight, fill=fill,
                      anchor=anchor, data_container=data_container, **kw)
        return len(lines) * step

    def badge(self, x, y, text, color="blue", size=18, pad_x=14, pad_y=8,
              filled=False, name=None):
        """Draw an auto-sized rounded status/hypothesis pill with container QA link."""
        gid = self._unique_id(name or "badge")
        frame_id = self._unique_id(f"{gid}-frame")
        w = max(44.0, self._estimate_width(text, size) * 1.12 + pad_x * 2)
        h = size + pad_y * 2
        bg = f"{color}_light" if (filled and f"{color}_light" in COLORS) else ("#FFFFFF" if not filled else color)
        txt_col = color if not filled else ("ink" if f"{color}_light" in COLORS else "#FFFFFF")
        with self.group(gid):
            self.rect(x, y, round(w, 2), round(h, 2), fill=bg, stroke=color, rx=round(h / 2, 2),
                      sw=1.6, id=frame_id, **{"data-panel-frame": "1"})
            self.text(round(x + w / 2, 2), round(y + h * 0.5 + size * 0.34, 2), text,
                      size=size, weight=600, fill=txt_col, anchor="middle", data_container=frame_id)
        return (round(w, 2), round(h, 2))

    def callout(self, x, y, target_x, target_y, text, subtext="", color="blue",
                align="left", size=20, name=None):
        """Draw a leader-line molecular callout with anchor dot and optional subtitle."""
        gid = self._unique_id(name or "callout")
        anchor = "start" if align == "left" else "end"
        dx = 12 if align == "left" else -12
        elbow_x = x - dx * 0.4
        with self.group(gid):
            self.polyline([(target_x, target_y), (elbow_x, y - size * 0.25), (x, y - size * 0.25)],
                          stroke="muted", sw=1.5)
            self.circle(target_x, target_y, 3.8, fill=color, stroke="#FFFFFF", sw=1.2)
            self.text(x + dx * 0.6, y, text, size=size, weight=600, fill=color, anchor=anchor)
            if subtext:
                self.text(x + dx * 0.6, y + size * 1.32, subtext, size=round(size * 0.84, 1),
                          weight=400, fill="muted", anchor=anchor)

    @property
    def bio(self):
        """Lazy accessor for biomedical diagram primitives in scripts/bio_primitives.py."""
        import bio_primitives
        return bio_primitives.BioKit(self)

    @staticmethod
    def _wrap_lines(text, max_units, size):
        words = str(text).split()
        if not words:
            return []
        def width(s):
            return sum(size * (0.92 if ord(c) > 0x2E80 else (0.30 if c in " il.,:;|'!" else 0.55)) for c in s)
        lines, cur = [], ""
        for w in words:
            cand = (cur + " " + w).strip()
            if cur and width(cand) > max_units:
                lines.append(cur)
                cur = w
            else:
                cur = cand
        if cur:
            lines.append(cur)
        return lines

    def card(self, x, y, width, height, number, title, subtitle="", color="blue"):
        """Draw a card with an independently identifiable frame rect (`panel-N-frame`).
        Title and subtitle wrap to fit the frame and carry data-container pointing to it;
        card height expands if needed so wrapped text never spills outside the frame."""
        if width <= 0 or height <= 0:
            raise ValueError("Card width and height must be positive")
        gid = f"panel-{number}"
        frame_id = self._unique_id(f"panel-{number}-frame")
        title_lines = self._wrap_lines(title, max(20, width - 85), 28) or [str(title)]
        subtitle_lines = self._wrap_lines(subtitle, max(20, width - 44), 23) if subtitle else []
        sub_start = y + 90 + max(0, len(title_lines) - 1) * 33
        divider_y = (sub_start + (len(subtitle_lines) - 1) * 28 + 20) if subtitle_lines else (y + 96 + max(0, len(title_lines) - 1) * 33)
        actual_h = max(height, divider_y - y + 18)
        with self.group(gid):
            self.rect(x, y, width, actual_h, "#FFFFFF", "line", 15, 1.6, id=frame_id, **{"data-panel-frame": "1"})
            self.line(x+18, y, x+width-18, y, color, 4)
            self.circle(x+30, y+42, 18, color)
            self.text(x+30, y+50, number, size=24, weight=700,
                      fill="#FFFFFF", anchor="middle", data_container=frame_id)
            for i, line in enumerate(title_lines):
                self.text(x+61, y+51 + i*33, line, size=28, weight=700, data_container=frame_id)
            for i, line in enumerate(subtitle_lines):
                self.text(x+22, sub_start + i*28, line, size=23, fill="muted", data_container=frame_id)
            self.line(x+20, divider_y, x+width-20, divider_y)
        return actual_h

    def energy_landscape(self, x, y, width=350, height=220):
        """Draw an illustrative full multi-basin surface, not a measured landscape."""
        if width <= 0 or height <= 0:
            raise ValueError("Landscape dimensions must be positive")
        def energy(u, v):
            return (.36+.21*(u*u+v*v)+.10*math.sin(4*u)*math.cos(3*v)
                    -.49*math.exp(-((u-.38)**2+(v+.28)**2)/.105)
                    -.32*math.exp(-((u+.48)**2+(v-.30)**2)/.14)
                    +.23*math.exp(-((u+.24)**2+(v+.50)**2)/.12))
        def project(u, v):
            return (x+width/2+width*(.30*u-.185*v),
                    y+height*(.64+.14*u+.12*v-.54*energy(u,v)))
        def tint(z):
            t=max(0, min(1, (z+.1)))**.6
            lo=(158,153,188); hi=(224,234,241)
            return "#"+"".join(f"{round(a+(b-a)*t):02x}" for a,b in zip(lo,hi))
        with self.group("schematic-energy-landscape"):
            self.arrow(x+.025*width, y+.90*height, x+.025*width,
                       y+.08*height, "slate", 1.6, 6)
            self.text(x, y+.055*height, "E", size=20, fill="muted")
            patches=[]
            nu,nv=25,21
            for i in range(nu):
                for j in range(nv):
                    u=-1+2*i/nu;v=-1+2*j/nv
                    vertices=[(u,v),(u+2/nu,v),(u+2/nu,v+2/nv),(u,v+2/nv)]
                    patches.append((u+v,vertices))
            for _,vertices in sorted(patches,key=lambda q:q[0]):
                z=sum(energy(u,v) for u,v in vertices)/4
                points=[project(u,v) for u,v in vertices]
                self._el("polygon", points=" ".join(f"{a:.3f},{b:.3f}" for a,b in points),
                         fill=tint(z),stroke="#AEBFCC",stroke_width=.5)
            points=[]
            for k in range(45):
                t=k/44
                u=-.79+1.17*t;v=-.78+.50*t+.10*math.sin(math.pi*t)
                a,b=project(u,v);points.append((a,b-2))
            self.path("M"+" L".join(f"{a:.3f} {b:.3f}" for a,b in points),
                      "orange",sw=2.4,stroke_dasharray="4 4")
            self.circle(*points[0],3,"#FFFFFF","orange",1.5)
            self.circle(*points[-1],4,"orange","#FFFFFF",1.3)

    def save(self, destination):
        if self._open_groups:
            raise ValueError("Finish named groups before saving")
        destination=Path(destination)
        destination.parent.mkdir(parents=True,exist_ok=True)
        w_attr = f"{self.width_mm:g}mm" if self.width_mm else f"{self.width}"
        h_attr = f"{self.height_mm:g}mm" if self.height_mm else f"{self.height}"
        content=(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w_attr}" '
                 f'height="{h_attr}" viewBox="0 0 {self.width} {self.height}">\n'
                 f'<title>{escape(self.title)}</title>\n'
                 f'<g font-family="{escape(self.font_family, quote=True)}">\n'
                 +'\n'.join(self.elements)+'\n</g>\n</svg>\n')
        ET.fromstring(content)
        destination.write_text(content,encoding="utf-8")
        return destination

    @staticmethod
    def export(svg_path, formats=("pdf","png"), png_width=2400):
        svg_path=Path(svg_path).resolve()
        if not svg_path.is_file():
            raise FileNotFoundError(svg_path)
        if any(fmt not in ("pdf","png") for fmt in formats):
            raise ValueError("Supported export formats: pdf, png")
        executable=find_inkscape()
        if not executable:
            raise RuntimeError("Inkscape is required for vector PDF and PNG export")
        outputs=[]
        for fmt in formats:
            output=svg_path.with_suffix("."+fmt)
            command=[executable,str(svg_path),"--export-type="+fmt,
                     "--export-filename="+str(output)]
            if fmt=="png":
                command.append("--export-width="+str(png_width))
            subprocess.run(command,check=True,capture_output=True,text=True)
            outputs.append(output)
        return outputs
