"""面の表と許可名の /2 の検査（12-desktop-cowork-design の 3.1.3・3.3.1・5.1 の lint の行・LD-114・LD-124）。
欄の名前と意味は 13-desktop-contracts が正本で、形の規則は core/surface.py の関数を使う（同じ規則を 2 か所に持たない）。

- check_profiles: references/safety/surface-profiles.json の形（欄ごとの事実の入れ物・面ごとの欄・値の形）と 0.1.0 の不変条件
  （cli の provisional は false・cowork の base は work・cowork の dynamic は none・入口の値の一覧が面をまたいで重ならない）。
  unsupported の remote_env が core/envpolicy の READ_ALLOWED にあること。cowork の egress_tls_relay は none か unknown だけ
  （relay と観測されたときの「自身・自社の承認の問の文に中継を出す」〔12 の 3.7・LD-119 の (3)〕は未実装なので、relay の面の表を
  拒む。LD-128 の (5) の L-4。実装は観測の後）
- check_allowlist: references/safety/window-allowlist.json が /2 で、command_tools・file_tools・check_form の規則
  （host の名前は conditional に bb_forms、vm の名前は conditional に入れない・input_keys に実行されるものを変える鍵を置かない など）。
  面の表との突き合わせ（cowork の topology が split なら vm の名前がある）と、hooks/hooks.json の PreToolUse の matcher が * でない
  入り口の名前の集合が vm の名前の集合と同じこと
- check_release_gate: 公開の関門（LD-124 の (2)）。面の表と許可名の assumed の値を 1 件ずつ違反にする。ふだんの自己試験では
  実物に当てない（公開の手順では試験を環境変数 BB_RELEASE_GATE=1 で回して実物に当て、観測で assumed を 0 件にしたコミットで
  試験の APPLY_TO_DISTRIBUTION を True にする。0 件なのに False のままならメタ試験が落ちる。LD-128 の (6)・13-desktop-contracts の 6 章）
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
# LD-128 の (5) の L-4: 中継（relay）の扱い（承認の問の文に中継を出す）を実装するまで、面の表に置いてよい egress_tls_relay の値
EGRESS_ALLOWED = ("none", "unknown")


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
    egress = profiles.value("cowork", "egress_tls_relay")
    if egress not in EGRESS_ALLOWED:
        problems.append(distribution.violation(
            PROFILES, 0, "surface.profiles",
            "cowork の egress_tls_relay が %s（none か unknown だけ。中継があるときに自身・自社の承認の問の文へ中継を出す扱いを"
            "実装するまで置かない。LD-128 の (5) の L-4）" % egress))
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
    vm_names = set(table.names_on("vm"))
    profiles, profile_problems = _profiles(root)
    if profiles is None:
        problems.extend(profile_problems)
    elif profiles.value("cowork", "topology") == "split" and not vm_names:
        problems.append(distribution.violation(ALLOWLIST, 0, "surface.allowlist",
                                               "面の表の cowork の topology が split なのに、side が vm の command_tools が無い"))
    matchers = _hook_matchers(root)
    if matchers is None:
        problems.append(distribution.violation(HOOKS_JSON, 0, "surface.allowlist", "hooks.json の PreToolUse の matcher を読めない"))
        return problems
    for matcher in matchers:
        if matcher == "*":
            continue
        names = set(matcher.split("|")) if isinstance(matcher, str) else set()
        if names != vm_names:
            problems.append(distribution.violation(
                HOOKS_JSON, 0, "surface.allowlist",
                "PreToolUse の matcher %r の名前の集合が、command_tools の side が vm の名前（%s）と違う（12 の 3.3.1）"
                % (matcher, "・".join(sorted(vm_names)) or "なし")))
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
