# 重大度
# - 自社コード（severity.source = decision_table）: references/severity/decision-table.json の決定表だけで決める。
#   基点は本プラグインの基準 base_risk（影響と前提条件。IPA の危険度の区分は使わない）。
#   入力の欄が欠けたら unrated（未評価。低く付けない）、base_risk が null（基準で決められない）なら unclassified（未分類）、
#   露出・データが unknown なら厳しい側の行（倒した軸を basis.assumed_strict に記録して報告書の前提に出す）
# - 依存（source = advisory）: 照会元の重大度の区分を使う（CVSS は版・ベクトル・出典・取得日つきで「未検算」と示すだけで、
#   0.1.0 は計算しない）。区分が無ければ unrated。台帳には照会元の区分のまま残し、使うときに level_of で KEV の掲載を加味する（下）。EPSS は段を変えず、同じ重大度の
#   中の並び順にだけ使う
# - KEV（実際に悪用された脆弱性の一覧）に載った依存（level_of）: 影響を受ける条件に該当すると確認できたもの（影響する機能の呼び出しまで、コードで
#   追跡できたもの。applies）は critical、該当するか分からないもの（名前と版の一致だけなど）は high。照会元の区分の方が高ければ、
#   下げない。報告書・並び順・受容の確認・再確認の対象の変種・北極星指標のどれも、台帳の値でなく level_of を使う
# - 悪性と報告された部品（malicious）: 使い方によらず危険なので、名前と版が一致した時点で critical（照会元に区分が無くても）・追跡済み
#   （confidence_of。検証の AI が確度を下げても変わらない）。報告書と北極星指標は、台帳の確度でなく confidence_of を使う
# - 決定表は読み込みのたびに、行の値を derivation（基点・1 段上げ・上限）から計算し直して一致を確かめる
#
# 報告書（report）が使う関数: load()・label(level)・rank(level)・at_least(level, "high")・level_of(finding)・priority_key(finding)・notices()
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os

from core import BBError, jsonio, knowledge, paths, safe_io

SCHEMA = "bb.decision-table/1"
LEVELS = ("low", "medium", "high", "critical")
NON_LEVELS = ("unclassified", "unrated")
ALL_LEVELS = LEVELS + NON_LEVELS
LABELS = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "unclassified": "未分類", "unrated": "未評価"}
_RANK = {"unrated": 0, "unclassified": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
# 並べるときの重さ（priority_key と受容の確認の並び）。未分類・未評価は重大度が分からないので低く付けない（High 以上の後、Medium と Low
# より前）。一覧の外の値も未評価と同じ。段の比べ（rank・at_least）は変えない
_ORDER = {"critical": 5, "high": 4, "unclassified": 3, "unrated": 3, "medium": 2, "low": 1}
INPUT_AXES = ("base_risk", "exposure", "data_class")
BASE_RISKS = ("high", "mid", "low")
EXPOSURES = ("public_unauth", "public_auth", "internal", "unknown")
DATA_CLASSES = ("personal", "credential", "payment", "other", "unknown")
SOURCES = ("decision_table", "advisory")
CVSS_NOTE = "未検算"
KEV_APPLIES, KEV_UNKNOWN = "critical", "high"  # KEV に載った依存の重大度（該当すると確認できたもの・分からないもの）
MALICIOUS_LEVEL = "critical"  # 悪性と報告された部品の重大度（版の一致で決める）
MALICIOUS_PREFIXES = ("MAL-", knowledge.COMPROMISED_PREFIX)  # 悪性の報告の ID の頭（OSV の悪性のパッケージの記録・既知の侵害版の一覧の項目）
TRACED = ("firm", "confirmed")  # 影響する機能の呼び出しまで追跡できた確度
_CACHE = {}


class SeverityError(BBError):
    """決定表が読めない・形が違う・行の値が規則と合わない（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


def default_path():
    return os.path.join(paths.references_root(), "severity", "decision-table.json")


def label(level):
    return LABELS.get(level, level)


def rank(level):
    """高いほど大きい（未評価・未分類は 0）"""
    return _RANK.get(level, 0)


def at_least(level, threshold):
    """level が threshold 以上か（未評価・未分類はどの段にも届かない）"""
    if level in NON_LEVELS or level not in _RANK:
        return False
    return _RANK[level] >= _RANK[threshold]


def order_rank(level):
    """並べるときの重さ（高いほど先。未分類・未評価と一覧の外の値は High の後・Medium の前）"""
    return _ORDER.get(level, _ORDER["unrated"])


def rated(level):
    """段の決まった重大度（Critical・High・Medium・Low）か。未分類・未評価・一覧の外・無いときは偽"""
    return level in LEVELS


def _ids(items):
    if not isinstance(items, list):
        raise SeverityError("決定表の値の一覧の形が違います")
    out = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise SeverityError("決定表の値の項目の形が違います")
        out.append(item["id"])
    return tuple(out)


class DecisionTable(object):
    def __init__(self, doc):
        if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
            raise SeverityError("決定表の schema が違います")
        if _ids(doc.get("levels")) != LEVELS or _ids(doc.get("non_levels")) != NON_LEVELS:
            raise SeverityError("決定表の段の並びが違います")
        inputs = doc.get("inputs")
        if not isinstance(inputs, dict):
            raise SeverityError("決定表の inputs がありません")
        if (
            sorted(inputs) != sorted(INPUT_AXES)
            or _ids(inputs.get("base_risk")) != BASE_RISKS
            or _ids(inputs.get("exposure")) != EXPOSURES
            or _ids(inputs.get("data_class")) != DATA_CLASSES
        ):
            raise SeverityError("決定表の入力の値が違います")
        self.derivation = doc.get("derivation")
        self.fallbacks = doc.get("fallbacks")
        if not isinstance(self.fallbacks, dict) or self.fallbacks.get("missing_input") != "unrated" or self.fallbacks.get("base_risk_null") != "unclassified":
            raise SeverityError("決定表の fallbacks が規則（欠け = 未評価・基準で決められない = 未分類）と違います")
        notices = doc.get("notices")
        if not isinstance(notices, list) or not all(isinstance(text, str) and text for text in notices):
            raise SeverityError("決定表の notices の形が違います")
        self.notices = list(notices)
        self.status = doc.get("status")
        self.rows = {}
        for row in doc.get("rows") or []:
            if not isinstance(row, dict) or sorted(row) != ["assumed_strict", "base_risk", "data_class", "exposure", "level", "row_id"]:
                raise SeverityError("決定表の行の欄が違います")
            key = (row["base_risk"], row["exposure"], row["data_class"])
            if key[0] not in BASE_RISKS or key[1] not in EXPOSURES or key[2] not in DATA_CLASSES or key in self.rows:
                raise SeverityError("決定表の行の組が違うか重複しています")
            if row["row_id"] != "%s.%s.%s" % key or row["level"] not in LEVELS:
                raise SeverityError("決定表の行の row_id か段が違います: " + str(row.get("row_id")))
            expected_strict = [axis for axis, value in (("exposure", key[1]), ("data_class", key[2])) if value == "unknown"]
            if row["assumed_strict"] != expected_strict:
                raise SeverityError("決定表の行の assumed_strict が違います: " + row["row_id"])
            if row["level"] != self.derive(*key):
                raise SeverityError("決定表の行の段が derivation と合いません: " + row["row_id"])
            self.rows[key] = row
        if len(self.rows) != len(BASE_RISKS) * len(EXPOSURES) * len(DATA_CLASSES):
            raise SeverityError("決定表の行が 60 行ではありません")

    def derive(self, base_risk, exposure, data_class):
        """derivation（基点・1 段上げ・上限）からの段"""
        derivation = self.derivation
        if not isinstance(derivation, dict) or not isinstance(derivation.get("base"), dict):
            raise SeverityError("決定表の derivation の形が違います")
        base = derivation["base"].get(base_risk)
        if base not in LEVELS:
            raise SeverityError("決定表の基点が違います: " + str(base_risk))
        raise_on = derivation.get("raise_one_step") or {}
        step = LEVELS.index(base)
        if exposure in (raise_on.get("exposure") or []):
            step += 1
        if data_class in (raise_on.get("data_class") or []):
            step += 1
        cap = derivation.get("cap")
        if cap not in LEVELS:
            raise SeverityError("決定表の上限が違います")
        return LEVELS[min(step, LEVELS.index(cap))]

    def decide(self, inputs):
        """自社コードの重大度（台帳の severity の欄）。inputs は base_risk・exposure・data_class の辞書で、
        欄が無いものは「欠け」として扱う（低く付けない）。値が一覧の外なら欠けと同じに扱う"""
        inputs = dict(inputs or {})
        basis = {
            "base_risk": inputs.get("base_risk"),
            "exposure": inputs.get("exposure"),
            "data_class": inputs.get("data_class"),
            "row_id": None,
            "assumed_strict": [],
            "label_source": None,
        }
        result = {"level": "unrated", "source": "decision_table", "basis": basis, "raised_by": []}
        if any(axis not in inputs for axis in INPUT_AXES):
            return result
        if inputs["exposure"] not in EXPOSURES or inputs["data_class"] not in DATA_CLASSES:
            return result
        if inputs["base_risk"] is None:
            result["level"] = "unclassified"
            return result
        if inputs["base_risk"] not in BASE_RISKS:
            return result
        row = self.rows[(inputs["base_risk"], inputs["exposure"], inputs["data_class"])]
        basis["row_id"] = row["row_id"]
        basis["assumed_strict"] = list(row["assumed_strict"])
        result["level"] = row["level"]
        return result


def load(path=None):
    """決定表（既定は references/severity/decision-table.json。1 回だけ読む）"""
    if path is None and "table" in _CACHE:
        return _CACHE["table"]
    target = path or default_path()
    try:
        doc = safe_io.read_json(target, max_bytes=1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise SeverityError("決定表を読めません: " + safe_io.to_slash(target))
    table = DecisionTable(doc)
    if path is None:
        _CACHE["table"] = table
    return table


def decide(inputs, table=None):
    return (table or load()).decide(inputs)


def notices(table=None):
    """報告書に出す注記（「本プラグインの基準（影響と前提条件）による自己評価」）"""
    return list((table or load()).notices)


# ---- 依存の勧告 ----


def from_advisory(advisory):
    """依存の指摘の、台帳に残す重大度。照会元の区分（severity_label）をそのまま使い、無ければ unrated。
    CVSS は計算しない（0.1.x）。KEV・EPSS は raised_by に入れる（KEV の掲載による引き上げは level_of）"""
    advisory = advisory or {}
    label_doc = advisory.get("severity_label") or {}
    level = label_doc.get("level") if label_doc.get("level") in LEVELS else "unrated"
    raised = []
    if advisory.get("kev_status") == "listed":
        raised.append("kev")
    if advisory.get("epss_status") == "ok" and advisory.get("epss"):
        raised.append("epss")
    basis = {
        "base_risk": None,
        "exposure": None,
        "data_class": None,
        "row_id": None,
        "assumed_strict": [],
        "label_source": label_doc.get("source") if level != "unrated" else None,
    }
    return {"level": level, "source": "advisory", "basis": basis, "raised_by": raised}


def kev_listed(finding):
    """KEV（実際に悪用された脆弱性の一覧）に載っている指摘か（掲載を確かめられなかったものは含まない）"""
    return ((finding.get("source") or {}).get("kev") or {}).get("listed") is True


def kev_unknown(finding):
    """KEV への掲載を確かめられなかった指摘か（照会の失敗など。載っていないという意味ではない）"""
    kev = (finding.get("source") or {}).get("kev")
    return isinstance(kev, dict) and kev.get("listed") is None


def epss_score(finding):
    """EPSS の値（照会元の値。無ければ None）"""
    value = ((finding.get("source") or {}).get("epss") or {}).get("score")
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def malicious(finding):
    """悪性と報告された部品（OSV の MAL- の勧告・既知の侵害版の一覧と一致した版・一覧の項目に当たる勧告）か。別名でまとめると GHSA の ID が先に
    なるので、別名も見る。影響する機能を呼び出しているかによらず危険なので、経路で分けない"""
    source = finding.get("source") or {}
    names = [source.get("advisory_id")] + list(source.get("aliases") or [])
    return any(isinstance(name, str) and name.startswith(MALICIOUS_PREFIXES) for name in names)


def confidence_of(finding):
    """指摘の確度。悪性と報告された部品は、名前と版の一致だけで追跡済みとする（level_of と同じく、台帳の値は変えずに、読むときに決める）"""
    level = (finding.get("confidence") or {}).get("level")
    return TRACED[0] if malicious(finding) and level not in TRACED else level


def traced(finding):
    """確度が追跡済み以上の指摘か"""
    return confidence_of(finding) in TRACED


def path_known(finding):
    """今の分析に、照合済みの経路（依存は、影響する機能を呼び出す所）の記録があるか"""
    analysis = finding.get("analysis") or {}
    return bool(analysis.get("dataflow")) and not analysis.get("dataflow_unverified")


def applies(finding):
    """依存の指摘で、影響を受ける条件に該当すると確認できているか: 確度が追跡済み以上で、呼び出す所の記録が今の分析にある。確度は再検出で下がらない
    ので、確度だけで決めると、呼び出しが無くなった後も該当すると読んでしまう"""
    return traced(finding) and path_known(finding)


def recorded_level(finding):
    """台帳の重大度（自社のコードと設定は決定表、依存は照会元の区分）"""
    return (finding.get("severity") or {}).get("level")


def level_of(finding):
    """指摘の重大度。KEV に載った依存は、影響を受ける条件に該当すると確認できたものを critical、分からないものを high とする（台帳の重大度の方が
    高ければ下げない）。分析が後から変われば、値も変わる"""
    level = recorded_level(finding)
    if malicious(finding):
        return MALICIOUS_LEVEL
    if not kev_listed(finding):
        return level
    raised = KEV_APPLIES if applies(finding) else KEV_UNKNOWN
    return raised if rank(raised) > rank(level) else level


def priority_key(finding):
    """並び順（重大度 → 悪性の報告 → KEV の掲載 → EPSS の値）。重大度は order_rank の順（未分類・未評価は High の後で、Medium と Low より前）。KEV と EPSS は、
    同じ重大度の中の順にだけ使う（重大度の低い物を、高い物より先に並べない）"""
    marks = (0 if malicious(finding) else 1, 0 if kev_listed(finding) else 1)
    epss = epss_score(finding)
    score = -(epss if epss is not None else -1.0)
    return (-order_rank(level_of(finding)),) + marks + (score, finding.get("finding_id") or "")
