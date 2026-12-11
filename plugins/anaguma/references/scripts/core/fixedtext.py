# 固定文（references/fixed-text/fixed-texts.json。付録 A の逐語）の読み込み。文は改変せずに返す
# 正本の形（T1-10 が決めた形）: {"schema": "bb.fixed-texts/1", "source", "note",
#   "texts": {ID: 文}, "composites": {親の ID: [部分の ID]}, "since": {ID: 版}}。未知の欄は拒む
# - ID は FT-SC1 の形と、1 行に複数の文がある固定文の部分（FT-B2.hook の形）
# - since が 0.1.0 でない文（FT-I は 0.2.0）は 0.1.0 では返さない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

from core import BBError, jsonio, paths, safe_io

RELEASE = "0.1.0"
SCHEMA = "bb.fixed-texts/1"
TOP_KEYS = ("schema", "source", "note", "texts", "composites", "since")
_BODY = r"[A-Z][A-Z0-9]{0,7}(?:[.][a-z][a-z0-9_]{0,31})?"
_FILE_ID = re.compile("FT-" + _BODY)
_ID = re.compile("(FT-)?(" + _BODY + ")")
_CACHE = {}


class FixedTextError(BBError):
    """固定文の正本が読めない・ID が無い・この版で出さない文（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


class FixedTexts(object):
    def __init__(self, texts, composites=None, since=None):
        self.texts = dict(texts)
        self.composites = dict(composites or {})
        self.since = dict(since or {})


def default_path():
    return os.path.join(paths.references_root(), "fixed-text", "fixed-texts.json")


def normalize_id(ft_id):
    """FT-SC1・SC1・FT-B2.hook を FT- 付きの ID にそろえる"""
    match = _ID.fullmatch(ft_id) if isinstance(ft_id, str) else None
    if match is None:
        raise FixedTextError("固定文の ID の形が違います: " + str(ft_id))
    return "FT-" + match.group(2)


def _file_id(key):
    if not isinstance(key, str) or not _FILE_ID.fullmatch(key):
        raise FixedTextError("固定文の正本の ID の形が違います: " + str(key))
    return key


def parse_document(data):
    """正本の内容を検査して FixedTexts にする"""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise FixedTextError("固定文の正本の schema が違います")
    unknown = sorted(set(data) - set(TOP_KEYS))
    if unknown:
        raise FixedTextError("固定文の正本に未知の欄があります: " + ", ".join(unknown))
    source = data.get("texts")
    if not isinstance(source, dict) or not source:
        raise FixedTextError("固定文の正本に文がありません")
    texts = {}
    for key, value in source.items():
        if not isinstance(value, str) or not value:
            raise FixedTextError("固定文の値が文字列でありません: " + str(key))
        texts[_file_id(key)] = value
    composites = {}
    raw = data.get("composites", {})
    if not isinstance(raw, dict):
        raise FixedTextError("固定文の部分の表の形が違います")
    for key, value in raw.items():
        if not isinstance(value, list) or not value or any(_file_id(item) not in texts for item in value):
            raise FixedTextError("固定文の部分が正本にありません: " + str(key))
        composites[_file_id(key)] = list(value)
    since = {}
    raw = data.get("since", {})
    if not isinstance(raw, dict):
        raise FixedTextError("固定文の版の表の形が違います")
    for key, value in raw.items():
        if not isinstance(value, str) or not value:
            raise FixedTextError("固定文の版の形が違います: " + str(key))
        since[_file_id(key)] = value
    return FixedTexts(texts, composites, since)


def load(path=None):
    path = path or default_path()
    try:
        data = safe_io.read_json(path, max_bytes=4 * 1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise FixedTextError("固定文の正本を読めません: " + safe_io.to_slash(path))
    return parse_document(data)


def table():
    if "table" not in _CACHE:
        _CACHE["table"] = load()
    return _CACHE["table"]


def texts():
    """{ID: 文} の写し"""
    return dict(table().texts)


def get(ft_id, book=None):
    """ID（FT-SC1・SC1・FT-B2.hook）の文を逐語で返す。無い・この版で出さない文は FixedTextError"""
    book = table() if book is None else book
    key = normalize_id(ft_id)
    if key not in book.texts:
        raise FixedTextError("固定文がありません: " + key)
    since = book.since.get(key) or book.since.get(key.split(".")[0])
    if since is not None and since != RELEASE:
        raise FixedTextError("この版では出さない固定文です: " + key)
    return book.texts[key]


def parts(ft_id, book=None):
    """複数の文からなる固定文（FT-B2・FT-M）の部分の ID の並び。部分を持たない固定文は [ID]"""
    book = table() if book is None else book
    key = normalize_id(ft_id)
    return list(book.composites.get(key, [key]))
