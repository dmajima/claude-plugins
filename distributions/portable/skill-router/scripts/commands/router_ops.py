"""Diagnostics for both hosts. Never include prompt contents or raw exceptions.

``<base>`` can be inside the opened repository, so nothing read from there is
repeated as it was written: an agent reads this answer. Only numbers, booleans,
times, hashes, the words listed below, and the names of skills that are really
installed get through.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, deque
from datetime import datetime
from pathlib import Path
from typing import Any

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "routing"))

import config_io
import index_store
import installed
import clean_old_sessions
import cleanup_plan

TIERS = ("high", "mid", "low", "skip", "error")
STATS = ("total_plugins_installed", "total_plugins_enabled", "total_skills_indexed",
         "skills_with_evals", "skipped_plugins", "scan_duration_ms")
POSTINGS = ("total_keywords", "total_postings", "skipped_overgeneric_keywords")
SESSION = re.compile(r"[0-9a-f]{64}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def normal(path: Path) -> bool:
    if config_io.is_reparse_point(path):
        raise ValueError("Unexpected link")
    return path.is_file()


def read(path: Path) -> dict:
    if not normal(path):
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def number(value: Any) -> int | float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def numbers(source: Any, keys: tuple[str, ...]) -> dict | None:
    return {k: number(source.get(k)) for k in keys} if isinstance(source, dict) else None


def moment(value: Any) -> str | None:
    try:
        return datetime.fromisoformat(value).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return None


def digest(value: Any) -> str | None:
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) else None


def chosen_model() -> str | None:
    """The model in the user's own settings, or the default one."""
    import embedding_client

    section = config_io.embedding_section()
    return embedding_client.EmbeddingConfig.from_dict(section).model


def model(value: Any) -> str | None:
    """Repeat a model name only when it is the one the user chose."""
    if value is None:
        return None
    wanted = chosen_model()
    return wanted if value == wanted else "other"


def embedding(source: Any) -> dict | None:
    if not isinstance(source, dict):
        return None
    return {"enabled": source.get("enabled") is True, "model": model(source.get("model")),
            **(numbers(source, ("skills_vectorised", "build_duration_ms")) or {})}


def session(name: str) -> str:
    """A folder name the hook made (an ID or a hash), or a stand-in for any other."""
    import hashlib

    return name if SESSION.fullmatch(name) else "other-" + hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:12]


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
                    if isinstance(item, dict) and number(item.get("ts")) is not None:
                        latest.append(item)
                except (ValueError, RecursionError):
                    continue
    recent = sorted(latest, key=lambda r: r["ts"], reverse=True)[:10]
    index = index_store.load_index(base)
    inverted = index_store.inverted_for(index, index_store.MAX_POSTINGS_PER_KEYWORD) if index else {}
    stats = numbers(index.get("stats"), STATS)
    if stats is not None:
        stats["embedding"] = embedding(index["stats"].get("embedding"))
    return {
        "snapshot": index_store.snapshot_path(base).name if "snapshot" in index else "index.json" if index else None,
        "generated_at": moment(index.get("generated_at")), "stats": stats,
        "inverted": numbers(inverted.get("stats"), POSTINGS),
        "recent": Counter(r["tier"] for r in recent if r.get("tier") in TIERS),
        "scores": Counter(str(int(r["top1"] * 2) / 2) for r in recent
                          if number(r.get("top1")) is not None and abs(r["top1"]) < 1000),
        **result, "expired_sessions": [session(name) for name in result["expired_sessions"]],
    }


def known_names(base: Path) -> set[str]:
    """Names the index gives to skills that the user really has installed."""
    known = installed.installed_plugins()
    return {s["qualified_name"] for s in index_store.load_index(base).get("skills", [])
            if isinstance(s, dict) and installed.is_installed(s, known=known)}


def entry(source: Any) -> dict | None:
    if not isinstance(source, dict):
        return None
    return {"content_hash": digest(source.get("content_hash")), "model": model(source.get("model")),
            "idx": number(source.get("idx")), "generated_at": moment(source.get("generated_at"))}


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
    if not isinstance(entries, dict):
        entries = {}
    if len(args) == 2 and args[0] == "--show":
        return {"entry": entry(entries.get(args[1]))}
    if args:
        raise ValueError("Unexpected cache argument")
    import embedding_enrich

    vector_hash = digest(manifest.get("vectors_sha256"))
    vectors_ok = bool(vector_hash and embedding_enrich.vectors_sha256(base) == vector_hash)
    verified = embedding_enrich.load_manifest(base)
    stats = embedding_enrich.cache_stats(base) if vectors_ok else {}
    names = known_names(base)
    newest = sorted((k for k in verified if k in names),
                    key=lambda k: moment(verified[k].get("generated_at")) or "", reverse=True)[:5]
    return {"entries": len(entries), "generated_at": moment(manifest.get("generated_at")),
            "integrity": {"schema": number(manifest.get("schema_version")), "vectors": vectors_ok,
                          "entries": bool(verified) and verified == entries},
            "dim": number(stats.get("dim")) or None, "newest": {k: number(verified[k].get("idx")) for k in newest},
            "models": Counter(model(e.get("model")) for e in entries.values() if isinstance(e, dict)),
            "files": {p.name: p.stat().st_size for p in available}}


def main(argv: list[str]) -> int:
    action, toggle, *args = argv
    inspect = {"router-status": status, "router-embedding-cache": cache}[action]
    base = config_io.resolve_base_dir()
    codex = config_io.is_codex()
    if args[:1] == ["--find-project"]:
        args = args[1:]
        if not codex:
            index_store.find_project(base)
    answer = {"base": str(base), "venv_base": str(config_io.resolve_venv_base()), "toggle": toggle,
              **({} if codex else {"project": str(index_store.project())})}
    try:
        config_io.require_private_storage(base)
    except config_io.StorageRefused as exc:
        # The content may come from the repository. Say why it is not used, and stop.
        print(json.dumps({**answer, "usable": False, "reason": exc.reason}, ensure_ascii=False))
        return 0
    ignored, line = config_io.storage_ignored(base)
    answer.update({"usable": True, "ignored": ignored}, **({"ignore_line": line} if ignored is False else {}))
    print(json.dumps({**answer, **inspect(base, args)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError):
        sys.exit("Check this host's router arguments and paths. For cleanup, preview current targets again.")
