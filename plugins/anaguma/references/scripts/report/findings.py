# 指摘（親）と該当箇所（子）の中身
# - 集約（report/grouping.py）の結果から、詳細（detail.md）と HTML の報告書が共通で使う中身を、書式によらない部品の並びで作る。
#   Markdown と HTML のどちらも同じ文になり、片方だけに書き忘れることがない
# - 部品（report/parts.py）の文は伏せる前の文のまま渡す。伏せる・記号を逃がす（Markdown）・HTML のエスケープは、書き出す側が
#   部品ごとに必ず行う（書き出す側が忘れても、書く前の最後の走査が残りを伏せる）
# - 数値・ID・版・引用は、台帳・証拠・知識資産の値だけを使う。AI（エージェント）が書いた文には、見出しに必ず印（AI_TEXT・AI_PLAN）を付ける
# - 指摘 1 件の欄は 想定される影響 → 対策 → 該当箇所 → 修正後の確認方法 → 参考情報、該当箇所の欄は 該当コード → 問題点 → 修正案 →
#   再確認の結果 → 判定の根拠 の順にそろえる。どの指摘にも同じ断りは common_items に集め、4 章の初めに 1 回だけ書く
# - 診断担当者だけが使う物（検証 7 問の結果・観点表の説明文・理由コード）は詳細にだけ出す。顧客に渡す HTML は for_customer で除く
# - 1 か所に指摘（ID）が 2 件以上あるときは、どの ID にも同じ部品は 1 回だけ書き、違う部品は ID ごとにまとめる（Block）。
#   案のある該当箇所のすべてに共通する対策・試験の案は、親に 1 回だけ書く
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from core import jsonio, names
from ledger import ledger as ledger_mod
from ledger import severity, state_map
from report import consequences, grouping, links, mask
from report.parts import AID_EPSS, AID_KEV, Block, Code, Command, Field, Links, Mark, Prose, Text
from report.parts import count_of as _count
from report.parts import join_text as _join

# ---- 表示のラベル（内部の符号は日本語のラベルだけで出す）----

EXPOSURE_LABELS = {"public_unauth": "公開（認証不要）", "public_auth": "公開（認証あり）", "internal": "内部", "unknown": "不明"}
DATA_LABELS = {"personal": "個人情報", "credential": "認証情報", "payment": "決済", "other": "その他", "unknown": "不明"}
# 本プラグインの基準の危険度（影響と前提条件。severity の base_risk。IPA の危険度の区分は使わない）
BASE_RISK_LABELS = {"high": "高", "mid": "中", "low": "低"}
STRICT_LABELS = {"exposure": "露出", "data_class": "扱うデータ"}
VERSION_LABELS = {"verified": "確認済み", "declared": "申告だけで、確認していない", "unverifiable": "確認できない"}  # 修正を含む版で再確認したか
BASIS_LABELS = {
    "seed_match": "パターンの一致（経路は未追跡）",
    "dataflow_traced": "入力から処理までの経路を、照合した引用で追跡",
    "outside_seed": "パターンの照合では出ず、AI がコードを読んで見つけた候補",
    "advisory_match": "依存の名前と版が、勧告に当たる（使われ方は未追跡）",
    "verifier_confirm": "別の AI による検証で、指摘のとおりと判断",
    "verifier_downgrade": "別の AI による検証で、確度を引き下げ",
    "verifier_needs_human": "別の AI による検証で、人の確認が必要と判断",
    "regression": "再確認（retest）の結果",
}
VERIFIER_BASES = frozenset(("verifier_confirm", "verifier_downgrade", "verifier_needs_human"))
# 検証（別の AI がコードを読み直す）の判断。「確認」とだけ書くと、人が確認したか、動かして確かめたように読めるので使わない
DECISION_LABELS = {"confirm": "指摘のとおりと判断", "withdraw": "誤検知と判断", "downgrade": "確度を下げると判断", "needs_human": "人の確認が必要と判断"}
VERIFIED_NOTE = "コードの読み直しです。人の確認ではなく、動かしての確認でもありません"
GATE_LABELS = {"pass": "通過", "fail": "不通過", "unknown": "不明", "n_a": "対象外"}
RAISED_LABELS = {"malicious": "悪性のコードの報告", "kev": "KEV 掲載（悪用の報告あり）", "epss": "EPSS の値あり"}
STATE_LABELS = {"open": "未対応", "fix_pending": "修正確認待ち", "fixed": "修正確認済み", "accepted": "受容"}
UNSEEN_LABELS = {
    "static": "コードの静的な読解に基づきます。実行時の設定・データ・前段の防御（WAF など）は確認していません。",
    "config": "設定ファイルの記述に基づきます。実環境の設定の状態は確認していません。",
}
UNSEEN_OF = {"static": "コードの指摘", "config": "設定の指摘"}  # 上の文が、どの分野の指摘の話か
# 依存は、勧告ごとに根拠が違う（使っている所まで追跡したか、名前と版の一致だけか）ので、指摘ごとに書く
DEPS_TRACED = "影響する機能を呼び出す所を、コードで追跡しました（動かしての確認はしていません）。"
DEPS_MALICIOUS = "悪性のコードを含むと報告された版と、名前と版が一致しました。影響する機能を呼び出しているかによらず、対応が必要です。"
DEPS_MALICIOUS_FIXED = "悪性のコードを含むと報告された版と、名前と版が一致していました。"  # どれも修正確認済みのとき
DEPS_LOST = "前の診断では追跡済みでしたが、今の分析では、影響する機能を呼び出す所を照合し切れていません。今も呼び出しているかは確認していません。"
DEPS_UNSEEN = "名前と版の一致だけに基づきます。影響する機能が実際に呼ばれるか（到達性）は確認していません。"
EVIDENCE_LABELS = {
    "none": "引用の記録がありません",
    "secret": "秘密の値を含むおそれがあるので、引用を残していません。所在の行を、対象のファイルで確認してください",
    "missing": "ファイルがありません（保持の期限で削除済みの可能性があります）",
    "mismatch": "ハッシュが台帳と一致しないため、載せません",
    "too_large": "2 KiB を超えるため、載せません",
    "unreadable": "読めないため、載せません",
}
LANG_FENCES = {"python": "python", "javascript": "javascript", "typescript": "typescript", "vue": "vue", "csharp": "csharp"}
ACTIVE_STATES = grouping.ACTIVE_STATES
_STATE_ORDER = ("open", "fix_pending", "fixed", "accepted")
LEVELS = ("critical", "high", "medium", "low", "unclassified", "unrated")  # 表に並べる順
_CONFIDENCE_ORDER = ("confirmed", "firm", "tentative")
# 指摘と該当箇所の欄の見出し（詳細と HTML で同じ。HTML の試験も読むので、綴りを 1 か所に置く）
IMPACT_HEAD, REMEDY_HEAD, SPOTS_HEAD, VERIFY_HEAD, RELATED_HEAD = "想定される影響", "対策", "該当箇所", "修正後の確認方法", "参考情報"
PROPOSAL_HEAD, RECHECK_HEAD, GROUNDS_HEAD = "修正案・テスト案", "再確認の結果", "判定の根拠"
# AI が書いた文の印。見出しの後ろに括弧で付ける（HTML では見出しの横の札になる）
AI_TEXT = "AI の説明・未検証"
AI_PLAN = "AI の案・未検証"
QUOTE_LABEL = "該当コード"
OLD_QUOTE_LABEL = "該当コード（指摘したときのもの）"  # 修正確認待ち・修正確認済み（今のコードと読み違えないように）
QUOTE_LABELS = frozenset((QUOTE_LABEL, OLD_QUOTE_LABEL))
RATIONALE_LABEL = "問題点（%s）" % AI_TEXT
PROPOSAL_NOTE = "（%s）" % AI_PLAN
PROPOSALS = (("diff", "修正案（差分）"), ("root_fix", "根本的解決"), ("mitigation", "保険的対策"))
TEST_LABEL = "テスト案"
ABSENT_LABEL = "AI の案が無いもの"
ALSO_IMPACT_LABEL = "「%s」の影響"
FIX_LABEL = "一般的な対策"
VERIFY_LABEL = "診断項目の確認方法（非破壊）"
DETECTION_LABEL = "診断項目の説明"
FIXED_IN_LABEL = "修正済みの版（照会元の値）"
NOTE_LABEL = "別の AI による検証の注記（%s）" % AI_TEXT
WITHDRAWN_LABEL = "誤検知の理由（%s）" % AI_TEXT
GATES_LABEL = "検証 7 問の結果"
# AI が書いた文の印を付ける見出し（HTML で、印を札にするのはこの見出しだけ）
AI_HEADS = frozenset(["問題点", "別の AI による検証の注記", "誤検知の理由", TEST_LABEL] + [label for _name, label in PROPOSALS])
MALICIOUS_TRUST = "悪性のコードを含むと報告された版は、使われ方によらず、名前と版の一致だけで追跡済みとします（別の AI による検証が反対の判断でも、変えません）"
HAPPENED_LABEL = "何が起きたか"  # 再確認の結果の、理由の 3 要素の 1 つめ（HTML にも出す）
VERSION_NOW_LABEL = "再確認のときの、この部品の版"  # 指摘した版と違う版があるときだけ出す
VERSION_NOW_NOTES = {  # 再検査の要素の判定（judge の R・V・U）ごとの文
    "R": "この版も、同じ勧告に当たります",
    "V": "この版は、同じ勧告に当たりません",
    "U": "この版が勧告に当たるかは、確かめていません",
}
VERSION_SAME_NOTE = "指摘した版のまま、残っています"
VERSION_LISTED_NOTE = "侵害された版の一覧の %s に当たる、悪性のコードを含むと報告された版です"
OUTSIDE_LABEL = "確かめていないこと"  # 直した（という申告のある）指摘の、コードの外の対応の断り
OUTSIDE_NOTE = "%sが済んだか。済んでいなければ、直ちに行ってください"
RAISED_LABEL = "同じ重大度の中で先に並べる理由"
KEV_MARK = "KEV 掲載"  # 一覧で添える語（並び順は重大度なので、悪用の報告がある指摘を、順だけでは見分けられない）
MARKS = ((RAISED_LABELS["malicious"], severity.malicious), (KEV_MARK, severity.kev_listed))  # 指摘に添える印（語, 見分け方）
RETEST_NOTE = "修正したら、診断担当者に再確認を依頼してください。"
RETEST_HEAD = "再確認の命令（診断担当者が新しいセッションで実行"  # 後ろに「）」か、分けて実行する回数が続く
DNP_IMPACT = "静的な再検査では検出条件が消えており、修正は入っている見込みです。ただし動的な再確認が済むまで「修正確認済み」にしません"
TENTATIVE_NOTE = "診断担当者が確認するまで、修正の依頼に使わない"
HANDLING_HEADS = ("対応内容", "対応の目安", "担当")  # 指摘ごとの対応（report_render の handling の 3 つの値の名前）
HANDLING_SEP = "／"  # 3 つの値を 1 行に書くときの区切り（値の中にある「・」と紛れないように）
ALSO_SHOWN = 10  # 「ほかの問題にも当たる」該当箇所の番号を並べる数（残りは件数）
# どの指摘にも共通の断り（4 章の初めに 1 回だけ書く）
CODE_NOTE = "該当コードは、対象のファイルと照合した引用で、秘密と個人情報を伏せています。「%s」「%s」の印がある文は AI が書いたもので、内容を確認していません。" % (AI_TEXT, AI_PLAN)
GENERAL_NOTE = "「%s」と「%s」は、診断項目ごとの一般的な説明です。この対象で実際に起きるかは、確度が「再現済み」のもののほかは確認していません。" % (IMPACT_HEAD, FIX_LABEL)
IMPACT_NOTE = "業務への影響は、対象の利用者と扱うデータに照らして確認してください。"
UNCHANGED_NOTE = "対象のコードと設定は変更していません。修正は、開発担当者が内容を確認してから行ってください。"
COMMON_NOTES = (CODE_NOTE, GENERAL_NOTE, IMPACT_NOTE, UNCHANGED_NOTE)
# 診断担当者だけが使う物の見出し（詳細にだけ出す）
OPERATOR_LABELS = frozenset((GATES_LABEL, DETECTION_LABEL, VERIFY_LABEL))
MAX_RETEST_IDS = 200  # scope/args.py の MAX_IDS と同じ（1 回の retest で指定できる指摘の数。超えたら命令を分ける）


def for_customer(items):
    """顧客に渡す HTML に出す部品だけ（理由コードと、診断担当者だけが使う物を除く。除いた物は詳細にある）"""
    return [item for item in items if not isinstance(item, Mark) and not (isinstance(item, Field) and item.label in OPERATOR_LABELS)]


def _distinct(items):
    out = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out


# ---- 集約した値（親と該当箇所の重大度・確度・状態）----


def incident_names(source, reported):
    """勧告の ID と別名。本プラグインの侵害版の一覧の項目があれば、もとになった勧告の ID（reported: 項目の ID → 勧告の ID の並び）も入れる。同じ事案かは、
    重なりで見分ける"""
    names = [name for name in [source.get("advisory_id")] + list(source.get("aliases") or []) if isinstance(name, str)]
    return frozenset(names + [other for name in names for other in (reported or {}).get(name) or []])


def nothing_left(content, text):
    """対応が要らない指摘（修正確認済みだけ）の、対応の欄の文。コードの外の対応があるものは、それが済んでいるときに限ると書く"""
    return "%sが済んでいれば不要" % content.left[1] if content.left else text


def unresolved(views):
    """未対応・修正確認待ちの指摘（無ければ全部）"""
    return [view for view in views if view["state"] in ACTIVE_STATES] or list(views)


def level_of(views):
    """いちばん高い重大度（直していない指摘から決める）"""
    return max((view["level"] for view in unresolved(views)), key=severity.order_rank)


def confidence_of(views):
    """いちばん高い確度（直していない指摘から決める）"""
    levels = [view["confidence"] for view in unresolved(views)]
    return min(levels, key=lambda level: _CONFIDENCE_ORDER.index(level) if level in _CONFIDENCE_ORDER else len(_CONFIDENCE_ORDER))


def state_of(views):
    """いちばん進んでいない状態"""
    states = [view["state"] for view in views]
    return min(states, key=lambda state: _STATE_ORDER.index(state) if state in _STATE_ORDER else len(_STATE_ORDER))


def is_waiting(view):
    """対応が必要な、推定の指摘か（再確認で判定できなかった推定の指摘を含む。修正を依頼する前に、診断担当者が確認する）"""
    return view["state"] in ACTIVE_STATES and view["confidence"] == "tentative"


def spot_waiting(spot):
    """該当箇所の、直していない指摘がすべて推定か"""
    active = [view for view in spot.views if view["state"] in ACTIVE_STATES]
    return bool(active) and all(is_waiting(view) for view in active)


def has_waiting(spot):
    """該当箇所に、対応が必要な推定の指摘が 1 件でもあるか（追跡済みの指摘と同じ場所の物を含む）"""
    return any(is_waiting(view) for view in spot.views)


def group_waiting(group):
    """直していない該当箇所が、すべて推定か（直した箇所は数えない）"""
    active = [spot for spot in group.spots if spot.active]
    return bool(active) and all(spot_waiting(spot) for spot in active)


NEED_FIX, NEED_CONFIRM, NEED_RECHECK = "fix", "confirm", "recheck"


def need_of(spot):
    """該当箇所に要ること: 直す・直す前に人が確かめる（未対応が推定だけか、直していない指摘がどれも推定の箇所）・再確認を待つ（未対応が
    残っていない箇所）。直した箇所は None"""
    active = [view for view in spot.views if view["state"] in ACTIVE_STATES]
    if not active:
        return None
    left = [view for view in active if view["state"] == "open"]
    if any(not is_waiting(view) for view in left):
        return NEED_FIX
    return NEED_CONFIRM if left or spot_waiting(spot) else NEED_RECHECK


def tally(values, label_of, order):
    """「High 2・Medium 1」の形の内訳（order の順）"""
    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    known = [value for value in order if value in counts] + sorted(value for value in counts if value not in order)
    names_ = [(label_of(value), counts[value]) for value in known]
    return _join("%s%s%d" % (name, "" if name.endswith("）") else " ", count) for name, count in names_)


def confidence_tally(content):
    """指摘の、該当箇所ごとの確度の内訳（「追跡済み 4・推定 1」）"""
    return tally([spot.confidence for spot in content.spots], state_map.confidence_label, _CONFIDENCE_ORDER)


def merged(views, items_of):
    """指摘ごとの部品の並びを、まとまり（Block）の並びにする。どの指摘にもある部品は 1 回だけ先に置き、一部の指摘にしか無い
    部品は、持ち主の ID の組ごとにまとめる（指摘が 1 件ならまとまりは 1 つ）"""
    order = []
    owners = {}
    for view in views:
        for item in items_of(view):
            if item not in owners:
                owners[item] = []
                order.append(item)
            if view["id"] not in owners[item]:
                owners[item].append(view["id"])
    shared = [item for item in order if len(owners[item]) == len(views)]
    blocks = [Block((), shared)] if shared else []
    for item in order:
        ids = tuple(owners[item])
        if len(ids) == len(views):
            continue
        block = next((block for block in blocks if block.ids == ids), None)
        if block is None:
            block = Block(ids, [])
            blocks.append(block)
        block.items.append(item)
    return blocks


def gather(*parts):
    """まとまりの並びの組を、持ち主（ID の組）ごとにつなぐ（全部に共通の物が先。並びの中の順は保つ）"""
    found = {}
    for blocks in parts:
        for block in blocks:
            found.setdefault(tuple(block.ids), []).extend(block.items)
    return [Block(ids, found[ids]) for ids in sorted(found, key=bool)]


def whole(views, items_of):
    """指摘ごとの部品の並びを、分けずにまとまり（Block）にする。同じ並びの指摘は 1 つにまとめる。並びの順に意味がある物（再確認の結果と、
    その理由）に使う（merged は、共通の部品だけを抜き出すので、初めの部品が入れ替わることがある）"""
    found = []
    for view in views:
        items = items_of(view)
        if not items:
            continue
        block = next((block for block in found if block.items == items), None)
        if block is None:
            block = Block([], items)
            found.append(block)
        block.ids.append(view["id"])
    return [Block(() if len(block.ids) == len(views) else tuple(block.ids), block.items) for block in found]


def first_line(location, quote):
    """引用の初めの行の番号。引用の行数が所在の行の範囲と合うときだけ（伏せて行が減った・途中で切った引用に、違う番号を付けない）"""
    start, end = location.get("line_start"), location.get("line_end")
    if not isinstance(start, int) or not isinstance(end, int):
        return None
    lines = quote[:-1] if quote.endswith("\n") else quote
    return start if end - start == lines.count("\n") else None


def proposals(blocks):
    """まとまりの並びの中の、エージェントの案（文とコード。差分は箇所ごとの案なので除く）"""
    return [item for block in blocks for item in block.items if isinstance(item, (Prose, Code)) and getattr(item, "lang", "") != "diff"]


class SpotContent(object):
    """該当箇所 1 か所の中身"""

    __slots__ = ("spot", "number", "place", "also", "level", "confidence", "state", "rows", "basis", "severity", "remedy", "tests", "absent", "grounds", "recheck")


class GroupContent(object):
    """指摘（親）1 件の中身"""

    __slots__ = (
        "group", "number", "title", "level", "kev", "confidence", "state", "waiting", "handling", "left", "rows", "overview", "impact", "remedy", "verify", "related", "spots",
    )


class FindingContent(object):
    """材料（report_render.Report）から、親と該当箇所の中身を作る"""

    def __init__(self, report):
        self.r = report

    # ---- 名前と所在 ----

    def viewpoint(self, viewpoint_id):
        return self.r.vp.get(viewpoint_id) or {}

    def key_title(self, key, views):
        """鍵の題名（問題の名前）。観点は consequences.py の名前、依存はパッケージの名前（views はその鍵の指摘を 1 件以上含む並び）。侵害された版が
        修正確認済みで、ほかの脆弱性だけが残っているときは、残っている問題の名前にする"""
        if key[0] == grouping.KIND_VIEWPOINT:
            return self.problem(key[1])
        own = unresolved([view for view in views if grouping.key_of(view) == key])
        package = grouping.package_of(own[0])
        what = "侵害された版（悪性のコードの報告）" if any(self.is_malicious(view) for view in own) else "既知の脆弱性"
        return "依存 %s（%s）の%s" % (package.get("name"), package.get("ecosystem"), what)

    def problem(self, viewpoint_id):
        """観点の指摘の題名（問題の名前。無ければ観点表の題名か ID）"""
        return consequences.name_of(viewpoint_id) or self.viewpoint(viewpoint_id).get("title") or viewpoint_id

    @staticmethod
    def is_malicious(view):
        """悪性と報告された部品の指摘か"""
        return severity.malicious(view["finding"])

    def outside_step(self, view):
        """指摘の、コードの外で行う対応 (対応内容, 短い名前)（無ければ None）"""
        return consequences.MALICIOUS_STEP if self.is_malicious(view) else consequences.FIRST_STEPS.get(view["finding"]["class"]["viewpoint_id"])

    def unchecked_step(self, view):
        """修正確認済みか修正確認待ちの指摘で、済んだかを確かめていない、コードの外の対応（無ければ None）"""
        return self.outside_step(view) if view["state"] in ("fixed", "fix_pending") else None

    def title(self, group):
        return self.key_title(group.key, group.views)

    @staticmethod
    def lines_text(location):
        start, end = location.get("line_start"), location.get("line_end")
        if not start:
            return ""
        return "（%d〜%d 行）" % (start, end) if end and end != start else "（%d 行）" % start

    def place(self, view):
        """所在の文（パス・行・シンボルか設定の鍵かパッケージの版）"""
        location = view["finding"]["location"]
        lines = self.lines_text(location)
        package = grouping.package_of(view)
        if package is not None:
            return "%s%sの %s %s" % (location.get("path"), lines, package.get("name"), package.get("version"))
        if location.get("kind") == "config_key" and location.get("config_key"):
            return "%s%sの設定 %s" % (location.get("path"), lines, location["config_key"])
        return "%s%s%s" % (location.get("path"), lines, ("の " if lines else " の ") + location["symbol"] if location.get("symbol") else "")

    def spot_place(self, spot):
        """該当箇所の所在の文。自社のコードと設定は、まとめた指摘のどの行も含む範囲にする（代表の指摘の行だけでは、残りの行がどこにも
        出ないため）"""
        location = spot.view["finding"]["location"]
        if grouping.package_of(spot.view) is not None:
            return self.place(spot.view)
        starts = [view["finding"]["location"].get("line_start") for view in spot.views]
        ends = [view["finding"]["location"].get("line_end") for view in spot.views]
        lines = [line for line in starts + ends if isinstance(line, int) and line > 0]
        if not lines:
            return self.place(spot.view)
        merged_location = dict(location, line_start=min(lines), line_end=max(lines))
        return self.place({"finding": {"location": merged_location}})

    def what(self, view):
        """ID の表の「内容」の列（問題の名前か、勧告の ID）"""
        source = view["finding"].get("source") or {}
        if grouping.package_of(view) is not None and source.get("advisory_id"):
            return source["advisory_id"]
        return self.problem(view["finding"]["class"]["viewpoint_id"])

    def subject(self, view):
        """指摘 1 件を、題名と所在で指す文（受容・撤回・再確認の結果の並び）"""
        return "%s: %s" % (self.key_title(grouping.key_of(view), [view]), self.place(view))

    # ---- 該当箇所 ----

    def basis_items(self, view):
        """根拠: 照合済みの引用・経路・エージェントの説明"""
        finding = view["finding"]
        items = []
        quoted = QUOTE_LABEL if view["state"] == "open" else OLD_QUOTE_LABEL
        text, status = self.r.m["evidence"].get(view["id"], (None, "none"))
        if text is not None:
            condition = (finding.get("detection") or {}).get("condition") or {}
            lang = LANG_FENCES.get(condition.get("language"), "text")
            quote = ledger_mod.truncate_utf8(mask.mask(text), ledger_mod.SNIPPET_MAX_BYTES)
            items.append(Code(quoted, quote, lang, first_line(finding["location"], quote)))
        else:
            if status == "none" and finding["class"].get("rule_id") in ledger_mod.secret_seed_ids():
                status = "secret"
            items.append(Field(quoted, EVIDENCE_LABELS.get(status, EVIDENCE_LABELS["unreadable"])))
        analysis = finding.get("analysis") or {}
        flow = [step for step in analysis.get("dataflow") or [] if isinstance(step, dict)]
        if flow:
            places = " → ".join("%s（%s〜%s 行）" % (step.get("path"), step.get("line_start"), step.get("line_end")) for step in flow)
            items.append(Field("使っている所（引用を照合済み）" if grouping.package_of(view) else "データの経路（引用を照合済み）", places))
        if analysis.get("rationale"):
            items.append(Prose(RATIONALE_LABEL, analysis["rationale"]))
        if finding.get("introduced_by"):
            items.append(Text("修正によって生じた新しい指摘です（元の指摘: %s）" % finding["introduced_by"]))
        return items

    def severity_items(self, view):
        """重大度の根拠（依存は照会元の値。CVSS は未検算）"""
        finding = view["finding"]
        sev = finding.get("severity") or {}
        basis = sev.get("basis") or {}
        label = severity.label(view["level"])
        items = []
        if sev.get("source") == "advisory":
            source = finding.get("source") or {}
            items.append(links.advisory_links(source, (self.r.m.get("compromised_names") or {}).get(source.get("advisory_id")) or ()))
            origin = "（%s）" % basis["label_source"] if basis.get("label_source") else ""
            recorded = severity.recorded_level(finding)
            if view["level"] == recorded:
                items.append(Field("重大度 " + label, "照会元の区分" + origin))
            else:
                given = "照会元の区分%sは %s ですが" % (origin, severity.label(recorded)) if recorded in severity.LEVELS else "照会元に重大度の区分はありませんが"
                if severity.malicious(finding):
                    reason = "悪性のコードを含むと報告された版で、使い方によらず危険な"
                else:
                    known = "影響する機能を呼び出す所を、コードで追跡できた" if severity.applies(finding) else "影響を受ける条件に該当するかを、確認できていない"
                    reason = "KEV（実際に悪用された脆弱性の一覧）に掲載されていて、" + known
                items.append(Field("重大度 " + label, "%s、%sので、%s にしています" % (given, reason, label)))
            if view["level"] == "unrated":
                items.append(Text("照会元に重大度の区分が無いため「未評価」です（低くは付けていません）"))
            for item in source.get("cvss") or []:
                if isinstance(item, dict):
                    items.append(links.cvss_links(item, self.cvss_text(item)))
            items.append(Links("KEV", ((self.kev_text(source.get("kev")), None), (AID_KEV, links.kev_url(source)))))
            items.append(Links("EPSS", ((self.epss_text(source.get("epss")), None), (AID_EPSS, links.EPSS_PAGE))))
        elif view["level"] == "unrated":
            items.append(Field("重大度 " + label, "決定表の入力（影響と前提条件の基準・露出・扱うデータ）が欠けたため、低くは付けていません"))
        elif view["level"] == "unclassified":
            items.append(Field("重大度 " + label, "本プラグインの基準（影響と前提条件）で決められませんでした。人が重大度を決めてください"))
        else:
            items.append(
                Field(
                    "重大度 " + label,
                    "次の 3 つから、決定表で決めました: 影響と前提条件の基準 %s／露出 %s／扱うデータ %s"
                    % (
                        BASE_RISK_LABELS.get(basis.get("base_risk"), "不明"),
                        EXPOSURE_LABELS.get(basis.get("exposure"), "不明"),
                        DATA_LABELS.get(basis.get("data_class"), "不明"),
                    ),
                )
            )
            items.append(Mark("決定表の行", basis.get("row_id") or "記録なし"))
        strict = [STRICT_LABELS.get(axis, axis) for axis in basis.get("assumed_strict") or []]
        if strict:
            items.append(Text("%s が不明のため、厳しい側の値で評価しました" % _join(strict)))
        return items

    def cvss_text(self, item):
        return "%s %s（スコア %s・出典 %s・取得日 %s）" % (
            item.get("version") or "版の記載なし",
            item.get("vector"),
            item.get("score") if item.get("score") is not None else "記載なし",
            item.get("source") or "記載なし",
            self.r.local_date(item["fetched_at"]) if item.get("fetched_at") else "記載なし",
        )

    @staticmethod
    def kev_text(kev):
        if not isinstance(kev, dict):
            return "照会の記録がありません"
        catalog = kev.get("catalog_version") or "版の記載なし"
        if kev.get("listed") is True:
            return "掲載あり（追加 %s・米国の政府機関向けの対応期限 %s・カタログ %s）" % (kev.get("date_added") or "記載なし", kev.get("due_date") or "記載なし", catalog)
        if kev.get("listed") is False:
            return "掲載なし（カタログ %s）" % catalog
        return "掲載を確かめられませんでした（未掲載とは限りません）"

    @staticmethod
    def epss_text(epss):
        if not isinstance(epss, dict):
            return "値の記録がありません（照会しなかったか、照会先に値が無かったもの）"
        # EPSS の出典の表示（SRC-EPSS）: FIRST と Empirical Security とスコアの日付（モデルの版は付録の「照会の取得日」）
        return "%s（パーセンタイル %s・スコアの日付 %s・FIRST と Empirical Security）" % (
            epss.get("score"),
            epss.get("percentile") if epss.get("percentile") is not None else "記載なし",
            epss.get("date") or "記載なし",
        )

    def remedy_items(self, view):
        """修正案（AI の案）と、親と違う観点の一般的な対策"""
        remediation = view["finding"].get("remediation") or {}
        fixed = self.fixed_versions_item(view)
        items = [fixed] if fixed is not None else []
        for name, label in PROPOSALS:
            value = remediation.get(name)
            if isinstance(value, str) and value.strip():
                items.append(Code(label + PROPOSAL_NOTE, value, "diff") if name == "diff" else Prose(label + PROPOSAL_NOTE, value))
        return items

    @staticmethod
    def test_items(view):
        test = (view["finding"].get("remediation") or {}).get("regression_test")
        return [Code(TEST_LABEL + PROPOSAL_NOTE, test, "text")] if isinstance(test, str) and test.strip() else []

    @staticmethod
    def absent_items(view):
        """AI の案が無いものの名前（無いことを、黙って省かない。どの指摘でも同じ 1 行の形にする）"""
        remediation = view["finding"].get("remediation") or {}
        names_ = PROPOSALS + (("regression_test", TEST_LABEL),)
        absent = [label for name, label in names_ if not (isinstance(remediation.get(name), str) and remediation[name].strip())]
        return [Field(ABSENT_LABEL, _join(absent))] if absent else []

    def regression_items(self, view):
        """再確認の結果と、判定不能の理由（3 要素と理由コード）"""
        regression = view["regression"]
        if not regression:
            return []
        parts = [self.r.local_date(regression.get("at")), "修正を含む版か: " + VERSION_LABELS.get(regression.get("version_check"), "記録なし")]
        judged = regression.get("result") != "indeterminate"  # 判定できなかった結果に、確認した範囲と確度を書かない（確かめたように読めるため）
        range_label = (self.r.smap.range_labels or {}).get(regression.get("range"))
        if range_label and judged:
            parts.append("確認した範囲: " + range_label)
        if regression.get("confidence") and judged:
            parts.append(("解消の確度: " if regression.get("result") == "resolved" else "判定の確度: ") + state_map.confidence_label(regression["confidence"]))
        items = [Field("結果", "%s（%s）" % (self.r.regression_label(view), _join(parts)))]
        items += self.version_items(view)
        step = self.unchecked_step(view)
        items += [Field(OUTSIDE_LABEL, OUTSIDE_NOTE % step[0])] if step else []
        codes = view["codes"]
        if not codes:
            return items
        first = codes[0]
        entry = self.r.book.get(first)
        if self.r.dynamic_not_performed(view):
            items.append(
                Text("判定不能（理由: %s）。コードでは解消の見込み。影響: %s。次の手段: %s" % (entry["what"], DNP_IMPACT, entry["next"]))
            )
        else:
            undecided = regression.get("result") == "indeterminate"
            impact = (
                "この指摘の再確認の結果は判定不能です。修正の確認とは数えず、状態は進めていません" if undecided else "再確認の判定の前提に当たる理由です"
            )
            items += [Field(HAPPENED_LABEL, entry["what"]), Field("影響", impact), Field("次の手段", entry["next"])]
        items.append(Mark("理由コード", first + ("（ほか: %s）" % _join(codes[1:]) if len(codes) > 1 else "")))
        return items

    def version_items(self, view):
        """依存の指摘を、この実行で再確認したときの、その部品の版。台帳は指摘した版のままなので、版を変えたのに残っている理由が分かるように書く。指摘した
        版だけなら出さない。ほかの版もあれば、残っている指摘した版も並べる（上げ終えたように読めないように）"""
        flagged, found = (grouping.package_of(view) or {}).get("version"), []
        for element in self.r.rechecked.get(view["id"], []):
            version, verdict = element.get("version"), element.get("static")
            if isinstance(version, str) and verdict in VERSION_NOW_NOTES:
                note = VERSION_LISTED_NOTE % _join(element["listed"]) if element.get("listed") else VERSION_NOW_NOTES[verdict]
                found.append((version, VERSION_SAME_NOTE if version == flagged else note))
        texts = _distinct("%s（%s）" % pair for pair in found)
        return [Field(VERSION_NOW_LABEL, _join(texts))] if any(version != flagged for version, _note in found) else []

    def confidence_items(self, view):
        """確度の根拠と、検証の記録"""
        finding = view["finding"]
        confidence = finding.get("confidence") or {}
        history = [item for item in confidence.get("history") or [] if isinstance(item, dict)]
        # 検証の後は、確度の根拠が「検証」に替わる。元の調べ方が分かるように、履歴の順に並べる（検証の判断は、下の行に書くので重ねない）
        bases = _distinct([item.get("reason") for item in history if item.get("reason") in BASIS_LABELS] + [confidence.get("basis")])
        if isinstance(finding.get("verification"), dict):
            bases = [basis for basis in bases if basis not in VERIFIER_BASES] or bases
        items = [Field("調べ方", " → ".join(BASIS_LABELS.get(basis, "記録の理由（ほか）") for basis in bases) or "記録なし")]
        items += [Text(MALICIOUS_TRUST)] if self.is_malicious(view) else []
        if len(set(item.get("level") for item in history)) > 1:
            steps = ["%s（%s）" % (state_map.confidence_label(item.get("level")), self.r.local_date(item.get("at"))) for item in history]
            items.append(Field("確度の履歴", " → ".join(steps)))
        analysis = finding.get("analysis") or {}
        if _count(analysis.get("dataflow_unverified")):
            items.append(Text("経路の引用のうち %d 件は対象の内容と照合できず、根拠に使っていません" % analysis["dataflow_unverified"]))
        if _count(analysis.get("quote_occurrences")) > 1:
            items.append(Text("同じ引用が %d 箇所にあります（所在は候補の行に最も近い 1 箇所）" % analysis["quote_occurrences"]))
        verification = finding.get("verification")
        if isinstance(verification, dict):
            gates = verification.get("gates") or {}
            gate_text = _join("%s %s" % (gate.upper(), GATE_LABELS.get(gates.get(gate), "記録なし")) for gate in ledger_mod.GATES)
            items.append(Field("別の AI による検証", "%s（%s）" % (DECISION_LABELS.get(verification.get("decision"), "記録なし"), VERIFIED_NOTE)))
            items.append(Field(GATES_LABEL, "%s（検証したエージェントの判断: %s）" % (gate_text, DECISION_LABELS.get(verification.get("requested"), "記録なし"))))
            if _count(verification.get("evidence_unverified")):
                items.append(Text("検証の引用のうち %d 件は対象の内容と照合できず、使っていません" % verification["evidence_unverified"]))
            if isinstance(verification.get("note"), str) and verification["note"].strip():
                items.append(Prose(NOTE_LABEL, verification["note"]))
        else:
            items.append(Field("別の AI による検証", "行っていません"))
        return items

    def spot(self, spot):
        content = SpotContent()
        content.spot = spot
        content.number = spot.number
        content.place = self.spot_place(spot)
        content.also = [self.key_title(key, spot.views) for key in spot.also()]  # 同じ場所にある、親とは別の問題の名前（一覧でも分かるように）
        content.level = level_of(spot.views)
        content.confidence = confidence_of(spot.views)
        content.state = state_of(spot.views)
        content.rows = [(view["id"], self.what(view), view["level"], view["confidence"], self.r.status_text(view)) for view in spot.views]
        content.basis = merged(spot.views, self.basis_items)
        content.severity = merged(spot.views, self.severity_items)
        content.remedy = merged(spot.views, self.remedy_items)
        for key in spot.also():
            # 親と違う観点の一般的な対策（親の対策には無いので、この箇所に書く）
            if key[0] == grouping.KIND_VIEWPOINT and self.viewpoint(key[1]).get("fix"):
                ids = tuple(view["id"] for view in spot.views if grouping.key_of(view) == key)
                item = Field(FIX_LABEL, self.viewpoint(key[1])["fix"])
                block = next((block for block in content.remedy if block.ids == ids), None)
                if block is None:
                    content.remedy.append(Block(ids, [item]))
                else:
                    block.items.append(item)
        content.tests = merged(spot.views, self.test_items)
        content.absent = merged([view for view in spot.views if view["state"] in ACTIVE_STATES], self.absent_items)
        content.grounds = merged(spot.views, self.confidence_items)
        content.recheck = whole(spot.views, self.regression_items)
        return content

    # ---- 指摘（親）----

    def references(self, group):
        """指摘の観点の ID と、基準の ID（CWE・OWASP・ASVS）。どちらも重複なし"""
        viewpoints, standards = [], []
        for view in group.views:
            klass = view["finding"]["class"]
            viewpoints.append(klass["viewpoint_id"])
            for name in ("cwe", "owasp", "asvs"):
                standards += list(klass.get(name) or [])
        return _distinct(viewpoints), _distinct(standards)

    def group_rows(self, group, content):
        """見出し表"""
        spots = group.spots
        level = severity.label(content.level)
        levels = [level_of(spot.views) for spot in spots]
        if len(set(levels)) > 1:
            level += "（%s）" % tally(levels, severity.label, LEVELS)
        confidences = [confidence_of(spot.views) for spot in spots]
        confidence = state_map.confidence_label(content.confidence)
        if len(set(confidences)) > 1:
            confidence += "（%s）" % tally(confidences, state_map.confidence_label, _CONFIDENCE_ORDER)
        if content.waiting:
            confidence += "（%s）" % TENTATIVE_NOTE
        elif "tentative" in confidences:
            confidence += "。推定の該当箇所は、%s" % TENTATIVE_NOTE
        rows = [
            ("該当箇所", "%d か所（%s）" % (len(spots), spots[0].number if len(spots) == 1 else "%s〜%s" % (spots[0].number, spots[-1].number))),
            ("重大度", level),
            ("確度", confidence),
            ("状態", self.r.state_tally(spots)),
        ]
        rows += list(zip(HANDLING_HEADS, content.handling or ([nothing_left(content, "")] if content.left else [])))
        # 台帳の raised_by は、重大度が上がったときにしか書き換わらない。並び順と同じく、今の照会元の記録から決める
        found = [view["finding"] for view in unresolved(group.views)]
        raised = [RAISED_LABELS["malicious"]] if any(severity.malicious(finding) for finding in found) else []
        raised += [RAISED_LABELS["kev"]] if any(severity.kev_listed(finding) for finding in found) else []
        raised += [RAISED_LABELS["epss"]] if any(severity.epss_score(finding) is not None for finding in found) else []
        if raised:
            rows.append((RAISED_LABEL, _join(raised)))
        return rows

    def related_items(self, group):
        """参考情報: 診断項目・基準（原典へのリンク）・パッケージ・出典の注記と、診断項目の説明（詳細だけ）"""
        viewpoints, standards = self.references(group)
        items = [Field("診断項目", _join("%s %s" % (viewpoint_id, self.viewpoint(viewpoint_id).get("title") or "") for viewpoint_id in viewpoints))]
        found = links.standard_links(standards)
        items += [Links("関連する基準", tuple(found))] if found else []
        packages = links.package_links(group)
        items += [packages] if packages else []
        items += self.attribution_items(group)
        detection = self.viewpoint(group.key[1]).get("detection") if group.kind == grouping.KIND_VIEWPOINT else None
        return items + ([Field(DETECTION_LABEL, detection)] if isinstance(detection, str) and detection else [])

    def attribution_items(self, group):
        """出典の注記（記録の規則 3）: 使った観点の出典の表示（資料名・提供者・AI 要約か加工の旨）と原典の URL"""
        items = []
        for viewpoint_id in self.references(group)[0]:
            viewpoint = self.viewpoint(viewpoint_id)
            attribution = viewpoint.get("attribution")
            if not isinstance(attribution, str) or not attribution:
                continue
            urls = [links.readable(url) for url in viewpoint.get("source_urls") or [] if isinstance(url, str) and url.startswith("https://")]
            # 原典が 2 つ以上なら、どこの資料かをホスト名（開くページの物）で示す
            hosts = [url.split("/")[2] for url in urls]
            shown = []
            for index, (host, url) in enumerate(zip(hosts, urls)):
                # 同じホストの資料が 2 つ以上なら、番号で分ける（同じ文が別の行き先を指さないように）
                nth = " %d" % (hosts[: index + 1].count(host)) if hosts.count(host) > 1 else ""
                shown.append(("原典（%s%s）" % (host, nth) if len(urls) > 1 else "原典", url))
            items.append(Links("出典の注記", ((attribution, None),) + tuple(shown)))
        return _distinct(items)

    def fixed_versions_item(self, view):
        """依存の指摘の、修正が入った版（この実行の照会の結果にある勧告だけ。無ければ None）"""
        package, source = grouping.package_of(view), view["finding"].get("source") or {}
        if package is None:
            return None
        versions = self.r.fixed_versions(package, source.get("advisory_id"))
        if versions is None:
            return None
        return Field(FIXED_IN_LABEL, _join(versions) or "照会元に記録がありません")

    def overview_items(self, group):
        """指摘の要点（数と、ほかの指摘との関係）。依存は、使われ方をどこまで確かめたかも書く（対応の判断に要るため）"""
        items = []
        if group.kind == grouping.KIND_PACKAGE:
            items.append(self.usage_item(group))
            items += self.reach_items(group)
        else:
            items.append(Text("「%s」に当たる記述を、%d か所で検出しました。" % (self.title(group), len(group.spots))))
        for key, _count_of in group.also():
            numbers = [spot.number for spot in group.spots if key in spot.also()]
            shown = _join(numbers[:ALSO_SHOWN] + (["ほか %d か所" % (len(numbers) - ALSO_SHOWN)] if len(numbers) > ALSO_SHOWN else []))
            items.append(Text("%s は「%s」にも当たります（その該当箇所に併記しています）。" % (shown, self.key_title(key, group.views))))
        for spot in group.linked:
            items.append(Text("指摘 %d の該当箇所 %s も、この指摘に当たります（重ねて書かず、指摘 %d に記載しています）。" % (spot.group.number, spot.number, spot.group.number)))
        return items

    def usage_item(self, group):
        """依存の、指摘した版が当たる勧告の数。修正確認済みの版は入れない（どれも修正確認済みなら、その版の事を書く）。今も使っているかは、直した
        という申告の後では分からないので、「使っている」と書かない"""
        views = unresolved(group.own_views())
        package, ids = grouping.package_of(views[0]), frozenset(view["id"] for view in views)
        versions = _distinct(grouping.package_of(view).get("version") for view in views)
        count = sum(1 for spot in group.spots if any(view["id"] in ids for view in spot.views))
        return Text(
            "%s（%s）の版 %s は、公開された勧告 %d 件に当たります（%d か所）。"
            % (package.get("name"), package.get("ecosystem"), _join(versions), len(self.incidents(views)), count)
        )

    def incidents(self, views):
        """依存の指摘を、同じ事案の勧告（別名が重なる物。本プラグインの侵害版の一覧の項目は、もとになった勧告と同じ物）ごとにまとめた並び"""
        found = []
        for view in views:
            names = incident_names(view["finding"].get("source") or {}, self.r.m.get("compromised_names")) or frozenset([view["id"]])
            same = [other for other in found if other[0] & names]
            merged = (names.union(*(other[0] for other in same)), [item for other in same for item in other[1]] + [view])
            found = [other for other in found if not other[0] & names] + [merged]
        return [members for _names, members in found]

    @staticmethod
    def reach_items(group):
        """依存の、使っている所をどこまで確かめたか（悪性と報告された版・経路を追跡した勧告・確度は追跡済みだが今の分析では照合し切れない勧告・名前と
        版の一致だけの勧告を分ける）"""
        views = unresolved(group.own_views())
        harmful = DEPS_MALICIOUS if views[0]["state"] in ACTIVE_STATES else DEPS_MALICIOUS_FIXED
        order = (harmful, DEPS_TRACED, DEPS_LOST, DEPS_UNSEEN)
        told = dict((note, []) for note in order)
        for view in views:
            finding = view["finding"]
            note = DEPS_TRACED if severity.applies(finding) else DEPS_LOST if severity.traced(finding) else DEPS_UNSEEN
            told[harmful if severity.malicious(finding) else note].append((finding.get("source") or {}).get("advisory_id") or view["id"])
        used = [note for note in order if told[note]]
        if len(used) == 1:
            return [Text(used[0])]
        return [Text("%s: %s" % (_join(_distinct(told[note])), note)) for note in used]

    def impact_items(self, group):
        """想定される影響: 親の観点（依存は勧告）の文。あわせて当たる観点の文は、分けて添える（親の文と取り替えない）"""
        items = [Text(self.r.impact_sentence(group, group.views) + "。")]
        for key, _spots in group.also():
            text = consequences.of(key[1]) if key[0] == grouping.KIND_VIEWPOINT else None
            if text:
                items.append(Field(ALSO_IMPACT_LABEL % self.key_title(key, group.views), text + "。"))
        return items

    def remedy_of_group(self, group):
        items = []
        fixes = self.r.fixes_of([view for view in unresolved(group.views) if grouping.package_of(view) is not None])
        if fixes:
            items.append(Field(FIXED_IN_LABEL, fixes))
        for viewpoint_id in _distinct(view["finding"]["class"]["viewpoint_id"] for view in group.own_views()):
            fix = self.viewpoint(viewpoint_id).get("fix")
            if isinstance(fix, str) and fix:
                items.append(Field(FIX_LABEL, fix))
        return items

    def verify_of_group(self, group):
        items = [Text(RETEST_NOTE)] if any(view["state"] in ACTIVE_STATES for view in group.views) else []
        for viewpoint_id in _distinct(view["finding"]["class"]["viewpoint_id"] for view in group.own_views()):
            verify = self.viewpoint(viewpoint_id).get("verify")
            if isinstance(verify, str) and verify:
                items.append(Field(VERIFY_LABEL, verify))
        return items

    @staticmethod
    def hoist(target, spots, name):
        """案のある該当箇所のすべてに同じ対策・試験の案は、親に 1 回だけ書いて該当箇所から外す。該当箇所が 1 か所だけの指摘も同じ（案の置き場所を、
        どの指摘でもそろえるため。ただし、その場所の一部の指摘だけの案は、持ち主が分かるように該当箇所に残す）"""
        having = [spot for spot in spots if proposals(getattr(spot, name))]
        single = len(spots) == 1
        if not having or (len(having) < 2 and not single):
            return
        where = "" if single else "（すべての該当箇所に共通）" if len(having) == len(spots) else "（%s に共通）" % _join(spot.number for spot in having)
        for item in _distinct(proposals([block for block in getattr(having[0], name) if not single or not block.ids])):
            if not all(item in proposals(getattr(spot, name)) for spot in having):
                continue
            target.append(item._replace(label=item.label + where))
            for spot in having:
                blocks = [Block(block.ids, [other for other in block.items if other != item]) for block in getattr(spot, name)]
                setattr(spot, name, [block for block in blocks if block.items])

    @staticmethod
    def retest_commands(group):
        """直していない指摘を再確認する命令（1 回で指定できる数を超えたら分ける）"""
        ids = [view["id"] for view in group.views if view["state"] in ACTIVE_STATES]
        parts = [ids[start : start + MAX_RETEST_IDS] for start in range(0, len(ids), MAX_RETEST_IDS)]
        out = []
        for index, part in enumerate(parts, 1):
            label = RETEST_HEAD + "%s）" % ("。%d 回に分ける %d 回目" % (len(parts), index) if len(parts) > 1 else "")
            out.append(Command(label, "%s ids=%s" % (names.command("retest"), ",".join(part))))
        return out

    def group(self, group):
        content = GroupContent()
        content.group = group
        content.number = group.number
        content.title = self.title(group)
        content.level = level_of(group.views)
        content.confidence = confidence_of(group.views)
        content.state = state_of(group.views)
        content.waiting = group_waiting(group)
        content.handling = self.r.handling(group)
        content.left = None if content.handling else self.r.left_step(group)
        content.kev = self.r.has_kev(group)
        content.rows = self.group_rows(group, content)
        content.spots = [self.spot(spot) for spot in group.spots]
        content.overview = self.overview_items(group)
        content.impact = self.impact_items(group)
        content.remedy = self.remedy_of_group(group)
        self.hoist(content.remedy, content.spots, "remedy")
        content.verify = self.verify_of_group(group)
        self.hoist(content.verify, content.spots, "tests")
        content.verify += self.retest_commands(group)
        content.related = self.related_items(group)
        return content

    def common_items(self):
        """どの指摘にも共通の留意事項（4 章の初めに 1 回だけ書く）。確認していない範囲は分野で違うので、2 つ以上の分野の指摘があれば、
        どの分野の話かを書く（依存は、指摘ごとに書く）"""
        found = set(view["area"] for view in self.r.listed)
        areas = [area for area in UNSEEN_LABELS if area in found]
        unseen = [("%s: " % UNSEEN_OF[area] if len(found) > 1 else "") + UNSEEN_LABELS[area] for area in areas]
        return [Text(text) for text in COMMON_NOTES + tuple(unseen)]


def local_date(text, tz):
    """日時か日付の文を、利用者の地域の日付にする（形が違えば「日付不明」）"""
    if isinstance(text, str) and len(text) == 10:
        return text
    moment = moment_of(text)
    return moment.astimezone(tz).date().isoformat() if moment is not None else "日付不明"


def moment_of(text):
    """日時の文（UTC。秒の小数は無くてもよい）の値。形が違えば None"""
    if not isinstance(text, str):
        return None
    try:
        return jsonio.parse_iso_utc(text if "." in text else text[:-1] + ".000" + text[-1:])
    except jsonio.JsonError:
        return None
