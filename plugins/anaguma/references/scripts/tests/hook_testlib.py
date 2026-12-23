# Claude Code のフックの設定（adapters/claude-code.json）と、各イベントの入口のスクリプト（一段目）を試験から引く部品
# - Claude Code は、設定の各イベントの command（bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<入口>.sh"）を bash -c で起こし、
#   その bash が PATH で探した bash で入口のスクリプトを起こす
# - 試験は command の形を COMMAND で確かめてから、入口のスクリプトを試験の bash で直に起こす（PATH の bash の探索を試験の環境に任せない。
#   PATH を空にする行・作業ディレクトリに偽の命令を置く行でも、入口から先の振る舞いを同じに確かめられる）。command を bash -c で起こす
#   通しの行は test_hooks_allowlist の AdapterCommand と hooks/tests/test_hooks.sh の AD の節が確かめる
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
# plugin.json の hooks の値と、その設定の配布物の中の場所
MANIFEST_HOOKS = "./adapters/claude-code.json"
ADAPTER_REL = "adapters/claude-code.json"
# command の形（check.mjs の Claude Code の形と同じ。引数・前置き・制御構造を持たない）
COMMAND = re.compile(r'^bash "\$\{CLAUDE_PLUGIN_ROOT\}/(references/scripts/hooks/[A-Za-z0-9_.-]+\.sh)"$')
# イベント → 入口のスクリプトの名前（ホストは名前の claude- で示す）
ENTRIES = {"PreToolUse": "claude-pre.sh", "PostToolUse": "claude-post.sh", "SessionEnd": "claude-end.sh", "SessionStart": "claude-start.sh"}


def adapter_path(plugin_root=PLUGIN):
    return os.path.join(plugin_root, *ADAPTER_REL.split("/"))


def load(plugin_root=PLUGIN):
    """フックの設定（辞書）"""
    with open(adapter_path(plugin_root), "r", encoding="utf-8") as handle:
        return json.load(handle)


def command(event, matcher=None, plugin_root=PLUGIN):
    """event の項目の command（1 本）。matcher を渡すと、その matcher の項目の command。項目が無ければ None"""
    for entry in load(plugin_root)["hooks"].get(event) or []:
        if matcher is None or entry.get("matcher") == matcher:
            return entry["hooks"][0]["command"]
    return None


def entry_rel(text):
    """command の入口のスクリプトの、プラグインの根からの相対の綴り（形が違えば AssertionError）"""
    match = COMMAND.match(text or "")
    if match is None:
        raise AssertionError("フックの command の形が違う: %r" % (text,))
    return match.group(1)


def entry_script(event, matcher=None, plugin_root=PLUGIN):
    """event の入口のスクリプトの絶対パス（command の形を確かめる）。項目が無ければ None"""
    text = command(event, matcher, plugin_root)
    if text is None:
        return None
    return os.path.join(plugin_root, *entry_rel(text).split("/"))
