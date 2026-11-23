# 遮断の条件（08-impl-contracts の 0.3・2.3、SC-4・SC-12、AC-07・AC-17、INV-08・INV-28）
# - Breaker: 応答の列から止めるかを決める（入出力をしない）。止める理由は実行記録の stop.reason の符号
#     他者のデータらしき応答（other_party_data）/ WAF・CDN の遮断の兆候（breaker_edge）/ 5xx が 1 件（breaker_5xx）/
#     403・429・タイムアウトの連続 3 回（breaker_403_429_timeout。2 回までは続ける）/
#     直近 5 件の応答時間の中央値が基準線（最初の 3 件の中央値）の 3 倍超（breaker_latency。3.0 倍ちょうどは続ける）
#   一度止めたら戻らない（自動で再開しない）
# - Signatures: 遮断の兆候の署名表（references/safety/edge-signatures.json）。当たらなくても「遮断なし」と言わない
# - PiiPatterns: 個人情報の既知の形式（references/evidence/pii-patterns.json）。件数だけを返し、値を返さない
# - ObserveSignatures: 能動の確認の応答の観察の署名（references/safety/observe-signatures.json。エラー表示と、パストラバーサルで
#   読めたファイルの先頭の形）。当たった署名の ID だけを返す（U10・LD-54 の (3)）
# ファイルを読むのは 3 つの表の読み込みだけ。形の誤りは BreakerConfigError（probe は送らない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

from core import BBError, jsonio, paths, safe_io

# ---- 遮断器の値（0.3・SC-4。利用者は下げられ、上げられない）----
CONSECUTIVE_LIMIT = 3
STREAK_STATUSES = (403, 429)
STREAK_ERRORS = ("timeout",)
SERVER_ERROR_MIN = 500
SERVER_ERROR_MAX = 599
BASELINE_COUNT = 3
RECENT_COUNT = 5
LATENCY_RATIO = 3
# 応答時間の悪化とみなす中央値の下限（ミリ秒）。ループバックの 0〜数ミリ秒の揺れで止めないための値（本モジュールで決定。
# 設計に値が無い。中央値がこれ未満のときは悪化とみなさない）
LATENCY_FLOOR_MS = 100

STOP_OTHER_PARTY = "other_party_data"
STOP_EDGE = "breaker_edge"
STOP_5XX = "breaker_5xx"
STOP_STREAK = "breaker_403_429_timeout"
STOP_LATENCY = "breaker_latency"
# 遮断器の作動（理由コードは BREAKER_TRIPPED。breakers.md の 2 章）
TRIPPING = (STOP_OTHER_PARTY, STOP_EDGE, STOP_5XX, STOP_STREAK, STOP_LATENCY)

EDGE_SCHEMA = "bb.edge-signatures/1"
PII_SCHEMA = "bb.pii-patterns/1"
OBSERVE_SCHEMA = "bb.observe-signatures/1"
MAX_PATTERN_LENGTH = 200
MAX_HEADER_VALUE = 4096
PII_SCAN_MAX_BYTES = 1024 * 1024
LUHN_RETRY_MAX = 20000
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_HEADER_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_FLAG_NAMES = {"IGNORECASE": re.IGNORECASE, "MULTILINE": re.MULTILINE, "DOTALL": re.DOTALL, "ASCII": re.ASCII}
_CACHE = {}


class BreakerConfigError(BBError):
    """署名表・個人情報の形式の表が読めない・形が違う（内部エラー。送らない側に倒す）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


# ---- 遮断器 ----


def median(values):
    """整数の列の中央値（奇数の件数だけを渡す。3 件と 5 件）"""
    ordered = sorted(int(value) for value in values)
    if not ordered or len(ordered) % 2 == 0:
        raise ValueError("中央値は奇数の件数で求める")
    return ordered[len(ordered) // 2]


def latency_exceeded(latencies):
    """直近 5 件の中央値が、最初の 3 件の中央値の 3 倍を超えたか（5 件に満たないうちは判定しない）。
    比べるのは整数のミリ秒どうし（recent > 3 × baseline）で、中央値が下限未満のときは悪化とみなさない"""
    if len(latencies) < max(BASELINE_COUNT, RECENT_COUNT):
        return False
    baseline = median(latencies[:BASELINE_COUNT])
    recent = median(latencies[-RECENT_COUNT:])
    if recent < LATENCY_FLOOR_MS:
        return False
    return recent > LATENCY_RATIO * baseline


class Breaker(object):
    """遮断器の状態（連続の数・応答時間の列・作動した理由）。observe は止める理由か None を返す"""

    def __init__(self):
        self.streak = 0
        self.latencies = []
        self.tripped = None

    def _trip(self, reason):
        self.tripped = reason
        return reason

    def observe(self, status=None, error=None, elapsed_ms=0, edge_block=False, other_party=False):
        """1 件の結果を足す。status は状態コード（応答が無ければ None）、error は失敗の種類の符号"""
        if self.tripped is not None:
            return self.tripped
        if other_party:
            return self._trip(STOP_OTHER_PARTY)
        if edge_block:
            return self._trip(STOP_EDGE)
        if isinstance(status, int) and SERVER_ERROR_MIN <= status <= SERVER_ERROR_MAX:
            return self._trip(STOP_5XX)
        if status in STREAK_STATUSES or (status is None and error in STREAK_ERRORS):
            self.streak += 1
        elif status is not None:
            self.streak = 0
        # 接続できないなど応答の無いほかの失敗は、連続を進めも戻しもしない
        if self.streak >= CONSECUTIVE_LIMIT:
            return self._trip(STOP_STREAK)
        if status is not None:
            self.latencies.append(max(0, int(elapsed_ms)))
            if latency_exceeded(self.latencies):
                return self._trip(STOP_LATENCY)
        return None


# ---- 表の読み込みの部品 ----


def _keys_exact(obj, keys, what):
    if not isinstance(obj, dict) or sorted(obj) != sorted(keys):
        raise BreakerConfigError("%sの欄が違います" % what)


def _pattern(text, what):
    if text is None:
        return None
    if not isinstance(text, str) or text == "" or len(text) > MAX_PATTERN_LENGTH:
        raise BreakerConfigError("%sの正規表現の形が違います" % what)
    try:
        return re.compile(text, re.IGNORECASE)
    except re.error:
        raise BreakerConfigError("%sの正規表現を読めません" % what)


def _read(path):
    try:
        return safe_io.read_json(path, max_bytes=1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BreakerConfigError("表を読めません: " + safe_io.to_slash(path))


# ---- 遮断の兆候の署名表 ----


def edge_signatures_path():
    return os.path.join(paths.references_root(), "safety", "edge-signatures.json")


class _HeaderCond(object):
    __slots__ = ("name", "pattern")

    def __init__(self, raw, what):
        _keys_exact(raw, ("name", "pattern"), what)
        if not isinstance(raw["name"], str) or not _HEADER_NAME.fullmatch(raw["name"]):
            raise BreakerConfigError("%sのヘッダの名前が違います" % what)
        self.name = raw["name"]
        self.pattern = _pattern(raw["pattern"], what)

    def matches(self, header_map):
        values = header_map.get(self.name)
        if not values:
            return False
        if self.pattern is None:
            return True
        return any(self.pattern.search(value[:MAX_HEADER_VALUE]) for value in values)


class _Entry(object):
    __slots__ = ("id", "vendor", "statuses", "headers", "body")

    def __init__(self, raw, kind):
        what = "署名表の %s の項目" % kind
        keys = ("id", "vendor", "statuses", "headers", "body") if kind == "block" else ("id", "vendor", "headers")
        _keys_exact(raw, keys, what)
        for name in ("id", "vendor"):
            if not isinstance(raw[name], str) or not _ID.fullmatch(raw[name]):
                raise BreakerConfigError("%sの %s が違います" % (what, name))
        self.id = raw["id"]
        self.vendor = raw["vendor"]
        statuses = raw.get("statuses", [])
        if not isinstance(statuses, list) or any(isinstance(code, bool) or not isinstance(code, int) or not 100 <= code <= 599 for code in statuses):
            raise BreakerConfigError("%sの状態コードが違います" % what)
        self.statuses = tuple(statuses)
        if not isinstance(raw["headers"], list) or len(raw["headers"]) > 8:
            raise BreakerConfigError("%sの headers が違います" % what)
        self.headers = tuple(_HeaderCond(item, what) for item in raw["headers"])
        self.body = _pattern(raw.get("body"), what)
        if kind == "block" and not self.headers and self.body is None:
            raise BreakerConfigError("%sは headers か body を持ちます（状態コードだけでは当てない）" % what)
        if kind == "markers" and not self.headers:
            raise BreakerConfigError("%sは headers を持ちます" % what)

    def matches(self, status, header_map, body_text):
        if self.statuses and status not in self.statuses:
            return False
        if not all(cond.matches(header_map) for cond in self.headers):
            return False
        if self.body is not None and (body_text is None or not self.body.search(body_text)):
            return False
        return True


def header_map(headers):
    """[(名前, 値)] を {小文字の名前: [値]} にする（同じ名前の複数の行を残す）"""
    out = {}
    for name, value in headers or ():
        if isinstance(name, str) and isinstance(value, str):
            out.setdefault(name.strip().lower(), []).append(value)
    return out


class Signatures(object):
    """署名表（block: 遮断の兆候・markers: 前段の WAF・CDN の手掛かり）"""

    TOP = ("schema", "version", "status", "source", "note", "body_window_bytes", "block", "markers")

    def __init__(self, doc):
        _keys_exact(doc, self.TOP, "署名表")
        if doc["schema"] != EDGE_SCHEMA:
            raise BreakerConfigError("署名表の schema が違います")
        window = doc["body_window_bytes"]
        if isinstance(window, bool) or not isinstance(window, int) or not 256 <= window <= 65536:
            raise BreakerConfigError("署名表の body_window_bytes が違います")
        if not isinstance(doc["block"], list) or not isinstance(doc["markers"], list):
            raise BreakerConfigError("署名表の block・markers が違います")
        self.body_window = window
        self.block = tuple(_Entry(item, "block") for item in doc["block"])
        self.markers = tuple(_Entry(item, "markers") for item in doc["markers"])
        ids = [entry.id for entry in self.block] + ["m:" + entry.id for entry in self.markers]
        if len(set(ids)) != len(ids):
            raise BreakerConfigError("署名表の id が重複しています")

    def body_text(self, body):
        """本文の先頭を latin-1 で読んだ文字列（照合だけに使い、どこにも残さない）"""
        if not body:
            return ""
        return bytes(body[: self.body_window]).decode("latin-1")

    def match(self, status, headers, body):
        """{"block": [署名の id], "markers": [vendor]}。当たらなければどちらも空（「遮断なし」を意味しない）"""
        hmap = header_map(headers)
        text = self.body_text(body)
        block = [entry.id for entry in self.block if entry.matches(status, hmap, text)]
        markers = []
        for entry in self.markers:
            if entry.matches(status, hmap, text) and entry.vendor not in markers:
                markers.append(entry.vendor)
        return {"block": block, "markers": markers}


def load_signatures(path=None):
    """署名表を読む（既定の表は 1 回だけ）"""
    key = ("edge", path)
    if key not in _CACHE:
        _CACHE[key] = Signatures(_read(path or edge_signatures_path()))
    return _CACHE[key]


# ---- 個人情報の既知の形式（他者のデータらしき応答）----


def pii_patterns_path():
    return os.path.join(paths.references_root(), "evidence", "pii-patterns.json")


def luhn_ok(digits):
    """Luhn の検査（数字だけの文字列）"""
    if not digits.isdigit() or not 12 <= len(digits) <= 19:
        return False
    total = 0
    for index, ch in enumerate(reversed(digits)):
        value = ord(ch) - 48
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


class _Pii(object):
    __slots__ = ("id", "kind", "regex", "validate")

    def __init__(self, raw, kinds):
        _keys_exact(raw, ("id", "kind", "regex", "flags", "value_groups", "validate"), "個人情報の形式")
        if not isinstance(raw["id"], str) or not raw["id"] or raw["kind"] not in kinds:
            raise BreakerConfigError("個人情報の形式の id か kind が違います")
        flags = 0
        if not isinstance(raw["flags"], list):
            raise BreakerConfigError("個人情報の形式の flags が違います")
        for name in raw["flags"]:
            if name not in _FLAG_NAMES:
                raise BreakerConfigError("個人情報の形式の flags に使えない名前があります")
            flags |= _FLAG_NAMES[name]
        if raw["validate"] not in (None, "luhn"):
            raise BreakerConfigError("個人情報の形式の validate が違います")
        if not isinstance(raw["regex"], str) or not raw["regex"]:
            raise BreakerConfigError("個人情報の形式の regex が違います")
        try:
            self.regex = re.compile(raw["regex"], flags)
        except re.error:
            raise BreakerConfigError("個人情報の形式の regex を読めません")
        self.id = raw["id"]
        self.kind = raw["kind"]
        self.validate = raw["validate"]

    def count(self, text):
        """当たりの件数。Luhn に通らない当たりは、1 文字後ろから探し直す（長い数字の並びに埋もれたカード番号を
        見落とさないため）。探し直しが上限に達したら 1 件として数える（他者のデータらしき応答として止める側に倒す）"""
        found = 0
        position = 0
        retries = 0
        while position <= len(text):
            match = self.regex.search(text, position)
            if match is None:
                break
            if self.validate == "luhn":
                digits = "".join(ch for ch in match.group(0) if ch.isdigit())
                if not luhn_ok(digits):
                    retries += 1
                    if retries > LUHN_RETRY_MAX:
                        return found + 1
                    position = match.start() + 1
                    continue
            found += 1
            position = match.end() if match.end() > match.start() else match.start() + 1
        return found


class PiiPatterns(object):
    """他者のデータらしき応答の検出（既知の形式だけ。件数だけを返す）"""

    def __init__(self, doc):
        if not isinstance(doc, dict) or doc.get("schema") != PII_SCHEMA:
            raise BreakerConfigError("個人情報の形式の表の schema が違います")
        kinds = doc.get("kinds")
        patterns = doc.get("patterns")
        if not isinstance(kinds, list) or not isinstance(patterns, list) or not patterns:
            raise BreakerConfigError("個人情報の形式の表の形が違います")
        names = []
        for item in kinds:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise BreakerConfigError("個人情報の種類の形が違います")
            names.append(item["id"])
        self.patterns = tuple(_Pii(item, names) for item in patterns)

    def counts(self, body):
        """本文に当たった既知の形式の件数 {種類: 件数}（値は返さない。当たらなければ空）"""
        if not body:
            return {}
        text = bytes(body[:PII_SCAN_MAX_BYTES]).decode("utf-8", "replace")
        out = {}
        for pattern in self.patterns:
            found = pattern.count(text)
            if found:
                out[pattern.kind] = out.get(pattern.kind, 0) + found
        return out


def load_pii(path=None):
    """個人情報の既知の形式の表を読む（既定の表は 1 回だけ）"""
    key = ("pii", path)
    if key not in _CACHE:
        _CACHE[key] = PiiPatterns(_read(path or pii_patterns_path()))
    return _CACHE[key]


# ---- 能動の確認の応答の観察の署名 ----


def observe_signatures_path():
    return os.path.join(paths.references_root(), "safety", "observe-signatures.json")


class ObserveSignatures(object):
    """エラー表示（error）と、パストラバーサルで読めたファイルの先頭の形（path）の署名。当たった ID だけを返す"""

    TOP = ("schema", "version", "status", "source", "note", "body_window_bytes", "error", "path")
    GROUPS = ("error", "path")

    def __init__(self, doc):
        _keys_exact(doc, self.TOP, "観察の署名の表")
        if doc["schema"] != OBSERVE_SCHEMA:
            raise BreakerConfigError("観察の署名の表の schema が違います")
        window = doc["body_window_bytes"]
        if isinstance(window, bool) or not isinstance(window, int) or not 256 <= window <= 1024 * 1024:
            raise BreakerConfigError("観察の署名の表の body_window_bytes が違います")
        self.body_window = window
        self.groups = {}
        seen = set()
        for group in self.GROUPS:
            items = doc[group]
            if not isinstance(items, list) or not items:
                raise BreakerConfigError("観察の署名の表の %s が違います" % group)
            compiled = []
            for item in items:
                _keys_exact(item, ("id", "pattern"), "観察の署名")
                if not isinstance(item["id"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9_]{0,63}", item["id"]) or item["id"] in seen:
                    raise BreakerConfigError("観察の署名の id が違うか重複しています")
                seen.add(item["id"])
                compiled.append((item["id"], _pattern(item["pattern"], "観察の署名")))
            self.groups[group] = tuple(compiled)

    def text(self, body):
        """本文の先頭を latin-1 で読んだ文字列（照合だけに使い、どこにも残さない）"""
        return bytes(body[: self.body_window]).decode("latin-1") if body else ""

    def hits(self, group, body=None, text=None):
        """当たった署名の ID の並び（表の順）"""
        value = self.text(body) if text is None else text
        return [sid for sid, pattern in self.groups[group] if pattern.search(value)]


def load_observe(path=None):
    """観察の署名の表を読む（既定の表は 1 回だけ）"""
    key = ("observe", path)
    if key not in _CACHE:
        _CACHE[key] = ObserveSignatures(_read(path or observe_signatures_path()))
    return _CACHE[key]
