# 状態 × 最新の回帰結果の写像（08-impl-contracts の 5.6、spec 7.3・F-4・AC-24 (a)(b)・UX-8）
# - references/severity/state-map.json の 25 セル（定義 16・不整合 9）を読み、形と不整合のセルの並びを確かめる
# - 不整合のセルの組は台帳が取り込みを拒否する。判定不能は状態を進めない。遷移は TRANSITIONS の矢印だけ
# - 一覧の状態欄の表示（1 セル 40 字以内。k/N と日付の差し込み・版の付記・受容の期限切れ）
#
# 報告書（report）が使う関数: load()・StateMap.display(finding, today, tz)・StateMap.effective_state(finding, today)・
#   state_label(value)・result_label(value)・confidence_label(level)
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timezone

from core import BBError, jsonio, paths, safe_io

SCHEMA = "bb.state-map/1"
STATES = ("open", "fix_pending", "fixed", "accepted", "withdrawn")
RESULTS = ("none", "unresolved", "partial", "resolved", "indeterminate")
REGRESSION_RESULTS = ("unresolved", "partial", "resolved", "indeterminate")
DISPLAY_MAX = 40
# 不整合の 9 セル（AC-24 (a)。JSON の valid と一致することを読み込みのたびに確かめる）
EXPECTED_INVALID = (
    ("fix_pending", "unresolved"),
    ("fix_pending", "partial"),
    ("fix_pending", "resolved"),
    ("fixed", "none"),
    ("fixed", "unresolved"),
    ("fixed", "partial"),
    ("fixed", "indeterminate"),
    ("accepted", "resolved"),
    ("withdrawn", "resolved"),
)
# 状態の遷移（F-4 の状態遷移図）。同じ状態のままの更新は遷移に数えない。
# 図に無い矢印は 1 本だけ足した: 誤検知（撤回）→ 未対応（誤検知の受容を提案ファイルから消したとき。抑制を解く側で安全側）
TRANSITIONS = {
    "open": ("fix_pending", "accepted", "withdrawn"),
    "fix_pending": ("fixed", "open"),
    "fixed": ("open",),
    "accepted": ("open",),
    "withdrawn": ("open",),
}
CONFIDENCE_LABELS = {"tentative": "推定", "firm": "追跡済み", "confirmed": "再現済み"}
SLOT_RATIO = "k/N"
SLOT_DATE = "日付"
_SAMPLE_SLOTS = {SLOT_RATIO: "20/20", SLOT_DATE: "2026-11-23"}
_CACHE = {}


class StateMapError(BBError):
    """写像表が読めない・形が違う（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


def default_path():
    return os.path.join(paths.references_root(), "severity", "state-map.json")


def _ids(items, what):
    if not isinstance(items, list):
        raise StateMapError("写像表の %s の形が違います" % what)
    result = []
    labels = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("label"), str):
            raise StateMapError("写像表の %s の項目の形が違います" % what)
        result.append(item["id"])
        labels[item["id"]] = item["label"]
    return tuple(result), labels


def _fill(template, slots, values):
    text = template
    for slot in slots:
        if slot not in values:
            raise StateMapError("写像表に未知の差し込みがあります: " + str(slot))
        text = text.replace(slot, values[slot])
    return text


class StateMap(object):
    def __init__(self, doc):
        if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
            raise StateMapError("写像表の schema が違います")
        states, self.state_labels = _ids(doc.get("states"), "states")
        results, self.result_labels = _ids(doc.get("results"), "results")
        if states != STATES or results != RESULTS:
            raise StateMapError("写像表の状態か回帰結果の並びが違います")
        cells = doc.get("cells")
        if not isinstance(cells, list) or len(cells) != len(STATES) * len(RESULTS):
            raise StateMapError("写像表のセルの数が 25 ではありません")
        self.cells = {}
        for cell in cells:
            if not isinstance(cell, dict) or sorted(cell) != ["display", "note", "result", "slots", "state", "valid"]:
                raise StateMapError("写像表のセルの欄が違います")
            key = (cell.get("state"), cell.get("result"))
            if key[0] not in STATES or key[1] not in RESULTS or key in self.cells:
                raise StateMapError("写像表のセルの組が違うか重複しています")
            if not isinstance(cell.get("valid"), bool) or not isinstance(cell.get("slots"), list):
                raise StateMapError("写像表のセルの形が違います")
            if cell["valid"]:
                if not isinstance(cell.get("display"), str) or not cell["display"]:
                    raise StateMapError("写像表の定義のセルに表示がありません")
                if len(_fill(cell["display"], cell["slots"], _SAMPLE_SLOTS)) > DISPLAY_MAX:
                    raise StateMapError("写像表の表示が 40 字を超えます")
            elif cell.get("display") is not None:
                raise StateMapError("写像表の不整合のセルに表示があります")
            self.cells[key] = cell
        invalid = tuple(key for key in ((s, r) for s in STATES for r in RESULTS) if not self.cells[key]["valid"])
        if sorted(invalid) != sorted(EXPECTED_INVALID):
            raise StateMapError("写像表の不整合のセルが AC-24 の 9 セルと違います")
        annotations = doc.get("annotations")
        if not isinstance(annotations, dict):
            raise StateMapError("写像表の annotations がありません")
        self.version_declared = annotations.get("version_declared")
        self.range_labels = annotations.get("range")
        expired = annotations.get("acceptance_expired")
        if (
            not isinstance(self.version_declared, str)
            or not isinstance(self.range_labels, dict)
            or sorted(self.range_labels) != ["local", "staging", "static_only"]
            or not isinstance(expired, dict)
            or not isinstance(expired.get("display"), str)
            or not isinstance(expired.get("slots"), list)
        ):
            raise StateMapError("写像表の annotations の形が違います")
        self.acceptance_expired = expired

    # ---- セル ----

    def cell(self, state, result):
        key = (state, result)
        if key not in self.cells:
            raise StateMapError("写像表に無い組: %s × %s" % key)
        return self.cells[key]

    def is_valid(self, state, result):
        key = (state, result)
        return key in self.cells and self.cells[key]["valid"]

    @staticmethod
    def result_of(finding):
        regression = finding.get("last_regression")
        if regression is None:
            return "none"
        return regression.get("result")

    def check(self, finding):
        """台帳に入れてよい組か。だめなら理由の符号（state_unknown・result_unknown・state_map_invalid）"""
        state = (finding.get("state") or {}).get("value")
        result = self.result_of(finding)
        if state not in STATES:
            return "state_unknown"
        if result not in RESULTS:
            return "result_unknown"
        if not self.is_valid(state, result):
            return "state_map_invalid"
        return None

    @staticmethod
    def check_transition(before, after):
        """遷移してよいか（before が None は新規で、open だけを許す。同じ状態は遷移でなく更新）"""
        if before is None:
            return after == "open"
        if before == after:
            return before in STATES
        return after in TRANSITIONS.get(before, ())

    # ---- 表示 ----

    @staticmethod
    def _local_date(text, tz):
        if not text:
            return "日付不明"
        if len(text) == 10:
            return text
        try:
            return jsonio.parse_iso_utc(text).astimezone(tz or timezone.utc).date().isoformat()
        except jsonio.JsonError:
            return "日付不明"

    @staticmethod
    def acceptance_expired_on(finding, today):
        """受容の期限が切れていれば期限の日付（YYYY-MM-DD）、切れていなければ None（期限の当日は有効）。
        期限切れで未対応に戻した指摘（状態は未対応で、受容の記録だけを残したもの）も期限切れとして表示する"""
        state = (finding.get("state") or {}).get("value")
        suppression = finding.get("suppression") or {}
        if state not in ("accepted", "open") or today is None or suppression.get("kind") != "accepted":
            return None
        expires = suppression.get("expires")
        if not expires:
            return None
        try:
            if jsonio.parse_date(expires) < today:
                return expires
        except jsonio.JsonError:
            return expires
        return None

    def effective_state(self, finding, today=None):
        """(状態, 付記)。受容の期限が切れたものは ("open", "acceptance_expired")"""
        state = (finding.get("state") or {}).get("value")
        if self.acceptance_expired_on(finding, today) is not None:
            return "open", "acceptance_expired"
        return state, None

    def display(self, finding, today=None, tz=None):
        """一覧の状態欄の表示（40 字以内）。不整合の組は StateMapError"""
        expired = self.acceptance_expired_on(finding, today)
        if expired is not None:
            return _fill(self.acceptance_expired["display"], self.acceptance_expired["slots"], {SLOT_DATE: expired})
        state = (finding.get("state") or {}).get("value")
        result = self.result_of(finding)
        cell = self.cell(state, result)
        if not cell["valid"]:
            raise StateMapError("不整合の組は表示しません: %s × %s" % (state, result))
        regression = finding.get("last_regression") or {}
        values = {SLOT_RATIO: "%s/%s" % (regression.get("k", "?"), regression.get("n", "?"))}
        if state == "accepted":
            values[SLOT_DATE] = (finding.get("suppression") or {}).get("expires") or "日付不明"
        else:
            values[SLOT_DATE] = self._local_date(regression.get("at"), tz)
        text = _fill(cell["display"], cell["slots"], values)
        if state == "fixed" and result == "resolved":
            label = self.range_labels.get(regression.get("range"))
            if label:
                text += "（%s）" % label
            if regression.get("version_check") == "declared":
                text += self.version_declared
        return text[:DISPLAY_MAX]

    def state_label(self, value):
        return self.state_labels.get(value, value)

    def result_label(self, value):
        return self.result_labels.get(value, value)


def load(path=None):
    """写像表（既定は references/severity/state-map.json。1 回だけ読む）"""
    if path is None and "map" in _CACHE:
        return _CACHE["map"]
    target = path or default_path()
    try:
        doc = safe_io.read_json(target, max_bytes=1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise StateMapError("状態の写像表を読めません: " + safe_io.to_slash(target))
    result = StateMap(doc)
    if path is None:
        _CACHE["map"] = result
    return result


def confidence_label(level):
    return CONFIDENCE_LABELS.get(level, level)
