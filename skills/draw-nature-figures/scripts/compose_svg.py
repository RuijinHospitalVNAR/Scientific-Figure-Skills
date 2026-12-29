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


def _load_raster_panel(path):
    """Load a local raster image (PNG/JPEG/TIFF/WEBP) as base64 data URI + aspect ratio."""
    import base64
    import io
    ext = path.suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"):
        raise ValueError(f"{path.name}: unsupported image format '{ext}' (use PNG/JPEG/TIFF/WEBP)")
    raw = path.read_bytes()
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("Pillow is required to embed raster image panels") from exc
    with Image.open(io.BytesIO(raw)) as im:
        px_w, px_h = im.size
        if px_w <= 0 or px_h <= 0:
            raise ValueError(f"{path.name}: invalid image dimensions")
        if ext in (".jpg", ".jpeg"):
            mime, payload = "image/jpeg", raw
        elif ext == ".png":
            mime, payload = "image/png", raw
        else:
            buf = io.BytesIO()
            im.convert("RGBA" if "A" in im.getbands() else "RGB").save(buf, format="PNG")
            mime, payload = "image/png", buf.getvalue()
    b64 = base64.b64encode(payload).decode("ascii")
    return {
        "kind": "image",
        "path": str(path),
        "data_uri": f"data:{mime};base64,{b64}",
        "px_size": [px_w, px_h],
        "aspect": px_w / px_h,
    }


def _build_raster_panel_svg(item, label, x_mm, y_mm, w_mm, h_mm):
    """Create a nested <svg> for a raster panel with optional vector scale bar, channels, and kDa markers."""
    panel_root_id = f"panel-{label}"
    sub = ET.Element(f"{{{SVG_NS}}}svg", {
        "id": panel_root_id,
        "x": f"{x_mm:.3f}", "y": f"{y_mm:.3f}",
        "width": f"{w_mm:.3f}", "height": f"{h_mm:.3f}",
        "viewBox": f"0 0 {w_mm:.3f} {h_mm:.3f}",
    })
    ET.SubElement(sub, f"{{{SVG_NS}}}image", {
        "id": f"{label}-img",
        "x": "0", "y": "0", "width": f"{w_mm:.3f}", "height": f"{h_mm:.3f}",
        "preserveAspectRatio": "xMidYMid meet",
        "href": item["data_uri"],
    })
    ET.SubElement(sub, f"{{{SVG_NS}}}rect", {
        "id": f"{label}-frame",
        "x": "0", "y": "0", "width": f"{w_mm:.3f}", "height": f"{h_mm:.3f}",
        "fill": "none", "stroke": "#CBD5DF", "stroke-width": "0.2",
    })
    # Optional fluorescence/IF channel labels (vector text along top-left inside panel)
    channels = item.get("channels") or []
    if channels:
        if not isinstance(channels, list):
            raise ValueError(f"panel '{label}': channels must be a list")
        cx = 1.8
        cy = 3.4
        font_mm = 2.2
        for ci, ch in enumerate(channels):
            if not isinstance(ch, dict) or not str(ch.get("text", "")).strip():
                raise ValueError(f"panel '{label}': each channel needs a non-empty 'text'")
            txt = str(ch["text"]).strip()
            color = str(ch.get("color", "#FFFFFF"))
            tw = estimate_text_mm(txt, font_mm)
            ET.SubElement(sub, f"{{{SVG_NS}}}rect", {
                "id": f"{label}-ch-bg-{ci + 1}",
                "x": f"{cx - 0.7:.3f}", "y": f"{cy - font_mm * 0.95:.3f}",
                "width": f"{tw + 1.4:.3f}", "height": f"{font_mm * 1.25:.3f}",
                "rx": "0.4", "fill": "#111820", "fill-opacity": "0.65",
            })
            ET.SubElement(sub, f"{{{SVG_NS}}}text", {
                "id": f"{label}-ch-{ci + 1}",
                "x": f"{cx:.3f}", "y": f"{cy:.3f}",
                "font-size": f"{font_mm:.2f}", "font-weight": "700", "fill": color,
            }).text = txt
            cx += tw + 2.6
    # Optional physical scale bar (vector rect + label)
    sb = item.get("scale_bar")
    if sb:
        if not isinstance(sb, dict) or "label" not in sb:
            raise ValueError(f"panel '{label}': scale_bar needs 'label' and 'fraction' (or 'width_mm')")
        sb_label = str(sb["label"]).strip()
        if not sb_label:
            raise ValueError(f"panel '{label}': scale_bar.label cannot be empty")
        if "width_mm" in sb:
            bar_w = float(sb["width_mm"])
        else:
            frac = float(sb.get("fraction", 0.2))
            if not (0 < frac <= 0.6):
                raise ValueError(f"panel '{label}': scale_bar.fraction must be in (0, 0.6]")
            bar_w = w_mm * frac
        if not (0 < bar_w < w_mm * 0.85):
            raise ValueError(f"panel '{label}': scale_bar width out of bounds")
        bar_h = float(sb.get("thickness_mm", 0.85))
        color = str(sb.get("color", "#FFFFFF"))
        pos = str(sb.get("position", "bottom-right"))
        pad = 2.2
        bx = pad if "left" in pos else max(pad, w_mm - pad - bar_w)
        by = (pad + 2.8) if "top" in pos else max(pad, h_mm - pad - bar_h)
        ET.SubElement(sub, f"{{{SVG_NS}}}rect", {
            "id": f"{label}-scalebar-bar",
            "x": f"{bx:.3f}", "y": f"{by:.3f}",
            "width": f"{bar_w:.3f}", "height": f"{bar_h:.3f}",
            "fill": color,
        })
        ET.SubElement(sub, f"{{{SVG_NS}}}text", {
            "id": f"{label}-scalebar-label",
            "x": f"{bx + bar_w / 2.0:.3f}", "y": f"{by - 0.9:.3f}",
            "font-size": "2.20", "font-weight": "700", "text-anchor": "middle", "fill": color,
        }).text = sb_label
    # Optional Western blot kDa markers (vector tick + label on left edge)
    markers = item.get("kda_markers") or []
    if markers:
        if not isinstance(markers, list):
            raise ValueError(f"panel '{label}': kda_markers must be a list")
        for mi, mk in enumerate(markers):
            if not isinstance(mk, dict) or "y_frac" not in mk or "label" not in mk:
                raise ValueError(f"panel '{label}': each kda_marker needs 'y_frac' and 'label'")
            yf = float(mk["y_frac"])
            if not (0.02 <= yf <= 0.98):
                raise ValueError(f"panel '{label}': kda_marker y_frac must be in [0.02, 0.98]")
            ym = yf * h_mm
            mtxt = str(mk["label"]).strip()
            color = str(mk.get("color", INK))
            ET.SubElement(sub, f"{{{SVG_NS}}}line", {
                "id": f"{label}-kda-tick-{mi + 1}",
                "x1": "0", "y1": f"{ym:.3f}", "x2": "1.6", "y2": f"{ym:.3f}",
                "stroke": color, "stroke-width": "0.35",
            })
            ET.SubElement(sub, f"{{{SVG_NS}}}text", {
                "id": f"{label}-kda-{mi + 1}",
                "x": "2.1", "y": f"{ym + 0.75:.3f}",
                "font-size": "2.10", "font-weight": "600", "fill": color,
            }).text = mtxt
    return sub


def _validate_clean_labels(labels):
    clean = []
    for lab in labels:
        lab = str(lab)
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", lab):
            raise ValueError(f"label {lab!r} must contain only letters, digits, '_', '.' or '-' for safe SVG ids")
        clean.append(lab)
    if len(set(clean)) != len(clean):
        raise ValueError("panel labels must be unique")
    return clean


def compose_layout(grid, panel_map, width_mm, gutter_mm, row_gutter_mm, margin_mm,
                   title_mm, label_mm, col_weights=None, row_weights=None, equal_row_height=False):
    """Compose SVG and optional raster panels onto a 2D rectangular or asymmetric spanning grid."""
    if not isinstance(grid, list) or not grid or not all(isinstance(r, list) and r for r in grid):
        raise ValueError("grid must be a non-empty 2D list of panel keys")
    n_rows = len(grid)
    n_cols = len(grid[0])
    if any(len(r) != n_cols for r in grid):
        raise ValueError("every row in grid must have the same number of columns")
    if width_mm <= 0 or title_mm <= 0 or label_mm <= 0:
        raise ValueError("width_mm, title_mm and label_mm must be positive")
    if gutter_mm < 0 or row_gutter_mm < 0 or margin_mm < 0:
        raise ValueError("gutter_mm, row_gutter_mm and margin_mm must be non-negative")

    col_w_weights = list(col_weights) if col_weights is not None else [1.0] * n_cols
    row_h_weights = list(row_weights) if row_weights is not None else [1.0] * n_rows
    if len(col_w_weights) != n_cols or any(not isinstance(w, (int, float)) or w <= 0 for w in col_w_weights):
        raise ValueError(f"col_weights must have {n_cols} positive numbers")
    if len(row_h_weights) != n_rows or any(not isinstance(w, (int, float)) or w <= 0 for w in row_h_weights):
        raise ValueError(f"row_weights must have {n_rows} positive numbers")

    # Parse spans and enforce contiguous rectangles
    cells_by_key = {}
    key_order = []
    for r in range(n_rows):
        for c in range(n_cols):
            cell = grid[r][c]
            if cell is None or str(cell).strip() in ("", "."):
                continue
            k = str(cell)
            if k not in cells_by_key:
                cells_by_key[k] = []
                key_order.append(k)
            cells_by_key[k].append((r, c))
    if not key_order:
        raise ValueError("grid contains no panel keys")
    missing_keys = [k for k in key_order if k not in panel_map]
    if missing_keys:
        raise ValueError(f"grid references unknown panel keys: {missing_keys}")
    unused_keys = [k for k in panel_map if k not in cells_by_key]
    if unused_keys:
        raise ValueError(f"panels defined but not placed in grid: {unused_keys}")

    spans = {}
    for k in key_order:
        coords = cells_by_key[k]
        rs = [r for r, _ in coords]
        cs = [c for _, c in coords]
        r0, r1, c0, c1 = min(rs), max(rs), min(cs), max(cs)
        expected_cells = (r1 - r0 + 1) * (c1 - c0 + 1)
        if len(coords) != expected_cells:
            raise ValueError(f"panel '{k}' has a non-rectangular or disjoint span in grid")
        spans[k] = (r0, r1, c0, c1)

    labels_list = _validate_clean_labels([panel_map[k]["label"] for k in key_order])
    for k, lab in zip(key_order, labels_list):
        panel_map[k]["label"] = lab

    avail_w = width_mm - margin_mm * 2 - gutter_mm * (n_cols - 1)
    if avail_w <= 0:
        raise ValueError(f"available panel width is {avail_w:.3f} mm; increase width_mm or reduce margins/gutter")
    total_cw = sum(col_w_weights)
    col_w = [avail_w * w / total_cw for w in col_w_weights]
    col_x = []
    cx = margin_mm
    for w in col_w:
        col_x.append(cx)
        cx += w + gutter_mm

    # Inspect panel geometries
    geos = {}
    for k in key_order:
        item = panel_map[k]
        if item["kind"] == "svg":
            refuse_untrusted(item["root"], item["path"])
            geos[k] = panel_geometry(item["root"], item["path"])
        else:
            geos[k] = {"aspect": item["aspect"], "px_size": item["px_size"]}

    # Title wrapping and per-row label bands
    warnings = []
    wrapped = {}
    row_max_title_lines = [0] * n_rows
    for k in key_order:
        r0, _r1, c0, c1 = spans[k]
        box_w = sum(col_w[c0:c1 + 1]) + gutter_mm * (c1 - c0)
        title = panel_map[k].get("title", "") or ""
        max_tw = max(1.0, box_w - label_mm * 0.9)
        tlines = wrap_title_mm(title, max_tw, title_mm) if title else []
        if tlines and any(estimate_text_mm(ln, title_mm) > box_w for ln in tlines):
            warnings.append(f"title '{title[:40]}' exceeds panel width even after wrapping; consider a shorter title")
        wrapped[k] = tlines
        row_max_title_lines[r0] = max(row_max_title_lines[r0], len(tlines))

    row_label_band = []
    for r in range(n_rows):
        has_panel_start = any(spans[k][0] == r for k in key_order)
        if not has_panel_start:
            row_label_band.append(0.0)
        elif row_max_title_lines[r]:
            row_label_band.append(label_mm * 1.1 + (row_max_title_lines[r] - 1) * title_mm * 1.3 + title_mm * 0.65 + 1.8)
        else:
            row_label_band.append(label_mm * 1.5)

    # Compute row heights: first single-row panels, then expand if multi-row spanning panels need more height
    row_h = [0.0] * n_rows
    for k in key_order:
        r0, r1, c0, c1 = spans[k]
        if r0 == r1:
            box_w = sum(col_w[c0:c1 + 1]) + gutter_mm * (c1 - c0)
            nat_h = box_w / geos[k]["aspect"]
            if equal_row_height and row_h[r0] > 0:
                row_h[r0] = min(row_h[r0], nat_h)
            else:
                row_h[r0] = max(row_h[r0], nat_h)

    positive_rows = [h for h in row_h if h > 0]
    fallback_h = (sum(positive_rows) / len(positive_rows)) if positive_rows else (avail_w / n_cols / 1.35)
    for r in range(n_rows):
        if row_h[r] <= 0:
            row_h[r] = fallback_h * (row_h_weights[r] / (sum(row_h_weights) / n_rows))

    for k in key_order:
        r0, r1, c0, c1 = spans[k]
        if r1 > r0:
            box_w = sum(col_w[c0:c1 + 1]) + gutter_mm * (c1 - c0)
            nat_h = box_w / geos[k]["aspect"]
            span_h = sum(row_h[r0:r1 + 1]) + sum(row_label_band[r0 + 1:r1 + 1]) + row_gutter_mm * (r1 - r0)
            if nat_h > span_h:
                deficit = nat_h - span_h
                w_slice = row_h_weights[r0:r1 + 1]
                w_sum = sum(w_slice)
                for rr, ww in zip(range(r0, r1 + 1), w_slice):
                    row_h[rr] += deficit * ww / w_sum

    row_y = []
    cy = margin_mm
    for r in range(n_rows):
        row_y.append(cy)
        cy += row_label_band[r] + row_h[r] + (row_gutter_mm if r < n_rows - 1 else 0.0)
    total_h = cy + margin_mm

    out = ET.Element(f"{{{SVG_NS}}}svg", {
        "width": f"{width_mm:g}mm", "height": f"{total_h:.3f}mm",
        "viewBox": f"0 0 {width_mm:g} {total_h:.3f}",
        "font-family": LABEL_FONT,
    })
    ET.SubElement(out, f"{{{SVG_NS}}}title").text = "Composite figure"
    ET.SubElement(out, f"{{{SVG_NS}}}rect", {"width": f"{width_mm:g}", "height": f"{total_h:.3f}", "fill": "#FFFFFF"})

    layout_panels = []
    raster_count = 0
    for k in key_order:
        item = panel_map[k]
        label = item["label"]
        title = item.get("title", "") or ""
        tlines = wrapped[k]
        r0, r1, c0, c1 = spans[k]
        box_x = col_x[c0]
        box_w = sum(col_w[c0:c1 + 1]) + gutter_mm * (c1 - c0)
        box_y = row_y[r0] + row_label_band[r0]
        span_h = sum(row_h[r0:r1 + 1]) + sum(row_label_band[r0 + 1:r1 + 1]) + row_gutter_mm * (r1 - r0)
        aspect = geos[k]["aspect"]
        if box_w / max(span_h, 1e-6) > aspect:
            h_draw = span_h
            w_draw = span_h * aspect
        else:
            w_draw = box_w
            h_draw = box_w / aspect

        panel_root_id = f"panel-{label}"
        ids_rewritten = 0
        if item["kind"] == "svg":
            prefix = f"{label}-"
            root = copy.deepcopy(item["root"])
            mapping = rewrite_ids(root, prefix, root_id=panel_root_id, scope=panel_root_id)
            ids_rewritten = len(mapping)
            root.set("x", f"{box_x:.3f}")
            root.set("y", f"{box_y:.3f}")
            root.set("width", f"{w_draw:.3f}")
            root.set("height", f"{h_draw:.3f}")
            root.set("viewBox", " ".join(f"{v:g}" for v in geos[k]["viewBox"]))
            root.attrib.pop("version", None)
            out.append(root)
        else:
            raster_count += 1
            sub = _build_raster_panel_svg(item, label, box_x, box_y, w_draw, h_draw)
            out.append(sub)

        label_base = row_y[r0] + label_mm * 1.1
        ET.SubElement(out, f"{{{SVG_NS}}}text", {
            "id": f"label-{label}", "x": f"{box_x:.3f}", "y": f"{label_base:.3f}",
            "font-size": f"{label_mm:.2f}", "font-weight": "700", "fill": INK,
        }).text = label
        if title and tlines:
            for li, line in enumerate(tlines):
                ET.SubElement(out, f"{{{SVG_NS}}}text", {
                    "id": f"title-{label}" + (f"-{li + 1}" if len(tlines) > 1 else ""),
                    "x": f"{box_x + label_mm * 0.9:.3f}",
                    "y": f"{label_base + li * title_mm * 1.3:.3f}",
                    "font-size": f"{title_mm:.2f}", "font-weight": "400", "fill": MUTED,
                }).text = line

        layout_panels.append({
            "key": k, "label": label, "id": panel_root_id, "kind": item["kind"],
            "grid_span": {"row_start": r0, "row_end": r1, "col_start": c0, "col_end": c1},
            "x_mm": round(box_x, 3), "y_mm": round(box_y, 3),
            "width_mm": round(w_draw, 3), "height_mm": round(h_draw, 3),
            "slot_width_mm": round(box_w, 3), "slot_height_mm": round(span_h, 3),
            "aspect": round(aspect, 4), "ids_rewritten": ids_rewritten,
            "title_lines": len(tlines), "title_text": title,
        })

    info = {
        "mode": "grid-2d",
        "rows": n_rows, "cols": n_cols,
        "width_mm": width_mm, "height_mm": round(total_h, 3),
        "panels": layout_panels,
        "col_widths_mm": [round(w, 3) for w in col_w],
        "row_heights_mm": [round(h, 3) for h in row_h],
        "row_label_bands_mm": [round(b, 3) for b in row_label_band],
        "gutter_mm": gutter_mm, "row_gutter_mm": row_gutter_mm, "margin_mm": margin_mm,
        "label_mm": label_mm, "title_mm": title_mm,
        "equal_height": bool(equal_row_height),
        "raster_panels": raster_count,
        "warnings": warnings,
    }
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


def _check_output_collisions(planned_outputs, input_hashes):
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


def main():
    parser = argparse.ArgumentParser(description="Compose editable SVG panels at a fixed physical width.")
    parser.add_argument("--panels", type=Path, nargs="+", default=None,
                        help="input SVG panel paths (single-row or with --grid ROWS COLS)")
    parser.add_argument("--grid", type=int, nargs=2, metavar=("ROWS", "COLS"), default=None,
                        help="arrange --panels into a regular ROWS x COLS 2D grid")
    parser.add_argument("--layout", type=Path, default=None,
                        help="JSON specification for 2D asymmetric spanning layouts and optional raster image panels")
    parser.add_argument("--labels", nargs="+", default=None)
    parser.add_argument("--titles", nargs="*", default=None)
    parser.add_argument("--journal", default=None, choices=["personal", "nature", "science", "cell", "pnas"],
                        help="optional journal preset (sets default width, label case and label size when not explicitly given)")
    parser.add_argument("--column", default="full", choices=["single", "one-and-half", "double", "full"],
                        help="column width preset used with --journal when --width-mm is omitted (default: full)")
    parser.add_argument("--width-mm", type=float, default=None)
    parser.add_argument("--gutter-mm", type=float, default=None)
    parser.add_argument("--row-gutter-mm", type=float, default=None)
    parser.add_argument("--margin-mm", type=float, default=None)
    parser.add_argument("--relative-widths", type=float, nargs="+", default=None)
    parser.add_argument("--equal-height", action="store_true", help="share one panel height; widths follow aspect ratios")
    parser.add_argument("--label-mm", type=float, default=None)
    parser.add_argument("--title-mm", type=float, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", default="composite")
    parser.add_argument("--export", nargs="*", default=["pdf", "png"], choices=["pdf", "png"])
    parser.add_argument("--png-width", type=int, default=2400)
    args = parser.parse_args()

    if bool(args.panels) == bool(args.layout):
        parser.error("provide either --panels or --layout (mutually exclusive)")
    if args.layout and args.grid:
        parser.error("--grid cannot be combined with --layout")

    hashlib = __import__("hashlib")
    input_hashes = {}
    input_list = []
    panel_roots_for_text = []
    labels = []

    planned_outputs = [args.out.resolve() / f"{args.name}.svg"]
    planned_outputs += [args.out.resolve() / f"{args.name}.{ext}" for ext in args.export]
    planned_outputs.append(args.out.resolve() / f"{args.name}_compose.json")

    try:
        if args.layout:
            if not args.layout.is_file():
                raise ValueError(f"missing layout file: {args.layout}")
            layout_raw = args.layout.read_bytes()
            input_hashes[str(args.layout.resolve())] = hashlib.sha256(layout_raw).hexdigest()
            cfg = json.loads(layout_raw.decode("utf-8-sig"))
            if not isinstance(cfg, dict) or "grid" not in cfg or "panels" not in cfg:
                raise ValueError("layout JSON must be an object containing 'grid' and 'panels'")
            base_dir = args.layout.resolve().parent
            journal = args.journal or cfg.get("journal")
            column = args.column if args.column != "full" else cfg.get("column", "full")
            width_mm = args.width_mm if args.width_mm is not None else cfg.get("width_mm")
            label_mm = args.label_mm if args.label_mm is not None else cfg.get("label_mm")
            title_mm = args.title_mm if args.title_mm is not None else cfg.get("title_mm")
            gutter_mm = float(args.gutter_mm if args.gutter_mm is not None else cfg.get("gutter_mm", 4.0))
            row_gutter_mm = float(args.row_gutter_mm if args.row_gutter_mm is not None else cfg.get("row_gutter_mm", gutter_mm))
            margin_mm = float(args.margin_mm if args.margin_mm is not None else cfg.get("margin_mm", 2.0))

            jp_mod = None
            if journal:
                import journal_presets as jp_mod
                jspec = jp_mod.get_journal_spec(journal)
                if width_mm is None:
                    width_mm = jp_mod.resolve_width_mm(journal, column, default_column="full")
                if label_mm is None:
                    label_mm = float(jspec["panel_label_mm"])
                if title_mm is None:
                    title_mm = float(jspec["title_mm"])
            else:
                width_mm = float(width_mm) if width_mm is not None else 180.0
                label_mm = float(label_mm) if label_mm is not None else 3.5
                title_mm = float(title_mm) if title_mm is not None else 2.8

            raw_panels = cfg["panels"]
            if not isinstance(raw_panels, dict) or not raw_panels:
                raise ValueError("layout JSON 'panels' must be a non-empty object")
            panel_map = {}
            for idx, (k, pspec) in enumerate(raw_panels.items()):
                if not isinstance(pspec, dict) or not pspec.get("file"):
                    raise ValueError(f"layout panel '{k}' must specify 'file'")
                fpath = Path(pspec["file"])
                if not fpath.is_absolute():
                    fpath = base_dir / fpath
                if not fpath.is_file():
                    raise ValueError(f"missing panel file for '{k}': {fpath}")
                input_hashes[str(fpath.resolve())] = hashlib.sha256(fpath.read_bytes()).hexdigest()
                input_list.append(str(fpath))
                pkind = str(pspec.get("type", "svg")).lower()
                default_label = jp_mod.panel_label_for(idx, journal) if jp_mod else chr(ord("a") + idx)
                lab = str(pspec.get("label", default_label))
                title = str(pspec.get("title", "") or "")
                if pkind == "svg":
                    root = ET.parse(fpath).getroot()
                    if local(root.tag) != "svg":
                        raise ValueError(f"{fpath.name}: root is not svg")
                    refuse_untrusted(root, fpath)
                    panel_roots_for_text.append(root)
                    panel_map[str(k)] = {"kind": "svg", "path": fpath, "root": root, "label": lab, "title": title}
                elif pkind == "image":
                    info_img = _load_raster_panel(fpath)
                    info_img.update({
                        "label": lab, "title": title,
                        "scale_bar": pspec.get("scale_bar"),
                        "channels": pspec.get("channels"),
                        "kda_markers": pspec.get("kda_markers"),
                    })
                    panel_map[str(k)] = info_img
                else:
                    raise ValueError(f"layout panel '{k}': unsupported type '{pkind}' (use 'svg' or 'image')")
            _check_output_collisions(planned_outputs, input_hashes)
            out, layout = compose_layout(
                cfg["grid"], panel_map, float(width_mm), gutter_mm, row_gutter_mm, margin_mm,
                float(title_mm), float(label_mm),
                col_weights=cfg.get("col_weights"), row_weights=cfg.get("row_weights"),
                equal_row_height=bool(args.equal_height or cfg.get("equal_height", False)),
            )
            labels = [p["label"] for p in layout["panels"]]
        else:
            gutter_mm = float(args.gutter_mm if args.gutter_mm is not None else 4.0)
            row_gutter_mm = float(args.row_gutter_mm if args.row_gutter_mm is not None else gutter_mm)
            margin_mm = float(args.margin_mm if args.margin_mm is not None else 2.0)
            if args.journal:
                import journal_presets as jp
                journal_spec = jp.get_journal_spec(args.journal)
                width_mm = args.width_mm if args.width_mm is not None else jp.resolve_width_mm(args.journal, args.column, default_column="full")
                label_mm = args.label_mm if args.label_mm is not None else float(journal_spec["panel_label_mm"])
                title_mm = args.title_mm if args.title_mm is not None else float(journal_spec["title_mm"])
                labels = args.labels or [jp.panel_label_for(i, args.journal) for i in range(len(args.panels))]
            else:
                width_mm = args.width_mm if args.width_mm is not None else 180.0
                label_mm = args.label_mm if args.label_mm is not None else 3.5
                title_mm = args.title_mm if args.title_mm is not None else 2.8
                labels = args.labels or [chr(ord("a") + i) for i in range(len(args.panels))]
            titles = list(args.titles) if args.titles is not None else []
            titles += [""] * (len(args.panels) - len(titles))
            if len(labels) != len(args.panels):
                raise ValueError("--panels and --labels must have the same count")
            panels = []
            for path in args.panels:
                if not path.is_file():
                    raise ValueError(f"missing panel: {path}")
                root = ET.parse(path).getroot()
                if local(root.tag) != "svg":
                    raise ValueError(f"{path.name}: root is not svg")
                refuse_untrusted(root, path)
                panels.append((path, root))
                panel_roots_for_text.append(root)
                input_list.append(str(path))
                input_hashes[str(path.resolve())] = hashlib.sha256(path.read_bytes()).hexdigest()
            _check_output_collisions(planned_outputs, input_hashes)
            if args.grid:
                n_rows, n_cols = args.grid
                if n_rows < 1 or n_cols < 1:
                    raise ValueError("--grid ROWS COLS must be positive integers")
                if len(panels) > n_rows * n_cols:
                    raise ValueError(f"--grid {n_rows} {n_cols} has {n_rows * n_cols} slots for {len(panels)} panels")
                grid_keys = []
                panel_map = {}
                idx = 0
                for r in range(n_rows):
                    row = []
                    for c in range(n_cols):
                        if idx < len(panels):
                            k = f"p{idx}"
                            row.append(k)
                            panel_map[k] = {
                                "kind": "svg", "path": panels[idx][0], "root": panels[idx][1],
                                "label": labels[idx], "title": titles[idx],
                            }
                            idx += 1
                        else:
                            row.append(None)
                    grid_keys.append(row)
                col_weights = args.relative_widths if args.relative_widths is not None else None
                out, layout = compose_layout(
                    grid_keys, panel_map, float(width_mm), gutter_mm, row_gutter_mm, margin_mm,
                    float(title_mm), float(label_mm),
                    col_weights=col_weights, equal_row_height=args.equal_height,
                )
            else:
                relative = args.relative_widths or [1.0] * len(args.panels)
                out, layout = compose(panels, labels, float(width_mm), gutter_mm, relative, titles,
                                      float(title_mm), float(label_mm), margin_mm, args.equal_height)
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
    for root in panel_roots_for_text:
        panel_texts += ["".join(el.itertext()).strip() for el in root.iter() if local(el.tag) == "text" and "".join(el.itertext()).strip()][:3]
    verification = verify(svg_path, panel_texts[:12], {"blue": "#527FA2", "purple": "#7C6BA3", "orange": "#C99455", "teal": "#58948D"})
    verification["export_note"] = export_note
    # R2-01: verify every input is byte-identical after writing the outputs.
    modified_inputs = [p for p, digest in input_hashes.items()
                       if not Path(p).is_file() or hashlib.sha256(Path(p).read_bytes()).hexdigest() != digest]
    if modified_inputs:
        raise SystemExit(f"[compose] input files were modified during composition: {modified_inputs}")
    report = {
        "inputs": input_list,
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
