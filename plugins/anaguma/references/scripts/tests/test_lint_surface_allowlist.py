"""許可名の /2 の lint の試験（12-desktop-cowork-design の 3.3.1・5.1 の lint の行・13-desktop-contracts の 2 章・6 章・LD-133。
checks/surface_lint.py の check_allowlist）。

表の行: 実物の許可名の写しに変異を当てた fixture で、/2 の形・command_tools と file_tools と check_form と progress_entrypoints の規則・
面の表との突き合わせ（progress_entrypoints は面の表の desktop-code の entrypoints の中だけ。x20 の M3）・フックの設定
（adapters/claude-code.json）の PreToolUse の項目が matcher を持たない（すべての道具の呼び出しに当たる。道具の名前ごとの入り口を置かない。
Cowork の仮想マシンのシェルの入り口は LD-133 で外した。* と空の matcher も置かない）・既定の置き場所の hooks/hooks.json を置かないことを
確かめる。ファイルが無い・読めないときは違反。
Codex のフックの設定（adapters/codex.json。sa-025〜sa-040）: 事象の並びが Claude Code の設定と同じ・matcher の * と読めない matcher を
置かない・ハンドラの欄は type・command・timeout だけ・command は ${PLUGIN_ROOT} と codex- の入口だけで、その入口がある・timeout は正の数で
SessionEnd は 3 秒以下。Claude Code の設定の command は claude- の入口だけ（Codex の入口を起こさない）。
Claude Code の設定の command の形（sa-041〜sa-050・sa-053〜sa-060）: "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/claude-<名前>.sh"
だけ（command を動かしている bash 自身を特権モードで起こして入口を動かし、PATH で bash を探さない）で、そのハンドラの shell は bash。PATH で
bash を探す bash "…" の形・特権モードでない "$BASH" "…" の形・$BASH の引用や綴りの崩れ・-p の重ね・大文字の -P・-p の前後の別の選択肢・
空白の重ね・引数・Codex のルートの変数は違反。Codex の設定の "$BASH" と "$BASH" -p の形も違反（Codex は今の形だけ）。
両方の設定の command は全体を形と突き合わせ、末尾の改行 1 つも違反にする（sa-051・sa-052）。
実物: プラグインの許可名・面の表・フックの設定で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
import surface_support as ss  # noqa: E402
from checks import surface_lint  # noqa: E402

APPLY_TO_DISTRIBUTION = True

HOOKS = {"hooks": {"PreToolUse": [{"hooks": []}]}}
VM_HOOK = {"matcher": "mcp__workspace__bash", "hooks": []}


def tree(change=None, hooks=None, profiles=None, drop=(), files_extra=None):
    data = ss.allowlist_data()
    if change is not None:
        change(data)
    prof = ss.profiles_data()
    if profiles is not None:
        profiles(prof)
    files = {
        surface_lint.ALLOWLIST: json.dumps(data, ensure_ascii=False),
        surface_lint.PROFILES: json.dumps(prof, ensure_ascii=False),
        surface_lint.ADAPTER: json.dumps(HOOKS if hooks is None else hooks),
    }
    for rel in drop:
        files.pop(rel)
    files.update(files_extra or {})
    return files


EVENTS = ("PreToolUse", "PostToolUse", "SessionEnd", "SessionStart")
SHORT = {"PreToolUse": "pre", "PostToolUse": "post", "SessionEnd": "end", "SessionStart": "start"}
SCRIPT = "references/scripts/hooks/%s-%s.sh"


def host_hooks(host, change=None):
    """ホストのフックの設定（4 つの事象・各 1 項目・ハンドラ 1 つ）。change はその辞書を変える関数。Claude Code の command は、command を
    動かしている bash 自身（$BASH）を特権モード（-p）で起こして入口を動かす形、Codex の command は bash で起こす形"""
    hooks = {}
    for event in EVENTS:
        if host == "claude":
            command = '"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/%s"' % (SCRIPT % (host, SHORT[event]))
        else:
            command = 'bash "${PLUGIN_ROOT}/%s"' % (SCRIPT % (host, SHORT[event]))
        hook = {"type": "command", "timeout": 3 if event == "SessionEnd" else 10, "command": command}
        if host == "claude":
            hook["shell"] = "bash"
        entry = {"hooks": [hook]}
        if host == "claude" and event == "PostToolUse":
            entry["matcher"] = "AskUserQuestion"
        hooks[event] = [entry]
    data = {"description": "x", "hooks": hooks}
    if change is not None:
        change(data)
    return data


def codex_tree(change=None, claude_change=None, text=None, scripts=True):
    """両方のホストのフックの設定と入口のスクリプトを置いた形"""
    files = {surface_lint.CODEX_ADAPTER: text if text is not None else json.dumps(host_hooks("codex", change))}
    if scripts:
        for host in ("claude", "codex"):
            for event in EVENTS:
                files[SCRIPT % (host, SHORT[event])] = "#!/usr/bin/env bash\nexit 0\n"
    return tree(hooks=host_hooks("claude", claude_change), files_extra=files)


def codex_hook(event, **values):
    """Codex の設定の event のハンドラの欄を変える関数"""
    return lambda data: data["hooks"][event][0]["hooks"][0].update(values)


def claude_command(event, command):
    """Claude Code の設定の event のハンドラの command を変える関数（両方の設定を置いた形の claude_change に渡す）"""
    return lambda data: data["hooks"][event][0]["hooks"][0].update({"command": command})


def claude_drop(event, key):
    """Claude Code の設定の event のハンドラから欄 key を外す関数"""
    return lambda data: data["hooks"][event][0]["hooks"][0].pop(key)


CLAUDE_PRE = "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/claude-pre.sh"


def vm_tool(data):
    data["command_tools"]["mcp__workspace__bash"] = {"status": "observed", "observed": dict(ss.TEST_OBSERVED), "input_keys": ["command"],
                                                     "input": {"command": "command", "timeout": None, "background": None}}
    data["conditional"]["mcp__workspace__bash"] = "bb_forms"


ROWS = (
    ("sa-001", tree(), []),
    # LD-133: 道具の名前ごとの PreToolUse の入り口（Cowork の仮想マシンのシェルの段など）は置かない
    ("sa-002", tree(hooks={"hooks": {"PreToolUse": [{"hooks": []}, VM_HOOK]}}), ["surface.allowlist"]),
    ("sa-003", tree(hooks={"hooks": {"PreToolUse": [{"hooks": []}, {"matcher": "Bash", "hooks": []}]}}), ["surface.allowlist"]),
    ("sa-005", tree(lambda d: d.update({"schema": "bb.window-allowlist/1"})), ["surface.allowlist"]),
    ("sa-007", tree(lambda d: d["command_tools"]["PowerShell"]["input_keys"].append("env")), ["surface.allowlist"]),
    ("sa-010", tree(drop=(surface_lint.ALLOWLIST,)), ["surface.allowlist"]),
    ("sa-011", tree(drop=(surface_lint.ADAPTER,)), ["surface.allowlist"]),
    ("sa-012", tree(lambda d: d["check_form"].update({"re": "("})), ["surface.allowlist"]),
    ("sa-013", tree(drop=(surface_lint.PROFILES,)), ["surface.profiles"]),
    # 観測した名前として足すシェルの道具は、規則（conditional の bb_forms など）に合えば表の形としては読める
    ("sa-014", tree(vm_tool), []),
    # LD-133 の (A)（x20 の M3）: 進捗の道具を通す入口の値は、面の表の desktop-code の入口の値の中だけ
    ("sa-015", tree(lambda d: d.update({"progress_entrypoints": ["claude-desktop", "cli"]})), ["surface.allowlist"]),
    ("sa-016", tree(lambda d: d.update({"progress_entrypoints": ["x-other"]})), ["surface.allowlist"]),
    ("sa-017", tree(lambda d: d.update({"progress_entrypoints": []})), ["surface.allowlist"]),
    ("sa-018", tree(lambda d: d.update({"progress_entrypoints": ["x-other"]}),
                    profiles=lambda p: ss.set_fact(p, "desktop-code", "entrypoints", ["claude-desktop", "x-other"])), []),
    # PreToolUse の項目は matcher を持たない（* は正規表現として読めず、空の値は全部の道具に当たる意味を版の解釈に任せる）
    ("sa-019", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "*", "hooks": []}]}}), ["surface.allowlist"]),
    ("sa-020", tree(hooks={"hooks": {"PreToolUse": [{"matcher": "", "hooks": []}]}}), ["surface.allowlist"]),
    # PreToolUse の項目が無い・形が違う設定は読めないとする
    ("sa-021", tree(hooks={"hooks": {"PreToolUse": []}}), ["surface.allowlist"]),
    ("sa-022", tree(hooks={"hooks": {"PreToolUse": ["x"]}}), ["surface.allowlist"]),
    ("sa-023", tree(hooks={"hooks": {"PostToolUse": [{"matcher": "AskUserQuestion", "hooks": []}]}}), ["surface.allowlist"]),
    # 既定の置き場所の hooks/hooks.json は、マニフェストの hooks の設定と二重に登録されるので置かない
    ("sa-024", tree(files_extra={surface_lint.IMPLICIT_HOOKS: json.dumps(HOOKS)}), ["surface.allowlist"]),
    # Codex のフックの設定（事象の並びは Claude Code と同じ。command は ${PLUGIN_ROOT} と codex- の入口だけ）
    ("sa-025", codex_tree(), []),
    ("sa-026", codex_tree(lambda d: d.update({"hooks": dict(reversed(list(d["hooks"].items())))})), ["surface.codex"]),
    ("sa-027", codex_tree(lambda d: d["hooks"].pop("SessionEnd")), ["surface.codex"]),
    ("sa-028", codex_tree(lambda d: d["hooks"]["PreToolUse"][0].update({"matcher": "*"})), ["surface.codex"]),
    ("sa-029", codex_tree(lambda d: d["hooks"]["PostToolUse"][0].update({"matcher": "("})), ["surface.codex"]),
    # 読める正規表現の matcher は形としては通す（すべてに当てるときは置かない）
    ("sa-030", codex_tree(lambda d: d["hooks"]["PostToolUse"][0].update({"matcher": "Bash|apply_patch"})), []),
    ("sa-031", codex_tree(codex_hook("PreToolUse", shell="bash")), ["surface.codex"]),
    ("sa-032", codex_tree(codex_hook("PreToolUse", command='bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/codex-pre.sh"')), ["surface.codex"]),
    ("sa-033", codex_tree(codex_hook("PreToolUse", command='bash "${PLUGIN_ROOT}/references/scripts/hooks/claude-pre.sh"')), ["surface.codex"]),
    ("sa-034", codex_tree(codex_hook("PreToolUse", command='bash "${PLUGIN_ROOT}/references/scripts/hooks/codex-pre.sh" x')), ["surface.codex"]),
    ("sa-035", codex_tree(scripts=False), ["surface.codex"] * 4),
    ("sa-036", codex_tree(codex_hook("SessionEnd", timeout=10)), ["surface.codex"]),
    ("sa-037", codex_tree(codex_hook("PreToolUse", timeout="10")), ["surface.codex"]),
    ("sa-038", codex_tree(codex_hook("PostToolUse", timeout=0)), ["surface.codex"]),
    ("sa-039", codex_tree(text="{broken"), ["surface.codex"]),
    # Claude Code の設定は claude- の入口だけを起こす
    ("sa-040", codex_tree(claude_change=lambda d: d["hooks"]["SessionStart"][0]["hooks"][0].update(
        {"command": '"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/codex-start.sh"'})), ["surface.allowlist"]),
    # Claude Code の設定の command は "$BASH" -p の形だけ（PATH で bash を探す bash "…" の形・特権モードでない "$BASH" "…" の形・綴りの崩れは
    # 違反）。ハンドラの shell は bash
    ("sa-041", codex_tree(claude_change=claude_command("PreToolUse", 'bash "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-042", codex_tree(claude_change=claude_command("PreToolUse", '$BASH -p "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-043", codex_tree(claude_change=claude_command("PreToolUse", '"${BASH}" -p "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    # 入口の bash が特権モードでない形（環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV の起動ファイルを読み、本体を起こさずに 0 で終わり得る）
    ("sa-044", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-045", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -p "%s" x' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-046", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH"  -p "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-047", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -p "${PLUGIN_ROOT}/references/scripts/hooks/claude-pre.sh"')),
     ["surface.allowlist"]),
    ("sa-048", codex_tree(claude_change=claude_drop("PostToolUse", "shell")), ["surface.allowlist"]),
    ("sa-049", codex_tree(claude_change=lambda d: d["hooks"]["SessionEnd"][0]["hooks"][0].update({"shell": "powershell"})), ["surface.allowlist"]),
    # Codex の設定は今の形（bash "${PLUGIN_ROOT}/…"）だけ（Codex はフックをシェルで起こし、$BASH が無い）
    ("sa-050", codex_tree(codex_hook("PreToolUse", command='"$BASH" "${PLUGIN_ROOT}/references/scripts/hooks/codex-pre.sh"')), ["surface.codex"]),
    # command の末尾の改行 1 つも違反（command の全体を形と突き合わせる。check.mjs も末尾の改行を通さない）
    ("sa-051", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -p "%s"\n' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-052", codex_tree(codex_hook("PreToolUse", command='bash "${PLUGIN_ROOT}/references/scripts/hooks/codex-pre.sh"\n')), ["surface.codex"]),
    # -p の形の崩れ（重ね・空白の重ね・大文字・前後の別の選択肢・-p でない選択肢・単引用符）は違反（check.mjs の例外と同じ 1 つの綴り）
    ("sa-053", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -p -p "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-054", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -p  "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-055", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -P "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-056", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -x -p "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-057", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -p -x "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-058", codex_tree(claude_change=claude_command("PreToolUse", '"$BASH" -x "%s"' % CLAUDE_PRE)), ["surface.allowlist"]),
    ("sa-059", codex_tree(claude_change=claude_command("PreToolUse", "'$BASH' -p \"%s\"" % CLAUDE_PRE)), ["surface.allowlist"]),
    # Codex の設定の "$BASH" -p の形も違反（Codex は今の形だけ）
    ("sa-060", codex_tree(codex_hook("PreToolUse", command='"$BASH" -p "${PLUGIN_ROOT}/references/scripts/hooks/codex-pre.sh"')), ["surface.codex"]),
)


class Allowlist(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    found = surface_lint.check_allowlist(root)
                    self.assertEqual(sorted(set(ls.rules(found))), sorted(set(expect)), ls.render(found))

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(ls.render(surface_lint.check_allowlist()), "")


if __name__ == "__main__":
    unittest.main()
