"""Diagnostics for both hosts. Never include prompt contents or raw exceptions."""
from __future__ import annotations

import json
import sys
from collections import Counter, deque
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "routing"))

import config_io
import index_store
import clean_old_sessions
import cleanup_plan


def normal(path: Path) -> bool:
    if config_io.is_reparse_point(path):
        raise ValueError("Unexpected link")
    return path.is_file()


def read(path: Path) -> dict:
    if not normal(path):
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def status(base: Path, args: list[str]) -> dict:
    if args and args[0] != "--clean":
        raise ValueError("Unexpected status argument")
    root = base / "sessions"
    if config_io.is_reparse_point(root):
        raise ValueError("Unexpected sessions link")
    result = clean_old_sessions.cleanup(base, args[1:]) if args else {"expired_sessions": [], "applied": False}
    latest = []
    for child in root.glob("*"):
        if not child.is_dir() or config_io.is_reparse_point(child):
            continue
        path = child / "route_decisions.jsonl"
        if not normal(path):
            continue
        with path.open("r", encoding="utf-8") as lines:
            for line in deque(lines, maxlen=10):
                try:
                    item = json.loads(line)
                    if isinstance(item, dict) and isinstance(item.get("ts"), (int, float)):
                        latest.append(item)
                except ValueError:
                    continue
    recent = sorted(latest, key=lambda r: r["ts"], reverse=True)[:10]
    index = index_store.load_index(base)
    inverted = index_store.inverted_for(index, index_store.MAX_POSTINGS_PER_KEYWORD) if index else {}
    return {
        "snapshot": index.get("snapshot", "index") + ".json" if index else None,
        "generated_at": index.get("generated_at"), "stats": index.get("stats"),
        "inverted": inverted.get("stats"),
        "recent": Counter(r.get("tier") for r in recent),
        "scores": Counter(str(int(r["top1"] * 2) / 2) for r in recent if "top1" in r),
        **result,
    }


def cache(base: Path, args: list[str]) -> dict:
    clearing = args[:1] == ["--clear"]
    root = cleanup_plan.checked_root(base, "embeddings_cache") if clearing else base / "embeddings_cache"
    if config_io.is_reparse_point(root):
        raise ValueError("Unexpected cache link")
    available = [p for p in (root / "vectors.npz", root / "manifest.json") if normal(p)]
    if clearing:
        result = cleanup_plan.preview_or_apply(root, available, args[1:])
        return {"clear": [p.name for p in available], **result}
    manifest = read(root / "manifest.json")
    entries = manifest.get("entries", {})
    if len(args) == 2 and args[0] == "--show":
        return {"entry": entries.get(args[1])}
    if args:
        raise ValueError("Unexpected cache argument")
    import embedding_enrich

    vector_hash = manifest.get("vectors_sha256")
    vectors_ok = bool(vector_hash and embedding_enrich.vectors_sha256(base) == vector_hash)
    verified = embedding_enrich.load_manifest(base)
    stats = embedding_enrich.cache_stats(base) if vectors_ok else {}
    newest = sorted(verified, key=lambda k: verified[k].get("generated_at", ""), reverse=True)[:5]
    return {"entries": len(entries), "generated_at": manifest.get("generated_at"),
            "integrity": {"schema": manifest.get("schema_version"), "vectors": vectors_ok,
                          "entries": bool(verified) and verified == entries},
            "dim": stats.get("dim") or None, "newest": {k: verified[k].get("idx") for k in newest},
            "models": Counter(e.get("model") for e in entries.values()),
            "files": {p.name: p.stat().st_size for p in available}}


if __name__ == "__main__":
    try:
        action, toggle, *args = sys.argv[1:]
        base = config_io.resolve_base_dir()
        inspect = {"router-status": status, "router-embedding-cache": cache}[action]
        ignored, line = config_io.storage_ignored(base)
        print(json.dumps({"base": str(base), "venv_base": str(config_io.resolve_venv_base()),
                          "ignored": ignored, **({"ignore_line": line} if ignored is False else {}),
                          "toggle": toggle, **inspect(base, args)}, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        sys.exit("Check this host's router arguments and paths. For cleanup, preview current targets again.")
