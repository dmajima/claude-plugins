# 正規化 JSON・SHA-256・JSONL の 1 行・時刻の書式（08-impl-contracts の 5.1）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import re
from datetime import datetime, timezone

ZERO_HASH = "0" * 64
TIME_RE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[.][0-9]{3}Z"
DATE_RE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_TIME = re.compile(TIME_RE)
_DATE = re.compile(DATE_RE)


class JsonError(ValueError):
    """JSON として読めない・約束の外の値"""


def canonical(obj):
    """正規化 JSON の文字列（ensure_ascii=False・sort_keys・区切りの空白なし）"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def canonical_bytes(obj):
    return canonical(obj).encode("utf-8")


def jsonl_line(obj):
    """JSONL の 1 行（正規化 JSON + LF）のバイト列"""
    return canonical_bytes(obj) + b"\n"


def sha256_hex(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha256_obj(obj):
    return sha256_hex(canonical_bytes(obj))


def _reject_constant(name):
    raise JsonError("JSON に使えない値: " + name)


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise JsonError("重複した鍵: " + key)
        result[key] = value
    return result


def loads(text):
    """厳しい読み込み（重複した鍵・NaN・Infinity を拒む）"""
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError:
            raise JsonError("UTF-8 として読めない")
    if text.startswith(chr(0xFEFF)):
        raise JsonError("BOM 付きの JSON は扱わない")
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)
    except JsonError:
        raise
    except ValueError as exc:
        raise JsonError("JSON として読めない: " + exc.__class__.__name__)


def iso_utc(dt):
    """UTC の YYYY-MM-DDTHH:MM:SS.sssZ"""
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (dt.microsecond // 1000)


def parse_iso_utc(text):
    """iso_utc の逆。形が違えば JsonError"""
    if not isinstance(text, str) or not _TIME.fullmatch(text):
        raise JsonError("時刻の形が違う")
    try:
        dt = datetime.strptime(text[:-1], "%Y-%m-%dT%H:%M:%S.%f")
    except ValueError:
        raise JsonError("時刻として読めない")
    return dt.replace(tzinfo=timezone.utc)


def is_time(text):
    try:
        parse_iso_utc(text)
    except JsonError:
        return False
    return True


def parse_date(text):
    """YYYY-MM-DD を date にする。形が違えば JsonError"""
    if not isinstance(text, str) or not _DATE.fullmatch(text):
        raise JsonError("日付の形が違う")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise JsonError("日付として読めない")


def epoch(dt):
    """aware datetime を epoch の整数秒にする"""
    return int(dt.timestamp())
