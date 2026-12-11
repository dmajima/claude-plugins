# 封筒（08-impl-contracts の 2.5）の組み立てと出力
# 標準出力には 1 行の JSON を 1 個だけ出す（UTF-8・ensure_ascii=False）。標準エラーは人向けの短い行だけ
# 封筒の文字列は秘匿の検査を通してから出す（sanitizer に report/mask の関数を渡す。core は report を import しない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json

from core import names
from core import reasons as reasons_mod

ENVELOPE_VERSION = "1"
_KEYS = ("bb", "cmd", "run_id", "ok", "exit", "stop", "reasons", "display", "next", "data")
_CONFIG = {"sanitizer": None}


def configure(sanitizer=None):
    """この処理の中で出す封筒すべてに通す秘匿の検査の関数（entry/dispatch が report/mask から渡す）"""
    _CONFIG["sanitizer"] = sanitizer


def envelope(cmd, run_id=None, exit_code=0, stop=None, reasons=(), display=(), next_=(), data=None, book=None):
    """封筒を組み立てる。reasons と stop のコードは一覧（reason-codes.json）で検査し、全順序に並べる"""
    codes = list(reasons)
    if codes or stop is not None:
        book = book or reasons_mod.book()
        codes = book.sort(codes)
        if stop is not None:
            book.check_emittable(stop["code"])
    return {
        "bb": ENVELOPE_VERSION,
        "cmd": cmd,
        "run_id": run_id,
        "ok": exit_code == 0,
        "exit": int(exit_code),
        "stop": stop,
        "reasons": codes,
        "display": [str(line) for line in display],
        "next": list(next_),
        "data": dict(data or {}),
    }


def error_envelope(cmd, run_id, exit_code, message):
    """理由コードを持たない短い封筒（想定外の例外・使い方の誤り・環境の不備）。traceback を出さない"""
    return {
        "bb": ENVELOPE_VERSION,
        "cmd": cmd,
        "run_id": run_id,
        "ok": False,
        "exit": int(exit_code),
        "stop": None,
        "reasons": [],
        "display": [message],
        "next": [],
        "data": {},
    }


def _sanitize(value, sanitizer):
    if isinstance(value, str):
        return sanitizer(value)
    if isinstance(value, list):
        return [_sanitize(item, sanitizer) for item in value]
    if isinstance(value, dict):
        return dict((key, _sanitize(item, sanitizer)) for key, item in value.items())
    return value


def render(env, sanitizer=None):
    """1 行の JSON 文字列にする（改行を含めない）"""
    if sanitizer is not None:
        env = _sanitize(env, sanitizer)
    ordered = dict((key, env[key]) for key in _KEYS)
    return json.dumps(ordered, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def emit(env, stream=None, sanitizer=None):
    """標準出力（か stream）に 1 行で出し、終了コードを返す。sanitizer を渡さなければ configure の値を使う"""
    stream = sys.stdout if stream is None else stream
    sanitizer = _CONFIG["sanitizer"] if sanitizer is None else sanitizer
    stream.write(render(env, sanitizer) + "\n")
    stream.flush()
    return env["exit"]


def note(message):
    """人向けの短い 1 行を標準エラーに出す（モデルは読まなくてよい）"""
    sys.stderr.write(names.DISPLAY_PREFIX + message + "\n")
    sys.stderr.flush()


def bash_next(entry, rest, timeout_ms=None):
    """next の Bash の命令（3.1 の許可形。ENTRY は B01 の data.entry の綴り）"""
    return {"tool": "Bash", "command": 'bash "%s" %s' % (entry, rest), "timeout_ms": timeout_ms}


def ask_next():
    return {"tool": "AskUserQuestion", "ref": "data.ask"}


def agent_next():
    return {"tool": "Agent", "ref": "data.packet"}


def write_next(path):
    return {"tool": "Write", "path": path}
