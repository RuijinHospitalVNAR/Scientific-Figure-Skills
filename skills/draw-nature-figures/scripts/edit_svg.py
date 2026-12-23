"""Local edit of an editable SVG: change named text without touching other objects.

    python edit_svg.py INPUT.svg --out OUTPUT.svg --set-text caption=结合检测
    python edit_svg.py INPUT.svg --out OUTPUT.svg --replace-text Binding=结合检测 --expect-unchanged fixed
    python edit_svg.py INPUT.svg --set-attr caption.font-family="Noto Sans SC, Microsoft YaHei, sans-serif" --out OUT.svg

Only the targeted elements change. Every other element is compared in canonical
form before and after; the report lists changed ids and proves the rest untouched.
The input file is never modified (--out must differ from the input, including
same-file hard links). Text containing child elements (for example <tspan> with
superscript/subscript, baseline-shift or dy formatting) is NOT flattened by
default: those edits are refused unless --allow-flatten is explicitly given.
If an --expect-unchanged lock fails or a target is missing, --out is NOT written
(existing target files are left byte-identical). --json prints the report;
exit 1 on lock violation / refused / missing target, exit 2 on input errors.
"""
import argparse
import json
import os
from pathlib import Path
import sys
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
    if el.tail is not None and removed == 0:
        pass
    return removed


def main():
    parser = argparse.ArgumentParser(description="Local text edits in an editable SVG with proof that other objects are unchanged.")
    parser.add_argument("svg", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--set-text", action="append", default=[], metavar="ID=TEXT")
    parser.add_argument("--replace-text", action="append", default=[], metavar="OLD=NEW")
    parser.add_argument("--set-attr", action="append", default=[], metavar="ID.ATTR=VALUE")
    parser.add_argument("--expect-unchanged", action="append", default=[], metavar="ID")
    parser.add_argument("--allow-flatten", action="store_true",
                        help="explicitly allow replacing text elements that contain <tspan> children (drops inline formatting)")
    parser.add_argument("--allow-partial", action="store_true",
                        help="write --out even when some edit targets were missing or refused (never overrides --expect-unchanged)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if not args.svg.is_file():
        print(f"[edit_svg] missing: {args.svg}", file=sys.stderr)
        return 2
    try:
        same = args.out.resolve() == args.svg.resolve() or (args.out.exists() and os.path.samefile(args.out, args.svg))
    except OSError:
        same = args.out.resolve() == args.svg.resolve()
    if same:
        print("[edit_svg] --out must differ from the input (input files are never overwritten)", file=sys.stderr)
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

    changes, missing, refused = [], [], []

    def try_set_text(el, value, op):
        nonlocal_ident = el.attrib.get("id")
        if len(list(el)) > 0 and not args.allow_flatten:
            tags = sorted({local(c.tag) for c in el})
            refused.append(f"{op}:{nonlocal_ident or '?'} (contains child elements {tags}; refusing to flatten tspan/formatting without --allow-flatten)")
            return
        old = full_text(el)
        removed = set_text(el, value)
        changes.append({"id": nonlocal_ident, "op": op, "before": old, "after": value,
                        "removed_children": removed, "flattened": removed > 0})

    for spec in args.set_text:
        ident, _, value = spec.partition("=")
        el = by_id.get(ident)
        if el is None or local(el.tag) != "text":
            missing.append(f"set-text:{ident}")
            continue
        try_set_text(el, value, "set-text")
    for spec in args.replace_text:
        old, _, new = spec.partition("=")
        hits = [el for el in root.iter() if local(el.tag) == "text" and full_text(el).strip() == old]
        if not hits:
            missing.append(f"replace-text:{old}")
        for el in hits:
            try_set_text(el, new, "replace-text")
    for spec in args.set_attr:
        target, _, value = spec.partition("=")
        ident, _, attr = target.partition(".")
        el = by_id.get(ident)
        if el is None or not attr or attr.lower().startswith("on"):
            missing.append(f"set-attr:{ident}")
            continue
        changes.append({"id": ident, "op": "set-attr", "attr": attr, "before": el.attrib.get(attr), "after": value})
        el.set(attr, value)

    locked = {}
    for ident in args.expect_unchanged:
        el = by_id.get(ident)
        if el is None:
            locked[ident] = "missing"
        else:
            locked[ident] = "unchanged" if canonical(el) == before[el] else "changed"
    violations = [k for k, v in locked.items() if v != "unchanged"]

    # Transactional output: never write the requested target when a lock fails.
    # Also withhold partial edits on missing/refused targets unless --allow-partial is set.
    can_write = not violations and (not missing and not refused or args.allow_partial)
    written = False
    if can_write:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
        written = True

    after = {el: canonical(el) for el in root.iter()}
    changed = [el.attrib.get("id") or local(el.tag) for el in root.iter() if before.get(el) != after[el]]
    unchanged = [el for el in root.iter() if before.get(el) == after[el]]
    if violations:
        status = "lock_failed"
    elif not written:
        status = "not_written"
    else:
        status = "ok"
    report = {
        "status": status, "output_written": written,
        "input": str(args.svg), "output": str(args.out),
        "input_sha256": __import__("hashlib").sha256(args.svg.read_bytes()).hexdigest(),
        "changes": changes, "not_found": missing, "refused": refused,
        "changed_objects": changed if written else [], "in_memory_changed_objects": changed,
        "unchanged_objects": len(unchanged),
        "expect_unchanged": locked, "violations": violations,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for c in changes:
            print(f"changed {c['id']}: {c['op']} {c.get('before')!r} -> {c.get('after')!r}")
        print(f"status={status}; written={written}; violations={violations}; refused={len(refused)}; missing={len(missing)}")
        if refused:
            print("refused (use --allow-flatten only intentionally):", file=sys.stderr)
            for r in refused:
                print(" ", r, file=sys.stderr)
    return 1 if violations or missing or refused else 0


if __name__ == "__main__":
    sys.exit(main())
