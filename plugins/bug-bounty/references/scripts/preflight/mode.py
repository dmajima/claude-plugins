# 対話・非対話の判定（08-impl-contracts の 2.3・3.2 の B13・5.8、LD-12 の (1)・LD-35、SC-15・INV-17・INV-34・AC-45）
# - 対話とみなすのは、引数に --non-interactive が無く、CLAUDE_CODE_SESSION_ATTENDED がちょうど "1" のときだけ
# - "0" は NON_INTERACTIVE。欠落・空・"01"・空白付き・"true" などの想定外は MODE_UNDETERMINED（どちらも非対話として扱う）
# - CLAUDE_CODE_ENTRYPOINT は記録と表示だけに使い、判定に使わない
# - B13（mode downgrade）で非対話に切り替えた実行は、その実行の中では対話に戻さない（以後の判定でも維持する）
# - 環境変数は deps.env（envpolicy の許可名だけの写し）から envpolicy.get で読む（2.1 の 5）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from core import envpolicy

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
REASONS = (REASON_ATTENDED, REASON_NOT_ATTENDED, REASON_ARGUMENT, REASON_MISSING, REASON_EMPTY, REASON_UNEXPECTED, REASON_DOWNGRADED)

LABELS = {INTERACTIVE: "対話", NON_INTERACTIVE: "非対話", UNDETERMINED: "判別できないため非対話として扱う"}
REASON_LABELS = {
    REASON_ATTENDED: "CLAUDE_CODE_SESSION_ATTENDED が 1",
    REASON_NOT_ATTENDED: "CLAUDE_CODE_SESSION_ATTENDED が 0",
    REASON_ARGUMENT: "引数に --non-interactive がある",
    REASON_MISSING: "CLAUDE_CODE_SESSION_ATTENDED が無い",
    REASON_EMPTY: "CLAUDE_CODE_SESSION_ATTENDED が空",
    REASON_UNEXPECTED: "CLAUDE_CODE_SESSION_ATTENDED が想定外の値",
    REASON_DOWNGRADED: "確認（AskUserQuestion）が使えない・応答しないため、以後を非対話として扱う",
}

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
    """承認が要る処理を行ってよい（対話）か。値が無い・形の外は非対話"""
    return isinstance(attended, dict) and attended.get("value") == INTERACTIVE and not is_downgraded(attended)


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


def decide(environ=None, non_interactive_arg=False, previous=None):
    """対話・非対話の判定（LD-12 の (1)）。previous は state.json の attended（B13 の後は切り替えを維持する）"""
    if is_downgraded(previous):
        return downgrade(previous)
    entry = entrypoint(environ)
    if non_interactive_arg:
        # 指定の値が真偽でなくても、指定があれば非対話に倒す（安全側）
        return _result(NON_INTERACTIVE, REASON_ARGUMENT, entry)
    value, reason = classify(envpolicy.get(ATTENDED_VAR, environ))
    return _result(value, reason, entry)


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
    """利用者に見せる 1 行（例「対話か非対話か: 非対話（CLAUDE_CODE_SESSION_ATTENDED が 0）」）"""
    view = window_view(attended)
    text = "対話か非対話か: " + LABELS[view["value"]]
    if view["reason"] is not None:
        text += "（" + REASON_LABELS[view["reason"]] + "）"
    return text


def main(argv, deps=None):
    """B13 `mode downgrade --run <R>`。評価のやり直しは preflight.downgrade_main（preflight が本モジュールを読むので関数の中で読む）"""
    from preflight import preflight as preflight_mod

    return preflight_mod.downgrade_main(argv, deps)
