"""面の表と許可名の /2 の検査（12-desktop-cowork-design の 3.1.3・3.3.1・5.1 の lint の行・LD-114・LD-124・LD-129・LD-133）。
欄の名前と意味は 13-desktop-contracts が正本で、形の規則は core/surface.py の関数を使う（同じ規則を 2 か所に持たない）。

- check_profiles: references/safety/surface-profiles.json の形（欄ごとの事実の入れ物・面ごとの欄・値の形・面は cli と
  desktop-code だけ）と 0.1.0 の不変条件（cli の provisional は false・入口の値の一覧が面をまたいで重ならない）。unsupported の
  remote_env が core/envpolicy の READ_ALLOWED にあること
- check_allowlist: references/safety/window-allowlist.json が /2 で、command_tools・file_tools・check_form・progress_entrypoints の
  規則（シェルの道具の名前は conditional に bb_forms・input_keys に実行されるものを変える鍵を置かない など）。面の表との突き合わせ
  （進捗の道具を通す入口の値 progress_entrypoints は、面の表の desktop-code の entrypoints の中だけ。LD-133 の (A)・x20 の M3）と、
  hooks/hooks.json の PreToolUse の matcher が * だけであること（道具の名前ごとの入り口を置かない。Cowork の仮想マシンのシェルの
  入り口は LD-133 で外した）
- check_release_gate: 公開の関門（LD-124 の (2)）。面の表と許可名の assumed の値を 1 件ずつ違反にする（試験の
  APPLY_TO_DISTRIBUTION が True で、ふだんの試験で実物に当てる。公開の手順では環境変数 BB_RELEASE_GATE=1 でも実物に当たる。
  LD-128 の (6)・13-desktop-contracts の 6 章）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from checks import distribution
from core import envpolicy, jsonio, surface

PROFILES = "references/safety/surface-profiles.json"
ALLOWLIST = "references/safety/window-allowlist.json"
HOOKS_JSON = "hooks/hooks.json"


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


def _hook_matchers(root):
    """hooks.json の PreToolUse の matcher の並び（読めなければ None）"""
    text = distribution.text_of(root, HOOKS_JSON)
    if text is None:
        return None
    try:
        entries = jsonio.loads(text)["hooks"]["PreToolUse"]
        return [entry.get("matcher") for entry in entries]
    except (jsonio.JsonError, KeyError, TypeError, AttributeError):
        return None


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
                "progress_entrypoints の %s が面の表の desktop-code の entrypoints に無い（進捗の道具は Desktop の Code の面だけで通す。"
                "LD-133 の (A)）" % "・".join(outside)))
    matchers = _hook_matchers(root)
    if matchers is None:
        problems.append(distribution.violation(HOOKS_JSON, 0, "surface.allowlist", "hooks.json の PreToolUse の matcher を読めない"))
        return problems
    for matcher in matchers:
        if matcher != "*":
            problems.append(distribution.violation(
                HOOKS_JSON, 0, "surface.allowlist",
                "PreToolUse の matcher %r が * でない（道具の名前ごとの入り口を置かない。LD-133）" % (matcher,)))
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
