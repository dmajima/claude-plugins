"""Build the routing index for skill-router (design v2 section 3.1).

Outputs (atomically replaced):
  <base>/index-<scope>.json   skill records and keyword postings in one snapshot
  <base>/index.log             append-only log
  <base>/error.log             append-only error log

An unrecoverable error is logged and exits non-zero. The hook reports the
reason and lets the session start in every case.

Schema support
--------------
``~/.claude/plugins/installed_plugins.json`` schema versions accepted by
this builder are listed in :data:`SUPPORTED_INSTALLED_SCHEMA`.  When a
new schema version ships, update **all** of the following together:

1. :data:`SUPPORTED_INSTALLED_SCHEMA` -- add the new integer to the
   ``frozenset``.
2. :func:`_resolve_install_path` -- ensure the new shape (e.g. extra
   wrappers around the per-key value) is recognised.  The current
   implementation already handles ``dict`` (v1) and ``list[dict]`` (v2);
   a v3 extension that adds, say, scope wrappers needs an additional
   branch here.
3. :func:`_count_installed_plugins` -- keep the totals consistent with
   how the new schema represents per-plugin entries.
4. ``scripts/tests/test_build_index.py`` -- add cases that
   round-trip the new shape.

Index snapshots are JSON-only by
design; the builder used to also emit ``index.pkl`` as a fast-load
cache, but that has been removed because :func:`pickle.load` against
attacker-controllable data is an RCE vector when ``<base>`` itself is
under user-writable storage.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import parse_evals  # noqa: E402  (sibling module, see design v2 section 3.2.6)
import config_io  # noqa: E402
import index_store  # noqa: E402
from installed import in_project  # noqa: E402
import text_tokens  # noqa: E402

# Bound by :func:`_load_embedding_stack` on first use, not at import time.
embedding_client: Any = None
embedding_enrich: Any = None


def _load_embedding_stack() -> bool:
    """Import the embedding modules on first use.  True when they are usable.

    ``embedding_client`` pulls in numpy and fastembed - hundreds of milliseconds
    and ~50 MB of address space that the default configuration (embedding
    disabled) never uses.  Bound to module globals so callers (and tests) can
    reach them as ``build_index.embedding_enrich`` once loaded.
    """
    global embedding_client, embedding_enrich
    if embedding_client is not None:
        return True
    try:
        import embedding_client as _client
        import embedding_enrich as _enrich
    except Exception:  # pragma: no cover - fail-open
        return False
    embedding_client, embedding_enrich = _client, _enrich
    return True


SCHEMA_VERSION = 3
MAX_POSTINGS_PER_KEYWORD = index_store.MAX_POSTINGS_PER_KEYWORD
build_inverted_index = index_store.build_inverted_index
# Versions of ~/.claude/plugins/installed_plugins.json that this builder
# understands.  Encountering an unknown version logs a warning but keeps
# scanning (fail-open, see module docstring).
SUPPORTED_INSTALLED_SCHEMA: frozenset[int] = frozenset({1, 2})

# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------


# ``<base>`` を決めるのは lib/places.mjs で、config_io が環境変数から受け取る。
# ここでは再エクスポートし、モジュール属性としての差し替え（テストの patch）が
# 効くようにする。
resolve_base_dir = config_io.resolve_base_dir


_LOG_MAX_BYTES = 1_048_576  # 1 MiB per log file
_ERROR_LOG_MAX_BYTES = 1_048_576  # 1 MiB cap for the append-only error log
_LOG_BACKUP_COUNT = 3  # rotate to .1 / .2 / .3, then drop


def _setup_logger(base: Path) -> logging.Logger:
    base.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("skill_router.build_index")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger
    # Rotating handler (1 MiB x 3 backups = 4 MiB cap) prevents the log
    # from growing unboundedly across long-lived dev environments
    # (security review Suggestion / CWE-779).
    # route.py と同じ理由で、先に 0600 の実体を用意してからハンドラを開く。
    # route.py と同じく、ハンドラ生成の失敗で索引構築ごと止めない。
    try:
        config_io.open_append(base / "index.log").close()
        handler = logging.handlers.RotatingFileHandler(
            base / "index.log",
            maxBytes=_LOG_MAX_BYTES,
            backupCount=_LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
    except OSError:
        return logger
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    # 埋め込み側の警告（MAX_PATH フォールバック等）を index.log へ寄せる。
    # route.py 側も同じロガーを自分のファイルへ束ねるため、どちらの経路から
    # 呼ばれても警告が残る。
    embedding_logger = logging.getLogger("skill_router.embedding")
    if not embedding_logger.handlers:
        embedding_logger.setLevel(logging.INFO)
        embedding_logger.addHandler(handler)
    return logger


# ---------------------------------------------------------------------------
# Plugin enumeration
# ---------------------------------------------------------------------------


def _read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


_PLUGIN_KEY_RE = re.compile(r"^[A-Za-z0-9._@:-]{1,128}$")


def _enabled_plugin_keys(settings: Any) -> set[str]:
    """settings.json -> set of "plugin@marketplace" keys that are enabled."""
    out: set[str] = set()
    if not isinstance(settings, dict):
        return out
    enabled = settings.get("enabledPlugins") or {}
    if isinstance(enabled, dict):
        for key, val in enabled.items():
            if val is True:
                out.add(key)
    return out


def _iso8601_to_epoch(ts: Any) -> int:
    """Parse an ISO8601 string to epoch seconds, robust to TZ suffixes.

    Handles both ``Z`` and ``+HH:MM`` offsets.  Returns 0 for empty,
    malformed, or non-string values so missing timestamps sort below
    any real one in :func:`_entry_score`.
    """
    if not isinstance(ts, str) or not ts.strip():
        return 0
    candidate = ts.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        return int(datetime.fromisoformat(candidate).timestamp())
    except (ValueError, TypeError):
        return 0


def _entry_score(entry: dict, expected_scope: str | None) -> tuple[int, int, int, str]:
    """Score an installed_plugins.json entry to pick the best match.

    Tuple ordering (descending priority via ``max`` natural order):
      1. scope match against ``expected_scope`` (1 if match, else 0)
      2. installPath existing as a directory on disk
      3. timestamp recency in epoch seconds (lastUpdated -> installedAt)
      4. installPath as deterministic tiebreaker
    """
    entry_scope = entry.get("scope")
    scope_match = 1 if expected_scope and entry_scope == expected_scope else 0

    raw_path = entry.get("installPath") or entry.get("path") or ""
    path_exists = 1 if raw_path and Path(raw_path).is_dir() else 0

    recency = _iso8601_to_epoch(entry.get("lastUpdated") or entry.get("installedAt"))

    return (scope_match, path_exists, recency, raw_path)


def _resolve_install_path(
    installed: Any, key: str, *, expected_scope: str | None = None, project: Path | None = None
) -> Path | None:
    if not isinstance(installed, dict):
        return None
    plugin, _, marketplace = key.partition("@")
    plugins_section = installed.get("plugins") or installed
    if not isinstance(plugins_section, dict):
        return None
    entry = plugins_section.get(key) or plugins_section.get(plugin)
    if project is not None:
        entries = entry if isinstance(entry, list) else [entry]
        entry = [e for e in entries if isinstance(e, dict) and in_project(e, project)]
    if isinstance(entry, list):
        candidates = [e for e in entry if isinstance(e, dict)]
        if not candidates:
            return None
        entry = max(candidates, key=lambda e: _entry_score(e, expected_scope))
    if not isinstance(entry, dict):
        return None
    install_path = entry.get("installPath") or entry.get("path")
    if not install_path:
        return None
    candidate = Path(install_path)
    # Reject symlinks at any level on the way down to the install dir,
    # so a tampered ``installed_plugins.json`` cannot redirect skill
    # discovery into an attacker-controlled directory.  ``resolve()``
    # also canonicalises ``..`` segments.
    try:
        if candidate.is_symlink():
            return None
        resolved = candidate.resolve(strict=True)
    except OSError:
        return None
    return resolved if resolved.is_dir() else None


def _count_installed_plugins(installed: Any) -> int:
    """Count the total number of installed plugin entries.

    Handles both v1 (``dict`` per key) and v2 (``list[dict]`` per key)
    layouts of ``installed_plugins.json``; entries of unrecognised
    shapes are ignored rather than counted.
    """
    if not isinstance(installed, dict):
        return 0
    plugins = installed.get("plugins") or {}
    if not isinstance(plugins, dict):
        return 0
    total = 0
    for value in plugins.values():
        if isinstance(value, list):
            total += sum(1 for entry in value if isinstance(entry, dict))
        elif isinstance(value, dict):
            total += 1
    return total


# ---------------------------------------------------------------------------
# Skill metadata extraction
# ---------------------------------------------------------------------------


_FRONTMATTER_RE = re.compile(r"^---\n(.+?)\n---", re.DOTALL)
_USE_WHEN_RE = re.compile(r"\bUse\s+(?:when|for)\s+(.+)", re.IGNORECASE)


def _scalar(val: str) -> str:
    raw = val.strip()
    quoted = re.fullmatch(r"""("(?:\\.|[^"\\])*"|'(?:''|[^'])*')(?:\s+#.*)?""", raw)
    if quoted:
        value = quoted.group(1)
        if value.startswith("'"):
            return value[1:-1].replace("''", "'")
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    return re.split(r"(?:^|\s+)#", raw, maxsplit=1)[0].strip()


def _parse_frontmatter(text: str) -> dict[str, Any]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}
    out: dict[str, Any] = {}
    lines = match.group(1).splitlines()
    for i, line in enumerate(lines):
        if line.startswith((" ", "\t")):
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        if key == "trigger":
            raw = val.strip()
            if raw.startswith("[") and raw.endswith("]"):
                items = re.findall(r""""(?:\\.|[^"\\])*"|'(?:''|[^'])*'|[^,\s][^,]*""", raw[1:-1])
            elif raw:
                items = [raw]
            else:
                items = []
                for following in lines[i+1:]:
                    if following and not following.startswith((" ", "\t")):
                        break
                    if following.strip().startswith("- "):
                        items.append(following.strip()[2:])
            out[key] = [item for item in map(_scalar, items) if item]
            continue
        if key == "description" and val.strip() in ("|", ">", "|-", ">-"):
            block = []
            for following in lines[i+1:]:
                if following and not following.startswith((" ", "\t")):
                    break
                block.append(following.strip())
            out[key] = " ".join(block)
            continue
        out[key.strip()] = _scalar(val)
    return out


def _split_skip_phrases(text: str) -> tuple[list[str], list[str]]:
    verbs, nouns = text_tokens.skip_keys(text_tokens.skip_tokens(text))
    return sorted(verbs), sorted(nouns)


# トークナイザは text_tokens が所有する（router と同一の規則を使うため）。
# ここでは再エクスポートのみ行う。
extract_keywords = text_tokens.extract_keywords


_extract_trigger_phrases = text_tokens.quoted_phrases


def _extract_skill_record(
    skill_md: Path,
    install_path: Path,
    qualified_name: str,
    plugin: str,
    marketplace: str,
    scope: str,
) -> dict[str, Any] | None:
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return None
    fm = _parse_frontmatter(text)
    name = fm.get("name") or skill_md.parent.name
    description = fm.get("description", "")
    positive, skip_when = text_tokens.split_description(description)
    use_match = _USE_WHEN_RE.search(positive)
    use_when = use_match.group(1).strip().rstrip(".。") if use_match else ""
    skip_verbs, skip_nouns = _split_skip_phrases(skip_when)
    trigger_phrases = list(dict.fromkeys(_extract_trigger_phrases(positive) + fm.get("trigger", [])))
    evals = parse_evals.parse_skill_evals(skill_md.parent)
    keywords = extract_keywords(
        name,
        positive,
        " ".join(trigger_phrases),
        " ".join(c["prompt"] for c in evals),
    )
    return {
        "qualified_name": qualified_name,
        "skill_name": name,
        "plugin": plugin,
        "marketplace": marketplace,
        "scope": scope,
        "install_path": str(install_path),
        "skill_path": str(skill_md.parent.relative_to(install_path)).replace("\\", "/"),
        "description": description,
        "trigger_phrases": trigger_phrases,
        "use_when": use_when,
        "skip_when": skip_when,
        "skip_keywords_verb": skip_verbs,
        "skip_keywords_noun": skip_nouns,
        "evals": evals,
        "keywords": keywords,
        "extracted_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# Inverted index
# ---------------------------------------------------------------------------


def resolve_max_postings(base: Path) -> int:
    """``candidate_filter.max_postings_per_keyword`` from ``<base>/config.json``.

    A keyword pointing at more skills than this is treated as overgeneric and
    dropped from the inverted index.  Lowering it is the documented remedy for a
    bloated index (see the ``case-07`` / ``case-24`` diagnostics), which is why
    the key is read here rather than left as a constant.

    ``<base>`` can be supplied by a checked-out repository, so the value is
    clamped: 0 would drop every keyword and leave the router permanently
    silent, and a huge value would defeat the pruning that keeps scoring
    linear-ish.
    """
    try:
        section = config_io.load_raw_config(base).get("candidate_filter")
        if isinstance(section, dict):
            raw = section.get("max_postings_per_keyword",
                              MAX_POSTINGS_PER_KEYWORD)
            # JSON の `1e400` は float("inf") としてパースされ、int() が
            # OverflowError を送出する。捕捉しないと SessionStart の索引構築が
            # そのリポジトリで毎回失敗する。
            if isinstance(raw, float) and not math.isfinite(raw):
                return MAX_POSTINGS_PER_KEYWORD
            return max(1, min(500, int(raw)))
    except (TypeError, ValueError, OSError, OverflowError):
        pass
    return MAX_POSTINGS_PER_KEYWORD


def _write_outputs(
    base: Path, index: dict[str, Any], inverted: dict[str, Any]
) -> None:
    config_io.require_private_storage(base)
    path = index_store.snapshot_path(base)
    snapshot = {**index, "snapshot": path.stem, "inverted": inverted}
    payload = json.dumps(snapshot, ensure_ascii=False).encode("utf-8")
    try:
        if len(payload) > 2 * index_store.MAX_INDEX_BYTES:
            raise OSError("Oversized snapshot")
        config_io.atomic_write(path, payload)
    except OSError:
        logging.getLogger("skill_router.build_index").warning(
            "could not publish snapshot; keeping the previous index")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build() -> dict[str, Any]:
    base = resolve_base_dir()
    config_io.require_private_storage(base)
    logger = _setup_logger(base)
    started = time.perf_counter()

    if config_io.is_codex():
        import codex_registry

        plugins = codex_registry.registry()
        project_dir = None
        user_settings = {"enabledPlugins": dict.fromkeys(plugins, True)}
        project_settings = {}
        installed = {"plugins": plugins}
    else:
        user_settings_path = config_io.claude_home() / "settings.json"
        user_settings = _read_json(user_settings_path)
        project_dir = Path(os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd()))
        project_settings_path = project_dir / ".claude" / "settings.json"
        project_settings = {"enabledPlugins": {}}
        for settings in (project_settings_path, project_dir / ".claude" / "settings.local.json"):
            cfg = _read_json(settings)
            if isinstance(cfg, dict) and isinstance(cfg.get("enabledPlugins"), dict):
                project_settings["enabledPlugins"].update(cfg["enabledPlugins"])
        installed = _read_json(config_io.claude_home() / "plugins" / "installed_plugins.json")

    enabled_user = _enabled_plugin_keys(user_settings)
    # プロジェクト側 settings.json はリポジトリが供給しうる。キー名は
    # そのままログにも索引にも載るため、形式を検証してから採用する
    # （改行を含むキーでログ行を偽造されるのを防ぐ）。
    enabled_project = {
        key for key in _enabled_plugin_keys(project_settings)
        if _PLUGIN_KEY_RE.fullmatch(key)
    }
    enabled = enabled_user | enabled_project
    if isinstance(project_settings, dict):
        project_flags = project_settings.get("enabledPlugins")
        if isinstance(project_flags, dict):
            enabled.difference_update(k for k, v in project_flags.items() if v is not True)

    if isinstance(installed, dict):
        installed_schema = installed.get("version")
        if installed_schema is not None and installed_schema not in SUPPORTED_INSTALLED_SCHEMA:
            logger.warning(
                "unsupported installed_plugins schema (supported=%s)",
                sorted(SUPPORTED_INSTALLED_SCHEMA),
            )

    skills: list[dict[str, Any]] = []
    skipped_plugins = 0
    for key in sorted(enabled):
        scope = "project" if key in enabled_project else "user"
        install_path = _resolve_install_path(
            installed, key, expected_scope=scope, project=None if config_io.is_codex() else project_dir
        )
        if install_path is None:
            skipped_plugins += 1
            import session_state
            logger.warning("install path missing for %s",
                           config_io.sanitise_for_log(session_state.mask_secrets(key)))
            continue
        plugin, _, marketplace = key.partition("@")
        paths = (codex_registry.active_skills(install_path, plugins[key]["skills"])
                 if config_io.is_codex() else install_path.glob("skills/*/SKILL.md"))
        for skill_md in paths:
            qualified = f"{plugin}:{skill_md.parent.name}"
            try:
                record = _extract_skill_record(
                    skill_md, install_path, qualified, plugin, marketplace, scope
                )
            except Exception as exc:  # pragma: no cover - fail-open
                logger.error("extract failed (%s)", type(exc).__name__)
                continue
            if record is not None:
                skills.append(record)

    # ------------------------------------------------------------------
    # Optional embedding-based skill vectorisation.
    #
    # Gated by ``config_io.embedding_section()`` - the single decision point
    # shared with venv_lifecycle (which builds the venv) and route.py (which
    # consumes the vectors), so the flag can never be on in one and off in
    # another.  It is read from <venv-base>, not from the repository-relative
    # base, so a clone cannot trigger the dependency install.
    # When disabled, missing SDK, or any failure, the helper returns
    # ``({}, None)`` and the heuristic-only behaviour is preserved.
    # ------------------------------------------------------------------
    embedding_section = config_io.embedding_section()
    embedding_opted_in = config_io.embedding_opted_in(embedding_section)
    embed_started = time.perf_counter()
    embed_qn_to_idx: dict[str, int] = {}
    embedding_model: str | None = None
    sdk_available = False
    # opt-in のときだけ numpy / fastembed を読み込む。無効時に import すると、
    # このモジュールを取り込む route.py（プロンプト経路）にも費用が乗る。
    if embedding_opted_in and _load_embedding_stack():
        embedding_cfg = embedding_client.EmbeddingConfig.from_dict(
            embedding_section)
        embedding_model = embedding_cfg.model
        try:
            embed_qn_to_idx, _matrix = embedding_enrich.ensure_skill_vectors(
                skills, base, embedding_cfg
            )
            sdk_available = embedding_client.is_sdk_available()
        except Exception as exc:  # pragma: no cover - fail-open
            logger.error("embedding vectorisation failed (%s); continuing with heuristic only",
                         type(exc).__name__)
            embed_qn_to_idx = {}
    embed_duration_ms = int((time.perf_counter() - embed_started) * 1000)

    duration_ms = int((time.perf_counter() - started) * 1000)
    embedding_active = (
        embedding_opted_in and sdk_available and bool(embed_qn_to_idx)
    )
    index = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "python_version": list(sys.version_info[:3]),
        "stats": {
            "total_plugins_installed": _count_installed_plugins(installed),
            "total_plugins_enabled": len(enabled),
            "total_skills_indexed": len(skills),
            "skills_with_evals": sum(1 for s in skills if s["evals"]),
            "skipped_plugins": skipped_plugins,
            "scan_duration_ms": duration_ms,
            "embedding": {
                "enabled": bool(embedding_active),
                "model": embedding_model if embedding_active else None,
                "skills_vectorised": len(embed_qn_to_idx),
                "build_duration_ms": embed_duration_ms,
            },
        },
        "skills": skills,
    }
    inverted = build_inverted_index(skills, resolve_max_postings(base))
    _write_outputs(base, index, inverted)
    logger.info(
        "indexed skills=%d enabled=%d skipped=%d duration_ms=%d embedding=%s",
        len(skills),
        len(enabled),
        skipped_plugins,
        duration_ms,
        "on" if embedding_active else "off",
    )
    return index


def main(argv: Sequence[str] = ()) -> int:
    """Publish the index. The code only tells the hook what to report.

    Never stopping a session is the job of the hook, which maps any code to a
    reason. Returning 0 for a failure made it look as if there was no skill.
    """
    try:
        # Record "the venv was used" from the process that actually runs in it
        # (see venv_lifecycle.touch_last_used_if_active).  A no-op under the
        # system interpreter.
        try:
            import venv_lifecycle  # local import: keeps build()'s hot path lean

            venv_lifecycle.touch_last_used_if_active()
        except Exception:  # pragma: no cover - never block indexing
            pass
        if "--find-project" in argv and not config_io.is_codex():
            failure = None
            for project in index_store.projects_to_build(resolve_base_dir()):
                os.environ["CLAUDE_PROJECT_DIR"] = str(project)
                try:
                    build()
                except config_io.StorageRefused:
                    raise
                except Exception as exc:  # one of the others may be the opened project
                    failure = exc
            if failure is not None:
                raise failure
        else:
            build()
        return 0
    except config_io.StorageRefused:
        return config_io.EXIT_STORAGE_REFUSED
    except Exception:  # pragma: no cover - reported by the hook
        try:
            base = resolve_base_dir()
            config_io.require_private_storage(base)
            base.mkdir(parents=True, exist_ok=True)
            import traceback

            import session_state  # local import: keeps build()'s hot path lean

            # Mask secret-shaped substrings (sk-/ghp_/Bearer/...) before
            # persisting the traceback; SessionStart-time exceptions can
            # capture environment values or prompt fragments
            # (security review L-3, CWE-209).
            masked_tb = session_state.mask_secrets(traceback.format_exc())
            error_log = base / "error.log"
            # 恒常的に失敗する構成ではプロンプトごとに積み上がるため、
            # route.log / venv-construct.log と同様に上限を設ける。
            try:
                if error_log.exists() and error_log.stat().st_size > _ERROR_LOG_MAX_BYTES:
                    error_log.unlink()
            except OSError:
                pass
            # 追記は必ず config_io.open_append 経由。ここだけ素の open だった
            # ため、リポジトリが仕込んだリンク先へ traceback を書き込めた。
            with config_io.open_append(error_log) as fh:
                fh.write(f"=== {datetime.now(timezone.utc).isoformat()} ===\n")
                fh.write(masked_tb)
                if not masked_tb.endswith("\n"):
                    fh.write("\n")
        except OSError:
            pass
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
