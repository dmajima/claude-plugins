# retest の判定（08-impl-contracts の 2.3・3.2 の B23・B24・B27・3.4 の retest の順・5.6・6 章、spec 5.2・7.2・7.3、
# 付録 D の 4 の判定表、SC-14・SC-20、AC-15・AC-22・AC-46、INV-13・INV-16、LD-10）
#
# B24 `retest static --run <R>`（静的の再検査）
# - 対象: B22（ledger.retest_select）が実行記録に残した retest_selected の指摘のうち、修正確認待ちのもの
# - 台帳に保存した検出条件を対象の今の内容で再実行し、要素ごとに 残存 R・消滅 V・不明 U を決める
#   引用の指摘（condition.kind が quote）は 1 要素: 同じ抜粋（fingerprint.find_normalized）か、同じ囲むシンボルの中の
#   同じ seed の一致（inventory/seed の scan_text(only=[規則])）があれば R。どちらも無く、位置（ファイルと囲むシンボル）を
#   特定できれば V。シンボルが消えたら対象の同じ言語のファイルを走査し、別の場所の同じ抜粋は R（移動）、名前の参照が
#   残れば U（REMATCH_FAILED。改名や大幅な変更）、参照 0 件なら V（削除）。読めない・条件が欠ける・走査が上限で止まった
#   ときも U（「パターンが消えた」を「直った」にしない）
#   依存の指摘（condition.kind が advisory）は lockfile の今の記載ごとに 1 要素: 同じ版が残れば R、パッケージの記載が
#   無くなれば V。版が変わった記載は、同じ retest の実行の依存の照会（B19 の tmp/intel-results.json）の結果で決め
#   （元の助言が残れば R、照会できて助言が無ければ V、照会の失敗は U）、結果が無ければ U（REMATCH_FAILED）
# - 動的な再確認の要求を作業フォルダの tmp/dynamic-requests.json（scope/plan.py が読む。bb.dynamic-requests/1）に書く
#   （LD-54・LD-55。要求を作る関数は確認クラスごとに REQUEST_BUILDERS で差し替えられる）
#   受動: 観点の判断の規則が PASSIVE_RULES にある指摘だけ。規則と同じクラスの受動の dynamic_hint（param は null）が
#     あればその経路、無ければ設定の指摘（area が config）だけ base_urls[0] に 1 件
#   能動（U10 の 6 クラス）: 指摘の dynamic_hint（台帳が形を確かめたクラス・経路・名前）と base_urls[0] から、
#     active_values が実行の nonce から決めた値を入れた GET。hint の無い指摘は要求を作らない（元が再現済みなら
#     B27 で DYNAMIC_NOT_PERFORMED）。値を作るのは active_values の 1 か所だけで、モデルが値を書く経路は無い
#   版: 環境に version_source があれば、版の識別子を取る要求（kind が version・finding_id なし・check_class が VERSION）を
#     先頭に置く。kind=path の name は手掛かりの route と同じく base_url の経路からの相対（LD-59 の (5)）
#   手掛かりの無い指摘は、能動も受動も要求を作らない（LD-59 の (2)。受動も経路を明示した手掛かりがあるときだけ）
#   能動の要求を作らない指摘（LD-59 の (1)(3)。retest-static.json の dynamic_skip に理由を残す）: 手掛かりの根拠の
#     ファイルが記録の時点のハッシュと違う（hint_stale。元が再現済みなら B27 で REMATCH_FAILED）・finding-verifier の
#     判断が needs_human（needs_human）・seed の外で finding-verifier が確かめていない（unverified）
#   要求が 1 件も無ければ書かない（引数の無い retest は対象の変種を 2 つまで足す）
# - 結果は作業フォルダの tmp/retest-static.json（bb.retest-static/1）。SHA-256 を実行記録の retest_static に残し、B27 が照合する
#
# B23 `retest version --run <R>`（版確認。SC-20）
# - 修正の版 = 対象の HEAD（retest の指定が修正の申告）。配備の版 = probe の導出値の version_id（環境の version_source の
#   取り方で probe が取り出す）。git は tree/git_ro の呼び出し表（head・is_shallow・rev_commit・disambiguate・is_ancestor・
#   index_entries）だけを使う
# - 確認済み（verified）: 識別子が一意のコミット（16 進 7〜64 桁かタグ）に解け、HEAD がその祖先か同一で、再確認する指摘の
#   ファイルに未コミットの変更が無い。申告のみ（declared）: 環境に version_source が無い。確認不能（unverifiable）: それ以外
#   （修正を含まない版・曖昧な短縮 SHA・浅い clone・識別子なし・応答ごとの食い違い・未コミット・git の失敗）
# - 動的確認の計画が無いときは対象外（null。版確認は動的な再確認だけに効く）。tmp/retest-version.json と実行記録の
#   retest_version に残す
#
# B27 `retest judge --run <R>`（判定と状態の更新）
# - 要素（B24）・動的の観測（plan.json と実行記録の intent・result・stop）・版確認（B23）から judge_finding が回帰結果と
#   理由コードを決める。書き込みは台帳の唯一の書き手 ledger.record_regressions を通す（状態 × 回帰結果の 25 セルと遷移の
#   検査。不整合があれば 1 件も書かない）
# - 解消 → 修正確認済み / 未解消・一部解消 → 未対応 / 判定不能 → 修正確認待ちのまま（理由コードつき。状態を進めない）
# - 元の根拠が成立しない疑い（finding-verifier の判断が needs_human）は判定せず「誤検知候補」として人の確認へ回す。
#   要素が 0 件の指摘は台帳へ取り込まない。受容・誤検知・修正確認済みなどに変わった指摘は対象外
# - 修正で生じた新しい指摘は判定に混ぜない（別件は audit の取り込みが introduced_by つきで扱う。本モジュールは作らない）
# - next は report render（timeout_ms は null）
#
# 判定の規則（judge_finding。上から評価。付録 D の 4・spec 5.2）
#   要素: 静的の R・V・U。動的に再現すれば先頭の要素を R にする（動的に再現しても R）
#   版確認が確認済み・申告のみのどちらでもない（確認不能・修正を含まない版・記録なし）ときは、動的の結果を使わない
#   R が 1 つ以上 → V もあれば一部解消（k/N。k は V の数）、無ければ未解消
#   R が無く U が 1 つ以上 → 判定不能（U の理由。REMATCH_FAILED など）
#   すべて V → 遮断の兆候があれば判定不能（EDGE_PRESENT。元が再現済みなら DYNAMIC_NOT_PERFORMED も）
#            有効な動的の非再現（配信元の肯定的な証拠・遮断なし・前段の WAF・CDN の申告なし・前提確認 OK）で版が確認済み
#              → 解消（確度 confirmed。確認の範囲は検証環境）
#            元が再現済み（確度 confirmed）: 版が申告のみの有効な非再現 → 解消（firm）。それ以外 → 判定不能
#              （DYNAMIC_NOT_PERFORMED と原因の理由コード。静的所見は「解消の見込み」。NSM の分子外）
#            元が静的: 解消（firm。確認の範囲は静的のみ。版確認は動的だけに効く）
#   理由コードは 6.1 の全順序（reasons.book().sort）。上流の原因が無ければ DYNAMIC_NOT_PERFORMED が先頭（LD-10）
#   Cowork（面が cowork か基点が work）の動的確認は 0.1.0 の範囲外（U12・LD-119 の (1)）。動的の計画のある実行で、B25・B26 が
#   面の関門（細目 cowork_dynamic）で送らなかった記録があるか、面の判定の記録が動的確認をしない面（probe.dynamic_allowed が偽）
#   なら、送らなかった指摘と承認の無い指摘の原因に OUT_OF_RELEASE_SCOPE を付ける（元が再現済みの指摘は判定不能のまま）。
#   動的の計画が無い実行（Cowork の B14 は計画を作らない）の原因の判定し直しにも state を渡し、同じ理由コードを載せる
#
# probe（T2-02）との受け渡し（取り決めに細部が無いもの。本モジュールで決めた欄）
# - 実行記録の intent（plan_item_id・request_id）と result（request_id・status・derived・error）、stop（reason）を読む。
#   要求ごとに最後の試行の result を使う
# - result の derived（導出値。本文を含めない）から読む欄:
#   verdict（reproduced・not_reproduced・inconclusive）・origin_evidence（真偽。配信元の応答の肯定的な証拠）・
#   precondition（null か PRECONDITION_CODES の鍵）・positive_control（真偽か null。修正前に同じ確認が陽性になる対照）・
#   version_id（文字列か null。配備の版の識別子）・edge（probe_net の {block, markers}。block は遮断の兆候、markers は
#   前段の WAF・CDN の目印）か edge_signature（真偽）・kind が withheld（他者のデータらしき応答で導出値を伏せた）
# - verdict が無い導出値（観察の値だけ）は「再現も非再現も示さない」として扱う（元が再現済みの指摘は
#   DYNAMIC_NOT_PERFORMED、元が静的の指摘は静的の再検査で判定する）。欄が欠ける・形が違うときも同じく安全側に扱う
# - 要求の derive（probe が判定に使う役割の ID。LD-55 の (1)）: 受動は規則の ID（frame_protection・csp_present・
#   cookie_secure・https_valid）、能動は reflection（XSS-REFL）・location（REDIRECT）・header_injection（HDRINJ）・
#   error_markers（ERROR）・sqli_original|sqli_true|sqli_false|sqli_original_repeat（SQLI-CMP の 4 件の組。probe の
#   SQLI_ROLES）・path_traversal:unix|windows（PATH）、版は version_id。HDRINJ と PATH の derive は probe の導出の一覧の
#   外なので、probe は確認クラスの既定の導出を使い、判定は確認クラスで決める。組で決まる判定（SQL 注入の比較）は、
#   組のすべての要求の derived に同じ verdict と precondition を入れる約束。送らなかった要求（intent が無い）は送信の
#   未実施で、理由は probe-results.json の items[].code（skip は理由の種類。実行記録の probe_results の SHA-256 と
#   照合したもの）から読む
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import re
import secrets

import probe as probe_mod
import scope as scope_common
from core import BBError, jsonio, knowledge, netpolicy, output, paths, reasons, registry, safe_io, schema, surface, window
from core import deps as deps_mod
from intel import intel_parse, lockfile
from inventory import inventory as inventory_mod
from inventory import seed as seed_mod
from ledger import fingerprint
from ledger import ledger as ledger_mod
from runlog import run_log
from scope import consent as consent_mod
from scope import plan as plan_mod
from scope import scope_guard
from tree import git_ro

STATIC_FILE = "retest-static.json"
STATIC_SCHEMA = "bb.retest-static/1"
VERSION_FILE = "retest-version.json"
VERSION_SCHEMA = "bb.retest-version/1"
DYNAMIC_REQUESTS_FILE = plan_mod.DYNAMIC_REQUESTS_FILE
DYNAMIC_REQUESTS_SCHEMA = plan_mod.DYNAMIC_REQUESTS_SCHEMA
EVENT_SELECTED = "retest_selected"  # ledger.retest_select（B22）が書く
EVENT_STATIC = "retest_static"
EVENT_VERSION = "retest_version"
EVENT_JUDGED = "retest_judged"
TMP_MAX_BYTES = 64 * 1024 * 1024

R = "R"
V = "V"
U = "U"
VERDICT_VALUES = (R, V, U)
ORIGINS = ("s", "d")
RESULTS = ("resolved", "unresolved", "partial", "indeterminate")
STATE_AFTER = {"resolved": "fixed", "unresolved": "open", "partial": "open", "indeterminate": "fix_pending"}
VERSION_VALUES = ("verified", "declared", "unverifiable")
LIKELY_RESOLVED = "likely_resolved"
DNP = "DYNAMIC_NOT_PERFORMED"

# 受動の確認の判断の規則（probe の derive。LD-55）: 指摘の観点 → (確認クラス, メソッド, 規則の ID)。表に無い観点
# （VP-CFG-04・VP-TLS-01〜04 など）は確かめる対象を特定できないので要求を作らない。知識資産の dynamic-classes.json で
# そのクラスが passive で、そのメソッドを許し、観点を扱うときだけ使う
# 表の正本は台帳（ledger.PASSIVE_RULES。台帳が受動の手掛かりを取り込む観点と同じ表を使う。LD-59 の (5)）
PASSIVE_RULES = ledger_mod.PASSIVE_RULES
VERSION_CHECK_CLASS = "VERSION"  # 版の識別子を取る要求の check_class（kind が version。plan.py が通す）
TRAVERSAL_DEPTH = 8  # パストラバーサルの確認でたどる上の階層の数
# probe の導出値の precondition → 理由コード（None は理由コードの無い前提確認の NG。動的は実施できない扱い）
PRECONDITION_CODES = {
    "baseline_unstable": "BASELINE_UNSTABLE",
    "auth_expired": "AUTH_EXPIRED",
    "no_positive_control": "NO_POSITIVE_CONTROL",
    "route_gone": None,
    "needs_state_change": "NEEDS_STATE_CHANGE",
    "unreachable": "ENV_UNREACHABLE",
}
DERIVED_VERDICTS = ("reproduced", "not_reproduced", "inconclusive")
# 遮断器の作動の停止（probe/breaker.py の TRIPPING と同じ値。他者のデータらしき応答での停止も作動に数える）
BREAKER_STOPS = ("breaker_403_429_timeout", "breaker_5xx", "breaker_latency", "breaker_edge", "other_party_data")

# 対象の走査（移動先と参照の確認）の上限。件数と読む量は取り決めの 0.3 の診断全体の上限、時間は本モジュールで決定
# （B24 は timeout を指定しない Bash で呼ばれるので、既定の 2 分より前に終える。tree_guard の 90 秒と同じ）
SEARCH_LIMITS = {"files": 20000, "bytes": 256 * 1024 * 1024, "deadline_s": 90}
SYMBOL_LINES_MAX = 64  # 囲むシンボルを確かめる候補の行（名前の出現）の上限
LINES_KEPT = 5  # 要素に残す行の範囲の数
ELEMENTS_MAX = 20  # 依存の指摘の要素（lockfile の記載）の上限
EVENT_ITEMS_MAX = 200  # 実行記録の 1 行に残す指摘の数の上限（行の大きさの上限 256 KiB に収める）
FILE_MAX_BYTES = ledger_mod.FILE_MAX_BYTES
_IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,127}")
_HEX = re.compile(r"[0-9a-f]{7,64}")
_FULL_OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_NAME = re.compile(r"[A-Za-z_$][\w$]{0,127}")
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")

# 表示の日本語
RESULT_LABELS = {"resolved": "解消", "unresolved": "未解消", "partial": "一部解消", "indeterminate": "判定不能"}
VERSION_LABELS = {"verified": "確認済み", "declared": "申告のみ（版は未検証）", "unverifiable": "確認不能"}
VERSION_DETAIL_LABELS = {
    "same": "配備の版が修正の版と同じ",
    "descendant": "配備の版が修正の版を含む",
    "not_contained": "配備の版が修正を含まない",
    "ambiguous": "短縮 SHA が曖昧",
    "shallow": "浅い clone で祖先関係を確かめられない",
    "no_identifier": "配備の版の識別子を取得できなかった",
    "inconsistent": "応答ごとに版の識別子が違う",
    "identifier_invalid": "版の識別子の形が違う",
    "unknown_object": "版の識別子が対象の git に無い",
    "not_a_tag": "版の識別子がコミットでもタグでもない",
    "uncommitted": "修正がコミットされていない",
    "no_head": "対象にコミットが無い",
    "git_error": "git の読み取りが失敗した",
    "unsafe_repository": "git が safe.directory の規則で読み取りを止めた",
    "not_repository": "対象が git の作業ツリーではない",
    "no_version_source": "環境に版の取り方の登録が無い",
    "no_dynamic": "動的確認の計画が無い（版確認は動的な再確認だけに効く）",
}
SKIP_LABELS = {
    "accepted": "受容済み（対象外）",
    "withdrawn": "誤検知（撤回）",
    "fixed": "修正確認済み",
    "open": "状態が未対応に戻った",
    "unknown": "台帳に無い",
}


class JudgeError(BBError):
    def __init__(self, message, exit_code=1):
        BBError.__init__(self, message, exit_code=exit_code)


# ---- 判定（純粋。付録 D の 4。試験は変異の関数をここに差し替える）----


def element_count_ok(elements):
    """要素が 1 つ以上あるか（0 件は台帳へ取り込まない。付録 D の 4 の 16 行）"""
    return bool(elements)


def element_verdicts(elements, effect):
    """要素ごとの R・V・U。静的の判定に、動的の再現を足す（動的に再現すれば先頭の要素を R にする）"""
    verdicts = [element.get("static") if isinstance(element, dict) and element.get("static") in VERDICT_VALUES else U for element in elements]
    if verdicts and effect["reproduced"]:
        verdicts[0] = R
    return verdicts


def combine(verdicts):
    """R が 1 つ以上 → 一部解消か未解消 / R が無く U が 1 つ以上 → 判定不能 / すべて V → None（呼び手が決める）"""
    if R in verdicts:
        return "partial" if V in verdicts else "unresolved"
    if U in verdicts:
        return "indeterminate"
    return None


def dynamic_effect(dynamic, version, origin):
    """版確認を当てた後の動的の観測 {observed, reproduced, negative（有効な非再現）, blocked, codes, range}。
    版が確認済み・申告のみのどちらでもないときは、動的の結果（再現も非再現も）を判定に使わない（静的は独立）"""
    dynamic = dynamic if isinstance(dynamic, dict) else {}
    value = (version or {}).get("value") if isinstance(version, dict) else None
    observed = dynamic.get("observed") is True
    reproduced = observed and dynamic.get("reproduced") is True
    negative = observed and dynamic.get("negative") is True and not reproduced
    blocked = observed and dynamic.get("blocked") is True
    codes = [code for code in dynamic.get("codes") or [] if isinstance(code, str)]
    if observed and value not in ("verified", "declared"):
        reproduced = False
        negative = False
        codes.append("VERSION_UNVERIFIED")
    if blocked:
        negative = False
    range_ = dynamic.get("range") if dynamic.get("range") in ("local", "staging") else None
    return {"observed": observed, "reproduced": reproduced, "negative": negative, "blocked": blocked, "codes": codes, "range": range_}


def vanished_outcome(origin, effect, version):
    """すべての要素が V のときの (結果, 解消の確度, 理由コード, 確認の範囲, 静的所見)"""
    value = (version or {}).get("value") if isinstance(version, dict) else None
    if effect["blocked"]:
        codes = list(effect["codes"]) + ([DNP] if origin == "d" else [])
        return "indeterminate", None, codes, "static_only", LIKELY_RESOLVED if origin == "d" else None
    if effect["negative"] and value == "verified" and effect["range"]:
        return "resolved", "confirmed", [], effect["range"], None
    if origin == "d":
        if effect["negative"] and value == "declared" and effect["range"]:
            return "resolved", "firm", [], effect["range"], None
        return "indeterminate", None, list(effect["codes"]) + [DNP], "static_only", LIKELY_RESOLVED
    return "resolved", "firm", [], "static_only", None


def _sorted_codes(codes):
    return reasons.book().sort([code for code in codes if isinstance(code, str)])


def judge_finding(obs):
    """1 件の判定。obs: {origin（s・d）, elements: [{static, codes}], dynamic, version, suspect}。
    戻り値の decision: judged（回帰結果あり）・rejected（要素 0 件）・candidate（誤検知候補。判定しない）"""
    if obs.get("suspect"):
        return {"decision": "candidate"}
    elements = obs.get("elements") if isinstance(obs.get("elements"), list) else []
    if not element_count_ok(elements):
        return {"decision": "rejected", "why": "no_elements"}
    origin = "d" if obs.get("origin") == "d" else "s"
    version = obs.get("version") if isinstance(obs.get("version"), dict) else {}
    effect = dynamic_effect(obs.get("dynamic"), version, origin)
    verdicts = element_verdicts(elements, effect)
    result = combine(verdicts)
    notes = []
    static_first = elements[0].get("static") if elements and isinstance(elements[0], dict) else None
    if effect["reproduced"] and static_first in (V, U):
        notes.append("static_dynamic_mismatch")
    if effect["negative"] and static_first == R:
        notes.append("dynamic_not_reproduced")
    confidence = None
    static_outlook = None
    if result is None:
        result, confidence, codes, range_, static_outlook = vanished_outcome(origin, effect, version)
    else:
        codes = []
        for element, verdict in zip(elements, verdicts):
            if verdict == U:
                codes.extend((element.get("codes") if isinstance(element, dict) else None) or ["REMATCH_FAILED"])
        range_ = effect["range"] if (effect["reproduced"] or effect["negative"]) and effect["range"] else "static_only"
    if result == "indeterminate" and not codes:
        codes = [DNP] if origin == "d" else ["REMATCH_FAILED"]
    used_dynamic = range_ in ("local", "staging")
    value = version.get("value") if version.get("value") in VERSION_VALUES else None
    if used_dynamic:
        version_check = value
    elif origin == "d" and effect["observed"] and value != "verified" and value != "declared":
        version_check = "unverifiable"
    else:
        version_check = None
    return {
        "decision": "judged",
        "result": result,
        "state": STATE_AFTER[result],
        "k": verdicts.count(V),
        "n": len(verdicts),
        "codes": _sorted_codes(codes),
        "confidence": confidence,
        "static_outlook": static_outlook,
        "range": range_,
        "version_check": version_check,
        "raise": {"level": "confirmed", "reason": "dynamic_reproduced"} if effect["reproduced"] else None,
        "notes": notes,
        "verdicts": verdicts,
    }


def regression_record(outcome, now, run_id):
    """judge_finding の結果から台帳の last_regression（5.6）"""
    return {
        "result": outcome["result"],
        "k": outcome["k"],
        "n": outcome["n"],
        "at": now,
        "run_id": run_id,
        "version_check": outcome["version_check"],
        "range": outcome["range"],
        "reasons": list(outcome["codes"]),
        "confidence": outcome["confidence"],
        "static_outlook": outcome["static_outlook"],
    }


# ---- 動的の観測（純粋。probe の導出値から）----


def _true(value):
    return value is True


def _edge_block(data):
    """遮断の兆候（遮断の署名に当たった）。導出値の edge.block（probe_net）か edge_signature"""
    edge = data.get("edge") if isinstance(data.get("edge"), dict) else {}
    return _true(data.get("edge_signature")) or bool(edge.get("block"))


def _edge_markers(data):
    """前段の WAF・CDN の目印（遮断ではない。非再現を修正の証拠にしない）。導出値の edge.markers"""
    edge = data.get("edge") if isinstance(data.get("edge"), dict) else {}
    return bool(edge.get("markers"))


def classify_dynamic(origin, rows, edge_declared, stops, env_class):
    """1 件の指摘の probe の結果（rows: [{result か None}]）から動的の観測。
    非再現を修正の証拠にするのは、結果がそろい、どれも配信元の肯定的な証拠があり、遮断の署名が無く、前提確認が OK で、
    修正前に陽性になる対照（元が再現済みか、導出値の positive_control）があり、前段の WAF・CDN の申告が無いときだけ"""
    codes = []
    blocked = "breaker_edge" in stops
    tripped = any(stop in BREAKER_STOPS for stop in stops)
    if blocked:
        codes.extend(["EDGE_PRESENT", "BREAKER_TRIPPED"])
    elif tripped:
        codes.append("BREAKER_TRIPPED")
    results = [row for row in rows if isinstance(row, dict)]
    missing = len(rows) - len(results)
    derived = []
    errors = 0
    underived = 0
    for result in results:
        if result.get("error") or result.get("status") is None:
            errors += 1
            continue
        data = result.get("derived") if isinstance(result.get("derived"), dict) else None
        if data is None:
            underived += 1
            continue
        derived.append(data)
    reproduced = any(data.get("verdict") == "reproduced" and not _edge_block(data) for data in derived)
    if any(_edge_block(data) for data in derived):
        blocked = True
        codes.append("EDGE_PRESENT")
    marked = any(_edge_markers(data) for data in derived)
    if marked and not blocked:
        codes.append("EDGE_PRESENT")
    withheld = any(data.get("kind") == "withheld" or isinstance(data.get("other_party"), dict) for data in derived)
    if results and errors == len(results) and not reproduced:
        codes.append("ENV_UNREACHABLE")
    # 結果不明（intent だけ）・送信の誤り・導出値なし・遮断器の作動・遮断の目印・他者のデータらしき応答（導出値を伏せた）が
    # あれば、非再現を修正の証拠にしない
    negative = bool(derived) and not (missing or errors or underived or reproduced or blocked or tripped or marked or withheld)
    for data in derived:
        if data.get("verdict") != "not_reproduced":
            negative = False
            if data.get("verdict") not in DERIVED_VERDICTS:
                continue
        if not _true(data.get("origin_evidence")):
            negative = False
        precondition = data.get("precondition")
        if precondition is not None:
            negative = False
            code = PRECONDITION_CODES.get(precondition) if isinstance(precondition, str) else None
            if code:
                codes.append(code)
    if negative and origin != "d" and not all(_true(data.get("positive_control")) for data in derived):
        negative = False
        codes.append("NO_POSITIVE_CONTROL")
    if negative and edge_declared:
        negative = False
        codes.append("EDGE_PRESENT")
    return {
        "observed": True,
        "reproduced": reproduced,
        "negative": negative,
        "blocked": blocked,
        "codes": codes,
        "range": env_class if env_class in ("local", "staging") else None,
    }


# ---- 版確認（git_ro の呼び出し表だけ）----


def blob_oid(data, length):
    """git の blob の識別子（40 桁は SHA-1、64 桁は SHA-256）"""
    header = ("blob %d\0" % len(data)).encode("ascii")
    algorithm = hashlib.sha256 if length == 64 else hashlib.sha1
    return algorithm(header + data).hexdigest()


def _git(call_id, params, target, deps):
    try:
        return git_ro.run(call_id, params, cwd=target, deps=deps)
    except ValueError:
        return None


def _git_failure(result):
    if result is None:
        return "identifier_invalid"
    if result.kind == git_ro.UNSAFE_REPOSITORY:
        return "unsafe_repository"
    if result.kind == git_ro.NOT_REPOSITORY:
        return "not_repository"
    return "git_error"


def uncommitted(target, rels, deps):
    """再確認する指摘のファイルに、索引（ls-files -s）と違う作業ツリーの内容があるか。(真偽か None, 細目)。
    改行の CRLF と LF の違い（core.autocrlf）は同じとみなす。読めない・git の失敗は None（確かめられない）"""
    rels = sorted(set(rel for rel in rels if isinstance(rel, str)))
    if not rels:
        return False, None
    result = _git("index_entries", (), target, deps)
    if result is None or not result.ok:
        return None, _git_failure(result)
    try:
        entries = git_ro.parse_index_entries(result.out)
    except ValueError:
        return None, "git_error"
    index = dict((path, oid) for _mode, oid, stage, path in entries if stage == 0)
    for rel in rels:
        oid = index.get(rel)
        try:
            data = safe_io.read_bytes(os.path.join(target, *rel.split("/")), base=target, max_bytes=FILE_MAX_BYTES, missing_ok=True)
        except safe_io.SafeIOError:
            return None, "git_error"
        if oid is None:
            if data is not None:
                return True, "uncommitted"
            continue
        if data is None:
            return True, "uncommitted"
        if oid not in (blob_oid(data, len(oid)), blob_oid(data.replace(b"\r\n", b"\n"), len(oid))):
            return True, "uncommitted"
    return False, None


def resolve_identifier(target, identifier, deps):
    """配備の版の識別子をコミットに解く。(コミットの識別子か None, 細目)。16 進は 7 桁以上で一意のものだけ、
    それ以外はタグ（refs/tags/）だけを受ける（ブランチの名前は版を指さないので受けない）"""
    if not isinstance(identifier, str) or not _IDENT.fullmatch(identifier):
        return None, "identifier_invalid"
    if re.fullmatch(r"[0-9a-f]+", identifier):
        if not _HEX.fullmatch(identifier):
            return None, "identifier_invalid"
        if not _FULL_OID.fullmatch(identifier):
            listed = _git("disambiguate", (identifier,), target, deps)
            if listed is None or not listed.ok:
                return None, _git_failure(listed)
            candidates = [line.strip() for line in listed.out.split("\n") if line.strip()]
            if len(candidates) > 1:
                return None, "ambiguous"
            if not candidates:
                return None, "unknown_object"
        rev = identifier
    else:
        rev = "refs/tags/" + identifier
    result = _git("rev_commit", (rev,), target, deps)
    if result is None:
        return None, "identifier_invalid"
    if not result.ok:
        return None, _git_failure(result)
    if result.code != 0:
        if "ambiguous" in (result.err or ""):
            return None, "ambiguous"
        return None, "unknown_object" if rev == identifier else "not_a_tag"
    commit = result.out.strip().split("\n")[-1].strip() if result.out.strip() else ""
    if not _FULL_OID.fullmatch(commit):
        return None, "git_error"
    return commit, None


def version_decision(target, identifiers, version_source, dynamic_present, fix_paths, deps):
    """版確認（SC-20・AC-15）。{value（verified・declared・unverifiable か None）, detail, identifier, head, resolved, shallow}"""
    out = {"value": None, "detail": None, "identifier": None, "head": None, "resolved": None, "shallow": None}
    if not dynamic_present:
        out["detail"] = "no_dynamic"
        return out
    if not isinstance(version_source, dict):
        out.update(value="declared", detail="no_version_source")
        return out
    values = sorted(set(item for item in identifiers if isinstance(item, str) and item))
    if not values:
        out.update(value="unverifiable", detail="no_identifier")
        return out
    if len(values) > 1:
        out.update(value="unverifiable", detail="inconsistent")
        return out
    identifier = values[0]
    out["identifier"] = identifier if _IDENT.fullmatch(identifier) else None

    def unverifiable(detail):
        out.update(value="unverifiable", detail=detail)
        return out

    head = _git("head", (), target, deps)
    if head is None or not head.ok:
        return unverifiable(_git_failure(head))
    head_oid = head.out.strip()
    if head.code != 0 or not _FULL_OID.fullmatch(head_oid):
        return unverifiable("no_head")
    out["head"] = head_oid
    resolved, problem = resolve_identifier(target, identifier, deps)
    if resolved is None:
        return unverifiable(problem)
    out["resolved"] = resolved
    if resolved == head_oid:
        detail = "same"
    else:
        shallow = _git("is_shallow", (), target, deps)
        if shallow is None or not shallow.ok or shallow.out.strip() not in ("true", "false"):
            return unverifiable(_git_failure(shallow))
        out["shallow"] = shallow.out.strip() == "true"
        if out["shallow"]:
            return unverifiable("shallow")
        relation = _git("is_ancestor", (head_oid, resolved), target, deps)
        if relation is None or not relation.ok:
            return unverifiable(_git_failure(relation))
        if relation.code != 0:
            return unverifiable("not_contained")
        detail = "descendant"
    changed, problem = uncommitted(target, fix_paths, deps)
    if changed is None:
        return unverifiable(problem)
    if changed:
        return unverifiable("uncommitted")
    out.update(value="verified", detail=detail)
    return out


# ---- 対象の読み取りと走査（静的の再検査）----


class _Session(object):
    """B24 の 1 回の再検査の文脈（読み取りの写し・seed の表・対象のファイルの一覧・規則と名前ごとの候補を 1 回だけ作る）。
    走査で読む量と時間の上限は 1 回の B24 で共有する（超えたら、その後の走査はすべて「終えていない」）"""

    def __init__(self, deps, ctx, limits=None):
        self.deps = deps
        self.ctx = ctx
        self.limits = dict(SEARCH_LIMITS)
        self.limits.update(limits or {})
        self.cache = {}
        self._ruleset = None
        self._ruleset_failed = False
        self._files = None
        self._rule_hits = {}
        self._name_hits = {}
        self._intel = None
        self.files_complete = True
        self.search_incomplete = 0
        self.read_total = 0
        self.started = deps.monotonic() if callable(getattr(deps, "monotonic", None)) else None

    def read(self, rel):
        return ledger_mod.read_target_text(self.ctx, rel, self.cache)

    def intel_packages(self):
        """この実行の依存の照会（B19）の結果（作業フォルダの tmp/intel-results.json）。(エコシステム, 名前, 版) → 記録。
        無い・読めない・形が違うときは空（照会し直した結果が無いものとして扱う）"""
        if self._intel is None:
            table = {}
            run_id = self.ctx.run_id
            try:
                doc = safe_io.read_json(
                    os.path.join(paths.tmp_dir(self.deps, run_id), ledger_mod.INTEL_RESULTS_FILE),
                    base=paths.work_dir(self.deps, run_id),
                    max_bytes=ledger_mod.INTEL_MAX_BYTES,
                    missing_ok=True,
                )
            except (jsonio.JsonError, safe_io.SafeIOError):
                doc = None
            if isinstance(doc, dict) and doc.get("schema") == ledger_mod.INTEL_RESULTS_SCHEMA:
                for package in doc.get("packages") or []:
                    if isinstance(package, dict) and isinstance(package.get("name"), str):
                        key = (package.get("ecosystem"), _package_key(package.get("ecosystem"), package["name"]), package.get("version"))
                        table[key] = package
            self._intel = table
        return self._intel

    def read_other(self, rel):
        """走査のための読み取り（写しを残さない）。上限を超えたら (None, "limit")"""
        if self.read_total > self.limits["bytes"] or self._expired():
            return None, "limit"
        text, why = ledger_mod.read_target_text(self.ctx, rel)
        if text is not None:
            self.read_total += len(text)
        return text, why

    def _scan(self, key, store, wanted, matcher):
        """files のうち wanted(rel) のファイルで matcher(rel, text) が真のものの並び。(並び, 走査を終えたか)"""
        if key in store:
            return store[key]
        files = self.files()
        found = []
        complete = self.files_complete
        if complete:
            for rel in files:
                if not wanted(rel):
                    continue
                text, why = self.read_other(rel)
                if why == "limit":
                    complete = False
                    break
                if text is not None and matcher(rel, text):
                    found.append(rel)
        store[key] = (found, complete)
        return store[key]

    def rule_hits(self, rule):
        """seed の規則 rule が当たるファイルの相対パス（規則ごとに 1 回だけ走査する）"""
        ruleset = self.ruleset()
        if ruleset is None or rule not in ruleset.by_id:
            return [], False
        return self._scan(
            rule,
            self._rule_hits,
            lambda rel: _rule_applies(ruleset, rule, rel),
            lambda rel, text: bool(ruleset.scan_text(rel, text, ruleset.language_of(rel), only=[rule])["hits"]),
        )

    def name_hits(self, name, family):
        """名前 name が語として出る、同じ言語の系統（family）のファイルの相対パス"""
        if family is None or not _NAME.fullmatch(name or ""):
            return [], False
        pattern = _word(name)
        return self._scan(
            (name, family),
            self._name_hits,
            lambda rel: _family(fingerprint.language_of(rel)) == family,
            lambda rel, text: pattern.search(text) is not None,
        )

    def ruleset(self):
        if self._ruleset is None and not self._ruleset_failed:
            try:
                self._ruleset = seed_mod.RuleSet()
            except BBError:
                self._ruleset_failed = True
        return self._ruleset

    def _expired(self):
        if self.started is None:
            return False
        return self.deps.monotonic() - self.started > self.limits["deadline_s"]

    def files(self):
        """対象の通常のファイルの相対パス（リンク・junction を辿らない。生成物と依存のフォルダと .claude/.local は降りない）"""
        if self._files is not None:
            return self._files
        found = []
        stack = [""]
        root = self.ctx.target_realpath
        while stack:
            rel = stack.pop()
            folder = os.path.join(root, *rel.split("/")) if rel else root
            for name in safe_io.listdir(folder):
                child_rel = name if not rel else rel + "/" + name
                child = os.path.join(folder, name)
                if safe_io.is_link_like(child):
                    continue
                if safe_io.is_dir_nofollow(child):
                    lname = name.lower()
                    if lname in inventory_mod.SKIP_DIRS or (lname == ".local" and rel.split("/")[-1].lower() == ".claude"):
                        continue
                    stack.append(child_rel)
                elif safe_io.is_file_nofollow(child):
                    if len(found) >= self.limits["files"]:
                        self.files_complete = False
                        self._files = sorted(found)
                        return self._files
                    found.append(child_rel)
            if self._expired():
                self.files_complete = False
                break
        self._files = sorted(found)
        return self._files


def _family(language):
    return {"typescript": "javascript", "vue": "javascript"}.get(language, language)


def _word(name):
    return re.compile(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])")


def _in_scope(found, symbol):
    """囲むシンボル found が指摘のシンボル symbol の範囲か（入れ子の宣言を含む。空のシンボルは最上位だけ）"""
    if not symbol:
        return found == ""
    return found == symbol or found.startswith(symbol + ".")


class _Text(object):
    """1 ファイルの本文の字句と行の索引（囲むシンボルを何度も引くときに 1 回だけ作る）"""

    def __init__(self, text, language):
        self.text = text
        self.language = language
        self._tokens = None
        self.index = fingerprint.LineIndex(text)

    def symbol_at(self, line):
        """line 行を囲むシンボル（seed の外の言語は常に空。行が範囲の外なら None）"""
        if line < 1 or line > self.index.count:
            return None
        if self.language not in fingerprint.SEED_LANGUAGES:
            return ""
        if self._tokens is None:
            self._tokens = fingerprint.lex(self.text, self.language)
        return fingerprint.enclosing_symbol(self.text, line, self.language, tokens=self._tokens, index=self.index)

    def symbol_exists(self, symbol, extra_lines=()):
        """symbol（かその入れ子）に囲まれる行があるか。名前が出る行とその後ろ 2 行、extra_lines を候補にする"""
        name = symbol.rsplit(".", 1)[-1]
        candidates = set(line for line in extra_lines if isinstance(line, int) and not isinstance(line, bool))
        count = 0
        for match in _word(name).finditer(self.text):
            line = self.index.line_of(match.start())
            candidates.update((line, line + 1, line + 2))
            count += 1
            if count >= SYMBOL_LINES_MAX:
                break
        for line in sorted(candidates):
            found = self.symbol_at(line)
            if found is not None and _in_scope(found, symbol):
                return True
        return False


def _element(path, verdict, basis, code=None, lines=None, kind="quote"):
    element = {"kind": kind, "path": path, "static": verdict, "basis": basis, "codes": [code] if code else [], "lines": []}
    for start, end in (lines or [])[:LINES_KEPT]:
        element["lines"].append([start, end])
    return element


_DECODE_CODES = ("binary", "undecodable", "too_large")


def _read_code(why):
    return "UNSUPPORTED_FORMAT" if why in _DECODE_CODES else "REMATCH_FAILED"


def _seed_lines(session, rel, text, rule):
    """seed の規則 rule を本文に当て直した一致の行（規則が無ければ []・規則が知識資産に無ければ None）"""
    if rule is None:
        return []
    ruleset = session.ruleset()
    if ruleset is None or rule not in ruleset.by_id:
        return None
    language = ruleset.language_of(rel)
    scanned = ruleset.scan_text(rel, text, language, only=[rule])
    return sorted(set(hit["line"] for hit in scanned["hits"]))


def _quote_element(session, finding):
    detection = finding.get("detection") or {}
    condition = detection.get("condition") or {}
    raw_path = condition.get("path") or (finding.get("location") or {}).get("path")
    try:
        rel = fingerprint.normalize_path(raw_path)
    except ValueError:
        return _element(None, U, "path_invalid", "REMATCH_FAILED")
    digest = condition.get("digest")
    count = condition.get("tokens")
    first = condition.get("first") if isinstance(condition.get("first"), str) else None
    if not schema.matches(schema.SHA256, digest) or isinstance(count, bool) or not isinstance(count, int) or count < 1:
        return _element(rel, U, "condition_missing", "REMATCH_FAILED")
    language = condition.get("language") if condition.get("language") in fingerprint.SEED_LANGUAGES else fingerprint.language_of(rel)
    symbol = (detection.get("location") or {}).get("symbol") or ""
    if not isinstance(symbol, str):
        symbol = ""
    rule = condition.get("seed") if isinstance(condition.get("seed"), str) else None
    region = (detection.get("location") or {}).get("line_start"), (detection.get("location") or {}).get("line_end")
    text, why = session.read(rel)
    if text is None:
        if why == "missing":
            return _missing_file(session, rel, language, symbol, rule, digest, count, first)
        return _element(rel, U, "unreadable_" + str(why), _read_code(why))
    hits = fingerprint.find_normalized(text, digest, count, language, first)
    if hits:
        return _element(rel, R, "same_excerpt", lines=hits)
    seed_lines = _seed_lines(session, rel, text, rule)
    if seed_lines is None:
        return _element(rel, U, "rule_unknown", "REMATCH_FAILED")
    view = _Text(text, language)
    in_scope = []
    for line in seed_lines:
        found = view.symbol_at(line)
        if found is not None and _in_scope(found, symbol):
            in_scope.append((line, line))
    if in_scope:
        return _element(rel, R, "seed_rematch", lines=in_scope)
    name = symbol.rsplit(".", 1)[-1] if symbol else None
    extra = [line for line in region if isinstance(line, int) and not isinstance(line, bool)]
    if not symbol or view.symbol_exists(symbol, extra):
        # 位置（ファイルと囲むシンボル）を特定できた。ほかのファイルへ同じ抜粋のまま移っていなければ V
        return _located(session, rel, language, name, rule, digest, count, first)
    if not _NAME.fullmatch(name) or _word(name).search(text) or seed_lines:
        # シンボルが消え、名前の参照か同じ規則の一致が同じファイルに残る（改名か大幅な変更）
        return _element(rel, U, "symbol_changed", "REMATCH_FAILED")
    return _deleted(session, rel, language, name, rule, digest, count, first)


def _missing_file(session, rel, language, symbol, rule, digest, count, first):
    """ファイルが無くなった指摘: 参照 0 件（シンボルの名前か、シンボルの無い指摘は同じ seed の一致）を確かめたときだけ V"""
    if symbol:
        name = symbol.rsplit(".", 1)[-1]
        if not _NAME.fullmatch(name):
            return _element(rel, U, "file_removed_unmatched", "REMATCH_FAILED")
        return _deleted(session, rel, language, name, rule, digest, count, first)
    if rule is None:
        return _element(rel, U, "file_removed_no_key", "REMATCH_FAILED")
    ruleset = session.ruleset()
    if ruleset is None or rule not in ruleset.by_id:
        return _element(rel, U, "rule_unknown", "REMATCH_FAILED")
    return _deleted(session, rel, language, None, rule, digest, count, first)


def _rule_applies(ruleset, rule, rel):
    """seed の規則が rel のファイルに当たる種類か（言語の seed は言語、ファイルの seed は globs）"""
    item = ruleset.by_id.get(rule)
    if item is None:
        return False
    if item.globset is not None:
        return item.globset.match(rel)
    return item in ruleset.language_rules(ruleset.language_of(rel))


def _elsewhere(session, rel, language, name, rule, digest, count, first):
    """ほかのファイルの候補（名前 name が出る同じ言語の系統のファイル・同じ seed の規則 rule が当たるファイル）を調べる。
    戻り値 (同じ抜粋が見つかった移動先の要素か None, 走査を終えたか, 名前の候補, 規則の候補)"""
    by_name = []
    by_rule = []
    if name is not None:
        by_name, complete = session.name_hits(name, _family(language))
        if not complete:
            return None, False, [], []
    if rule is not None:
        by_rule, complete = session.rule_hits(rule)
        if not complete:
            return None, False, [], []
    by_name = [other for other in by_name if other != rel]
    by_rule = [other for other in by_rule if other != rel]
    for other in sorted(set(by_name + by_rule)):
        text, why = session.read_other(other)
        if why == "limit":
            return None, False, [], []
        if text is None:
            continue
        moved = fingerprint.find_normalized(text, digest, count, fingerprint.language_of(other), first)
        if moved:
            return _element(other, R, "moved", lines=moved), True, by_name, by_rule
    return None, True, by_name, by_rule


def _incomplete(session, rel):
    session.search_incomplete += 1
    return _element(rel, U, "search_incomplete", "REMATCH_FAILED")


def _located(session, rel, language, name, rule, digest, count, first):
    """位置を特定でき、その位置では検出条件が当たらない指摘: ほかのファイルへ同じ抜粋のまま移っていれば R、
    移っていないことを確かめられれば V、走査が上限で止まったら U。規則も名前も無い指摘は同じファイルの中だけで照合する"""
    if name is None and rule is None:
        return _element(rel, V, "condition_absent")
    moved, complete, _by_name, _by_rule = _elsewhere(session, rel, language, name, rule, digest, count, first)
    if moved is not None:
        return moved
    if not complete:
        return _incomplete(session, rel)
    return _element(rel, V, "condition_absent")


def _deleted(session, rel, language, name, rule, digest, count, first):
    """シンボルかファイルが消えた指摘: 同じ抜粋の移動先があれば R、参照が残れば U（改名や大幅な変更で照合できない）、
    参照 0 件を確かめられれば V（削除）。参照に数えるのは、シンボルの指摘は名前の出現、シンボルの無い指摘は同じ規則の一致
    （シンボルの指摘で同じ規則がほかのファイルに当たるのは別の指摘なので、移動先の探索にだけ使う）"""
    moved, complete, by_name, by_rule = _elsewhere(session, rel, language, name, rule, digest, count, first)
    if moved is not None:
        return moved
    if not complete:
        return _incomplete(session, rel)
    if (by_name if name is not None else by_rule):
        return _element(rel, U, "referenced_elsewhere", "REMATCH_FAILED")
    return _element(rel, V, "deleted_no_reference")


_LOCK_PARSERS = {
    lockfile.FORMAT_REQUIREMENTS: lockfile.parse_requirements,
    lockfile.FORMAT_NPM: lockfile.parse_package_lock,
    lockfile.FORMAT_PNPM: lockfile.parse_pnpm_lock,
}


def _package_key(ecosystem, name):
    if not isinstance(name, str):
        return None
    return intel_parse.pypi_normalize(name) if ecosystem == intel_parse.ECOSYSTEM_PYPI else name


def _advisory_elements(session, finding):
    condition = ((finding.get("detection") or {}).get("condition")) or {}
    rel = lockfile.normalize_relpath(condition.get("path"))
    ecosystem = condition.get("ecosystem")
    name = condition.get("name")
    version = condition.get("version")
    if rel is None or not all(isinstance(value, str) and value for value in (ecosystem, name, version)):
        return [_element(rel, U, "condition_missing", "REMATCH_FAILED", kind="advisory")]
    kind, _format_name = lockfile.classify(rel)
    parser = _LOCK_PARSERS.get(kind)
    if parser is None:
        return [_element(rel, U, "lockfile_format", "UNSUPPORTED_FORMAT", kind="advisory")]
    target = session.ctx.target_realpath
    try:
        data = safe_io.read_bytes(os.path.join(target, *rel.split("/")), base=target, max_bytes=lockfile.LOCKFILE_MAX_BYTES)
    except safe_io.SafeIOError as exc:
        if exc.kind == "missing":
            return [_element(rel, U, "lockfile_missing", "REMATCH_FAILED", kind="advisory")]
        return [_element(rel, U, "unreadable_" + exc.kind, _read_code(exc.kind), kind="advisory")]
    try:
        parsed = parser(lockfile.decode_text(data), rel)
    except lockfile.FormatError:
        return [_element(rel, U, "lockfile_unreadable", "UNSUPPORTED_FORMAT", kind="advisory")]
    wanted = _package_key(ecosystem, name)
    entries = [
        entry
        for entry in list(parsed.get("candidates") or []) + list(parsed.get("excluded") or [])
        if isinstance(entry, dict) and entry.get("ecosystem") == ecosystem and _package_key(ecosystem, entry.get("name")) == wanted
    ]
    if not entries:
        return [_element(rel, V, "package_removed", kind="advisory")]
    source = finding.get("source") if isinstance(finding.get("source"), dict) else {}
    ids = set([condition.get("advisory_id"), source.get("advisory_id")] + list(source.get("aliases") or []))
    ids.discard(None)
    elements = []
    for entry in sorted(entries, key=lambda item: (item.get("line") or 0, str(item.get("version")))):
        line = entry.get("line") if isinstance(entry.get("line"), int) and not isinstance(entry.get("line"), bool) else None
        lines = [(line, line)] if line else []
        if entry.get("version") == version:
            elements.append(_element(rel, R, "vulnerable_version_remains", lines=lines, kind="advisory"))
        else:
            verdict, basis, code = _requery(session, ecosystem, entry, ids)
            elements.append(_element(rel, verdict, basis, code, lines=lines, kind="advisory"))
        if len(elements) >= ELEMENTS_MAX:
            break
    return elements


# out_of_release_scope: B19 が Cowork の顧客の資産で照会しなかった依存（intel/intel_net.py の RELEASE_SCOPE_STATUS。LD-119 の (3)）
_LOOKUP_CODES = {"failed": "LOOKUP_FAILED", "partial": "LOOKUP_FAILED", "not_approved": "NOT_APPROVED", "invalid": "UNSUPPORTED_FORMAT",
                 "out_of_release_scope": "OUT_OF_RELEASE_SCOPE"}


def _requery(session, ecosystem, entry, ids):
    """版が変わった依存の記載の判定（同じ retest の実行の依存の照会〔B19〕の新しい結果で決める）。(R・V・U, 根拠, 理由コード)。
    照会の結果が無ければ U（REMATCH_FAILED。新しい版が助言の範囲の外か分からない）"""
    package = session.intel_packages().get((ecosystem, _package_key(ecosystem, entry.get("name")), entry.get("version")))
    if package is None:
        return U, "version_changed", "REMATCH_FAILED"
    for advisory in package.get("advisories") or []:
        if not isinstance(advisory, dict):
            continue
        names = set([advisory.get("advisory_id")] + [alias for alias in advisory.get("aliases") or [] if isinstance(alias, str)])
        if names & ids:
            return R, "advisory_still_applies", None
    if package.get("status") == "ok":
        return V, "advisory_not_applicable", None
    return U, "requery_" + str(package.get("status")), _LOOKUP_CODES.get(package.get("status"), "LOOKUP_FAILED")


def recheck_finding(session, finding):
    """1 件の指摘の要素の並び（検出条件の種類が分からなければ空。空は B27 が台帳へ取り込まない）"""
    condition = ((finding.get("detection") or {}).get("condition")) or {}
    kind = condition.get("kind")
    if kind == "quote":
        return [_quote_element(session, finding)]
    if kind == "advisory":
        return _advisory_elements(session, finding)
    return []


# ---- 動的な再確認の要求（B24 が書き、scope/plan.py が読む）----


def _dynamic_classes():
    """{クラスの ID: {mode, methods, viewpoints, static_only}}（読めなければ空。要求を作らない側に倒す）"""
    try:
        doc = knowledge.load("dynamic-classes")
    except BBError:
        return {}
    table = {}
    for item in knowledge.items("dynamic-classes", doc):
        class_id = knowledge.field("dynamic-classes", item, "class_id")
        if not isinstance(class_id, str):
            continue
        table[class_id] = {
            "mode": knowledge.field("dynamic-classes", item, "kind"),
            "methods": knowledge.field("dynamic-classes", item, "method") or [],
            "viewpoints": [value for value in item.get("viewpoints") or [] if isinstance(value, str)],
            "static_only": bool(knowledge.field("dynamic-classes", item, "static_only")),
        }
    return table


def choose_env(scope_doc, today):
    """動的な再確認に使う環境（LD-58 の (3)）。retest の B07 が環境の登録（step=env）を求める条件と食い違わせないため、
    判定は scope_guard.retest_env の 1 か所だけ: 回答の期限（answers_valid_until）が切れた環境は選ばず（期限切れの後の
    再登録は環境を足すだけなので、古い環境を選ぶと NO_ENV になる）、期限内の最新の登録。区分では絞らない（本番相当は
    計画の段で PROD_UNSUPPORTED）。期限内が無ければ None"""
    return scope_guard.retest_env(scope_doc, today)


def _pct(text):
    """百分率符号化（ASCII の英数字と -._~ のほかはすべて UTF-8 の %XX にする）"""
    out = []
    for byte in text.encode("utf-8"):
        ch = chr(byte)
        out.append(ch if ch.isascii() and (ch.isalnum() or ch in "-._~") else "%%%02X" % byte)
    return "".join(out)


def join_url(base, route, param=None, value=None):
    """環境の base_url の経路の後ろに route（/ から始まる相対）を足し、param があれば ?param=値（値は符号化）を付けた URL。
    base_url を読めなければ None"""
    try:
        target = netpolicy.parse_url(base)
    except netpolicy.UrlRejected:
        return None
    query = "%s=%s" % (param, _pct(value)) if param is not None else ""
    return netpolicy.build_url(target.scheme, target.host, target.host_kind, target.port, target.path.rstrip("/") + route, query)


def request_token(nonce, finding_id, class_id):
    """送る値の目印の素（実行の nonce・指摘・クラスから決める 16 桁の 16 進）"""
    return jsonio.sha256_hex("bb.active/1|%s|%s|%s" % (nonce, finding_id, class_id))[:16]


def active_values(class_id, token):
    """能動の確認で送る値（LD-54 の (3)）。[(derive, 値)]。値は token だけから決まり、モデルが値を書く経路は無い。
    IPA の検査文字列は使わない。derive は probe が判定に使う役割の ID（probe と合わせた値）"""
    marker = "bb" + token
    if class_id == "DYN-A-XSS-REFL":
        return [("reflection", marker + "<\"'>")]
    if class_id == "DYN-A-REDIRECT":
        return [("location", "https://%s.invalid/" % marker)]
    if class_id == "DYN-A-HDRINJ":
        return [("header_injection", "%s\r\nX-BB-Probe: %s" % (marker, marker))]
    if class_id == "DYN-A-ERROR":
        return [("error_markers", marker + "x")]
    if class_id == "DYN-A-SQLI-CMP":
        # 役割の名前は probe の SQLI_ROLES と同じ（probe が 4 件を組にして比べる）
        left = 11 + int(token[:4], 16) % 80
        right = left + 1 + int(token[4:6], 16) % 7
        return [
            ("sqli_original", "1"),
            ("sqli_true", "1 AND %d=%d" % (left, left)),
            ("sqli_false", "1 AND %d=%d" % (left, right)),
            ("sqli_original_repeat", "1"),
        ]
    if class_id == "DYN-A-PATH":
        up = "../" * TRAVERSAL_DEPTH
        return [("path_traversal:unix", up + "etc/passwd"), ("path_traversal:windows", up + "windows/win.ini")]
    return []


def _request(finding_id, method, url, check_class, derive, route, param, kind="check", hint_run_id=None, observe_name=None):
    """要求の 1 件（bb.dynamic-requests/1 の requests[]）。hint_run_id は手掛かりを記録した監査の run_id（承認画面の
    「参照系の確認は監査の時点〈run_id〉のコード」。LD-59 の (1)）、observe_name は受動の確認で観察する名前
    （DYN-P-COOKIE の Cookie の名前。probe はその名前の Cookie だけを見る。LD-59 の (2)）"""
    return {
        "kind": kind,
        "finding_id": finding_id,
        "method": method,
        "url": url,
        "check_class": check_class,
        "derive": derive,
        "route": route,
        "param": param,
        "hint_run_id": hint_run_id,
        "observe_name": observe_name,
    }


def _class_usable(classes, class_id, method):
    item = classes.get(class_id)
    return item is not None and not item["static_only"] and method in item["methods"]


def passive_requests(finding, env, classes, nonce):
    """受動の確認（環境の base_urls[0] の応答の観察。値を送らない）。観点の判断の規則が PASSIVE_RULES にあり、規則と
    同じクラスの受動の dynamic_hint（台帳が形を確かめたもの）で経路を明示した指摘だけ（LD-59 の (2)。手掛かりの無い
    指摘で根の経路 / に戻って観察しない）。メソッドは規則のもの（hint の method は使わない）。DYN-P-COOKIE は hint の
    param（Cookie の名前）を observe_name に入れる。DYN-P-TLS は https の環境だけ"""
    viewpoint_id = ((finding.get("class") or {}).get("viewpoint_id")) or ""
    rule = PASSIVE_RULES.get(viewpoint_id)
    hint = finding.get("dynamic_hint")
    if rule is None or ledger_mod.hint_problem(hint) is not None or hint["class_id"] != rule[0]:
        return []
    class_id, method, derive = rule
    if class_id in ledger_mod.HINT_CONFIG_ONLY and finding.get("area") != "config":
        return []
    item = classes.get(class_id)
    if not _class_usable(classes, class_id, method) or item["mode"] != "passive" or viewpoint_id not in item["viewpoints"]:
        return []
    base = env["base_urls"][0]
    if class_id == "DYN-P-TLS" and not base.lower().startswith("https://"):
        return []
    url = join_url(base, hint["route"])
    observe = hint["param"] if class_id in ledger_mod.HINT_NAMED_PASSIVE else None
    request = _request(finding["finding_id"], method, url, class_id, derive, hint["route"], None, hint_run_id=hint["run_id"], observe_name=observe)
    return [request] if url else []


def active_requests(finding, env, classes, nonce):
    """能動の確認（LD-54）。指摘の dynamic_hint（台帳が形を確かめたもの）のクラス・経路・名前と環境の base_urls[0] から、
    active_values の値を 1 つずつ入れた GET の要求。hint が無い・形が合わない・クラスが観点を扱わないときは作らない"""
    hint = finding.get("dynamic_hint")
    if ledger_mod.hint_problem(hint) is not None or hint["class_id"] not in ledger_mod.HINT_ACTIVE_CLASSES:
        return []
    class_id = hint["class_id"]
    item = classes.get(class_id)
    if not _class_usable(classes, class_id, "GET") or item["mode"] != "active" or finding["class"]["viewpoint_id"] not in item["viewpoints"]:
        return []
    token = request_token(nonce, finding["finding_id"], class_id)
    out = []
    for derive, value in active_values(class_id, token):
        url = join_url(env["base_urls"][0], hint["route"], hint["param"], value)
        if url is None:
            return []
        out.append(_request(finding["finding_id"], "GET", url, class_id, derive, hint["route"], hint["param"], hint_run_id=hint["run_id"]))
    return out


# 確認クラス → 要求を作る関数（クラスごとに差し替えられる。表に無いクラス〔DYN-A-AUTHZ・DYN-P-DIRLIST〕は要求を作らない）
REQUEST_BUILDERS = {}
for _class_id in ledger_mod.HINT_PASSIVE_CLASSES:
    REQUEST_BUILDERS[_class_id] = passive_requests
for _class_id in ledger_mod.HINT_ACTIVE_CLASSES:
    REQUEST_BUILDERS[_class_id] = active_requests


def build_requests(finding, env, classes, nonce):
    """1 件の指摘の動的な再確認の要求の並び（組み立てられなければ空）。hint のクラスの関数で作る。hint の無い指摘は
    能動も受動も作らない（LD-54・LD-59 の (2)）"""
    if not isinstance(env, dict) or not env.get("base_urls"):
        return []
    hint = finding.get("dynamic_hint")
    if isinstance(hint, dict) and hint.get("class_id") in REQUEST_BUILDERS:
        return REQUEST_BUILDERS[hint["class_id"]](finding, env, classes, nonce)
    return []


def version_request(env):
    """版の識別子を取る要求（LD-55 の (2)。環境に version_source があるときだけ。計画の先頭に置く。finding_id は無い）。
    kind が header は base_url の応答のその名前のヘッダを、path はその経路（手掛かりの route と同じく base_url の経路からの
    相対。LD-59 の (5)）の本文の先頭を、probe が version_source の pattern で取り出す"""
    source = env.get("version_source") if isinstance(env, dict) else None
    if not isinstance(source, dict) or not env.get("base_urls"):
        return None
    route = "/"
    if source.get("kind") == "path":
        route = source.get("name")
        if not schema.matches(ledger_mod.HINT_ROUTE, route) or any(part in (".", "..") for part in route.split("/")):
            return None
    elif source.get("kind") != "header":
        return None
    url = join_url(env["base_urls"][0], route)
    return _request(None, "GET", url, VERSION_CHECK_CLASS, "version_id", route, None, kind="version") if url else None


def _variants(selection_scope, args, requests, findings):
    """引数の無い retest の対象の変種（2 つまで。scope/ask.py の ① の質問の選択肢）"""
    if args.get("finding_ids") or args.get("ids") or args.get("finding_id") or args.get("report_id") or args.get("report"):
        return []
    ids = sorted(set(item["finding_id"] for item in requests))
    if len(ids) < 2:
        return []
    label = "最新の報告の未解消すべて" if selection_scope == "latest_report" else "未解消のすべて"
    variants = [{"label": label, "finding_ids": ids}]
    high = [fid for fid in ids if ((findings.get(fid) or {}).get("severity") or {}).get("level") in ("critical", "high")]
    if high and len(high) < len(ids):
        variants.append({"label": "重大度が High 以上の指摘だけ", "finding_ids": high})
    return variants


# ---- 作業フォルダと実行記録 ----


def _tmp_path(deps, run_id, name):
    return os.path.join(paths.tmp_dir(deps, run_id), name)


def _write_tmp(deps, run_id, name, doc):
    roots = paths.roots(deps)
    safe_io.ensure_dir(paths.tmp_dir(deps, run_id), roots)
    data = jsonio.canonical_bytes(doc)
    safe_io.write_bytes(_tmp_path(deps, run_id, name), data, roots)
    return jsonio.sha256_hex(data)


def _read_tmp(deps, run_id, name):
    """(文書か None, SHA-256 か None)。無ければ (None, None)。読めなければ JudgeError（検査不能）"""
    try:
        data = safe_io.read_bytes(_tmp_path(deps, run_id, name), base=paths.work_dir(deps, run_id), max_bytes=TMP_MAX_BYTES, missing_ok=True)
    except safe_io.SafeIOError:
        raise JudgeError("作業フォルダの %s を読めません（検査不能）" % name, exit_code=12)
    if data is None:
        return None, None
    try:
        return jsonio.loads(data), jsonio.sha256_hex(data)
    except jsonio.JsonError:
        raise JudgeError("作業フォルダの %s の形が違います（検査不能）" % name, exit_code=12)


def _runlog(deps, ctx):
    view = run_log.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(run_log.rel_path(ctx.run_id), view, "実行記録")
    return view


def _last_event(view, name):
    for event in reversed(view["events"]):
        if event.get("name") == name:
            return event
    return None


def _entry(deps, run_id):
    """next の命令の ENTRY（窓の印の entry。窓が無ければスクリプトの場所の bb.sh）。命令に入れられない綴りは None"""
    try:
        _sid, win, _status = window.find_window_by_run(deps, run_id)
    except BBError:
        win = None
    if isinstance(win, dict) and isinstance(win.get("entry"), str):
        entry = win["entry"]
    else:
        entry = safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def _next(deps, run_id, rest):
    entry = _entry(deps, run_id)
    return [output.bash_next(entry, rest)] if entry else []


def _retest_state(deps, run_id):
    state = window.load_state(deps, run_id)
    if state.get("mode") != "retest":
        raise JudgeError("retest の実行でだけ使います（mode が retest ではありません）", exit_code=2)
    return state


# Cowork の範囲の持ち越しの照らし（K1。LD-126 の (2)）: B24 の入口で、対象と登録簿を読む前に scope.rebind_problem を呼ぶ
REBIND_STATIC_LINE = "Cowork の retest では、この実行の ①（資産区分）の確認に答えた後でだけ、登録した範囲を使います。確かめに通らないため、静的の再検査をしません"
REBIND_STATIC_IMPACT = "静的の再検査をしていません（対象を読んでいません）"


def rebind_stop(deps, state, run_id, cmd, line, impact):
    """Cowork の範囲の持ち越しの照らしに通らなければ止める封筒（scope.stop_envelope の形。終了コード 10・理由コードは
    rebind_problem の値で、細目は data.rebind に残す・next は session end）。通れば（Cowork でない実行は常に）None"""
    problem = scope_common.rebind_problem(deps, state, run_id)
    if problem is None:
        return None
    code, detail = problem
    rest = "session end --run " + run_id
    return scope_common.stop_envelope(
        cmd, run_id, code, impact=impact, display=[line], data={"rebind": {"code": code, "detail": detail}},
        next_=[output.bash_next(scope_common.entry_spelling(deps, run_id), rest)],
    )


def _origin(finding):
    return "d" if ((finding.get("confidence") or {}).get("level")) == "confirmed" else "s"


def _suspect(finding):
    """元の根拠が成立しない疑い（finding-verifier の判断が needs_human。誤検知候補を含む〔5.13〕）"""
    return ((finding.get("verification") or {}).get("decision")) == "needs_human"


SKIP_HINT_STALE = "hint_stale"
SKIP_NEEDS_HUMAN = "needs_human"
SKIP_UNVERIFIED = "unverified"
DYNAMIC_SKIPS = (SKIP_HINT_STALE, SKIP_NEEDS_HUMAN, SKIP_UNVERIFIED)
SKIP_CODES = {SKIP_HINT_STALE: "REMATCH_FAILED"}  # B27 が元の再現済みの指摘に付ける原因の理由コード（既存の一覧から）


def active_skip(session, finding):
    """能動の手掛かりを持つ指摘から能動の要求を作らない理由（作ってよければ None。LD-59 の (1)(3)）。
    finding-verifier の判断が needs_human / seed の外の指摘（候補 ID が null）で finding-verifier が confirm していない /
    手掛かりの根拠のファイルが読めない・記録の時点のハッシュと違う（参照系だという判断は監査の時点のコードに基づく）"""
    hint = finding.get("dynamic_hint")
    if not isinstance(hint, dict) or hint.get("class_id") not in ledger_mod.HINT_ACTIVE_CLASSES:
        return None
    decision = (finding.get("verification") or {}).get("decision")
    if decision == "needs_human":
        return SKIP_NEEDS_HUMAN
    if (finding.get("analysis") or {}).get("candidate_id") is None and decision != "confirm":
        return SKIP_UNVERIFIED
    evidence = hint.get("evidence") if isinstance(hint.get("evidence"), dict) else {}
    text, _why = session.read(evidence.get("path") or "")
    if text is None or ledger_mod.hint_basis_sha256(text) != evidence.get("sha256"):
        return SKIP_HINT_STALE
    return None


def _raise_allowed(finding):
    """動的な再現で確度を再現済みに上げてよいか（観点表の retest の確度の上限が再現済みのときだけ）"""
    try:
        viewpoint = ledger_mod.viewpoint_table().get(((finding.get("class") or {}).get("viewpoint_id")))
    except BBError:
        return False
    ceiling = ((viewpoint or {}).get("confidence_ceiling") or {}).get("retest")
    return ledger_mod.CEILING_LEVELS.get(ceiling) == "confirmed"


# ---- B24 retest static ----

STATIC_FINDING = schema.Obj(
    required={
        "finding_id": schema.Str(pattern=schema.FINDING_ID),
        "origin": schema.Str(enum=ORIGINS),
        "elements": schema.Arr(schema.Obj(extra=True), max_items=ELEMENTS_MAX),
        "requests": schema.Arr(schema.Obj(extra=True), max_items=16),
    },
    optional={"dynamic_skip": schema.Nullable(schema.Str(enum=DYNAMIC_SKIPS))},
)
STATIC_DOC = schema.Obj(
    required={
        "schema": schema.Const(STATIC_SCHEMA),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "created_at": schema.Time(),
        "env_id": schema.Nullable(schema.Str(pattern=schema.ENV_ID)),
        "nonce": schema.Str(pattern=schema.NONCE),
        "findings": schema.Arr(STATIC_FINDING, max_items=100000),
        "skipped": schema.Arr(schema.Obj(extra=True), max_items=100000),
        "search_incomplete": schema.Int(minimum=0),
    }
)


def _run_nonce(deps):
    """送る値の素にする実行の nonce（32 桁の 16 進。Deps.token_hex が無ければ secrets）"""
    maker = deps.token_hex if callable(getattr(deps, "token_hex", None)) else secrets.token_hex
    value = maker(16)
    if not schema.matches(schema.NONCE, value):
        raise JudgeError("実行の nonce を作れません")
    return value


def static_recheck(deps, run_id, limits=None):
    """B24 の本体。封筒を返す"""
    cmd = "retest static"
    state = _retest_state(deps, run_id)
    stopped = rebind_stop(deps, state, run_id, cmd, REBIND_STATIC_LINE, REBIND_STATIC_IMPACT)
    if stopped is not None:
        return stopped
    ctx = run_log.target_context(deps, run_id, state)
    log = _runlog(deps, ctx)
    selected_event = _last_event(log, EVENT_SELECTED)
    if selected_event is None:
        raise JudgeError("retest の対象がまだ選ばれていません（retest select の後に呼んでください）", exit_code=1)
    view = ledger_mod.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(ledger_mod.LEDGER_NAME, view, "指摘台帳")
    selected = [fid for fid in selected_event.get("finding_ids") or [] if schema.matches(schema.FINDING_ID, fid)]
    session = _Session(deps, ctx, limits)
    scope_doc = None
    try:
        scope_doc, _status, _loc = scope_guard.load_scope(deps, state)
    except BBError:
        scope_doc = None
    env = choose_env(scope_doc, scope_common.today(deps))
    classes = _dynamic_classes()
    nonce = _run_nonce(deps)
    items = []
    skipped = []
    requests = []
    for fid in list(dict.fromkeys(selected)):
        finding = view["findings"].get(fid)
        if finding is None:
            skipped.append({"finding_id": fid, "reason": "unknown"})
            continue
        if finding["state"]["value"] != "fix_pending":
            skipped.append({"finding_id": fid, "reason": finding["state"]["value"]})
            continue
        elements = recheck_finding(session, finding)
        skip = active_skip(session, finding)
        built = [] if skip else build_requests(finding, env, classes, nonce)
        requests.extend(built)
        items.append({"finding_id": fid, "origin": _origin(finding), "elements": elements, "requests": built, "dynamic_skip": skip})
    env_id = env.get("env_id") if isinstance(env, dict) and schema.matches(schema.ENV_ID, env.get("env_id")) else None
    doc = {
        "schema": STATIC_SCHEMA,
        "run_id": run_id,
        "created_at": jsonio.iso_utc(deps.now()),
        "env_id": env_id,
        "nonce": nonce,
        "findings": items,
        "skipped": skipped,
        "search_incomplete": session.search_incomplete,
    }
    errors = schema.validate(doc, STATIC_DOC)
    if errors:
        raise JudgeError("静的の再検査の記録の形が違います: " + errors[0])
    digest = _write_tmp(deps, run_id, STATIC_FILE, doc)
    # 要求が 1 件も無いときは書かない（計画は静的の再検査だけになる。所有確認の GET だけの計画を作らない）。
    # 版の識別子を取る要求は、指摘の要求があるときだけ先頭に置く（LD-55 の (2)）
    request_path = _tmp_path(deps, run_id, DYNAMIC_REQUESTS_FILE)
    if requests:
        args = state.get("args") if isinstance(state.get("args"), dict) else {}
        versioned = version_request(env)
        request_doc = {
            "schema": DYNAMIC_REQUESTS_SCHEMA,
            "run_id": run_id,
            "env_id": env_id,
            "nonce": nonce,
            "requests": ([versioned] if versioned else []) + requests,
            "variants": _variants(selected_event.get("scope"), args, requests, view["findings"]),
        }
        _write_tmp(deps, run_id, DYNAMIC_REQUESTS_FILE, request_doc)
    elif safe_io.is_file_nofollow(request_path):
        safe_io.remove_file(request_path, paths.roots(deps))
    counts = {R: 0, V: 0, U: 0}
    codes = []
    skips = dict((name, 0) for name in DYNAMIC_SKIPS)
    for item in items:
        for element in item["elements"]:
            counts[element["static"]] += 1
            if element["static"] == U:
                codes.extend(element["codes"])
        if item["dynamic_skip"]:
            skips[item["dynamic_skip"]] += 1
            if item["dynamic_skip"] in SKIP_CODES:
                codes.append(SKIP_CODES[item["dynamic_skip"]])
    run_log.append_event(
        deps,
        ctx,
        EVENT_STATIC,
        {
            "static_sha256": digest,
            "counts": {"findings": len(items), "remaining": counts[R], "vanished": counts[V], "unknown": counts[U], "skipped": len(skipped)},
            "dynamic_requests": len(requests),
            "dynamic_skipped": skips,
            "finding_ids": [item["finding_id"] for item in items][:EVENT_ITEMS_MAX],
        },
    )
    display = ["静的の再検査: 指摘 %d 件（要素の数: 残存 %d・消滅 %d・不明 %d）" % (len(items), counts[R], counts[V], counts[U])]
    if any(skips.values()):
        display.append(
            "能動の確認を作らなかった指摘: 手掛かりの根拠のファイルが監査の後に変わった %d 件・人の確認待ち %d 件・"
            "seed の外で未検証 %d 件（静的の再検査で判定します）" % (skips[SKIP_HINT_STALE], skips[SKIP_NEEDS_HUMAN], skips[SKIP_UNVERIFIED])
        )
    if requests:
        display.append("動的な再確認の要求: %d 件（計画と承認の後に、検証環境へ GET・HEAD だけで確かめます）" % len(requests))
    elif any(item["origin"] == "d" for item in items):
        display.append("動的な再確認の要求を組み立てられませんでした（元が再現済みの指摘は、動的な再確認が済むまで「修正確認済み」にしません）")
    else:
        display.append("動的な再確認の要求はありません（静的の再検査で判定します）")
    if skipped:
        display.append("再検査しなかった指摘: %d 件（状態が変わった・台帳に無い）" % len(skipped))
    if session.search_incomplete:
        display.append("対象の走査が上限で止まり、移動や削除を確かめられなかった指摘が %d 件あります（不明として扱います）" % session.search_incomplete)
    data = {
        "static_file": safe_io.to_slash(_tmp_path(deps, run_id, STATIC_FILE)),
        "findings": [
            {
                "finding_id": item["finding_id"],
                "origin": item["origin"],
                "remaining": sum(1 for element in item["elements"] if element["static"] == R),
                "vanished": sum(1 for element in item["elements"] if element["static"] == V),
                "unknown": sum(1 for element in item["elements"] if element["static"] == U),
                "dynamic_skip": item["dynamic_skip"],
            }
            for item in items[:EVENT_ITEMS_MAX]
        ],
        "skipped": skipped[:EVENT_ITEMS_MAX],
        "dynamic_requests": len(requests),
        "env_id": env_id,
    }
    return output.envelope(cmd, run_id, 0, reasons=codes, display=display, next_=_next(deps, run_id, "plan make --run " + run_id), data=data)


# ---- B23 retest version ----


def _identifiers(rows):
    """実行記録の result 行の導出値の version_id（配備の版の識別子）"""
    out = []
    for row in rows:
        if row.get("type") != "result":
            continue
        derived = (row.get("data") or {}).get("derived")
        if isinstance(derived, dict) and isinstance(derived.get("version_id"), str) and derived["version_id"]:
            out.append(derived["version_id"])
    return out


def _load_static(deps, run_id, log):
    """B24 の記録（実行記録の retest_static の SHA-256 と照合したものだけ）"""
    doc, digest = _read_tmp(deps, run_id, STATIC_FILE)
    event = _last_event(log, EVENT_STATIC)
    if doc is None or event is None:
        raise JudgeError("静的の再検査の記録がありません（retest static の後に呼んでください）", exit_code=1)
    if event.get("static_sha256") != digest or schema.validate(doc, STATIC_DOC) or doc.get("run_id") != run_id:
        raise JudgeError("静的の再検査の記録が実行記録と一致しません（検査不能）", exit_code=12)
    return doc


def _load_plan(deps, state, run_id):
    try:
        plan, _status, _loc = plan_mod.load_plan(deps, state, run_id)
    except BBError:
        return None
    return plan


def _fix_paths(static_doc):
    out = []
    for item in static_doc["findings"]:
        if not item.get("requests"):
            continue
        for element in item["elements"]:
            if isinstance(element.get("path"), str):
                out.append(element["path"])
    return out


def version_check(deps, run_id):
    """B23 の本体。封筒を返す"""
    cmd = "retest version"
    state = _retest_state(deps, run_id)
    ctx = run_log.target_context(deps, run_id, state)
    log = _runlog(deps, ctx)
    static_doc = _load_static(deps, run_id, log)
    plan = _load_plan(deps, state, run_id)
    dynamic = plan.get("dynamic") if isinstance(plan, dict) else None
    env = None
    if isinstance(dynamic, dict):
        try:
            scope_doc, _status, _loc = scope_guard.load_scope(deps, state)
        except BBError:
            scope_doc = None
        env = scope_guard.env_by_id(scope_doc, dynamic.get("env_id"))
    if isinstance(dynamic, dict) and not isinstance(env, dict):
        # 計画の環境を範囲の記録から引けない（登録簿と一致しない）: 版の取り方を確かめられない
        decision = {"value": "unverifiable", "detail": "no_identifier", "identifier": None, "head": None, "resolved": None, "shallow": None}
    else:
        decision = version_decision(
            ctx.target_realpath,
            _identifiers(log["rows"]),
            env.get("version_source") if isinstance(env, dict) else None,
            isinstance(dynamic, dict),
            _fix_paths(static_doc),
            deps,
        )
    doc = {"schema": VERSION_SCHEMA, "run_id": run_id, "created_at": jsonio.iso_utc(deps.now())}
    doc.update(decision)
    digest = _write_tmp(deps, run_id, VERSION_FILE, doc)
    run_log.append_event(deps, ctx, EVENT_VERSION, {"version_sha256": digest, "value": decision["value"], "detail": decision["detail"]})
    if decision["value"] is None:
        line = "版の確認: 対象外（%s）" % VERSION_DETAIL_LABELS["no_dynamic"]
    else:
        line = "版の確認: %s" % VERSION_LABELS[decision["value"]]
        if decision["detail"] in VERSION_DETAIL_LABELS:
            line += "（%s）" % VERSION_DETAIL_LABELS[decision["detail"]]
    display = [line]
    codes = []
    if decision["value"] == "unverifiable":
        codes.append("VERSION_UNVERIFIED")
        display.append("版を確認できないため、動的な再確認の結果を判定に使いません（静的の再検査は独立に判定します）")
    data = {"value": decision["value"], "detail": decision["detail"], "version_file": safe_io.to_slash(_tmp_path(deps, run_id, VERSION_FILE))}
    return output.envelope(cmd, run_id, 0, reasons=codes, display=display, next_=_next(deps, run_id, "retest judge --run " + run_id), data=data)


# ---- B27 retest judge ----


def _approved_ids(deps, state, run_id, plan):
    """承認の記録が指す計画（か変種）の指摘の集合。承認が無い・照合に通らなければ空"""
    try:
        _loc, _plan, _plan_status, approval, approval_status = scope_guard.load_plan_and_approval(deps, state, run_id)
    except BBError:
        return set()
    if approval_status != registry.FILE_OK or schema.validate(approval, scope_guard.APPROVAL_SPEC) or approval.get("run_id") != run_id:
        return set()
    if approval["plan_hash"] not in scope_guard.plan_hashes(plan):
        return set()
    dynamic = plan.get("dynamic") or {}
    planned = set(item.get("finding_id") for item in dynamic.get("requests") or [] if item.get("finding_id"))
    if approval["plan_hash"] == plan["plan_hash"]:
        return planned
    for variant in plan.get("variants") or []:
        if variant.get("plan_hash") == approval["plan_hash"]:
            return planned & set(variant.get("finding_ids") or [])
    return set()


def _plan_codes(deps, state, static_doc):
    """動的確認の計画が作られなかったときの原因（scope_guard.dynamic_codes で計画の段と同じ判定をし直す。B14 と同じく state と
    deps を渡すので、Cowork の面〔動的確認を始めてよい面でない。面の記録か、起動した venv の場所の基点の種類で決まる〕では
    OUT_OF_RELEASE_SCOPE も載る。LD-119 の (1)）"""
    try:
        scope_doc, _status, loc = scope_guard.load_scope(deps, state)
        consent_doc, _consent_status = consent_mod.load_consent(deps, loc)
        env = scope_guard.env_by_id(scope_doc, static_doc.get("env_id"))
        asset_class = scope_doc["asset_class"] if scope_doc else None
        hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
        return list(
            scope_guard.dynamic_codes(
                asset_class, env, scope_common.attended_value(state), hook.get("status") == "confirmed", consent_doc, scope_common.today(deps), phase="plan",
                state=state, deps=deps,
            )
        )
    except (BBError, KeyError, TypeError):
        return []


class _Probe(object):
    """plan.json と実行記録の intent・result・stop（probe の記録）"""

    def __init__(self, rows):
        self.intents = {}
        self.results = {}
        self.stops = []
        for row in rows:
            data = row.get("data") if isinstance(row.get("data"), dict) else {}
            if row.get("type") == "intent" and isinstance(data.get("plan_item_id"), str):
                self.intents.setdefault(data["plan_item_id"], []).append(data.get("request_id"))
            elif row.get("type") == "result" and isinstance(data.get("request_id"), str):
                self.results.setdefault(data["request_id"], data)
            elif row.get("type") == "stop" and isinstance(data.get("reason"), str):
                self.stops.append(data["reason"])


PROBE_RESULTS_NAME = "probe-results.json"  # probe の結果（{対象フォルダ}/runs/{run_id}/。probe/__init__.py の RESULTS_NAME）
PROBE_RESULTS_EVENT = "probe_results"  # probe が結果のファイルの SHA-256 を残す実行記録の event
PROBE_REFUSED_EVENT = "probe_refused"  # probe（B25・B26）が送らなかったときの実行記録の event（detail に門の理由）


def cowork_dynamic_off(state, log, deps=None):
    """Cowork の面の関門で動的確認をしない実行か（LD-119 の (1)）。この実行の B25・B26 が面の関門（細目 cowork_dynamic）で
    送らなかった記録があるか、面と基点の種類（probe.surface_of。面の判定の記録と、deps を渡せば起動した venv の場所から求めた
    基点の種類）が Cowork（面が cowork か基点が work）で probe.dynamic_allowed が偽なら真。面の表を読めなければ、Cowork の
    ときだけ真（送信路も送らない）。Cowork でない実行は表を読まずに偽"""
    for row in log.get("rows") or []:
        data = row.get("data") if isinstance(row, dict) and isinstance(row.get("data"), dict) else {}
        if row.get("type") == "event" and data.get("name") == PROBE_REFUSED_EVENT and data.get("detail") == probe_mod.COWORK_DYNAMIC:
            return True
    name, base = probe_mod.surface_of(state, deps)
    if name != "cowork" and base != "work":
        return False
    try:
        return not probe_mod.dynamic_allowed(state, deps)
    except surface.SurfaceError:
        return True


def not_sent_codes(deps, ctx, log):
    """probe の結果のファイルの、送らなかった要求の理由コード（plan_item_id → コード）。ファイルは実行記録の
    probe_results の SHA-256 と照合したものだけを使う（一致しなければ検査不能）。記録が無ければ空"""
    event = _last_event(log, PROBE_RESULTS_EVENT)
    if event is None:
        return {}
    try:
        data = safe_io.read_bytes(ctx.path_of("runs/%s/%s" % (ctx.run_id, PROBE_RESULTS_NAME)), base=ctx.target_dir, max_bytes=TMP_MAX_BYTES)
        doc = jsonio.loads(data)
    except (safe_io.SafeIOError, jsonio.JsonError):
        raise JudgeError("probe の結果のファイルを読めません（検査不能）", exit_code=12)
    if jsonio.sha256_hex(data) != event.get("sha256") or not isinstance(doc, dict) or doc.get("run_id") != ctx.run_id:
        raise JudgeError("probe の結果のファイルが実行記録と一致しません（検査不能）", exit_code=12)
    book = reasons.book()
    out = {}
    for item in doc.get("items") or []:
        if not isinstance(item, dict) or item.get("sent") is True or not isinstance(item.get("plan_item_id"), str):
            continue
        # probe_net の要求ごとの記録: skip は送らなかった理由の種類（stopped・ownership・consent・class・destination・
        # limit・method）、code は理由コードか null
        code = item.get("code")
        if isinstance(code, str) and book.is_known(code) and book.get(code)["since"] == reasons.RELEASE:
            out[item["plan_item_id"]] = code
    return out


def dynamic_observations(deps, state, run_id, static_doc, log, ctx=None):
    """finding_id → 動的の観測（judge_finding の dynamic）"""
    plan = _load_plan(deps, state, run_id)
    dynamic = plan.get("dynamic") if isinstance(plan, dict) else None
    out = {}
    if not isinstance(dynamic, dict):
        causes = None
        for item in static_doc["findings"]:
            if item.get("dynamic_skip") in SKIP_CODES:
                out[item["finding_id"]] = {"observed": False, "codes": [SKIP_CODES[item["dynamic_skip"]]]}
            elif item.get("requests") or item["origin"] == "d":
                if causes is None:
                    causes = _plan_codes(deps, state, static_doc)
                out[item["finding_id"]] = {"observed": False, "codes": list(causes)}
            else:
                out[item["finding_id"]] = {"observed": False, "codes": []}
        return out
    approved = _approved_ids(deps, state, run_id, plan)
    probe = _Probe(log["rows"])
    unsent = not_sent_codes(deps, ctx, log) if ctx is not None else {}
    scope_doc = None
    try:
        scope_doc, _status, _loc = scope_guard.load_scope(deps, state)
    except BBError:
        scope_doc = None
    env = scope_guard.env_by_id(scope_doc, dynamic.get("env_id"))
    edge_declared = isinstance(env, dict) and env.get("edge_present") is True
    hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
    # Cowork の面の関門（LD-119 の (1)）: 送らなかった・承認の無い指摘の原因に OUT_OF_RELEASE_SCOPE を付ける（上流の原因が先頭）
    release_scope = [probe_mod.RELEASE_SCOPE_CODE] if cowork_dynamic_off(state, log, deps) else []
    for item in static_doc["findings"]:
        fid = item["finding_id"]
        planned = [request for request in dynamic.get("requests") or [] if request.get("finding_id") == fid]
        if not planned:
            # 能動の要求を作らなかった理由の理由コード（手掛かりが古い: REMATCH_FAILED。元が再現済みの判定不能の原因になる）
            out[fid] = {"observed": False, "codes": [SKIP_CODES[item["dynamic_skip"]]] if item.get("dynamic_skip") in SKIP_CODES else []}
            continue
        if fid not in approved:
            out[fid] = {"observed": False, "codes": release_scope + ["NOT_APPROVED"]}
            continue
        # 要求ごとに最後の試行の結果を使う（probe は接続できないアドレスの後に別のアドレスで送り直す）。送らなかった要求と
        # 結果の無い要求は None（一部だけ送った組〔SQL 注入の比較の 4 件など〕の非再現を修正の証拠にしない）
        rows = []
        sent_any = False
        for request in planned:
            attempts = [rid for rid in probe.intents.get(request.get("plan_item_id"), []) if isinstance(rid, str)]
            if attempts:
                sent_any = True
                rows.append(probe.results.get(attempts[-1]))
            else:
                rows.append(None)
        if not sent_any:
            codes = release_scope + [unsent[request.get("plan_item_id")] for request in planned if request.get("plan_item_id") in unsent]
            if "breaker_edge" in probe.stops:
                codes.extend(["EDGE_PRESENT", "BREAKER_TRIPPED"])
            elif any(stop in BREAKER_STOPS for stop in probe.stops):
                codes.append("BREAKER_TRIPPED")
            elif not codes and dynamic.get("class") != "local" and hook.get("status") != "confirmed":
                codes.append("HOOK_NOT_CONFIRMED")
            out[fid] = {"observed": False, "codes": codes}
            continue
        out[fid] = classify_dynamic(item["origin"], rows, edge_declared, probe.stops, dynamic.get("class"))
    return out


def _load_version(deps, run_id, log):
    doc, digest = _read_tmp(deps, run_id, VERSION_FILE)
    event = _last_event(log, EVENT_VERSION)
    if doc is None or event is None:
        return {"value": None, "detail": "not_checked"}
    if event.get("version_sha256") != digest or doc.get("schema") != VERSION_SCHEMA or doc.get("run_id") != run_id:
        raise JudgeError("版確認の記録が実行記録と一致しません（検査不能）", exit_code=12)
    value = doc.get("value") if doc.get("value") in VERSION_VALUES else None
    return {"value": value, "detail": doc.get("detail")}


def judge_run(deps, run_id):
    """B27 の本体。封筒を返す"""
    cmd = "retest judge"
    state = _retest_state(deps, run_id)
    ctx = run_log.target_context(deps, run_id, state)
    log = _runlog(deps, ctx)
    static_doc = _load_static(deps, run_id, log)
    version = _load_version(deps, run_id, log)
    view = ledger_mod.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(ledger_mod.LEDGER_NAME, view, "指摘台帳")
    observations = dynamic_observations(deps, state, run_id, static_doc, log, ctx)
    now = jsonio.iso_utc(deps.now())
    results = []
    judged = []
    skipped = list(static_doc["skipped"])
    candidates = []
    rejected = []
    for item in static_doc["findings"]:
        fid = item["finding_id"]
        finding = view["findings"].get(fid)
        if finding is None:
            skipped.append({"finding_id": fid, "reason": "unknown"})
            continue
        if finding["state"]["value"] != "fix_pending":
            skipped.append({"finding_id": fid, "reason": finding["state"]["value"]})
            continue
        obs = {
            "origin": _origin(finding),
            "elements": item["elements"],
            "dynamic": observations.get(fid),
            "version": version,
            "suspect": _suspect(finding),
        }
        outcome = judge_finding(obs)
        if outcome["decision"] == "candidate":
            candidates.append(fid)
            continue
        if outcome["decision"] == "rejected":
            rejected.append(fid)
            continue
        results.append(
            {
                "finding_id": fid,
                "last_regression": regression_record(outcome, now, run_id),
                "state": outcome["state"],
                "confidence": outcome["raise"] if outcome["raise"] and _raise_allowed(finding) else None,
            }
        )
        judged.append((fid, outcome))
    if results:
        ledger_mod.record_regressions(deps, ctx, results)
    counts = dict((name, 0) for name in RESULTS)
    dnp = 0
    codes = []
    for _fid, outcome in judged:
        counts[outcome["result"]] += 1
        if outcome["result"] == "indeterminate":
            codes.extend(outcome["codes"])
            if DNP in outcome["codes"] and outcome["static_outlook"] == LIKELY_RESOLVED:
                dnp += 1
    run_log.append_event(
        deps,
        ctx,
        EVENT_JUDGED,
        {
            "counts": counts,
            "version": version["value"],
            "results": [
                {
                    "finding_id": fid,
                    "result": outcome["result"],
                    "reasons": outcome["codes"],
                    "state": outcome["state"],
                    "notes": outcome["notes"],
                }
                for fid, outcome in judged[:EVENT_ITEMS_MAX]
            ],
            "candidates": candidates[:EVENT_ITEMS_MAX],
            "rejected": rejected[:EVENT_ITEMS_MAX],
            "skipped": skipped[:EVENT_ITEMS_MAX],
        },
    )
    display = ["回帰結果: " + "・".join("%s %d 件" % (RESULT_LABELS[name], counts[name]) for name in ("resolved", "unresolved", "partial", "indeterminate"))]
    if dnp:
        display.append(
            "判定不能のうち %d 件は、元の所見が再現済みで動的な再確認ができなかったため「修正確認済み」にしていません（静的所見: 解消の見込み）" % dnp
        )
    if candidates:
        display.append("誤検知候補 %d 件は判定せず、人の確認に回しました（状態は修正確認待ちのまま）" % len(candidates))
    if rejected:
        display.append("要素が 0 件の %d 件は判定できないため、台帳に取り込みませんでした" % len(rejected))
    if skipped:
        labels = []
        for reason in ("accepted", "withdrawn", "fixed", "open", "unknown"):
            number = sum(1 for entry in skipped if entry.get("reason") == reason)
            if number:
                labels.append("%s %d 件" % (SKIP_LABELS[reason], number))
        display.append("判定しなかった指摘: " + ("・".join(labels) if labels else "%d 件" % len(skipped)))
    display.append("本番の環境は確認していません（この版は検証環境とローカルだけを確認します）")
    data = {
        "counts": counts,
        "version": version["value"],
        "dynamic_not_performed": dnp,
        "results": [
            {"finding_id": fid, "result": outcome["result"], "state": outcome["state"], "reasons": outcome["codes"], "k": outcome["k"], "n": outcome["n"]}
            for fid, outcome in judged[:EVENT_ITEMS_MAX]
        ],
        "candidates": candidates[:EVENT_ITEMS_MAX],
        "rejected": rejected[:EVENT_ITEMS_MAX],
        "skipped": skipped[:EVENT_ITEMS_MAX],
    }
    return output.envelope(cmd, run_id, 0, reasons=codes, display=display, next_=_next(deps, run_id, "report render --run " + run_id), data=data)


# ---- 入口 ----


def main(argv, deps=None):
    """B24 `retest static --run <R>`・B23 `retest version --run <R>`・B27 `retest judge --run <R>`"""
    argv = list(argv)
    deps = deps_mod.ensure(deps)
    if len(argv) == 4 and argv[0] == "retest" and argv[2] == "--run" and schema.is_run_id(argv[3]):
        if argv[1] == "static":
            return output.emit(static_recheck(deps, argv[3]))
        if argv[1] == "version":
            return output.emit(version_check(deps, argv[3]))
        if argv[1] == "judge":
            return output.emit(judge_run(deps, argv[3]))
    raise BBError("使い方: retest static --run <run_id> / retest version --run <run_id> / retest judge --run <run_id>", exit_code=2)
