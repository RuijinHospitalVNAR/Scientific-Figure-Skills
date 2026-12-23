"""Local edit of an editable SVG: change named text without touching other objects.

    python edit_svg.py INPUT.svg --out OUTPUT.svg --set-text caption=结合检测
    python edit_svg.py INPUT.svg --out OUTPUT.svg --replace-text Binding=结合检测 --expect-unchanged fixed
    python edit_svg.py INPUT.svg --set-attr caption.font-family="Noto Sans SC, Microsoft YaHei, sans-serif" --out OUT.svg

Only the targeted elements change. Every other element is compared in canonical
form before and after; the report lists changed ids and proves the rest untouched.
The input file is never modified. --json prints the report; exit 1 if an
--expect-unchanged group changed or a target was not found.
"""
import argparse
import json
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


def local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def canonical(el):
    return ET.canonicalize(ET.tostring(el, encoding="unicode"), strip_text=False)


def full_text(el):
    return "".join(el.itertext())


def set_text(el, value):
    removed = sum(1 for child in el)
    for child in list(el):
        el.remove(child)
    el.text = value
    return removed


def main():
    parser = argparse.ArgumentParser(description="Local text edits in an editable SVG with proof that other objects are unchanged.")
    parser.add_argument("svg", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--set-text", action="append", default=[], metavar="ID=TEXT")
    parser.add_argument("--replace-text", action="append", default=[], metavar="OLD=NEW")
    parser.add_argument("--set-attr", action="append", default=[], metavar="ID.ATTR=VALUE")
    parser.add_argument("--expect-unchanged", action="append", default=[], metavar="ID")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if not args.svg.is_file():
        print(f"[edit_svg] missing: {args.svg}", file=sys.stderr)
        return 2
    if args.out.resolve() == args.svg.resolve():
        print("[edit_svg] --out must differ from the input", file=sys.stderr)
        return 2
    try:
        tree = ET.parse(args.svg)
    except (OSError, ET.ParseError) as exc:
        print(f"[edit_svg] cannot parse: {exc}", file=sys.stderr)
        return 2
    root = tree.getroot()
    before = {el: canonical(el) for el in root.iter()}
    by_id = {}
    for el in root.iter():
        ident = el.attrib.get("id")
        if ident and ident not in by_id:
            by_id[ident] = el

    changes, missing = [], []
    for spec in args.set_text:
        ident, _, value = spec.partition("=")
        el = by_id.get(ident)
        if el is None or local(el.tag) != "text":
            missing.append(f"set-text:{ident}")
            continue
        old = full_text(el)
        removed = set_text(el, value)
        changes.append({"id": ident, "op": "set-text", "before": old, "after": value, "removed_children": removed})
    for spec in args.replace_text:
        old, _, new = spec.partition("=")
        hits = [el for el in root.iter() if local(el.tag) == "text" and full_text(el).strip() == old]
        if not hits:
            missing.append(f"replace-text:{old}")
        for el in hits:
            removed = set_text(el, new)
            changes.append({"id": el.attrib.get("id"), "op": "replace-text", "before": old,
                            "after": new, "removed_children": removed})
    for spec in args.set_attr:
        target, _, value = spec.partition("=")
        ident, _, attr = target.partition(".")
        el = by_id.get(ident)
        if el is None or not attr:
            missing.append(f"set-attr:{ident}")
            continue
        changes.append({"id": ident, "op": "set-attr", "attr": attr, "before": el.attrib.get(attr), "after": value})
        el.set(attr, value)

    after = {el: canonical(el) for el in root.iter()}
    changed = [el.attrib.get("id") or local(el.tag) for el in root.iter() if before.get(el) != after[el]]
    unchanged = [el for el in root.iter() if before.get(el) == after[el]]
    locked = {}
    for ident in args.expect_unchanged:
        el = by_id.get(ident)
        if el is None:
            locked[ident] = "missing"
        else:
            locked[ident] = "unchanged" if canonical(el) == before[el] else "changed"
    violations = [k for k, v in locked.items() if v != "unchanged"]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    report = {
        "input": str(args.svg), "output": str(args.out),
        "changes": changes, "not_found": missing,
        "changed_objects": changed, "unchanged_objects": len(unchanged),
        "expect_unchanged": locked, "violations": violations,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for c in changes:
            print(f"changed {c['id']}: {c['op']} {c.get('before')!r} -> {c.get('after')!r}")
        print(f"changed objects: {changed or 'none'}; unchanged: {len(unchanged)}; expect-unchanged: {locked}")
        if missing:
            print("not found:", missing)
    return 1 if violations or missing else 0


if __name__ == "__main__":
    sys.exit(main())
