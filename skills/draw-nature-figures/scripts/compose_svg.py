"""Compose existing editable SVG panels into one multi-panel figure with a fixed physical width.

    python compose_svg.py --panels a.svg b.svg --labels a b --width-mm 180 --out OUT --name M1
    python compose_svg.py --panels schematic.svg D1.svg --relative-widths 1 1.3 --titles "..." "..." --out OUT --name M2

Each panel keeps its own viewBox and aspect ratio, is embedded as a nested <svg> with a
computed mm position. Every id, url(#id), href, ARIA reference, semantic data-target /
data-container reference and CSS #id reference is rewritten in ONE pass from original
values with a panel prefix; class/element selectors are scoped to the panel root id.
Only static SVG elements and local fragment references are accepted (scripts, event
attributes, foreignObject, @import, external/file hrefs and non-fragment CSS url() are
refused before any renderer runs). Inputs are never modified. Export (PDF via Inkscape,
PNG) and verification are recorded in NAME_compose.json.
"""
import argparse
from collections import Counter
import copy
import json
import os
import re
import shlex
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)
ET.register_namespace("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#")
ET.register_namespace("dc", "http://purl.org/dc/elements/1.1/")
ET.register_namespace("cc", "http://creativecommons.org/ns/")
URL_RE = re.compile(r"url\(\s*['\"]?#([^'\"\s)]+)['\"]?\s*\)")
URL_ANY_RE = re.compile(r"url\(\s*([^)]*?)\s*\)")
CSS_ID_RE = re.compile(r"#([A-Za-z_][\w.-]*)")
PX_MM = 25.4 / 96
UNIT_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": PX_MM, "q": 25.4 / 40}
LABEL_FONT = "Arial, Helvetica, sans-serif"
INK, MUTED = "#223245", "#657487"

ALLOWED_TAGS = {
    "svg", "g", "defs", "symbol", "use", "title", "desc", "metadata", "style",
    "rect", "circle", "ellipse", "line", "polyline", "polygon", "path",
    "text", "tspan", "textPath", "clipPath", "mask", "marker", "pattern",
    "linearGradient", "radialGradient", "stop", "image", "switch",
}
HARD_FORBIDDEN_TAGS = {"script", "foreignobject", "iframe", "object", "embed", "audio", "video", "canvas", "link", "handler"}
ALLOWED_LOWER = {t.lower() for t in ALLOWED_TAGS}
SEMANTIC_REF_ATTRS = ("data-target", "data-container", "data-for")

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
            log(f"[compose] {Path(path).name}: width/height ratio differs from viewBox; using the viewBox")
        return {"viewBox": vb, "aspect": aspect, "declared_mm": [w_mm, h_mm]}
    if w_mm and h_mm and w_mm > 0 and h_mm > 0:
        return {"viewBox": [0.0, 0.0, w_mm / PX_MM, h_mm / PX_MM], "aspect": w_mm / h_mm, "declared_mm": [w_mm, h_mm]}
    raise ValueError(f"{Path(path).name}: no usable viewBox or physical size")


def _check_css_text(css, problems, where):
    low = css.lower()
    if "@import" in low:
        problems.append(f"{where}: CSS @import is not allowed")
    if "expression(" in low.replace(" ", "") or "javascript:" in low or "vbscript:" in low:
        problems.append(f"{where}: active CSS construct is not allowed")
    for m in URL_ANY_RE.finditer(css):
        target = m.group(1).strip().strip("'\"").strip()
        if not target.startswith("#"):
            problems.append(f"{where}: non-local CSS url({m.group(1)[:40]}) is not allowed")


def refuse_untrusted(root, path):
    """Allow only static SVG elements and local fragment references; raise SystemExit otherwise."""
    problems = []
    forbidden_local = HARD_FORBIDDEN_TAGS | {"foreignobject"}
    # also reject animation/script-capable elements explicitly
    forbidden_local |= {"animate", "animatemotion", "animatetransform", "animatecolor", "set", "mpath", "discard", "cursor", "font-face-uri"}

    def walk(el, in_metadata=False):
        tag_local = local(el.tag).lower()
        here_meta = in_metadata or tag_local == "metadata"
        ns = el.tag.split("}")[0][1:] if isinstance(el.tag, str) and el.tag.startswith("{") else ""
        if tag_local in forbidden_local:
            problems.append(f"unsupported element <{local(el.tag)}>")
        elif not here_meta and tag_local not in ALLOWED_LOWER:
            problems.append(f"unsupported non-whitelisted element <{local(el.tag)}>" + (f" (ns {ns})" if ns and ns != SVG_NS else ""))
        if tag_local == "style" and el.text:
            _check_css_text(el.text, problems, "<style>")
        for key, value in el.attrib.items():
            kl = local(key).lower()
            v = (value or "").strip()
            low = v.lower()
            if kl.startswith("on") and len(kl) > 2:
                problems.append(f"event handler attribute '{local(key)}'")
            if "javascript:" in low or "vbscript:" in low:
                problems.append(f"script URL in attribute '{local(key)}'")
            if kl == "href":
                if v.startswith("#"):
                    pass
                elif tag_local == "image" and low.startswith("data:image/"):
                    pass
                else:
                    problems.append(f"non-local href '{v[:50]}'")
            if kl != "style" and URL_ANY_RE.search(v):
                _check_css_text(v, problems, f"attribute {local(key)}")
            elif kl == "style":
                _check_css_text(v, problems, "style attribute")
        for child in list(el):
            walk(child, here_meta)

    walk(root)
    if problems:
        uniq = sorted(set(problems))
        raise SystemExit(f"[compose] {Path(path).name} refused (static SVG + local refs only): " + "; ".join(uniq[:12]))
    return True


def _map_url(m, mapping):
    return f"url(#{mapping.get(m.group(1), m.group(1))})"


def _rewrite_urls(text, mapping):
    return URL_RE.sub(lambda m: _map_url(m, mapping), text)


def _rewrite_selector(sel, mapping, scope):
    # single pass on original selector text: never re-replace an already renamed id
    s = CSS_ID_RE.sub(lambda m: "#" + mapping.get(m.group(1), m.group(1)), sel)
    if not scope:
        return s
    parts = []
    for part in s.split(","):
        st = part.strip()
        if not st:
            continue
        if st.startswith("#") or st.startswith(":root"):
            parts.append(st)
        else:
            parts.append(f"#{scope} {st}")
    return ", ".join(parts)


def _rewrite_css(css, mapping, scope):
    out = []
    i, n = 0, len(css)
    while i < n:
        if css.startswith("/*", i):
            j = css.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(css[i:j])
            i = j
            continue
        j, depth_paren = i, 0
        while j < n:
            ch = css[j]
            if ch == "(":
                depth_paren += 1
            elif ch == ")":
                depth_paren = max(0, depth_paren - 1)
            if depth_paren == 0 and ch in "{;":
                break
            j += 1
        header = css[i:j]
        if j >= n:
            out.append(_rewrite_urls(header, mapping))
            break
        if css[j] == ";":
            out.append(_rewrite_urls(header, mapping) + ";")
            i = j + 1
            continue
        # find matching close brace
        k, depth = j + 1, 1
        while k < n and depth:
            if css[k] == "{":
                depth += 1
            elif css[k] == "}":
                depth -= 1
            k += 1
        body = css[j + 1:k - 1] if depth == 0 else css[j + 1:]
        st = header.strip()
        if st.lower().startswith(("@media", "@supports", "@layer", "@container")):
            out.append(header + "{" + _rewrite_css(body, mapping, scope) + "}")
        elif st.startswith("@"):
            out.append(header + "{" + _rewrite_urls(body, mapping) + "}")
        else:
            out.append(_rewrite_selector(header, mapping, scope) + "{" + _rewrite_urls(body, mapping) + "}")
        i = k
    return "".join(out)


def rewrite_ids(root, prefix, root_id=None, scope=None):
    """Rewrite all ids and references in ONE pass from original attribute/CSS values.

    Returns {original_id: new_id} for elements that had an id. root_id optionally overrides
    the new id of `root` itself (references to its original id are mapped to root_id too).
    scope, when given (the panel root id), scopes non-ID CSS selectors to that ancestor.
    """
    mapping = {}
    for el in root.iter():
        ident = el.get("id")
        if ident:
            mapping[ident] = (root_id if (root_id is not None and el is root) else prefix + ident)
    ref_list_attrs = {"aria-labelledby", "aria-describedby", "aria-controls", "aria-owns", "for"}
    semantic_attrs = set(SEMANTIC_REF_ATTRS)
    for el in root.iter():
        if "id" in el.attrib:
            el.set("id", mapping[el.attrib["id"]])
        for key, value in list(el.attrib.items()):
            kl = key.split("}")[-1]
            if kl == "id":
                continue
            new = value
            if URL_RE.search(new):
                new = _rewrite_urls(new, mapping)
            if kl in ("href",) and new.lstrip().startswith("#"):
                stripped = new.lstrip()
                target = stripped[1:]
                renamed = f"#{mapping.get(target, target)}"
                new = renamed if new == stripped else new[:len(new) - len(stripped)] + renamed
            elif kl in ref_list_attrs:
                new = " ".join(mapping.get(tok, tok) for tok in new.split())
            elif kl in semantic_attrs:
                tokens = new.split()
                new = " ".join(mapping.get(tok, tok) for tok in tokens) if len(tokens) > 1 else mapping.get(new, new)
            elif kl in ("begin", "end"):
                new = re.sub(r"^([A-Za-z_][\w.-]*)(?=\.)", lambda m: mapping.get(m.group(1), m.group(1)), new)
            if new != value:
                el.set(key, new)
        if local(el.tag) == "style" and el.text:
            el.text = _rewrite_css(el.text, mapping, scope)
    return mapping


def estimate_text_mm(text, size_mm):
    width = 0.0
    for ch in str(text):
        width += size_mm * (0.95 if ord(ch) > 0x2E80 else 0.56)
    return width


def wrap_title_mm(text, max_width_mm, size_mm):
    words = str(text).split()
    if not words:
        return []
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and estimate_text_mm(cand, size_mm) > max_width_mm:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def compose(panels, labels, width_mm, gutter_mm, relative, titles, title_mm, label_mm, margin_mm, equal_height=False):
    if not panels:
        raise ValueError("at least one panel is required")
    n_panels = len(panels)
    if not (len(labels) == len(relative) == n_panels and len(titles) == n_panels):
        raise ValueError("--panels, --labels, --titles and --relative-widths must have the same count")
    if width_mm <= 0 or title_mm <= 0 or label_mm <= 0:
        raise ValueError("width_mm, title_mm and label_mm must be positive")
    if gutter_mm < 0 or margin_mm < 0:
        raise ValueError("gutter_mm and margin_mm must be non-negative")
    if any((not isinstance(r, (int, float))) or r <= 0 for r in relative):
        raise ValueError("every relative width weight must be positive")
    clean_labels = []
    for i, lab in enumerate(labels):
        lab = str(lab)
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", lab):
            raise ValueError(f"label {lab!r} must contain only letters, digits, '_' or '-' for safe SVG ids")
        clean_labels.append(lab)
    if len(set(clean_labels)) != len(clean_labels):
        raise ValueError("panel labels must be unique")
    for (path, root) in panels:
        refuse_untrusted(root, path)

    available = width_mm - margin_mm * 2 - gutter_mm * (n_panels - 1)
    if available <= 0:
        raise ValueError(f"available panel width is {available:.3f} mm (width {width_mm} minus margins and gutters); increase width_mm or reduce margins/gutter")
    geometries = [panel_geometry(root, path) for (path, root) in panels]
    warnings = []
    if equal_height:
        height_shared = available / sum(g["aspect"] for g in geometries)
        sizes = [(height_shared * g["aspect"], height_shared) for g in geometries]
        rel_used = [1.0] * n_panels
    else:
        total_rel = sum(relative)
        rel_used = list(relative)
        sizes = [(available * r / total_rel, available * r / total_rel / g["aspect"]) for g, r in zip(geometries, relative)]

    x = margin_mm
    label_base = margin_mm + label_mm * 1.1
    wrapped_titles, max_title_lines = [], 0
    for (w, _h), title in zip(sizes, titles):
        max_tw = max(1.0, w - label_mm * 0.9)
        lines = wrap_title_mm(title, max_tw, title_mm) if title else []
        if lines and any(estimate_text_mm(ln, title_mm) > w for ln in lines):
            warnings.append(f"title '{title[:40]}' exceeds panel width even after wrapping; consider a shorter title")
        wrapped_titles.append(lines)
        max_title_lines = max(max_title_lines, len(lines))
    if max_title_lines:
        label_band = label_mm * 1.1 + (max_title_lines - 1) * title_mm * 1.3 + title_mm * 0.65 + 1.8
    else:
        label_band = label_mm * 1.5

    specs = []
    height_max = 0.0
    for (path, root), geo, (w, h) in zip(panels, geometries, sizes):
        specs.append({"path": str(path), "root": root, "geo": geo, "x": x, "y": margin_mm + label_band, "w": w, "h": h})
        height_max = max(height_max, h)
        x += w + gutter_mm
    height = margin_mm * 2 + label_band + height_max
    out = ET.Element(f"{{{SVG_NS}}}svg", {
        "width": f"{width_mm:g}mm", "height": f"{height:.3f}mm", "viewBox": f"0 0 {width_mm:g} {height:.3f}",
        "font-family": LABEL_FONT,
    })
    ET.SubElement(out, f"{{{SVG_NS}}}title").text = "Composite figure"
    ET.SubElement(out, f"{{{SVG_NS}}}rect", {"width": f"{width_mm:g}", "height": f"{height:.3f}", "fill": "#FFFFFF"})
    layout = []
    for idx, (spec, label, title, tlines) in enumerate(zip(specs, clean_labels, titles, wrapped_titles)):
        prefix = f"{label}-"
        panel_root_id = f"panel-{label}"
        root = copy.deepcopy(spec["root"])
        mapping = rewrite_ids(root, prefix, root_id=panel_root_id, scope=panel_root_id)
        root.set("x", f"{spec['x']:.3f}")
        root.set("y", f"{spec['y']:.3f}")
        root.set("width", f"{spec['w']:.3f}")
        root.set("height", f"{spec['h']:.3f}")
        root.set("viewBox", " ".join(f"{v:g}" for v in spec["geo"]["viewBox"]))
        root.attrib.pop("version", None)
        out.append(root)
        ET.SubElement(out, f"{{{SVG_NS}}}text", {
            "id": f"label-{label}", "x": f"{spec['x']:.3f}", "y": f"{label_base:.3f}",
            "font-size": f"{label_mm:.2f}", "font-weight": "700", "fill": INK}).text = label
        if title and tlines:
            for li, line in enumerate(tlines):
                ET.SubElement(out, f"{{{SVG_NS}}}text", {
                    "id": f"title-{label}" + (f"-{li + 1}" if len(tlines) > 1 else ""),
                    "x": f"{spec['x'] + label_mm * 0.9:.3f}",
                    "y": f"{label_base + li * title_mm * 1.3:.3f}",
                    "font-size": f"{title_mm:.2f}", "font-weight": "400", "fill": MUTED}).text = line
        layout.append({"label": label, "id": panel_root_id, "x_mm": round(spec["x"], 3), "y_mm": round(spec["y"], 3),
                       "width_mm": round(spec["w"], 3), "height_mm": round(spec["h"], 3),
                       "aspect": round(spec["geo"]["aspect"], 4), "ids_rewritten": len(mapping),
                       "title_lines": len(tlines), "title_text": title})
    info = {"width_mm": width_mm, "height_mm": round(height, 3), "panels": layout,
            "gutter_mm": gutter_mm, "margin_mm": margin_mm, "relative_widths": rel_used,
            "label_mm": label_mm, "title_mm": title_mm, "equal_height": bool(equal_height),
            "label_band_mm": round(label_band, 3), "warnings": warnings}
    return out, info


def verify(svg_path, panel_texts, expect_colors):
    result = {"svg": str(svg_path)}
    root = ET.parse(svg_path).getroot()
    ids_list = [el.get("id") for el in root.iter() if el.get("id")]
    counts = Counter(ids_list)
    result["duplicate_ids"] = sorted({i for i, c in counts.items() if c > 1})
    all_ids = set(ids_list)
    unresolved, unresolved_semantic = [], []
    semantic_count = 0
    for el in root.iter():
        for key, value in el.attrib.items():
            kl = key.split("}")[-1]
            for ref in URL_RE.findall(value):
                if ref not in all_ids:
                    unresolved.append(ref)
            if kl == "href" and value.lstrip().startswith("#") and value.lstrip()[1:] not in all_ids:
                unresolved.append(value.lstrip()[1:])
            if kl in SEMANTIC_REF_ATTRS:
                for tok in value.split():
                    semantic_count += 1
                    if tok not in all_ids:
                        unresolved_semantic.append(f"{kl}={tok}")
        if local(el.tag) == "style" and el.text:
            for ref in URL_RE.findall(el.text):
                if ref not in all_ids:
                    unresolved.append(ref)
    result["unresolved_refs"] = sorted(set(unresolved) | set(unresolved_semantic))
    result["unresolved_semantic_refs"] = sorted(set(unresolved_semantic))
    result["semantic_refs_checked"] = semantic_count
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
    parser.add_argument("--journal", default=None, choices=["personal", "nature", "science", "cell", "pnas"],
                        help="optional journal preset (sets default width, label case and label size when not explicitly given)")
    parser.add_argument("--column", default="full", choices=["single", "one-and-half", "double", "full"],
                        help="column width preset used with --journal when --width-mm is omitted (default: full)")
    parser.add_argument("--width-mm", type=float, default=None)
    parser.add_argument("--gutter-mm", type=float, default=4)
    parser.add_argument("--margin-mm", type=float, default=2)
    parser.add_argument("--relative-widths", type=float, nargs="+", default=None)
    parser.add_argument("--equal-height", action="store_true", help="share one panel height; widths follow aspect ratios")
    parser.add_argument("--label-mm", type=float, default=None)
    parser.add_argument("--title-mm", type=float, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", default="composite")
    parser.add_argument("--export", nargs="*", default=["pdf", "png"], choices=["pdf", "png"])
    parser.add_argument("--png-width", type=int, default=2400)
    args = parser.parse_args()

    journal_spec = None
    if args.journal:
        import journal_presets as jp
        journal_spec = jp.get_journal_spec(args.journal)
        if args.width_mm is None:
            args.width_mm = jp.resolve_width_mm(args.journal, args.column, default_column="full")
        if args.label_mm is None:
            args.label_mm = float(journal_spec["panel_label_mm"])
        if args.title_mm is None:
            args.title_mm = float(journal_spec["title_mm"])
        labels = args.labels or [jp.panel_label_for(i, args.journal) for i in range(len(args.panels))]
    else:
        if args.width_mm is None:
            args.width_mm = 180.0
        if args.label_mm is None:
            args.label_mm = 3.5
        if args.title_mm is None:
            args.title_mm = 2.8
        labels = args.labels or [chr(ord("a") + i) for i in range(len(args.panels))]
    titles = list(args.titles) if args.titles is not None else []
    titles += [""] * (len(args.panels) - len(titles))
    relative = args.relative_widths or [1.0] * len(args.panels)
    panels = []
    input_hashes = {}
    try:
        if len(labels) != len(args.panels):
            raise ValueError("--panels and --labels must have the same count")
        for path in args.panels:
            if not path.is_file():
                raise ValueError(f"missing panel: {path}")
            root = ET.parse(path).getroot()
            if local(root.tag) != "svg":
                raise ValueError(f"{path.name}: root is not svg")
            refuse_untrusted(root, path)
            panels.append((path, root))
            # R2-01: record the input hash at READ time; re-verified after any write below.
            input_hashes[str(path.resolve())] = __import__("hashlib").sha256(path.read_bytes()).hexdigest()
        # R2-01: refuse before writing anything when an output would collide with an input
        # (same resolved path, an existing symlink/hardlink identity, or the same file).
        planned_outputs = [args.out.resolve() / f"{args.name}.svg"]
        planned_outputs += [args.out.resolve() / f"{args.name}.{ext}" for ext in args.export]
        planned_outputs.append(args.out.resolve() / f"{args.name}_compose.json")
        for output in planned_outputs:
            for src_path in {Path(k) for k in input_hashes}:
                collision = output == src_path
                if not collision and output.exists() and src_path.exists():
                    try:
                        collision = os.path.samefile(output, src_path)
                    except OSError:
                        collision = False
                if collision:
                    raise ValueError(
                        f"refusing to write: output '{output}' is the same file as input panel '{src_path}'. "
                        "Choose a different --name or --out; the input was NOT modified")
        out, layout = compose(panels, labels, args.width_mm, args.gutter_mm, relative, titles,
                              args.title_mm, args.label_mm, args.margin_mm, args.equal_height)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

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
    panel_texts = list(labels)
    for root in [p[1] for p in panels]:
        panel_texts += ["".join(el.itertext()).strip() for el in root.iter() if local(el.tag) == "text" and "".join(el.itertext()).strip()][:3]
    verification = verify(svg_path, panel_texts[:12], {"blue": "#527FA2", "purple": "#7C6BA3", "orange": "#C99455", "teal": "#58948D"})
    verification["export_note"] = export_note
    # R2-01: verify every input is byte-identical after writing the outputs.
    modified_inputs = [p for p, digest in input_hashes.items()
                       if not Path(p).is_file() or __import__("hashlib").sha256(Path(p).read_bytes()).hexdigest() != digest]
    if modified_inputs:
        raise SystemExit(f"[compose] input files were modified during composition: {modified_inputs}")
    report = {
        "inputs": [str(p) for p in args.panels],
        "input_sha256": input_hashes,
        "inputs_unmodified": True,
        "layout": layout, "verification": verification,
        "reproduce": shlex.join(["python", Path(__file__).name] + sys.argv[1:]),
    }
    (args.out / f"{args.name}_compose.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    problems = verification["duplicate_ids"] or verification["unresolved_refs"] or export_note or layout.get("warnings")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
