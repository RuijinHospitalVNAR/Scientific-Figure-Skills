"""Validate third_party/manifest.json against the vendored files actually present.

Rules (AGENTS.md section 3):
- every entry marked `included` must list files with SHA-256 that exist and match;
- entries marked `not-included` must not point at existing local code;
- every entry needs a non-empty licence or an explicit `license: null` + reason.

Exit 0 when consistent, 1 otherwise. Prints a JSON summary."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "third_party" / "manifest.json"


def main():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    problems, checked = [], []
    for entry in data.get("entries", []):
        name = entry.get("name", "?")
        status = entry.get("status")
        if not entry.get("license") and not entry.get("notes"):
            problems.append(f"{name}: missing licence and no explanatory notes")
        if status == "included":
            files = entry.get("files") or []
            if not files:
                problems.append(f"{name}: included entry lists no files")
            for f in files:
                path = ROOT / f["path"]
                if not path.is_file():
                    problems.append(f"{name}: missing file {f['path']}")
                    continue
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != f["sha256"]:
                    problems.append(f"{name}: hash mismatch {f['path']}")
                checked.append({"entry": name, "path": f["path"], "ok": digest == f["sha256"]})
        elif status == "not-included":
            if entry.get("local_path") and (ROOT / entry["local_path"]).exists():
                problems.append(f"{name}: marked not-included but local path exists")
        elif status not in ("reference-only", "pending-verification"):
            problems.append(f"{name}: unknown status {status!r}")
    summary = {"entries": len(data.get("entries", [])), "files_checked": len(checked),
               "ok": not problems, "problems": problems}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
