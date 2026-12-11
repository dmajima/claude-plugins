# retest の対象の案内の文と印（LD-82・LD-91）。B04（scope/args.py）と B05・B13（preflight/preflight.py）が同じ文を使うので、
# どちらからも読める core に置く（preflight が読んでよい scope は consent だけで、scope は preflight を読まない。循環を作らない）
# - CWD_SCOPE_MISSING: state.json の args の欄の名前。retest で target=・指摘 ID・report= のどれも無く、cwd から決めた対象に
#   範囲が登録されていなかった（B04 が 3 要素を出した）実行で真。B04 が書き、B05・B13 が読む
# - RETEST_TARGET_COMMAND: target= に入れる値の置き場所の文（cwd から決めたパスは作業領域のことがあるので入れない。LD-91 の (2)）
# - UNREGISTERED_NEXT: B04 の 3 要素の次の手段。carried_next は、その実行を止める封筒の次の手段に足す文（LD-91 の (1)）
# - join_sentences: 理由コードの次の手段の逐語の後ろに文を足すとき、前の文が「。」で終わっていなければ「。」を挟む（逐語は変えない）
# 文を出すだけで、判定・読み書きをしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from core import names, safe_io

CWD_SCOPE_MISSING = "cwd_scope_missing"
TARGET_PLACEHOLDER = "<audit で診断した対象の絶対パス>"
RETEST_TARGET_COMMAND = '%s target="%s"' % (names.command("retest"), TARGET_PLACEHOLDER)
UNREGISTERED_NEXT = (
    "再確認する対象（audit で診断した対象）を target= で指定して retest をやり直す（" + RETEST_TARGET_COMMAND + "。"
    "指摘 ID・report= と併せて使える）。この対象を初めて診断するなら、先に " + names.command("audit") + " で範囲を確定する"
)
CARRIED_NEXT = "作業ディレクトリから決めた対象（%s）には登録された範囲がありません。" + UNREGISTERED_NEXT


def carried_next(target):
    """止める封筒の次の手段に足す文（何が起きたかの 1 文を添えた B04 の次の手段）。target は cwd から決めた対象のパス"""
    return CARRIED_NEXT % safe_io.to_slash(target)


def join_sentences(base, parts):
    """base の後ろに parts の文を順に足す。直前の文が「。」で終わっていなければ「。」を挟む（空の文は足さない）"""
    text = base
    for part in parts:
        if not part:
            continue
        text = text + ("" if not text or text.endswith("。") else "。") + part
    return text


def scope_missing_run(state):
    """state.json の内容から、cwd から決めた対象に範囲の無い retest の実行か（B05・B13 が読む）"""
    args = state.get("args") if isinstance(state, dict) and isinstance(state.get("args"), dict) else {}
    return isinstance(state, dict) and state.get("mode") == "retest" and args.get(CWD_SCOPE_MISSING) is True
