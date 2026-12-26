"""Session IDs, bounded mention history and routing diagnostics.

Context rows contain only identifiers for indexed skills mentioned in a turn.
Legacy prompts.jsonl is never opened. Decision logs are independent of the
sliding window, so their counts must not be compared to diagnose timeouts.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any, Iterable

import config_io

# A pasted private key can span many lines. Without a matching END marker
# treat the rest of the input as part of the key.
_PRIVATE_KEY_BLOCK = re.compile(
    r"-----BEGIN\s+((?:[A-Z0-9-]+\s+)?PRIVATE\s+KEY(?:\s+BLOCK)?)-----"
    r".*?(?:-----END\s+\1-----|\Z)",
    re.DOTALL,
)
# Match whole authorization headers before tokens nested in their values.
# Keep this stdlib-only list aligned with credentials-manager's prompt hook.
_SECRET_TOKEN = re.compile(
    r"(?i:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}"
    # Ignore the 'sk-' in words like 'task-management-system'. Shell and
    # URL escapes can introduce a boundary even after an ASCII letter.
    r"|(?:(?<![A-Za-z0-9_-])|(?<=\\[nrtvfe0])|(?<=\x60[nrtvf0])"
    r"|(?<=\\x[0-9a-fA-F]{2})|(?<=%[0-9a-fA-F]{2})|(?<=[\\%]u[0-9a-fA-F]{4}))"
    r"sk-[A-Za-z0-9_-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|xox[bpars]-[A-Za-z0-9-]{10,}"
    r"|(?:AKIA|ASIA)[0-9A-Z]{16}|github_pat_[A-Za-z0-9_]{20,}"
    r"|AIza[0-9A-Za-z_-]{35}"
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
)


def mask_secrets(text: str | None) -> str | None:
    """Mask each known credential in full, preserving surrounding prose."""
    if not text:
        return text
    return _SECRET_TOKEN.sub("***", _PRIVATE_KEY_BLOCK.sub("***", text))


def _hash_path(path: str) -> str:
    return hashlib.sha256(path.encode("utf-8", errors="replace")).hexdigest()


# Whitelist for session_id directory names: alphanumerics + . _ - only,
# 1..128 chars. Anything outside this set (path separators, '..',
# control characters, NUL bytes, etc.) MUST be replaced with a
# deterministic hash to prevent the value being used to escape the
# <base>/sessions/ subtree (CWE-22 / security review M-1).
_SAFE_SID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _normalise_session_id(sid: str) -> str:
    """Reduce ``sid`` to a path-safe token.

    Hash reserved, unsafe or credential-shaped values so the directory
    and the history record both use a stable, non-sensitive identifier.
    """
    if (_SAFE_SID_RE.fullmatch(sid) and not sid.endswith(".")
            and not _SECRET_TOKEN.search(sid)
            and not re.match(r"^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", sid, re.I)):
        return sid
    return _hash_path(sid)


def resolve_session_id(stdin_payload: dict[str, Any]) -> str:
    """Resolve session_id following v2 section 3.3.3 priority.

    Every return path is funnelled through :func:`_normalise_session_id`
    so an attacker that can influence ``stdin_payload`` /
    ``CLAUDE_SESSION_ID`` cannot inject path-traversal sequences.
    """
    sid = (stdin_payload.get("session_id") or "").strip()
    if sid:
        return _normalise_session_id(sid)
    transcript = (stdin_payload.get("transcript_path") or "").strip()
    if transcript:
        return _hash_path(transcript)
    env_sid = (os.environ.get("CODEX_THREAD_ID" if config_io.is_codex() else "CLAUDE_SESSION_ID") or "").strip()
    if env_sid:
        return _normalise_session_id(env_sid)
    seed = "|".join(
        [
            socket.gethostname(),
            os.getcwd(),
            str(int(time.time())),
            str(os.getpid()),
        ]
    )
    return hashlib.sha256(seed.encode("utf-8", errors="replace")).hexdigest()


def _ensure_ignored(base: Path, sid: str) -> None:
    """Keep session history out of Git. An unverifiable boundary disables persistence."""
    if config_io.is_reparse_point(base):
        raise OSError("Refusing a redirected history directory")
    marker = base / ".gitignore"
    if config_io.is_reparse_point(marker):
        raise OSError("Invalid history ignore marker")
    base.mkdir(parents=True, exist_ok=True)
    root = next((d for d in (base, *base.parents) if (d / ".git").exists()), None)
    if root is not None:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        def git(*args: str) -> subprocess.CompletedProcess:
            try:
                return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=base,
                                      env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, timeout=3, check=False)
            except subprocess.SubprocessError as error:
                raise OSError("Cannot verify history directory") from error

        tracked = git("ls-files", "-z", "--", ".")
        if tracked.returncode or tracked.stdout:
            raise OSError("Tracked or unreadable history directory")
    if not marker.exists() or marker.stat().st_size == 0:
        with config_io.open_write(marker) as fh:
            fh.write("# skill-router local data; never commit.\n*\n")
    if root is not None:
        targets = ("sessions/", f"sessions/{sid}/context.jsonl", f"sessions/{sid}/route_decisions.jsonl")
        if any(git("check-ignore", "-q", "--no-index", "--", path).returncode for path in targets):
            raise OSError("Session history is not ignored")


def session_dir(base: Path, session_id: str) -> Path:
    """Return the per-session directory, creating it on demand.

    Refuses to follow a symlinked ``sessions`` directory: ``base`` can resolve
    inside a checked-out repository, and a link there would redirect the prompt
    history somewhere the user did not choose (a tracked directory, another
    project, ...).  The link is replaced rather than followed.
    """
    _ensure_ignored(base, session_id)
    root = base / "sessions"
    if root.is_symlink():
        try:
            root.unlink()
        except OSError:
            pass
    # `is_symlink()` は Windows のジャンクションを検出しないため、実体比較も
    # 併用する。実体が別の場所を指す場合は履歴を書かない（呼び出し側は
    # OSError をフェイルオープンで扱う）。
    if config_io.is_reparse_point(root):
        raise OSError(f"sessions directory is a reparse point: {root}")
    target = root / session_id
    if target.is_symlink():
        # `<sid>` は Claude Code 供給の予測困難な値のため、リポジトリが先回りして
        # リンクを置く経路は現状ないが、`sessions` 親と同じ扱いで揃えておく。
        try:
            target.unlink()
        except OSError:
            pass
    if config_io.is_reparse_point(target):
        raise OSError("Refusing a redirected session")
    root.mkdir(parents=True, exist_ok=True)
    # 判定履歴は利用者のコンテンツであり、共有ホストでは既定 umask の
    # 0755 で他アカウントから読める。mode は umask でビットが落ちるだけなので、
    # 作成時指定なら chmod と違って緩い時間窓が生じない（Windows では無視される）。
    target.mkdir(mode=0o700, exist_ok=True)
    return target


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    """Append a diagnostic record without exposing a permissive creation mode."""
    with config_io.open_append(path) as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def mention_id(qualified_name: str) -> str:
    """Identify an indexed name, never a fragment taken from the prompt."""
    return _hash_path(qualified_name)[:32]


def update_context(
    base: Path, session_id: str, prompt: str, skills: Iterable[dict[str, Any]], n: int
) -> list[dict[str, Any]]:
    """Return preceding turns, then persist only the last n sets of mentions."""
    if n <= 0:
        return []
    recent = recent_context(base, session_id, n)
    text = mask_secrets(prompt) or ""
    mentions = set()
    for skill in skills:
        name = skill["qualified_name"]
        plugin = skill.get("plugin")
        if name in text or (isinstance(plugin, str) and plugin and plugin in text):
            mentions.add(mention_id(name))
    rows = [*recent, {"mentions": sorted(mentions)}][-n:]
    body = "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")
    try:
        if len(body) <= _MAX_CONTEXT_BYTES:
            config_io.atomic_write(session_dir(base, session_id) / "context.jsonl", body)
    except OSError:
        pass
    return recent


def append_route_decision(
    base: Path,
    session_id: str,
    decision: dict[str, Any],
) -> None:
    """Append a routing decision record. Fail-open."""
    try:
        record = {"ts": time.time(), "session_id": session_id, **decision}
        if isinstance(record.get("candidate"), str):
            record["candidate"] = mask_secrets(record["candidate"])
        if isinstance(record.get("alternatives"), list):
            record["alternatives"] = [
                mask_secrets(item) for item in record["alternatives"] if isinstance(item, str)
            ]
        _append_jsonl(
            session_dir(base, session_id) / "route_decisions.jsonl", record)
    except OSError:
        return


_MAX_CONTEXT_BYTES = 1_048_576


def recent_context(
    base: Path, session_id: str, n: int = 3
) -> list[dict[str, Any]]:
    """Accept only bounded, valid ID lists. Never re-emit fields read from disk."""
    path = base / "sessions" / session_id / "context.jsonl"
    if (n <= 0 or not path.is_file()
            or any(config_io.is_reparse_point(p) for p in (path, path.parent, path.parent.parent))):
        return []
    try:
        if path.stat().st_size > _MAX_CONTEXT_BYTES or path.stat().st_nlink != 1:
            return []
        with path.open("r", encoding="utf-8") as fh:
            tail = _iter_tail(fh, n)
    except (OSError, UnicodeError):
        return []
    out = []
    for line in tail:
        try:
            data = json.loads(line)
        except (ValueError, RecursionError):
            continue
        ids = data.get("mentions") if isinstance(data, dict) else None
        if isinstance(ids, list) and all(
            isinstance(item, str) and re.fullmatch("[0-9a-f]{32}", item) for item in ids
        ):
            out.append({"mentions": ids})
    return out


def _iter_tail(fh: Iterable[str], n: int) -> list[str]:
    """Return the last n lines with newlines stripped."""
    if n <= 0:
        return []
    buf: deque[str] = deque(maxlen=n)
    for line in fh:
        buf.append(line.rstrip("\n"))
    return list(buf)


if __name__ == "__main__":
    # Diagnostic dump used by /router-status; not for hook execution.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    print("resolved session_id:", resolve_session_id({}))
