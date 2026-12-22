"""Preview a single MIT change set. Apply only the approved snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def read(path):
    if path.is_symlink() or path.absolute() != path.resolve():
        raise ValueError(f"Linked path: {path}")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Expected an ordinary file: {path}")
    return path.read_bytes()


def manifests(root):
    found = {}
    for host in ("claude", "codex"):
        path = root / f".{host}-plugin" / "plugin.json"
        raw = read(path)
        if raw is not None:
            data = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(data, dict) or not data.get("name"):
                raise ValueError(f"Invalid manifest: {path}")
            found[path] = raw, data
    if not found or len({m["name"] for _, m in found.values()}) != 1:
        raise ValueError("Missing or inconsistent plugin manifests")
    return found


def encode(text, original):
    raw = original or b""
    if b"\r\n" in raw:
        text = text.replace("\n", "\r\n")
    return text.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")


def plan(root, args):
    template = Path(__file__).resolve().parents[2] / "template" / "LICENSE"
    body = template.read_text(encoding="utf-8").replace("{year}", args.year)
    body = body.replace("{copyright_holder}", args.holder)
    license_path = root / "LICENSE"
    old = read(license_path)
    if old is not None:
        old.decode("utf-8-sig")
    changes = {license_path: (old, encode(body, old))}
    for path, (raw, meta) in manifests(root).items():
        before = meta.copy()
        meta["license"] = "MIT"
        if args.author and not (meta.get("author") or {}).get("name"):
            meta["author"] = {**(meta.get("author") or {}), "name": args.author}
        text = json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
        changes[path] = raw, raw if before == meta else encode(text, raw)
    snapshot = [[str(p), hashlib.sha256(a).hexdigest() if a is not None else None,
                 hashlib.sha256(b).hexdigest()] for p, (a, b) in changes.items()]
    digest = hashlib.sha256(json.dumps(snapshot).encode("utf-8")).hexdigest()
    return digest, {p: pair for p, pair in changes.items() if pair[0] != pair[1]}


@contextmanager
def staged(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            if path.exists():
                os.chmod(tmp, path.stat().st_mode & 0o777)
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        yield tmp
    finally:
        tmp.unlink(missing_ok=True)


def apply(root, args, changes):
    lock = root / ".license.lock"
    lock.mkdir()
    try:
        with ExitStack() as stack:
            ready = {p: stack.enter_context(staged(p, b)) for p, (_, b) in changes.items()}
            if plan(root, args)[0] != args.apply:
                raise ValueError("Stale preview")
            written = []
            try:
                for path, tmp in ready.items():
                    if read(path) != changes[path][0]:
                        raise ValueError("File changed during apply")
                    os.replace(tmp, path)
                    written.append(path)
            except BaseException:
                for path in reversed(written):
                    old, new = changes[path]
                    if read(path) != new:
                        continue
                    if old is None:
                        path.unlink()
                    else:
                        with staged(path, old) as tmp:
                            os.replace(tmp, path)
                raise
    finally:
        lock.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin_dir", type=Path)
    parser.add_argument("--year", required=True)
    parser.add_argument("--holder", required=True)
    parser.add_argument("--author")
    parser.add_argument("--apply", metavar="APPROVED_SHA256")
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}(-\d{4})?", args.year) or any(
        not value.strip() or re.search(r"[{}\r\n]", value)
        for value in (args.holder, args.author) if value is not None
    ):
        parser.error("Invalid year, holder or author")
    root = args.plugin_dir.absolute()
    try:
        digest, changes = plan(root, args)
        if args.apply is not None:
            if args.apply != digest:
                parser.error("Stale or mismatched preview")
            apply(root, args, changes)
        print(json.dumps({"preview": args.apply is None, "digest": digest,
                          "changes": [str(p.relative_to(root)) for p in changes]}))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
