# 対話・非対話の判定（08-impl-contracts の 2.3・3.2 の B13・5.8、LD-12 の (1)・LD-35・LD-113、SC-15・INV-17・INV-34・AC-45、
#   12-desktop-cowork-design の 3.2）
# - 対話とみなすのは、引数に --non-interactive が無く、CLAUDE_CODE_SESSION_ATTENDED がちょうど "1" のときだけ（CLI と、面が
#   unknown・cli のときは今のまま。LD-113 の (1)）
# - "0" は NON_INTERACTIVE。欠落・空・"01"・空白付き・"true" などの想定外は MODE_UNDETERMINED（どちらも非対話として扱う）
# - 確認中（LD-113 の (2)）: 欠落・空・想定外のうち、面が cowork か desktop-code で、B03 の面の判定（state.json の surface）が
#   確認中を許し、その入口の値（フックが canary で見た CLAUDE_CODE_ENTRYPOINT）が面の表のその面の entrypoints（観測した対話の
#   値）にあって unattended_entrypoints に無く、窓が開いた（state.hook が confirmed で窓の印が有効）実行は、value を
#   undetermined のまま provisional を真にする（provisional_allowed）。最初の質問を 1 回だけ出せ、その回答がフックの記録と
#   結び付いたら（B12。scope/ask.py）対話（attended_bound）に上がる。"0" は確認中にしない（LD-113 の (6)）
# - bb.sh の環境の CLAUDE_CODE_ENTRYPOINT は記録と表示だけに使い、判定に使わない
# - B13（mode downgrade）で非対話に切り替えた実行は、その実行の中では対話に戻さない（以後の判定でも維持する）
# - 環境変数は deps.env（envpolicy の許可名だけの写し）から envpolicy.get で読む（2.1 の 5）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from core import askbind, envpolicy

ATTENDED_VAR = "CLAUDE_CODE_SESSION_ATTENDED"
ENTRYPOINT_VAR = "CLAUDE_CODE_ENTRYPOINT"

INTERACTIVE = "interactive"
NON_INTERACTIVE = "non_interactive"
UNDETERMINED = "undetermined"
VALUES = (INTERACTIVE, NON_INTERACTIVE, UNDETERMINED)

# 値ごとの理由コード（AC-45 の割り当て）。対話は理由コードを持たない
CODES = {INTERACTIVE: None, NON_INTERACTIVE: "NON_INTERACTIVE", UNDETERMINED: "MODE_UNDETERMINED"}

# 判定の理由（小文字の符号。窓の印の attended.reason にも書く）
REASON_ATTENDED = "attended_1"
REASON_NOT_ATTENDED = "attended_0"
REASON_ARGUMENT = "argument"
REASON_MISSING = "attended_missing"
REASON_EMPTY = "attended_empty"
REASON_UNEXPECTED = "attended_unexpected"
REASON_DOWNGRADED = "downgraded"
# 確認中の最初の回答がフックの記録と結び付いて上がった対話（B12 が書く。値の正本は core/askbind）
REASON_BOUND = askbind.REASON_BOUND
REASONS = (REASON_ATTENDED, REASON_NOT_ATTENDED, REASON_ARGUMENT, REASON_MISSING, REASON_EMPTY, REASON_UNEXPECTED, REASON_DOWNGRADED,
           REASON_BOUND)
# 確認中を許す面（12 の 3.2.2 の 1。cli・unknown は今の判定のまま）
PROVISIONAL_SURFACES = ("cowork", "desktop-code")

LABELS = {INTERACTIVE: "対話", NON_INTERACTIVE: "非対話", UNDETERMINED: "判別できないため非対話として扱う"}
REASON_LABELS = {
    REASON_ATTENDED: "CLAUDE_CODE_SESSION_ATTENDED が 1",
    REASON_NOT_ATTENDED: "CLAUDE_CODE_SESSION_ATTENDED が 0",
    REASON_ARGUMENT: "引数に --non-interactive がある",
    REASON_MISSING: "CLAUDE_CODE_SESSION_ATTENDED が無い",
    REASON_EMPTY: "CLAUDE_CODE_SESSION_ATTENDED が空",
    REASON_UNEXPECTED: "CLAUDE_CODE_SESSION_ATTENDED が想定外の値",
    REASON_DOWNGRADED: "確認（AskUserQuestion）が使えない・応答しないため、以後を非対話として扱う",
    REASON_BOUND: "最初の確認の回答がフックの記録と結び付いた",
}
# 確認中の表示（12 の 3.2.2 の 10）。理由ごとの「〜ため」
PROVISIONAL_LABEL = "確認中"
PROVISIONAL_REASON_LABELS = {
    REASON_MISSING: "CLAUDE_CODE_SESSION_ATTENDED が無いため",
    REASON_EMPTY: "CLAUDE_CODE_SESSION_ATTENDED が空のため",
    REASON_UNEXPECTED: "CLAUDE_CODE_SESSION_ATTENDED が想定外の値のため",
}
PROVISIONAL_TAIL = "、最初の確認への回答で決めます"
# 照らし直しに落ちて確認中に戻した後の表示（質問はもう出さない）
REBIND_FAILED_LABEL = "対話の根拠（最初の確認の回答の記録と窓）を照らし直せないため、確認中に戻した（質問はもう出さない）"

# CLAUDE_CODE_ENTRYPOINT を記録する形（形の外は値を残さず "unexpected" と記録する）
_ENTRYPOINT = re.compile(r"[A-Za-z0-9._-]{1,64}")
ENTRYPOINT_UNEXPECTED = "unexpected"


def entrypoint(environ=None):
    """CLAUDE_CODE_ENTRYPOINT の値（記録と表示だけ。無ければ None、形の外は "unexpected"）"""
    raw = envpolicy.get(ENTRYPOINT_VAR, environ)
    if raw is None:
        return None
    if isinstance(raw, str) and _ENTRYPOINT.fullmatch(raw):
        return raw
    return ENTRYPOINT_UNEXPECTED


def classify(raw):
    """CLAUDE_CODE_SESSION_ATTENDED の値（文字列か None）を (値, 理由) にする。"1" だけが対話"""
    if raw is None:
        return UNDETERMINED, REASON_MISSING
    if not isinstance(raw, str):
        return UNDETERMINED, REASON_UNEXPECTED
    if raw == "1":
        return INTERACTIVE, REASON_ATTENDED
    if raw == "0":
        return NON_INTERACTIVE, REASON_NOT_ATTENDED
    if raw == "":
        return UNDETERMINED, REASON_EMPTY
    return UNDETERMINED, REASON_UNEXPECTED


def _result(value, reason, entry):
    return {"value": value, "reason": reason, "code": CODES[value], "entrypoint": entry}


def _safe_entry(value):
    if value is None:
        return None
    if isinstance(value, str) and (_ENTRYPOINT.fullmatch(value) or value == ENTRYPOINT_UNEXPECTED):
        return value
    return ENTRYPOINT_UNEXPECTED


def is_downgraded(attended):
    """B13 で非対話に切り替えた記録か"""
    return isinstance(attended, dict) and attended.get("reason") == REASON_DOWNGRADED


def is_interactive(attended):
    """承認が要る処理を行ってよい（対話）か。値が無い・形の外は非対話。attended_bound は形を確かめる（根拠の照らし直しは
    scope の側が使うたびに行う。12 の 3.2.2 の 6）"""
    if not isinstance(attended, dict) or attended.get("value") != INTERACTIVE or is_downgraded(attended):
        return False
    if askbind.claims_bound(attended):
        return askbind.is_bound(attended)
    return True


def is_provisional(attended):
    """確認中か（value が undetermined で provisional が真）"""
    return askbind.is_provisional(attended)


def provisional_allowed(surface_record, window_open, profiles):
    """確認中を許すか（12 の 3.2.2 の 1 の表の 5 行目）: 窓が開き（window_open。state.hook が confirmed で窓の印が有効）、
    B03 の面の判定（surface_record。state.json の surface）が cowork か desktop-code で確認中を許し、その入口の値が面の表
    （profiles。core/surface の Profiles）のその面の provisional が真・entrypoints にあり・unattended に無い。面の表を
    読めない（None）・形が違うときは許さない"""
    if window_open is not True or profiles is None or not isinstance(surface_record, dict):
        return False
    name = surface_record.get("name")
    entry = surface_record.get("entrypoint")
    if name not in PROVISIONAL_SURFACES or surface_record.get("provisional") is not True:
        return False
    if not isinstance(entry, str) or not _ENTRYPOINT.fullmatch(entry):
        return False
    try:
        return bool(profiles.value(name, "provisional") is True and entry in profiles.entrypoints(name) and entry not in profiles.unattended(name))
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def _before(previous):
    if not isinstance(previous, dict):
        return None
    value = previous.get("before") if is_downgraded(previous) else previous.get("value")
    return value if value in VALUES else None


def downgrade(previous=None):
    """B13: 以後を非対話として扱う（2 つの信号が食い違ったので MODE_UNDETERMINED）。before に元の値を残す"""
    entry = _safe_entry(previous.get("entrypoint")) if isinstance(previous, dict) else None
    result = _result(UNDETERMINED, REASON_DOWNGRADED, entry)
    result["before"] = _before(previous)
    return result


def decide(environ=None, non_interactive_arg=False, previous=None, provisional=False):
    """対話・非対話の判定（LD-12 の (1)・LD-113）。previous は state.json の attended（B13 の後は切り替えを維持する）。
    provisional は provisional_allowed の結果（真のときだけ、欠落・空・想定外を確認中にする。"1"・"0"・引数は今のまま）。
    同じ実行で B05 をやり直したとき、確認中の条件が続いていれば、結び付いた対話（attended_bound）を保つ"""
    if is_downgraded(previous):
        return downgrade(previous)
    entry = entrypoint(environ)
    if non_interactive_arg:
        # 指定の値が真偽でなくても、指定があれば非対話に倒す（安全側）
        return _result(NON_INTERACTIVE, REASON_ARGUMENT, entry)
    value, reason = classify(envpolicy.get(ATTENDED_VAR, environ))
    if value != UNDETERMINED or provisional is not True:
        return _result(value, reason, entry)
    if askbind.is_bound(previous):
        kept = dict(previous)
        kept["entrypoint"] = entry
        return kept
    result = _result(UNDETERMINED, reason, entry)
    result["provisional"] = True
    return result


def window_view(attended):
    """窓の印の attended（5.8。value と reason だけ）"""
    value = attended.get("value") if isinstance(attended, dict) else None
    reason = attended.get("reason") if isinstance(attended, dict) else None
    if value not in VALUES:
        value = UNDETERMINED
    if reason not in REASONS:
        reason = None
    return {"value": value, "reason": reason}


def label(attended):
    """利用者に見せる 1 行（例「対話か非対話か: 非対話（CLAUDE_CODE_SESSION_ATTENDED が 0）」。確認中は「対話か非対話か: 確認中
    （CLAUDE_CODE_SESSION_ATTENDED が無いため、最初の確認への回答で決めます）」）"""
    if is_provisional(attended):
        if attended.get("rebind_failed"):
            return "対話か非対話か: " + PROVISIONAL_LABEL + "（" + REBIND_FAILED_LABEL + "）"
        reason = attended.get("reason") if attended.get("reason") in PROVISIONAL_REASON_LABELS else REASON_MISSING
        return "対話か非対話か: " + PROVISIONAL_LABEL + "（" + PROVISIONAL_REASON_LABELS[reason] + PROVISIONAL_TAIL + "）"
    view = window_view(attended)
    if view["reason"] == REASON_BOUND and not is_interactive(attended):
        view = {"value": UNDETERMINED, "reason": None}
    text = "対話か非対話か: " + LABELS[view["value"]]
    if view["reason"] is not None:
        text += "（" + REASON_LABELS[view["reason"]] + "）"
    return text


def main(argv, deps=None):
    """B13 `mode downgrade --run <R>`。評価のやり直しは preflight.downgrade_main（preflight が本モジュールを読むので関数の中で読む）"""
    from preflight import preflight as preflight_mod

    return preflight_mod.downgrade_main(argv, deps)
