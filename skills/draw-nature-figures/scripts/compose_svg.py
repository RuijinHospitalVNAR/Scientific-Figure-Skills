"""Compose existing editable SVG panels into one multi-panel figure with a fixed physical width.

    python compose_svg.py --panels a.svg b.svg --labels a b --width-mm 180 --out OUT --name M1
    python compose_svg.py --panels schematic.svg D1.svg --relative-widths 1 1.3 --titles "..." "..." --out OUT --name M2

Each panel keeps its own viewBox and aspect ratio, is embedded as a nested <svg> with a
computed mm position, and has every id, url(#id), href and CSS #id reference rewritten with
a panel prefix. Panels containing <script> or external links are refused; inputs are never
modified. Export (PDF via Inkscape, PNG) and verification (page size, extracted text, fonts,
raster count, colour presence) are recorded in NAME_compose.json.
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)
URL_RE = re.compile(r"url\(\s*['\"]?#([^'\"\s)]+)['\"]?\s*\)")
PX_MM = 25.4 / 96
UNIT_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": PX_MM, "q": 25.4 / 40}
LABEL_FONT = "Arial, Helvetica, sans-serif"
INK, MUTED = "#223245", "#657487"

sys.path.insert(0, str(Path(__file__).resolve().parent))


def local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def log(*parts):
    print(*parts, file=sys.stderr)


def length_mm(value):
    m = re.fullmatch(r"\s*(-?\d*\.?\d+)\s*(mm|cm|in|pt|pc|px|q)?\s*", value or "")
    if not m:
        return None
    return float(m.group(1)) * UNIT_MM[m.group(2) or "px"]


def panel_geometry(root, path):
    vb = [float(v) for v in re.split(r"[,\s]+", root.get("viewBox", "").strip()) if v] if root.get("viewBox") else None
    w_mm, h_mm = length_mm(root.get("width")), length_mm(root.get("height"))
    if vb and len(vb) == 4 and vb[2] > 0 and vb[3] > 0:
        aspect = vb[2] / vb[3]
        if w_mm and h_mm and abs(w_mm / h_mm - aspect) > 0.02 * aspect:
            log(f"[compose] {path.name}: width/height ratio differs from viewBox; using the viewBox")
        return {"viewBox": vb, "aspect": aspect, "declared_mm": [w_mm, h_mm]}
    if w_mm and h_mm and w_mm > 0 and h_mm > 0:
        return {"viewBox": [0.0, 0.0, w_mm / PX_MM, h_mm / PX_MM], "aspect": w_mm / h_mm, "declared_mm": [w_mm, h_mm]}
    raise SystemExit(f"[compose] {path.name}: no usable viewBox or physical size")


def refuse_untrusted(root, path):
    problems = []
    for el in root.iter():
        if local(el.tag) == "script":
            problems.append("script element")
        for key, value in el.attrib.items():
            if (key.split("}")[-1] == "href") and re.match(r"^\s*(https?:)?//", value):
                problems.append(f"external link {value[:40]}")
    if problems:
        raise SystemExit(f"[compose] {path.name} refused: " + "; ".join(sorted(set(problems))))


def rewrite_ids(root, prefix):
    """Prefix every id and every reference to it (url(#), href, aria-*, CSS text)."""
    mapping = {}
    for el in root.iter():
        ident = el.get("id")
        if ident:
            mapping[ident] = prefix + ident
    for el in root.iter():
        ident = el.get("id")
        if ident:
            el.set("id", mapping[ident])
        for key, value in list(el.attrib.items()):
            new = value
            for old, renamed in mapping.items():
                new = new.replace(f"url(#{old})", f"url(#{renamed})").replace(f"url('#{old}')", f"url('#{renamed}')")
                new = new.replace(f"url(#{old} ", f"url(#{renamed} ")
                if key.split("}")[-1] == "href" and new == f"#{old}":
                    new = f"#{renamed}"
            if key in ("aria-labelledby", "aria-describedby", "begin", "end", "repeatCount"):
                new = " ".join(mapping.get(tok, tok) for tok in new.split())
            if new != value:
                el.set(key, new)
        if local(el.tag) == "style" and el.text:
            text = el.text
            for old, renamed in mapping.items():
                text = re.sub(r"url\(\s*['\"]?#%s['\"]?\s*\)" % re.escape(old), f"url(#{renamed})", text)
                text = re.sub(r"#%s(?![\w-])" % re.escape(old), f"#{renamed}", text)
            el.text = text
    return mapping


def compose(panels, labels, width_mm, gutter_mm, relative, titles, title_mm, label_mm, margin_mm, equal_height=False):
    height_max = 0
    specs = []
    available = width_mm - margin_mm * 2 - gutter_mm * (len(panels) - 1)
    geometries = [panel_geometry(root, path) for (path, root) in panels]
    if equal_height:
        # one shared height H; widths follow each aspect exactly, so no panel is distorted
        height = available / sum(g["aspect"] for g in geometries)
        sizes = [(height * g["aspect"], height) for g in geometries]
        relative = [1.0] * len(panels)
    else:
        total_rel = sum(relative)
        sizes = [(available * rel / total_rel, available * rel / total_rel / g["aspect"]) for g, rel in zip(geometries, relative)]
    x = margin_mm
    title_band = title_mm * 1.6 if any(titles) else 0.0
    label_band = label_mm * 1.4
    for (path, root), geo, (w, h) in zip(panels, geometries, sizes):
        specs.append({"path": str(path), "root": root, "geo": geo, "x": x, "y": margin_mm + title_band + label_band,
                      "w": w, "h": h})
        height_max = max(height_max, h)
        x += w + gutter_mm
    height = margin_mm * 2 + title_band + label_band + height_max
    out = ET.Element(f"{{{SVG_NS}}}svg", {
        "width": f"{width_mm:g}mm", "height": f"{height:.3f}mm", "viewBox": f"0 0 {width_mm:g} {height:.3f}",
        "font-family": LABEL_FONT,
    })
    ET.SubElement(out, f"{{{SVG_NS}}}title").text = "Composite figure"
    ET.SubElement(out, f"{{{SVG_NS}}}rect", {"width": f"{width_mm:g}", "height": f"{height:.3f}", "fill": "#FFFFFF"})
    layout = []
    for spec, label, title in zip(specs, labels, titles):
        prefix = f"{label}-"
        root = copy.deepcopy(spec["root"])
        mapping = rewrite_ids(root, prefix)
        root.set("id", f"panel-{label}")
        root.set("x", f"{spec['x']:.3f}")
        root.set("y", f"{spec['y']:.3f}")
        root.set("width", f"{spec['w']:.3f}")
        root.set("height", f"{spec['h']:.3f}")
        root.set("viewBox", " ".join(f"{v:g}" for v in spec["geo"]["viewBox"]))
        for attr in ("version",):
            root.attrib.pop(attr, None)
        out.append(root)
        ET.SubElement(out, f"{{{SVG_NS}}}text", {
            "id": f"label-{label}", "x": f"{spec['x']:.3f}", "y": f"{margin_mm + label_mm:.3f}",
            "font-size": f"{label_mm:.2f}", "font-weight": "700", "fill": INK}).text = label
        if title:
            ET.SubElement(out, f"{{{SVG_NS}}}text", {
                "id": f"title-{label}", "x": f"{spec['x'] + label_mm * 0.9:.3f}", "y": f"{margin_mm + label_mm:.3f}",
                "font-size": f"{title_mm:.2f}", "font-weight": "400", "fill": MUTED}).text = title
        layout.append({"label": label, "id": f"panel-{label}", "x_mm": round(spec["x"], 3), "y_mm": round(spec["y"], 3),
                       "width_mm": round(spec["w"], 3), "height_mm": round(spec["h"], 3),
                       "aspect": round(spec["geo"]["aspect"], 4), "ids_rewritten": len(mapping)})
    return out, {"width_mm": width_mm, "height_mm": round(height, 3), "panels": layout,
                 "gutter_mm": gutter_mm, "margin_mm": margin_mm}


def verify(svg_path, panel_texts, expect_colors):
    result = {"svg": str(svg_path)}
    root = ET.parse(svg_path).getroot()
    ids = [el.get("id") for el in root.iter() if el.get("id")]
    result["duplicate_ids"] = sorted({i for i in ids if ids.count(i) > 1})
    all_ids = set(ids)
    unresolved = []
    for el in root.iter():
        for key, value in el.attrib.items():
            for ref in URL_RE.findall(value):
                if ref not in all_ids:
                    unresolved.append(ref)
            if key.split("}")[-1] == "href" and value.startswith("#") and value[1:] not in all_ids:
                unresolved.append(value[1:])
        if local(el.tag) == "style" and el.text:
            for ref in re.findall(r"url\(\s*['\"]?#([^'\"\s)]+)", el.text):
                if ref not in all_ids:
                    unresolved.append(ref)
    result["unresolved_refs"] = sorted(set(unresolved))
    result["named_objects"] = len(all_ids)
    result["text_objects"] = sum(1 for el in root.iter() if local(el.tag) == "text" and "".join(el.itertext()).strip())
    result["raster_images"] = sum(1 for el in root.iter() if local(el.tag) == "image")
    pdf = svg_path.with_suffix(".pdf")
    png = svg_path.with_suffix(".png")
    if pdf.is_file():
        try:
            import pymupdf
            doc = pymupdf.open(pdf)
            page = doc[0]
            text = page.get_text()
            result["pdf"] = {
                "page_mm": [round(page.rect.width / 72 * 25.4, 2), round(page.rect.height / 72 * 25.4, 2)],
                "texts_found": {t: (t in text) for t in panel_texts},
                "fonts": sorted({f[3] for f in page.get_fonts(full=True)}),
                "raster_images": len(page.get_images()),
            }
        except ImportError:
            result["pdf"] = "unverified: PyMuPDF not installed"
        except Exception as exc:
            result["pdf"] = f"unverified: {exc}"
    if png.is_file():
        try:
            from PIL import Image
            im = Image.open(png).convert("RGB")
            found = {}
            for name, hex_color in expect_colors.items():
                target = tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
                px = im.load()
                count = 0
                for yy in range(0, im.height, 2):
                    for xx in range(0, im.width, 2):
                        p = px[xx, yy]
                        if abs(p[0] - target[0]) + abs(p[1] - target[1]) + abs(p[2] - target[2]) < 40:
                            count += 1
                found[name] = count
            result["png"] = {"width_px": im.width, "height_px": im.height, "color_hits": found}
        except ImportError:
            result["png"] = "unverified: Pillow not installed"
    return result


def main():
    parser = argparse.ArgumentParser(description="Compose editable SVG panels at a fixed physical width.")
    parser.add_argument("--panels", type=Path, nargs="+", required=True)
    parser.add_argument("--labels", nargs="+", default=None)
    parser.add_argument("--titles", nargs="*", default=None)
    parser.add_argument("--width-mm", type=float, default=180)
    parser.add_argument("--gutter-mm", type=float, default=4)
    parser.add_argument("--margin-mm", type=float, default=2)
    parser.add_argument("--relative-widths", type=float, nargs="+", default=None)
    parser.add_argument("--equal-height", action="store_true", help="share one panel height; widths follow aspect ratios")
    parser.add_argument("--label-mm", type=float, default=3.5)
    parser.add_argument("--title-mm", type=float, default=2.8)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", default="composite")
    parser.add_argument("--export", nargs="*", default=["pdf", "png"], choices=["pdf", "png"])
    parser.add_argument("--png-width", type=int, default=2400)
    args = parser.parse_args()

    labels = args.labels or [chr(ord("a") + i) for i in range(len(args.panels))]
    titles = args.titles if args.titles is not None else []
    titles += [""] * (len(args.panels) - len(titles))
    relative = args.relative_widths or [1.0] * len(args.panels)
    if not (len(labels) == len(relative) == len(args.panels) == len(titles)):
        parser.error("--panels, --labels, --titles and --relative-widths must have the same count")
    panels = []
    for path in args.panels:
        if not path.is_file():
            raise SystemExit(f"[compose] missing panel: {path}")
        root = ET.parse(path).getroot()
        if local(root.tag) != "svg":
            raise SystemExit(f"[compose] {path.name}: root is not svg")
        refuse_untrusted(root, path)
        panels.append((path, root))
    out, layout = compose(panels, labels, args.width_mm, args.gutter_mm, relative, titles, args.title_mm, args.label_mm, args.margin_mm, args.equal_height)
    args.out.mkdir(parents=True, exist_ok=True)
    svg_path = args.out / f"{args.name}.svg"
    svg_path.write_text(ET.tostring(out, encoding="unicode") + "\n", encoding="utf-8")

    export_note = None
    if args.export:
        try:
            from nature_svg import Figure
            Figure.export(svg_path, formats=tuple(args.export), png_width=args.png_width)
        except Exception as exc:
            export_note = f"export failed: {exc}"
            log("[compose]", export_note)
    panel_texts = [t for t in labels]
    for root in [p[1] for p in panels]:
        panel_texts += ["".join(el.itertext()).strip() for el in root.iter() if local(el.tag) == "text" and "".join(el.itertext()).strip()][:3]
    verification = verify(svg_path, panel_texts[:12], {"blue": "#527FA2", "purple": "#7C6BA3", "orange": "#C99455", "teal": "#58948D"})
    verification["export_note"] = export_note
    report = {"inputs": [str(p) for p in args.panels], "layout": layout, "verification": verification,
              "reproduce": "python compose_svg.py --panels " + " ".join(p.name for p in args.panels) +
                           f" --labels {' '.join(labels)} --width-mm {args.width_mm:g}" + (" --equal-height" if args.equal_height else "") +
                           f" --out {args.out.name} --name {args.name}"}
    (args.out / f"{args.name}_compose.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    problems = verification["duplicate_ids"] or verification["unresolved_refs"] or export_note
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
