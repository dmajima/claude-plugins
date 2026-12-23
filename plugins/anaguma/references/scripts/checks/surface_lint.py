"""面の表と許可名の /2 の検査。
形の規則は core/surface.py の関数を使う（同じ規則を 2 か所に持たない）。

- check_profiles: references/safety/surface-profiles.json の形（欄ごとの事実の入れ物・面ごとの欄・値の形・面は cli と
  desktop-code だけ）と 0.1.0 の不変条件（cli の provisional は false・入口の値の一覧が面をまたいで重ならない）。unsupported の
  remote_env が core/envpolicy の READ_ALLOWED にあること
- check_allowlist: references/safety/window-allowlist.json が /2 で、command_tools・file_tools・check_form・progress_entrypoints の
  規則（シェルの道具の名前は conditional に bb_forms・input_keys に実行されるものを変える鍵を置かない など）。面の表との突き合わせ
  （進捗の道具を通す入口の値 progress_entrypoints は、面の表の desktop-code の entrypoints の中だけ）と、
  adapters/claude-code.json の PreToolUse の項目が matcher を持たないこと（matcher の無い項目がすべての道具の呼び出しに当たる。道具の
  名前ごとの入り口を置かない。Cowork の仮想マシンのシェルの入り口は外した）。既定の置き場所の hooks/hooks.json は置かない
  （マニフェストの hooks の設定と二重に登録される）。adapters/claude-code.json の command は Claude Code の形（"$BASH" -p
  "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/claude-<名前>.sh"。command を動かしている bash 自身を特権モードで起こして入口を動かし、
  PATH で bash を探さない）と claude- の入口だけで、そのハンドラの shell は bash（$BASH は bash のときだけ、その bash 自身の綴りになる）。
  adapters/codex.json があれば（規則 surface.codex）: 事象の並びが adapters/claude-code.json と同じ・各事象に項目がある・matcher の * と
  正規表現として読めない matcher を置かない・ハンドラの欄は type（command）・command・timeout だけ（Claude Code だけの欄 shell などを
  置かない）・command は bash "${PLUGIN_ROOT}/references/scripts/hooks/codex-<名前>.sh" の形だけで、その入口のスクリプトがある・
  timeout は正の数で、SessionEnd は Codex の上限の 3 秒以下
- check_release_gate: 公開の関門。面の表と許可名の assumed の値を 1 件ずつ違反にする（試験の
  APPLY_TO_DISTRIBUTION が True で、ふだんの試験で実物に当てる。公開の手順では環境変数 BB_RELEASE_GATE=1 でも実物に当たる）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from checks import distribution
from core import envpolicy, jsonio, surface

PROFILES = "references/safety/surface-profiles.json"
ALLOWLIST = "references/safety/window-allowlist.json"
# Claude Code のフックの設定（.claude-plugin/plugin.json の hooks が指す）と、置かない既定の置き場所
ADAPTER = "adapters/claude-code.json"
IMPLICIT_HOOKS = "hooks/hooks.json"
# Codex のフックの設定（.codex-plugin/plugin.json の hooks が指す）
CODEX_ADAPTER = "adapters/codex.json"
# 各ホストの command の形（ホストのプラグインのルートの変数と、ホストの名前で始まる入口のスクリプト。check.mjs の形をホストの入口に
# 絞ったもの）。group(1) は入口のスクリプトの、プラグインの根からの相対の綴り。Claude Code は、command を動かしている bash（shell が bash の
# とき、Claude Code が起こした bash 自身。$BASH は bash が起動の時に決め、環境の値を使わない）を特権モード（-p）で起こして入口を動かす形だけ
# （bash "…" の形は、その bash が PATH で bash を探すので使わない。-p の無い "$BASH" "…" の形は、入口の bash が環境の関数・SHELLOPTS・BASHOPTS・
# BASH_ENV の起動ファイルを読み、本体を起こさずに 0 で終わり得るので使わない）。Codex は今の形だけ（Codex はフックをシェル〔Windows は
# PowerShell〕で起こし、$BASH が無い）。どちらも fullmatch で command の全体と突き合わせる（match と $ の組では末尾の改行 1 つが通る。
# check.mjs も末尾の改行を通さない）
CLAUDE_COMMAND = re.compile(r'^"\$BASH" -p "\$\{CLAUDE_PLUGIN_ROOT\}/(references/scripts/hooks/claude-[a-z0-9-]+\.sh)"$')
CODEX_COMMAND = re.compile(r'^bash "\$\{PLUGIN_ROOT\}/(references/scripts/hooks/codex-[a-z0-9-]+\.sh)"$')
# Claude Code のハンドラの shell（command の $BASH が bash 自身の綴りになるのは bash のときだけ）
CLAUDE_SHELL = "bash"
# Codex のハンドラに置く欄と、Codex の SessionEnd の timeout の上限（秒）
CODEX_HOOK_KEYS = ("type", "command", "timeout")
CODEX_SESSION_END_MAX = 3


def _load(root, rel, rule):
    """(JSON の値か None, 違反)。無い・読めないときは違反（fail-closed）"""
    text = distribution.text_of(root, rel)
    if text is None:
        return None, [distribution.violation(rel, 0, rule, "ファイルが無い")]
    try:
        return jsonio.loads(text), []
    except jsonio.JsonError:
        return None, [distribution.violation(rel, 0, rule, "JSON として読めない（重複した鍵を含む）")]


def _profiles(root):
    """(Profiles か None, 違反)"""
    data, problems = _load(root, PROFILES, "surface.profiles")
    if data is None:
        return None, problems
    errors = surface.profile_errors(data)
    if errors:
        return None, [distribution.violation(PROFILES, 0, "surface.profiles", error) for error in errors]
    return surface.Profiles(data), []


def check_profiles(root=None):
    root = distribution.pin(root)
    profiles, problems = _profiles(root)
    if profiles is None:
        return problems
    name = profiles.unsupported("remote_env")
    if name not in envpolicy.READ_ALLOWED:
        problems.append(distribution.violation(PROFILES, 0, "surface.profiles",
                                               "unsupported.remote_env の %s が core/envpolicy の READ_ALLOWED に無い（B01 が読めない）" % name))
    return problems


def _pre_tool_use_entries(root):
    """adapters/claude-code.json の PreToolUse の項目の並び（読めない・形が違う・空なら None）"""
    text = distribution.text_of(root, ADAPTER)
    if text is None:
        return None
    try:
        entries = jsonio.loads(text)["hooks"]["PreToolUse"]
    except (jsonio.JsonError, KeyError, TypeError):
        return None
    if not isinstance(entries, list) or not entries or not all(isinstance(entry, dict) for entry in entries):
        return None
    return entries


def check_allowlist(root=None):
    root = distribution.pin(root)
    data, problems = _load(root, ALLOWLIST, "surface.allowlist")
    if data is None:
        return problems
    errors = surface.allowlist_errors(data)
    if errors:
        return [distribution.violation(ALLOWLIST, 0, "surface.allowlist", error) for error in errors]
    table = surface.AllowTable(data)
    profiles, profile_problems = _profiles(root)
    if profiles is None:
        problems.extend(profile_problems)
    else:
        outside = sorted(set(table.progress_entrypoints) - set(profiles.entrypoints("desktop-code")))
        if outside:
            problems.append(distribution.violation(
                ALLOWLIST, 0, "surface.allowlist",
                "progress_entrypoints の %s が面の表の desktop-code の entrypoints に無い（進捗の道具は Desktop の Code の面だけで通す）"
                % "・".join(outside)))
    if distribution.entry(root, IMPLICIT_HOOKS) is not None:
        problems.append(distribution.violation(
            IMPLICIT_HOOKS, 0, "surface.allowlist", "既定の置き場所の hooks/hooks.json を置かない（%s と二重に登録される）" % ADAPTER))
    entries = _pre_tool_use_entries(root)
    if entries is None:
        problems.append(distribution.violation(ADAPTER, 0, "surface.allowlist", "フックの設定の PreToolUse の項目を読めない"))
    else:
        for entry in entries:
            if "matcher" in entry:
                problems.append(distribution.violation(
                    ADAPTER, 0, "surface.allowlist",
                    "PreToolUse の項目に matcher %r がある（matcher を置かず、すべての道具の呼び出しに当てる。道具の名前ごとの入り口を置かない）"
                    % (entry["matcher"],)))
    problems.extend(_claude_command_problems(root))
    problems.extend(_codex_adapter_problems(root))
    return problems


def _hooks_of(root, rel):
    """フックの設定の hooks（事象 → 項目の並び）。無い・読めない・形が違えば None"""
    text = distribution.text_of(root, rel)
    if text is None:
        return None
    try:
        hooks = jsonio.loads(text)["hooks"]
    except (jsonio.JsonError, KeyError, TypeError):
        return None
    return hooks if isinstance(hooks, dict) else None


def _handlers(entries):
    """項目の並びのハンドラ（辞書の並び。形の違う項目は飛ばす）"""
    found = []
    for entry in entries if isinstance(entries, list) else []:
        for hook in (entry.get("hooks") if isinstance(entry, dict) else None) or []:
            found.append(hook)
    return found


def _claude_command_problems(root):
    """Claude Code の設定の command は、Claude Code の形（"$BASH" -p で入口を起こす）と claude- の入口だけ（Codex の入口を起こさない）。
    command のあるハンドラの shell は bash"""
    problems = []
    for event, entries in (_hooks_of(root, ADAPTER) or {}).items():
        for hook in _handlers(entries):
            command = hook.get("command") if isinstance(hook, dict) else None
            if command is None:
                continue
            if not (isinstance(command, str) and CLAUDE_COMMAND.fullmatch(command)):
                problems.append(distribution.violation(
                    ADAPTER, 0, "surface.allowlist",
                    "%s の command の形が違う（\"$BASH\" -p \"${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/claude-<名前>.sh\" だけ。"
                    "PATH で bash を探す bash \"…\" の形と、特権モードでない \"$BASH\" \"…\" の形は使わない）" % event))
            if hook.get("shell") != CLAUDE_SHELL:
                problems.append(distribution.violation(
                    ADAPTER, 0, "surface.allowlist",
                    "%s の shell が bash でない（%r。command の $BASH は、shell が bash のときだけ Claude Code が起こした bash 自身の綴りになる）"
                    % (event, hook.get("shell"))))
    return problems


def _regex_ok(text):
    try:
        re.compile(text)
    except re.error:
        return False
    return True


def _codex_adapter_problems(root):
    """Codex のフックの設定（adapters/codex.json）の違反（設定が無ければ空。マニフェストとの組は checks/classc.py が見る）"""
    if distribution.entry(root, CODEX_ADAPTER) is None:
        return []
    problems = []

    def bad(detail):
        problems.append(distribution.violation(CODEX_ADAPTER, 0, "surface.codex", detail))

    hooks = _hooks_of(root, CODEX_ADAPTER)
    if hooks is None:
        bad("Codex のフックの設定を読めない（hooks が事象の辞書でない）")
        return problems
    claude = _hooks_of(root, ADAPTER)
    if claude is not None and list(hooks) != list(claude):
        bad("事象の並び（%s）が %s の並び（%s）と違う" % ("・".join(hooks), ADAPTER, "・".join(claude)))
    for event, entries in hooks.items():
        if not isinstance(entries, list) or not entries or not all(isinstance(entry, dict) for entry in entries):
            bad("%s の項目を読めない（空でない辞書の並びにする）" % event)
            continue
        for entry in entries:
            if "matcher" in entry:
                matcher = entry["matcher"]
                if not isinstance(matcher, str) or matcher == "*" or not _regex_ok(matcher):
                    bad("%s の matcher %r は正規表現として読めない（* を置かない。すべての呼び出しに当てるときは matcher を置かない）" % (event, matcher))
            handlers = entry.get("hooks")
            if not isinstance(handlers, list) or not handlers:
                bad("%s の項目にハンドラが無い" % event)
                continue
            for hook in handlers:
                if not isinstance(hook, dict) or not set(hook) <= set(CODEX_HOOK_KEYS) or hook.get("type") != "command":
                    bad("%s のハンドラの欄は type（command）・command・timeout だけ（Claude Code だけの欄 shell などを置かない）" % event)
                    continue
                command = hook.get("command")
                match = CODEX_COMMAND.fullmatch(command) if isinstance(command, str) else None
                if match is None:
                    bad("%s の command の形が違う（bash \"${PLUGIN_ROOT}/references/scripts/hooks/codex-<名前>.sh\" だけ）" % event)
                elif distribution.entry(root, match.group(1)) is None:
                    bad("%s の command の入口のスクリプト %s が無い" % (event, match.group(1)))
                timeout = hook.get("timeout")
                if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
                    bad("%s の timeout は正の数（秒）にする" % event)
                elif event == "SessionEnd" and timeout > CODEX_SESSION_END_MAX:
                    bad("SessionEnd の timeout は %d 秒以下（Codex の上限）" % CODEX_SESSION_END_MAX)
    return problems


def check_release_gate(root=None):
    """公開の関門。assumed の値（面の表の欄・許可名の command_tools と file_tools）を 1 件ずつ違反にする。
    形が違う・読めないときも違反（関門は通さない）"""
    root = distribution.pin(root)
    profiles, problems = _profiles(root)
    if profiles is not None:
        for where in profiles.assumed():
            problems.append(distribution.violation(PROFILES, 0, "surface.gate", "%s が assumed（公開の前に観測して observed にする）" % where))
    data, load_problems = _load(root, ALLOWLIST, "surface.gate")
    problems.extend(load_problems)
    if data is not None:
        errors = surface.allowlist_errors(data)
        if errors:
            problems.extend(distribution.violation(ALLOWLIST, 0, "surface.gate", error) for error in errors)
        else:
            for where, status, _spec in surface.AllowTable(data).tool_status():
                if status == "assumed":
                    problems.append(distribution.violation(ALLOWLIST, 0, "surface.gate",
                                                           "%s が assumed（公開の前に観測して observed にする）" % where))
    return problems
