"""面の表と許可名の /2 の検査。
形の規則は core/surface.py の関数を使う（同じ規則を 2 か所に持たない）。

- check_profiles: references/safety/surface-profiles.json の形（欄ごとの事実の入れ物・面ごとの欄・値の形・面は cli と
  desktop-code だけ）と不変条件（cli の provisional は false・入口の値の一覧が面をまたいで重ならない）。unsupported の
  remote_env が core/envpolicy の READ_ALLOWED にあること
- check_allowlist: references/safety/window-allowlist.json が /2 で、command_tools・file_tools・check_form・progress_entrypoints の
  規則（シェルの道具の名前は conditional に bb_forms・input_keys に実行されるものを変える鍵を置かない など）。面の表との突き合わせ
  （進捗の道具を通す入口の値 progress_entrypoints は、面の表の desktop-code の entrypoints の中だけ）と、フックの設定
  （hooks/hooks.json。Claude Code が既定で読む置き場所で、生成器が作る）の突き合わせ: 事象は 4 つだけ・PreToolUse の項目が matcher を
  持たない（matcher の無い項目がすべての道具の呼び出しに当たる。道具の名前ごとの入り口を置かない）・どの事象のハンドラも、起動の行の
  全体が決めた形（HOOK_LINES。/bin/bash を特権モード〔-p〕で起こし、共有のランチャーに、種類・入口・機能の ID・事象を渡す）と同じで、
  shell は bash、onFailure は守りが block・ほかが continue。ランチャーと入口（hooks/run.mjs）が配布物にある
- 同じ関数が、ランチャーの読む一覧（hooks/launch.txt。生成器が作る）も決めた形と突き合わせる。一覧にある目印は、制御面の記録の置き場所で、
  どれも無ければランチャーが何も起こさずに終えるので、欠けると守りが働かない。起動の行に書かないのは、守りが止めたときに、ホストが行を付けて
  モデルへ渡すため
- check_release_gate: 公開の関門。面の表と許可名の assumed の値を 1 件ずつ違反にする（試験の
  APPLY_TO_DISTRIBUTION が True で、ふだんの試験で実物に当てる。公開の手順では環境変数 BB_RELEASE_GATE=1 でも実物に当たる）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from checks import distribution
from core import envpolicy, jsonio, names, surface

PROFILES = "references/safety/surface-profiles.json"
ALLOWLIST = "references/safety/window-allowlist.json"
# フックの設定（Claude Code が既定で読む置き場所）・フックの入口・共有のランチャー
HOOKS = "hooks/hooks.json"
HOOK_ENTRY = "hooks/run.mjs"
LAUNCH_LIST = "hooks/launch.txt"
LAUNCHER = "scripts/_shared/launch/launch.sh"
# 事象 → (種類, 機能の ID, 失敗したときの扱い, 目印〔制御面の基点からの相対〕)。守り（guard）は、ランチャーか入口が動かないときに止める
HOOK_LINES = {
    "PreToolUse": ("guard", "window-guard", "block",
                   ("control/*/window.json", "control/*/seal.json", "pending/*.json", "clear-handoff/ended/*.json")),
    "PostToolUse": ("lifecycle", "answer-record", "continue", ("control/*/window.json",)),
    "SessionEnd": ("lifecycle", "session-end", "continue", ("control/*/seal.json", "control/*/window.json")),
    "SessionStart": ("lifecycle", "session-start", "continue",
                     ("sealed-ended/*.json", "control/*/seal.json", "control/*/window.json", "clear-handoff/ended/*.json")),
}
# ハンドラの shell（起動の行は bash の書き方）
HOOK_SHELL = "bash"


def hook_command(event):
    """事象のハンドラの起動の行（この綴りだけを認める。末尾の改行も通さない）"""
    kind, feature, _on_failure, _markers = HOOK_LINES[event]
    return '/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/%s" %s "${CLAUDE_PLUGIN_ROOT}/%s" %s %s' % (LAUNCHER, kind, HOOK_ENTRY, feature, event)


def launch_list():
    """ランチャーの読む一覧の、行の並び（目印の行の順は問わない。最後の行 end が無い一覧は、途中で切れたものとして使われない）"""
    lines = ["plugin " + names.PLUGIN_NAME]
    for event, (_kind, feature, _on_failure, markers) in HOOK_LINES.items():
        lines.extend("marker %s %s %s/%s" % (feature, event, names.DATA_ROOT_SLASH, marker) for marker in markers)
    return lines + ["end"]


def _list_ok(text):
    """一覧が決めた形か。最初と最後の行は決まった場所に、目印の行は過不足なくあること"""
    wanted, lines = launch_list(), text.split("\n")
    return lines[-1] == "" and lines[:1] == wanted[:1] and lines[-2:-1] == wanted[-1:] and sorted(lines[1:-2]) == sorted(wanted[1:-1])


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


def _hooks_of(root):
    """フックの設定の hooks（事象 → 項目の並び）。無い・読めない・形が違えば None"""
    text = distribution.text_of(root, HOOKS)
    if text is None:
        return None
    try:
        hooks = jsonio.loads(text)["hooks"]
    except (jsonio.JsonError, KeyError, TypeError):
        return None
    return hooks if isinstance(hooks, dict) else None


def _entries_ok(entries):
    """事象の項目の並びとして読めるか（空でない辞書の並びで、どの項目もハンドラの空でない辞書の並びを持つ）"""
    if not isinstance(entries, list) or not entries or not all(isinstance(entry, dict) for entry in entries):
        return False
    return all(isinstance(entry.get("hooks"), list) and entry["hooks"] and all(isinstance(hook, dict) for hook in entry["hooks"])
               for entry in entries)


def _hook_problems(root):
    """フックの設定の違反（形は HOOK_LINES と hook_command）"""
    problems = []

    def bad(detail):
        problems.append(distribution.violation(HOOKS, 0, "surface.allowlist", detail))

    hooks = _hooks_of(root)
    if hooks is None:
        bad("フックの設定を読めない（hooks が事象の辞書でない）")
        return problems
    if sorted(hooks) != sorted(HOOK_LINES):
        bad("事象（%s）が決めた 4 つ（%s）と違う" % ("・".join(sorted(hooks)), "・".join(sorted(HOOK_LINES))))
    for event in sorted(HOOK_LINES):
        entries = hooks.get(event)
        if entries is None:
            continue
        if not _entries_ok(entries):
            bad("%s の項目を読めない" % event)
            continue
        for entry in entries:
            if event == "PreToolUse" and "matcher" in entry:
                bad("PreToolUse の項目に matcher %r がある（matcher を置かず、すべての道具の呼び出しに当てる。道具の名前ごとの入り口を置かない）"
                    % (entry["matcher"],))
            for hook in entry["hooks"]:
                if hook.get("command") != hook_command(event):
                    bad("%s の起動の行が決めた形と違う（共有のランチャーを /bin/bash -p で起こし、種類・入口・機能の ID・事象を渡す 1 つの綴りだけ）" % event)
                if hook.get("shell") != HOOK_SHELL:
                    bad("%s の shell が bash でない（%r）" % (event, hook.get("shell")))
                if hook.get("onFailure") != HOOK_LINES[event][2]:
                    bad("%s の onFailure が %s でない（%r）" % (event, HOOK_LINES[event][2], hook.get("onFailure")))
    for rel in (HOOK_ENTRY, LAUNCHER):
        if distribution.entry(root, rel) is None:
            problems.append(distribution.violation(rel, 0, "surface.allowlist", "フックの設定の起動の行が起こすファイルが無い"))
    text = distribution.text_of(root, LAUNCH_LIST)
    if text is None or not _list_ok(text):
        problems.append(distribution.violation(LAUNCH_LIST, 0, "surface.allowlist", "ランチャーの読む一覧が無いか、決めた形（プラグインの名前・事象ごとの目印・終わりの行）と違う"))
    return problems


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
    problems.extend(_hook_problems(root))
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
