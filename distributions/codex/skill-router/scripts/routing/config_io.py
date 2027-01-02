"""Shared ``config.json`` loader used by build_index and route.

Both SessionStart (`build_index.py`) and UserPromptSubmit (`route.py`)
need to inspect the user's `<base>/config.json`.  Earlier versions
duplicated the read logic with comments cross-referencing each other
("Kept separate to avoid a circular import").  This module breaks the
cycle by depending on neither side: it only performs JSON I/O, returns
plain dicts, and lets the caller merge with whatever defaults it owns.

Both directories are decided by ``lib/places.mjs`` and arrive in the environment.
They are a matched pair - ``<base>`` may be inside a checked-out repository,
``<venv-base>`` never is - so they are never worked out a second time here.

Public surface:

- :func:`resolve_base_dir()` -> Path
    Directory holding the index, config, session history and logs.
- :func:`require_private_storage(base)`
    Raise :class:`StorageRefused` for storage that must not be used.
- :func:`resolve_venv_base()` -> Path
    The user-owned directory that owns the venv and the settings which can
    trigger a dependency install.
- :func:`embedding_section(venv_base=None)` -> dict
    The ``embedding`` block, read from that directory only.
- :func:`embedding_enabled(venv_base=None)` -> bool
- :func:`load_raw_config(base)` -> dict
    Read ``<base>/config.json`` and return the top-level dict, or ``{}``
    on missing / malformed input.
- :func:`merge(default, override)` -> dict
    Deep-merge two configuration dicts (override wins on leaf
    conflicts, both sides recursed for nested dicts).
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any


# `<base>/config.json` の読み込み上限。設定ファイルとして現実的な値を
# 大きく上回るものは、内容を見るまでもなく無視する。
_MAX_CONFIG_BYTES = 1_048_576  # 1 MiB


def drop_symlink(path: Path) -> None:
    """Remove a symlink standing where we are about to write.

    ``<base>`` can resolve inside a checked-out repository, so any leaf there
    may be a link the clone planted.  Following it would let the repository
    choose which file we append to, truncate or overwrite - including files
    outside the repository.  The link is removed rather than followed; the
    caller then creates a regular file in its place.
    """
    try:
        if path.is_symlink():
            path.unlink()
    except OSError:
        pass


def is_reparse_point(path: Path) -> bool:
    """True when ``path`` resolves somewhere other than where it sits.

    ``Path.is_symlink()`` does not report Windows junctions, which a
    repository checkout can carry into ``<base>``.  Comparing the resolved
    path against ``parent.resolve() / name`` catches those: both sides go
    through ``resolve()``, so 8.3 short names and case normalise identically
    and only a real redirection makes them differ.  Comparing against
    ``absolute()`` instead would report every path below a directory whose
    name is stored in 8.3 short form (``SOMEUSR~1`` and the like) as
    redirected, which silently disables every write under it.
    """
    try:
        if path.is_symlink():
            return True
        if not path.exists():
            return False
        return path.resolve() != (path.parent.resolve() / path.name)
    except OSError:
        return True


def _private_fd(path: Path, flags: int) -> int:
    """Check the opened file before writing or truncating any bytes."""
    drop_symlink(path)
    if is_reparse_point(path):
        raise OSError("Refusing a redirected router file")
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags | os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or is_reparse_point(path) or not os.path.samestat(info, path.lstat())):
            raise OSError("Refusing a shared or redirected router file")
        return fd
    except BaseException:
        os.close(fd)
        raise


def open_append(path: Path, encoding: str = "utf-8"):
    """Open ``path`` for appending inside ``<base>``, never following a link.

    **Every append into ``<base>`` must go through here.**  The directory can
    resolve inside a checked-out repository, so a link planted at the leaf
    redirects the write to a file of the repository's choosing - including one
    outside the repository.  Requiring one helper is what keeps a new call site
    from forgetting the guard; the ``build_index`` error log did exactly that
    while three sibling call sites had it.

    The file is created owner-only on POSIX via the ``mode`` argument of
    :func:`os.open`, which applies at creation time.  A ``open()`` +
    ``os.chmod()`` sequence would leave the file readable under the process
    umask for the window in between.  The mode is ignored for an existing file,
    so an operator who deliberately widened it is not overridden.
    """
    fd = _private_fd(path, os.O_APPEND)
    return os.fdopen(fd, "a", encoding=encoding)


def open_write(path: Path, binary: bool = False, encoding: str = "utf-8"):
    """Open ``path`` for truncating writes inside ``<base>``, never via a link.

    The counterpart of :func:`open_append`, and subject to the same rule:
    snapshot replacement uses :func:`atomic_write`. Truncation
    is the more destructive of the pair - a link planted at the leaf lets a
    repository pick a file to empty and overwrite - and a write path added
    later is exactly how the guard gets missed.

    Created owner-only on POSIX via the ``mode`` argument of :func:`os.open`,
    which applies at creation time and therefore leaves no umask window.
    """
    fd = _private_fd(path, getattr(os, "O_BINARY", 0) if binary else 0)
    try:
        os.ftruncate(fd, 0)
    except OSError:
        os.close(fd)
        raise
    return os.fdopen(fd, "wb" if binary else "w",
                     **({} if binary else {"encoding": encoding}))


def atomic_write(path: Path, payload: bytes) -> None:
    """Publish a complete private file. No two writers share a staging name."""
    if is_reparse_point(path) or (path.exists() and path.stat().st_nlink != 1):
        raise OSError("Refusing a shared or redirected file")
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".router-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def sanitise_for_log(value: object, limit: int = 200) -> str:
    """Make an untrusted value safe to put in a log line.

    Keys read from a repository's settings.json can contain newlines, which
    would otherwise let the repository forge arbitrary log records (CWE-117).
    """
    text = str(value)
    escaped = text.encode("unicode_escape").decode("ascii", errors="replace")
    return escaped[:limit]


def is_codex() -> bool:
    # Chosen by the adapter, not inferred from an inherited environment.
    return os.environ.get("SKILL_ROUTER_HOST") == "codex"


def claude_home() -> Path:
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
    if not home.is_absolute():
        raise OSError("An absolute Claude home is required")
    return home


def codex_home() -> Path:
    home = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
    if not home.is_absolute():
        raise OSError("An absolute Codex home is required")
    return home


class StorageRefused(OSError):
    """The storage must be neither read nor written. ``reason`` is a fixed word.

    ``LINK``, ``REPOSITORY_ROOT``, ``TRACKED`` or ``GIT_UNAVAILABLE``.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# Told to the caller as an exit code, which the Node.js side turns into the
# reason PLACE_REFUSED. Zero would read as "there is nothing to recommend".
EXIT_STORAGE_REFUSED = 3


def _place(name: str) -> Path:
    value = os.environ.get(name, "")
    if not value or not Path(value).is_absolute():
        raise OSError(f"{name} is not set. lib/python.mjs starts this script")
    return Path(value)


def resolve_base_dir() -> Path:
    """Directory holding the index, config, session history and logs."""
    return _place("SKILL_ROUTER_BASE")


def resolve_venv_base() -> Path:
    """Directory that owns the venv, its sentinels and the settings that

    can trigger a dependency install.  Never inside the opened repository, so a
    clone can neither supply the interpreter the hooks execute nor switch on a
    ~650 MB install.
    """
    return _place("SKILL_ROUTER_VENV_BASE")


def git(directory: Path, *args: str) -> subprocess.CompletedProcess:
    """Ask Git about ``directory`` without obeying or changing the opened repository.

    The directory goes through ``-C``. The working directory stays where the hook
    started, because Windows looks for programs there before it reads PATH.
    What a partial clone lacks is not fetched: the source, which can be a
    command, comes from the settings of that repository.
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(LC_ALL="C", GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="none", GIT_NO_LAZY_FETCH="1")
    try:
        done = subprocess.run(
            ["git", "-C", str(directory), "--no-optional-locks",
             "-c", "core.fsmonitor=false", *args],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=3, check=False)
    except subprocess.SubprocessError as exc:
        raise OSError("Cannot verify router storage") from exc
    # Without the trees it needs, Git reports an error, lists only a part and
    # still ends with 0. That is not an answer.
    if not done.returncode and re.search(rb"^(?:error|fatal|BUG): ", done.stderr, re.MULTILINE):
        raise OSError("Git could not read the repository")
    return done


def _repository(base: Path) -> Path | None:
    return next((p for p in (base, *base.parents) if (p / ".git").exists()), None)


def require_private_storage(base: Path) -> None:
    """Refuse writes to tracked or redirected project storage.

    Storage that Git does not ignore is used as it is. A hook cannot ask, and
    refusing here left the recommendations off without telling anybody.
    :func:`storage_ignored` reports the state to the skill, which asks.
    """
    if any(is_reparse_point(part) for part in (base, *base.parents)):
        raise StorageRefused("LINK")
    root = _repository(base)
    if root is None:
        return
    if root == base:
        raise StorageRefused("REPOSITORY_ROOT")
    scope = base.relative_to(root).as_posix() + "/"
    try:
        tracked = git(root, "--literal-pathspecs", "ls-files", "-z", "--", scope)
    except OSError as exc:
        raise StorageRefused("GIT_UNAVAILABLE") from exc
    if tracked.returncode:
        raise StorageRefused("GIT_UNAVAILABLE")
    if tracked.stdout:
        raise StorageRefused("TRACKED")


def storage_ignored(base: Path) -> tuple[bool | None, str | None]:
    """Whether Git ignores what is written below ``base``, and the line that would.

    ``(None, None)`` outside a repository or when Git cannot answer. A file
    is checked rather than the directory: the ``.gitignore`` this plugin places
    in its own directory covers the files, not the directory itself.
    """
    root = _repository(base)
    if root is None or root == base:
        return None, None
    scope = base.relative_to(root).as_posix()
    try:
        code = git(root, "check-ignore", "--no-index", "-q", "--", scope + "/config.json").returncode
    except OSError:
        return None, None
    if code not in (0, 1):
        return None, None
    head, local, _ = scope.partition(".local/")
    return code == 0, f"/{head}{local}" if local else f"/{scope}/"


def embedding_section(venv_base: Path | None = None) -> dict[str, Any]:
    """Return the whole ``embedding`` block from ``<venv-base>/config.json``.

    The block is owned by the venv base in its entirety - not just the
    ``enabled`` switch - because every key in it (model, cache_dir, weight)
    only has meaning once the dependencies are installed, and splitting the
    ownership let a configuration exist where the venv was built but the
    feature stayed off.
    """
    try:
        base = venv_base if venv_base is not None else resolve_venv_base()
        section = load_raw_config(base).get("embedding")
    except Exception:
        return {}
    return section if isinstance(section, dict) else {}


def embedding_opted_in(section: dict) -> bool:
    """Only JSON true authorizes installation and model use."""
    return isinstance(section, dict) and section.get("enabled") is True


def embedding_enabled(venv_base: Path | None = None) -> bool:
    """Return True iff the user opted into embedding routing.

    Convenience wrapper over :func:`embedding_section` used by the venv
    builder; the indexer and the router read the whole section instead.  All
    three therefore resolve the flag from one file, so a configuration that
    turns embedding on always also builds the venv it needs.  It is read from
    ``<venv-base>/config.json`` only.  Any read error means "disabled" -
    failing towards *not* installing is the safe direction.
    """
    return embedding_opted_in(embedding_section(venv_base))


def load_raw_config(base: Path) -> dict[str, Any]:
    """Return the raw ``<base>/config.json`` as a dict, or ``{}`` on miss/error.

    Does **not** apply defaults; the caller owns its own default schema.
    Fail-open semantics: any IOError or JSON decode error returns ``{}``
    so the heuristic path remains usable.
    """
    path = base / "config.json"
    if not path.is_file():
        return {}
    try:
        # `<base>` はリポジトリ供給されうる。巨大な config.json を同梱されると
        # プロンプトごとに全読み込みが走る（index 側には既に 4 MiB 上限がある）。
        # 設定として現実的な上限で足切りする。
        if path.stat().st_size > _MAX_CONFIG_BYTES:
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        # 深くネストした JSON は json のパーサが再帰で処理するため
        # RecursionError（RuntimeError 派生であって OSError ではない）になる。
        # サイズ上限では防げない（2000 段で約 10 KB）。
        return {}
    return data if isinstance(data, dict) else {}


def merge(default: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` on top of ``default``.

    Returns a new dict; inputs are not mutated.  Nested dicts are
    merged recursively; lists and scalars are overwritten wholesale.
    Non-dict ``override`` values short-circuit and replace the
    corresponding default entry as-is.
    """
    out = dict(default)
    for key, val in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(val, dict):
            out[key] = merge(out[key], val)
        else:
            out[key] = val
    return out
