# 知識資産（references/knowledge/*.json）の読み込みと検査（08-impl-contracts の 5.14・AC-27・LD-51）
# 欄の名前と構造は kb-knowledge の成果物（references/knowledge/README.md の「JSON の項目の定義」）が正本（LD-51）。
# 5.14 の欄は論理名として扱い、成果物の欄への対応をこのモジュールが持つ（LOGICAL と field()）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os

from core import BBError, jsonio, paths, safe_io

ASSETS = ("viewpoints", "viewpoints-seeds", "viewpoints-incidents", "standards", "compromised", "dynamic-classes", "sources")
# 資産 → 鮮度の 6 欄を持つ項目の配列の場所
ITEM_PATHS = {
    "viewpoints": (("items",),),
    "viewpoints-seeds": (("seeds", "items"), ("seeds", "file_items")),
    "viewpoints-incidents": (),
    "standards": (("entries",),),
    "compromised": (("entries",),),
    "dynamic-classes": (("classes",), ("restrictions",)),
    "sources": (("sources",),),
}
# 表の全体で鮮度の 6 欄を持つもの
TABLE_PATHS = {
    "viewpoints-seeds": (("seeds",),),
    "viewpoints-incidents": (("ipa_10t_2026_tags",),),
    # 届出状況の付表 2 は書誌だけ（ipa_todokede_ref。深刻度の表は持たない。LD-134 の (3)）
    "standards": (("ipa_crosswalk",), ("ipa_todokede_ref",)),
}
# AC-27 の lint の欄（LD-51）
FRESHNESS_FIELDS = ("version", "last_reviewed", "next_review_due", "source_urls", "tier", "review_interval_days")
# 層ごとの確認間隔の既定（LD-01。層の値は multiyear。5.14 の multi_year は使わない）
TIER_DAYS = {"monthly": 35, "yearly": 400, "multiyear": 1095}
# seed の言語（LD-37・LD-51）
SEED_LANGUAGES = ("python", "javascript", "typescript", "vue", "csharp")
# 観点の means（成果物の値）→ 5.14 の method の値
MEANS_LOGICAL = {"静的": "static", "依存": "deps", "設定": "config", "回帰": "regression"}
# 出典の許容する用途（sources.json の use。U25: 2026-12-12 の利用条件の確認で、5.14 の terms_ok を根拠の確認〔terms_checked・
# terms_status・terms_urls〕と許容する用途〔use・use_scope・use_conditions〕に分けた。一律に可としない）
SOURCE_USES = ("fit", "conditional", "reference_only", "on_hold", "rejected")
# 点検（refresh）で自動で取得してよい用途。取り出すのは公開のメタデータ（版・日付・識別子）だけで、内容を取り込まない
# （参考のみの上流は、人が確かめるための比較だけ）。保留・不採用・記録の無い出典は取得しない
AUTO_FETCH_USES = ("fit", "conditional", "reference_only")
# 出典の根拠の確認と許容する用途の欄（knowledge_lint が確かめる）と、分ける前の欄（残っていれば違反）
SOURCE_TERMS_FIELDS = ("terms_checked", "terms_status", "terms_urls", "use", "use_scope", "use_conditions")
RETIRED_SOURCE_FIELDS = ("terms_ok", "terms")


def _means_to_logical(values):
    if not isinstance(values, list):
        return values
    return [MEANS_LOGICAL.get(value, value) for value in values]


def _release_is_current(value):
    # 版区分の 0.1.0 だけが 5.14 の in_release=true に当たる（ほかの値は values.release）
    return value == "0.1.0"


def _is_static_only(value):
    return value == "static_only"


def _fetch_to_logical(value):
    # 5.14 の api_json は成果物では api
    return "api_json" if value == "api" else value


# 5.14 の論理名 → 成果物の欄（"*" は全資産の共通。"a.b" は入れ子の欄。(欄, 変換) は値を 5.14 の形に直す）
LOGICAL = {
    "*": {
        "version": "version",
        "checked_at": "last_reviewed",
        "next_check": "next_review_due",
        "source_url": "source_urls",
        "tier": "tier",
        "interval_days": "review_interval_days",
    },
    "viewpoints": {
        "id": "id",
        "name": "title",
        "area": "areas",
        "method": ("means", _means_to_logical),
        "cwe": "basis.cwe",
        "owasp": "basis.owasp",
        "asvs": "basis.asvs",
        "ipa": "basis.ipa",
        # 5.14 の health_check（ウェブ健康診断の記号）は対応させない（U25: 健康診断仕様は参考のみで、資産に欄が無い）
        "languages": "languages",
        "p_level": "p_level",
        "in_release": ("release", _release_is_current),
        "seeds": "seeds",
    },
    "viewpoints-seeds": {
        "rule_id": "id",
        "language": "lang",
        "pattern": "pattern",
        "flags": "flags",
        "note": "hint",
        "fp_note": "fp_note",
        "viewpoints": "viewpoints",
    },
    "standards": {"id": "id", "url": "url", "name": "name_ja", "summary": "description"},
    "compromised": {
        "ecosystem": "ecosystem",
        "name": "package",
        "versions": "compromised_versions",
        "range": "compromised_range",
        "advisory": "identifiers",
        "sources": "primary_sources",
    },
    "dynamic-classes": {
        "class_id": "id",
        "method": "methods",
        "kind": "mode",
        "env_allowed": "env_allowed",
        "static_only": ("mode", _is_static_only),
    },
    "sources": {
        "id": "id",
        "kind": "kind",
        "url": "url",
        "extract": "extract",
        "last_checked": "last_checked",
        "auto_check": "auto_check",
        # 5.14 の terms_ok は使わない（SOURCE_USES の注記）。許容する用途は use
        "use": "use",
        "fetch": ("fetch_method", _fetch_to_logical),
    },
}
MAX_ASSET_BYTES = 8 * 1024 * 1024
_MISSING = object()
_CACHE = {}


class KnowledgeError(BBError):
    """知識資産が読めない・形が違う（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


def knowledge_dir():
    return os.path.join(paths.references_root(), "knowledge")


def asset_path(name):
    if name not in ASSETS:
        raise KnowledgeError("未知の知識資産: " + str(name))
    return os.path.join(knowledge_dir(), name + ".json")


def load(name, path=None):
    """資産を読む（同じ資産は 1 回だけ読む。path を渡したときは読み直す）"""
    if name not in ASSETS:
        raise KnowledgeError("未知の知識資産: " + str(name))
    if path is None and name in _CACHE:
        return _CACHE[name]
    target = path or asset_path(name)
    try:
        data = safe_io.read_json(target, max_bytes=MAX_ASSET_BYTES)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise KnowledgeError("知識資産を読めません: " + name)
    if not isinstance(data, dict):
        raise KnowledgeError("知識資産の形が違います: " + name)
    if path is None:
        _CACHE[name] = data
    return data


def _dig(data, keys):
    value = data
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            return _MISSING
        value = value[key]
    return value


def items(name, data=None):
    """資産の項目（鮮度の 6 欄を持つ配列の要素）を並べて返す。配列が 1 つも無ければ KnowledgeError"""
    data = load(name) if data is None else data
    found = False
    result = []
    for keys in ITEM_PATHS.get(name, ()):
        value = _dig(data, keys)
        if isinstance(value, list):
            found = True
            result.extend(item for item in value if isinstance(item, dict))
    if ITEM_PATHS.get(name) and not found:
        raise KnowledgeError("知識資産に項目の配列がありません: " + name)
    return result


def tables(name, data=None):
    """表の全体で鮮度の 6 欄を持つオブジェクト [(場所, オブジェクト)]"""
    data = load(name) if data is None else data
    result = []
    for keys in TABLE_PATHS.get(name, ()):
        value = _dig(data, keys)
        if isinstance(value, dict):
            result.append((".".join(keys), value))
    return result


def field(name, item, logical, default=None):
    """5.14 の論理名で項目の値を引く（対応は LOGICAL。対応に無い名前は同名の欄。欄が無ければ default）"""
    spec = LOGICAL.get(name, {}).get(logical) or LOGICAL["*"].get(logical) or logical
    actual, convert = spec if isinstance(spec, tuple) else (spec, None)
    value = _dig(item, actual.split("."))
    if value is _MISSING:
        return default
    return convert(value) if convert is not None else value


def seed_languages(data=None):
    """seed の言語の表（viewpoints-seeds.json の seeds.languages。言語 → globs・uses_rules_of・scan・note）"""
    data = load("viewpoints-seeds") if data is None else data
    table = _dig(data, ("seeds", "languages"))
    if not isinstance(table, dict):
        raise KnowledgeError("seed の言語の表がありません")
    return table


def rule_languages(language, data=None):
    """その言語のファイルに当てる seed の lang の並び（自分の言語と uses_rules_of。表に無い言語は空）"""
    table = seed_languages(data)
    entry = table.get(language)
    if not isinstance(entry, dict):
        return []
    result = [language]
    for other in entry.get("uses_rules_of") or []:
        if isinstance(other, str) and other not in result:
            result.append(other)
    return result


def _present(value):
    if value is None:
        return False
    if isinstance(value, (list, dict, str)) and len(value) == 0:
        return False
    return True


def missing_freshness(item):
    """鮮度の 6 欄の欠け・層の値の誤り（欄の名前の一覧）"""
    problems = [name for name in FRESHNESS_FIELDS if not _present(item.get(name))]
    tier = item.get("tier")
    if "tier" not in problems and tier not in TIER_DAYS:
        problems.append("tier")
    interval = item.get("review_interval_days")
    if "review_interval_days" not in problems and (isinstance(interval, bool) or not isinstance(interval, int) or interval < 1):
        problems.append("review_interval_days")
    return problems


def lint(name, data=None):
    """欠けの一覧 [(項目の id か表の場所, [欄])]。空なら合格"""
    data = load(name) if data is None else data
    problems = []
    for index, item in enumerate(items(name, data)):
        missing = missing_freshness(item)
        if missing:
            problems.append((str(item.get("id", "#%d" % index)), missing))
    for where, table in tables(name, data):
        missing = missing_freshness(table)
        if missing:
            problems.append((where, missing))
    return problems
