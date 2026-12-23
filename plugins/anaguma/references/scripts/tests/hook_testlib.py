# ホストごとのフックの設定（Claude Code は adapters/claude-code.json、Codex は adapters/codex.json）と、各イベントの入口のスクリプト
# （一段目）を試験から引く部品
# - Claude Code は、設定の各イベントの command（"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<入口>.sh"）を bash -c で起こし、
#   その bash 自身（$BASH）を特権モード（-p）で起こして入口のスクリプトを動かす（PATH で bash を探さない。入口の bash は環境の関数・SHELLOPTS・
#   BASHOPTS と、BASH_ENV・ENV が指す起動ファイルを読まない）
# - Codex は、設定の各イベントの command（bash "${PLUGIN_ROOT}/references/scripts/hooks/<入口>.sh"。${PLUGIN_ROOT} は Codex が実行の前に
#   文字として置き換える）をシェルで起こす。この版の Codex の入口（codex-*.sh）は何もせずに 0 で終える
# - 試験は command の形を COMMAND（Codex は CODEX_COMMAND）で確かめてから、入口のスクリプトを試験の bash で直に起こす（配布と同じく -p を
#   付ける。PATH を空にする行・作業ディレクトリに偽の命令を置く行でも、入口から先の振る舞いを同じに確かめられる）。command を bash -c で起こす通しの行は
#   test_hooks_allowlist の AdapterCommand（Codex は CodexAdapterCommand）と hooks/tests/test_hooks.sh の AD の節が確かめる
# 関数の host は "claude"（既定）か "codex"
# 試験の外では使わない（ファイルを書かない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
PLUGIN = os.path.dirname(os.path.dirname(_SCRIPTS))
# plugin.json の hooks の値と、その設定の配布物の中の場所（Claude Code）
MANIFEST_HOOKS = "./adapters/claude-code.json"
ADAPTER_REL = "adapters/claude-code.json"
# command の形（check.mjs が Claude Code の shell が bash の設定に限って認める "$BASH" -p の形と同じ。-p のほかの選択肢・引数・前置き・制御構造を
# 持たない）
COMMAND = re.compile(r'^"\$BASH" -p "\$\{CLAUDE_PLUGIN_ROOT\}/(references/scripts/hooks/[A-Za-z0-9_.-]+\.sh)"$')
# イベント → 入口のスクリプトの名前（ホストは名前の claude- で示す）
ENTRIES = {"PreToolUse": "claude-pre.sh", "PostToolUse": "claude-post.sh", "SessionEnd": "claude-end.sh", "SessionStart": "claude-start.sh"}
# Codex の同じもの（.codex-plugin/plugin.json の hooks の値・設定の場所・command の形〔check.mjs の Codex の形と同じ〕・入口の名前）
CODEX_MANIFEST_HOOKS = "./adapters/codex.json"
CODEX_ADAPTER_REL = "adapters/codex.json"
CODEX_COMMAND = re.compile(r'^bash "\$\{PLUGIN_ROOT\}/(references/scripts/hooks/[A-Za-z0-9_.-]+\.sh)"$')
CODEX_ENTRIES = {"PreToolUse": "codex-pre.sh", "PostToolUse": "codex-post.sh", "SessionEnd": "codex-end.sh", "SessionStart": "codex-start.sh"}
_HOSTS = {
    "claude": (ADAPTER_REL, COMMAND, ENTRIES),
    "codex": (CODEX_ADAPTER_REL, CODEX_COMMAND, CODEX_ENTRIES),
}


def _host(host):
    if host not in _HOSTS:
        raise AssertionError("知らないホスト: %r" % (host,))
    return _HOSTS[host]


def entries(host="claude"):
    """イベント → 入口のスクリプトの名前"""
    return dict(_host(host)[2])


def adapter_path(plugin_root=PLUGIN, host="claude"):
    return os.path.join(plugin_root, *_host(host)[0].split("/"))


def load(plugin_root=PLUGIN, host="claude"):
    """フックの設定（辞書）"""
    with open(adapter_path(plugin_root, host), "r", encoding="utf-8") as handle:
        return json.load(handle)


def command(event, matcher=None, plugin_root=PLUGIN, host="claude"):
    """event の項目の command（1 本）。matcher を渡すと、その matcher の項目の command。項目が無ければ None"""
    for entry in load(plugin_root, host)["hooks"].get(event) or []:
        if matcher is None or entry.get("matcher") == matcher:
            return entry["hooks"][0]["command"]
    return None


def entry_rel(text, host="claude"):
    """command の入口のスクリプトの、プラグインの根からの相対の綴り（形が違えば AssertionError）"""
    match = _host(host)[1].match(text or "")
    if match is None:
        raise AssertionError("フックの command の形が違う: %r" % (text,))
    return match.group(1)


def entry_script(event, matcher=None, plugin_root=PLUGIN, host="claude"):
    """event の入口のスクリプトの絶対パス（command の形を確かめる）。項目が無ければ None"""
    text = command(event, matcher, plugin_root, host)
    if text is None:
        return None
    return os.path.join(plugin_root, *entry_rel(text, host).split("/"))
