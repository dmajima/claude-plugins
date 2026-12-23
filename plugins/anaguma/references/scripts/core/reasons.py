# 理由コード（全件は references/severity/reason-codes.json）
# - 一覧の読み込み・全順序・3 要素（what・impact・next）の組み立て・一覧の外の拒否・since の検査
# - 一覧の形: {"schema": "bb.reason-codes/1", "source", "note", "groups": [{"id", "label"}],
#   "items": [{"code", "group", "order", "stage", "since", "what", "impact", "next", "details"}]}。未知の欄は拒む
# - 細目（details の各要素）は {"id", "label"} に、任意の "what"（その細目で止めたときの何が起きたか。項目の what の代わりに出す）を
#   足した形。impact と next は項目の文のまま。ほかの欄は拒む
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

from core import BBError, jsonio, paths, safe_io

RELEASE = "0.1.0"
SCHEMA = "bb.reason-codes/1"
TOP_KEYS = ("schema", "source", "note", "groups", "items")
ITEM_KEYS = ("code", "group", "order", "stage", "since", "what", "impact", "next", "details")
# 細目の欄（id と label は必ず。what は任意）
DETAIL_KEYS = ("id", "label")
DETAIL_OPTIONAL = ("what",)
STAGES = ("item", "run", "both")
SINCE = ("0.1.0", "0.2.0")
# 実行単位のコードの評価の順（一覧は順序を定めないので、ここで固定する）
RUN_ORDER = (
    "ARG_INVALID",
    "TARGET_ENV_OVERRIDE",
    "SCOPE_UNCONFIRMED",
    "ASSET_CLASS_UNKNOWN",
    "CWD_IN_TARGET",
    "TARGET_CONFIG_CHANGED",
    "CONSENT_MISSING",
    "CONSENT_EXPIRED",
    "CONSENT_SCOPE",
    "AI_PROCESSING_UNCONFIRMED",
    "CONTRACT_UNCONFIRMED",
    "LIMIT_EXCEEDED",
)
_CODE = re.compile(r"[A-Z][A-Z0-9_]{1,63}")
_CACHE = {}


class ReasonError(BBError):
    """一覧の外のコード・この版で出せないコード・一覧が読めない（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


def default_path():
    return os.path.join(paths.references_root(), "severity", "reason-codes.json")


def parse_document(data):
    """一覧のファイルの内容を検査し、(項目の並び, 群の ID の並び) を返す"""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ReasonError("理由コードの一覧の schema が違います")
    unknown = sorted(set(data) - set(TOP_KEYS))
    if unknown:
        raise ReasonError("理由コードの一覧に未知の欄があります: " + ", ".join(unknown))
    items = data.get("items")
    groups = data.get("groups", [])
    if not isinstance(items, list) or not isinstance(groups, list):
        raise ReasonError("理由コードの一覧の形が違います")
    group_ids = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("id"), str):
            raise ReasonError("理由コードの群の形が違います")
        group_ids.append(group["id"])
    return items, group_ids


def _details(item, code):
    """(細目の ID の並び, 細目の ID → what の辞書)。細目の無いコードは (None, {})"""
    details = item.get("details")
    if details is None:
        return None, {}
    if not isinstance(details, list):
        raise ReasonError("理由コードの細目の形が違います: " + code)
    ids = []
    whats = {}
    for detail in details:
        if not isinstance(detail, dict) or not set(DETAIL_KEYS) <= set(detail) or not set(detail) <= set(DETAIL_KEYS + DETAIL_OPTIONAL):
            raise ReasonError("理由コードの細目の形が違います: " + code)
        if any(not isinstance(detail[name], str) or not detail[name] for name in detail) or detail["id"] in ids:
            raise ReasonError("理由コードの細目の形が違います: " + code)
        ids.append(detail["id"])
        if "what" in detail:
            whats[detail["id"]] = detail["what"]
    return ids, whats


class ReasonBook(object):
    """items は一覧の項目の並び。group_ids を渡すと、各項目の group がその中か null であることも確かめる"""

    def __init__(self, items, group_ids=None):
        self.by_code = {}
        self.detail_ids = {}
        # コード → {細目の ID → what}（細目の what を持つものだけ）
        self.detail_whats = {}
        for item in items:
            if not isinstance(item, dict) or sorted(item) != sorted(ITEM_KEYS):
                raise ReasonError("理由コードの項目の欄が違います")
            code = item.get("code")
            if not isinstance(code, str) or not _CODE.fullmatch(code) or code in self.by_code:
                raise ReasonError("理由コードの名前が違うか重複しています")
            order = item.get("order")
            if order is not None and (isinstance(order, bool) or not isinstance(order, int)):
                raise ReasonError("理由コードの順の形が違います: " + code)
            group = item.get("group")
            if group is not None and (not isinstance(group, str) or (group_ids is not None and group not in group_ids)):
                raise ReasonError("理由コードの群が違います: " + code)
            if item.get("stage") not in STAGES or item.get("since") not in SINCE:
                raise ReasonError("理由コードの段か版の形が違います: " + code)
            for name in ("what", "next"):
                if not isinstance(item.get(name), str) or not item.get(name):
                    raise ReasonError("理由コードの文が欠けています: " + code)
            if item.get("impact") is not None and not isinstance(item.get("impact"), str):
                raise ReasonError("理由コードの影響の形が違います: " + code)
            self.detail_ids[code], self.detail_whats[code] = _details(item, code)
            self.by_code[code] = item

    def is_known(self, code):
        return code in self.by_code

    def get(self, code):
        if code not in self.by_code:
            raise ReasonError("一覧の外の理由コード: " + str(code))
        return self.by_code[code]

    def check_emittable(self, code):
        """一覧の中で、この版（0.1.0）から出してよいコードか。だめなら ReasonError"""
        item = self.get(code)
        if item["since"] != RELEASE:
            raise ReasonError("この版では出さない理由コード: " + code)
        return item

    def _rank(self, code):
        item = self.get(code)
        order = item.get("order")
        if order is not None:
            return (0, order, code)
        if code in RUN_ORDER:
            return (1, RUN_ORDER.index(code), code)
        return (2, 0, code)

    def sort(self, codes):
        """項目のコードは order の昇順、続けて実行単位のコードは RUN_ORDER の順。重複を除く"""
        unique = []
        for code in codes:
            self.check_emittable(code)
            if code not in unique:
                unique.append(code)
        return sorted(unique, key=self._rank)

    def stop(self, code, impact=None, detail=None, others=(), next_extra=None):
        """3 要素（what・impact・next）。what と next は一覧の逐語（細目が what を持てば、what はその細目の逐語）、impact は呼び手が
        件数から作る（無ければ一覧の逐語）"""
        item = self.check_emittable(code)
        if impact is None:
            impact = item.get("impact")
        if not isinstance(impact, str) or not impact:
            raise ReasonError("影響の文がありません: " + code)
        ids = self.detail_ids.get(code)
        if detail is not None and (ids is None or detail not in ids):
            raise ReasonError("一覧に無い細目: %s %s" % (code, detail))
        what = self.detail_whats.get(code, {}).get(detail, item["what"])
        next_text = join_next(item["next"], next_extra)
        rest = [other for other in self.sort(others) if other != code]
        return {"code": code, "detail": detail, "what": what, "impact": impact, "next": next_text, "others": rest}


def join_next(base, extra):
    """次の手段の逐語（base）の後ろに、場面の文（extra）を足す。extra が括弧で始まるときは base に続け、ほかは「。」で区切って
    別の文にする（audit の引数の一覧と retest の引数の一覧のように、2 つの文が空白 1 つでつながって 1 つに読めないようにする）"""
    if not extra:
        return base
    if extra.startswith("（") or base.endswith("。"):
        return base + extra
    return base + "。" + extra


def load_book(path=None):
    path = path or default_path()
    try:
        data = safe_io.read_json(path, max_bytes=4 * 1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise ReasonError("理由コードの一覧を読めません: " + safe_io.to_slash(path))
    items, group_ids = parse_document(data)
    return ReasonBook(items, group_ids)


def book():
    """既定の一覧（references/severity/reason-codes.json）。1 回だけ読む"""
    if "book" not in _CACHE:
        _CACHE["book"] = load_book()
    return _CACHE["book"]


def display_lines(stop):
    """display に出す 3 行（何が起きたか・影響・次の手段）"""
    return ["何が起きたか: " + stop["what"], "影響: " + stop["impact"], "次の手段: " + stop["next"]]
