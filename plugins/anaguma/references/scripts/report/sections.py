# 報告書の、指摘のほかの節（留意事項・診断の概要・受容と撤回・診断範囲・付録）の中身。節の名前と順は report/outline.py
# - 詳細（detail.md）と HTML の報告書が共通で使う部品（report/parts.py）の並びを作る。文は伏せる前の文のまま渡し、伏せる・記号を
#   逃がす・HTML のエスケープは、書き出す側が部品ごとに行う
# - report_render の Report に足す部分（材料 self.m と、集計 self.coverage・self.views などを読む）。書き込みも通信もしない
# - operator=False は、顧客に渡す HTML の形: 受託側の手元の記録・理由コード・理由の「何が起きたか」と「次の手段」・観点表の説明文を除く
#   （除いた物は詳細にある）。何をどれだけ診断していないかは、どちらの形でも落とさない
# - 判定不能・未実施・未照合を「該当なし」「解消」と言い換えない
# - 語: 観点表の「観点」は報告書では「診断項目」、「網羅の状況」は「診断範囲」と書く（内部の名前を報告書に出さない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re
from datetime import timezone

from core import fixedtext, jsonio, reasons
from inventory import inventory as inventory_mod
from inventory import work as work_mod
from ledger import acceptance, coverage, severity
from report import links
from report.findings import WITHDRAWN_LABEL
from report.parts import Entry, Field, Heading, Links, Mark, Para, See, Table, Text
from report.parts import count_of as _count
from report.parts import dict_of as _dict
from report.parts import join_text as _join
from runlog import run_log
from scope import consent as consent_mod
from scope import plan as plan_mod

# 顧客の資産の診断範囲の行（audit と retest の両方。版を約束しない形）。詳細の 3 要素の影響は、一覧が
# null なので場面の文（retest は計画〔B14〕と同じ scope/consent.py の文、audit は下の文）
CUSTOMER_DYNAMIC_LINE = "顧客の環境への動的確認（要求を送る確かめ）: この版では未対応"
CUSTOMER_DYNAMIC_AUDIT_IMPACT = "動的確認を行わず、静的・依存・設定の診断だけを行う"
AREA_LABELS = {"static": "静的", "deps": "依存", "config": "設定"}
AREA_TEXTS = {"static": "静的（コードの読解）", "deps": "依存（公開の脆弱性情報との照合）", "config": "設定（設定ファイルの読解）"}  # 診断方法と診断範囲に出す説明
REPORT_ONLY_LABEL = "報告書の再生成（report-only）"
TOOLS_TEXT = "併用ツールなし。静的レビューは AI がコードを読んで行います（人の専門家による確認は含みません）"
BENCH_NOTE = "測定していません（診断項目ごとの誤検知率の実測は、この報告書に含みません）"
UNSUPPORTED = "対象外（この版では未対応）"
MANUAL_NOTE = "手動確認が必要"  # 対象外の診断項目の区分（確認の仕方は、プラグインの観点表 references/knowledge/viewpoints.md）
OUT_OF_SCOPE_RESULT = "対象外（リポジトリの内容から判定できない）"  # P3 の観点の結果
# 参照資料の IPA の資料の注記の頭（記録の規則 3: IPA を参照した記述は資料名・IPA・URL と AI 要約の注記を表示する）
IPA_SOURCE_NOTE = "IPA の資料（資料名・URL は上の一覧）を基にした記述: "
# 既知の侵害版の一覧が 0 件のときの注記（読めた一覧に項目が無いときだけ、依存を診断した実行の診断方法に添える）
COMPROMISED_EMPTY_NOTE = ("既知の侵害版の一覧: 0 件（この版は名前と版で照合する項目を持ちません。依存の勧告の照会〔OSV。悪性のパッケージの記録を含む〕は"
                          "別に行っており、0 件は侵害版が無いことを意味しません）")
COMPROMISED_NOTE = "既知の侵害版の一覧: %d 件（名前と版で照合した項目の数。一致が無いことは、侵害版が無いことを意味しません）"
CVSS_LEGEND = "この版は CVSS の自己評価を出しません"
DETECTION_NOTE = "秘密と個人情報の検出は既知の形式に限ります。形式の外の値は伏せられないことがあります。"  # evidence/masking.md
PENDING_FILES_SHOWN = 10  # 取り込みの終わっていない packet のファイルの表示の上限（残りは件数）
NOT_REVIEWED_RELEASE = "対象外"  # 観点表の版区分「対象外」（本プラグインの診断の対象にしない）
REFERENCE_NOTE = "診断に使った資料（診断項目の一覧・出典一覧など）: "  # 資料の側の不備の知らせの頭（対象の問題と読み違えない形）
# 重大度の英語の横に添える語（IPA の CVSS v3 の深刻度の語。頭文字だけでは、専門でない読み手に重さが伝わらない）と、対応の目安
LEVEL_WORDS = {"critical": "緊急", "high": "重要", "medium": "警告", "low": "注意"}
WHEN_UNKNOWN = "重大度を人が決めてから"
WHEN_LABELS = {
    "critical": "直ちに",
    "high": "次のリリースまで",
    "medium": "計画的に（次の改修の機会）",
    "low": "余裕のあるときに",
    "unclassified": WHEN_UNKNOWN,
    "unrated": WHEN_UNKNOWN,
}
# 評価基準の表（重大度の表は上の 2 つから作る）。名前は ledger の表示の語と同じ
CONFIDENCE_ROWS = (
    ("再現済み", "検証環境で、データを壊さない方法で再現したもの"),
    ("追跡済み", "入力から危険な処理までの経路を、コードで追跡したもの"),
    ("推定", "パターンや助言との一致だけか、経路の追跡が途中のもの。診断担当者が確認するまで、修正の依頼と評価に使わない"),
)
STATE_ROWS = (
    ("未対応", "修正を確認していないもの"),
    ("修正確認待ち", "修正したと考えられるが、再確認が済んでいないもの"),
    ("修正確認済み", "再確認で、修正を確認したもの（確認した範囲を併記する）"),
    ("受容", "理由・承認者の役割・期限を定めて、対応しないと決めたもの"),
    ("撤回", "誤検知と判断したもの"),
)
ACTIVE_NOTE = "「対応が必要な指摘」は、状態が未対応か修正確認待ちの指摘です。"
# 指摘の一覧の 2 つの組（番号はこの順に付く）と、まとめ方と並び順の文
LIST_GROUPS = ("追跡済み・再現済みの指摘と、修正確認済みの指摘", "推定の指摘（対応が必要な該当箇所が、すべて推定のもの）")
ORDER_NOTE = "同じ内容の指摘を 1 つにまとめ、該当箇所をその下に並べています。並び順は、KEV の掲載、EPSS、重大度の順です。修正確認済みだけの指摘は後ろに置いています"
TERMS = (
    ("指摘・該当箇所", "指摘は、同じ原因と対策の問題を 1 つにまとめたもの。該当箇所は、その問題がある場所（ファイルと行、または部品の版）"),
    ("指摘 ID", "指摘 1 件ごとに付く番号（BB-…）。1 か所に 2 件以上付くことがある。再確認の指定に使う"),
    ("診断項目", "診断で確認する項目"),
    ("再確認（retest）", "修正の後に、同じ診断項目で確認し直す診断"),
    ("判定不能", "確認の前提がそろわず、判定できなかったもの。修正の確認に数えない"),
    ("未実施", "この実行で判定していないもの（異常なしの意味ではない）"),
    ("対象外", "この診断で扱わないもの（異常なしの意味ではない）"),
    ("動的確認", "動いている環境に要求を送って確認すること。コードを読むだけの確認は静的"),
    ("コミット・作業ツリー", "コミットは Git に記録したコードの版（番号で指す）。作業ツリーは、記録する前の変更も含む手元のファイル"),
    ("CWE", "弱点の種類に付けた世界共通の番号"),
    ("CVSS", "脆弱性の深刻さを 0〜10 で表す世界共通の点数。この報告書は照会元の値を示すだけで、自分では付けない"),
    ("KEV", "実際に悪用されたことが確かめられた脆弱性の一覧（米国の CISA が公開）"),
    ("EPSS", "今後 30 日のうちに悪用される見込みの推定値（FIRST が公開）"),
)


_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def local_time(moment, tz):
    local = moment.astimezone(tz or timezone.utc)
    offset = local.strftime("%z") or "+0000"
    return "%s（UTC%s:%s）" % (local.strftime("%Y-%m-%d %H:%M"), offset[:3], offset[3:5])


def reference_problems(fresh):
    """参照資料の欄の不正と読めない資産の件数の部品（材料は refresh_scan.freshness_summary。0 の項は書かない）。無ければ空の一覧。
    形の違う値からは件数を作らない"""
    fresh = _dict(fresh)
    out = []
    if _count(fresh.get("invalid")):
        out.append("記入の不備 %d 件" % _count(fresh.get("invalid")))
    errors = fresh.get("asset_errors")
    if isinstance(errors, list) and errors:
        out.append("読めない資産 %d 件" % len(errors))
    return out


def reference_note(fresh):
    """留意事項の参照資料の行。資料の欄の不正か読めない資産があるときだけ出し（診断の質に関わる）、無ければ None。
    確認の目安（next_review_due）を過ぎた資料の件数と、点検の記録（last_checked）は出さない"""
    problems = reference_problems(fresh)
    return REFERENCE_NOTE + _join(problems) if problems else None


def reference_dates_text(fresh):
    """付録の参照資料の確認日の行。確認日（last_reviewed）の最も古い日（日付の形でなければ「不明」）と、欄の不正・
    読めない資産の件数（0 でないときだけ同じ行に足す）。確認の目安を過ぎた資料の件数と内訳は出さない"""
    oldest = _dict(fresh).get("oldest_reviewed")
    try:
        jsonio.parse_date(oldest)
    except jsonio.JsonError:
        oldest = "不明"
    return _join(["参照資料の確認日: 最も古い確認日 " + oldest] + reference_problems(fresh))


def _line_numbers(value, limit=10):
    if not isinstance(value, list):
        return ""
    return _join("%d" % item for item in value[:limit] if isinstance(item, int) and not isinstance(item, bool))


def labelled(line):
    """「見出し: 文」の形の 1 行の部品（Markdown の行は Text と同じ。HTML は見出しを左にそろえる）"""
    label, sep, text = line.partition(": ")
    return Field(label, text) if sep and text and "。" not in label else Text(line)


def stop_items(stop, operator=True):
    """理由コードの 3 要素（何が起きたか・影響・次の手段）の部品。operator=False は影響の文だけ（顧客に渡す HTML）"""
    return [labelled(line) for line in reasons.display_lines(stop)] if operator else [Text(stop["impact"])]


class ReportSections(object):
    """report_render.Report の、指摘のほかの節"""

    # ---- ヘッダ・留意事項 ----

    def customer_items(self):
        """顧客と承諾（顧客の資産だけ）"""
        customer = self.customer
        return [
            Field("顧客", "%s（%s）" % (customer["name"], customer["word"])),
            Field("承諾の参照", customer["document_ref"]),
            Field("承諾の記録", customer["recorded"]),
            Text("承諾者の役割: %s・承諾書を確かめた者の役割: %s" % (customer["approver_role"], customer["verified_by_role"])),
        ]

    def reading_items(self):
        """結果の読み方（どの報告書にも出す留意事項）: どう診断したか・固定文 FT-C1〜C3・どこまで診断したか"""
        return [Text(self.method_sentence())] + [Text(fixedtext.get(ft)) for ft in ("FT-C1", "FT-C2", "FT-C3")] + [
            See(self.coverage_sentence() + "内訳は", "coverage", "を参照してください。")
        ]

    def note_items(self, operator=True):
        """留意事項: 結果の読み方に続けて、この実行の注記（1 件 1 行。上限で止めたときは、詳細にだけ 3 要素を足す）。operator=False は契約の
        未確認の警告（固定文 W）も除く"""
        limit = self.limit_info()
        items = self.reading_items()
        for line in self.notes(contract=operator):
            work = self.m["tmp"]["work"]
            if operator and limit and line == limit and isinstance(work, dict) and isinstance(work.get("limit"), dict):
                items.append(Entry(line, stop_items(self.book.stop("LIMIT_EXCEEDED", impact=limit))))
            else:
                items.append(Text(line))
        return items

    def undone_items(self, operator=True):
        """終わっていないことの一覧（取り込みの終わっていない packet・判定できていない再確認の対象・未実施の診断項目）。未実施の診断項目は、
        詳細では理由ごとに ID をまとめ、HTML では題名と理由の表にする"""
        items = []
        if self.pending:
            head = "取り込みの終わっていない packet の一覧（%d 件。範囲は未判定）:" % len(self.pending)
            items += [Heading("取り込みの終わっていない packet"), Entry(head, [Text(self.pending_text(item)) for item in self.pending])]
        cov = self.coverage
        if cov["kind"] == "retest" and cov["pending"]:
            items += [Heading("判定できていない再確認の対象"), Field("指摘 ID", _join(item["id"] for item in cov["pending"]))]
        if cov["kind"] != "audit" or not cov["not_performed"]:
            return items
        items.append(Heading("未実施の診断項目"))
        if not operator:
            rows = [(row["viewpoint_id"], row.get("title") or row["viewpoint_id"], self.reason_label(row)) for row in cov["not_performed"]]
            return items + [Table(("ID", "診断項目", "理由"), rows, ())]
        groups = {}
        for row in cov["not_performed"]:
            groups.setdefault(self.reason_label(row), []).append(row["viewpoint_id"])
        return items + [Field("%s（%d 項目）" % (label, len(ids)), _join(ids)) for label, ids in groups.items()]

    @staticmethod
    def pending_text(item):
        """取り込みの終わっていない packet の 1 行（packet・担当・段・試行・待ちの種類・ファイル・診断項目の数）"""
        files = [path for path in item.get("files") or [] if isinstance(path, str)]
        shown = _join(files[:PENDING_FILES_SHOWN])
        if len(files) > PENDING_FILES_SHOWN:
            shown += "・ほか %d 件" % (len(files) - PENDING_FILES_SHOWN)
        stage = "結果の取り込み待ち" if item.get("stage") == "ingest" else "出力の不正を記録し、再発行待ち"
        if isinstance(item.get("viewpoints"), list):
            scope = "診断項目 %d 件" % len(item["viewpoints"])
        else:
            scope = "packet のファイルを読めないため、その段の診断項目すべて"
        return "%s（%s・%s の段・%d 回目の試行・%s）: ファイル %d 件（%s）・%s" % (
            item["id"],
            item.get("agent") or "担当の記録なし",
            work_mod.PHASE_LABELS.get(item.get("area"), "段の記録なし"),
            _count(item.get("attempt")),
            stage,
            len(files),
            shown or "記録なし",
            scope,
        )

    # ---- 診断の概要 ----

    def criteria_items(self):
        """評価基準: 重大度・確度・状態の意味と、伏せた値の表記"""
        rows = [("%s（%s）" % (severity.label(level), word), WHEN_LABELS[level]) for level, word in LEVEL_WORDS.items()]
        rows.append(("・".join(severity.label(level) for level in severity.NON_LEVELS), WHEN_UNKNOWN))
        items = [
            Heading("重大度"),
            Table(("重大度", "対応の目安"), rows, ()),
            Field(
                "自社のコードと設定",
                "決定表（影響と前提条件・露出・扱うデータ）で決めています。%s%s。本プラグインの基準で決められないものは「未分類」、入力が欠けたものは「未評価」で、低くは付けていません"
                % ("".join("%sです。" % notice for notice in self.m["decision_notices"]), CVSS_LEGEND),
            ),
        ]
        items.append(Field("依存", "照会元の区分です。CVSS は照会元の値（版・ベクトル・出典・取得日）を FIRST の仕様のまま示し、未検算です"))
        if self.m["decision_status"] == "draft":
            items.append(Text("重大度は目安です（決定表の値は見直しの途中です）。最終の重大度は、業務への影響に照らして人が決めてください。"))
        items += [Heading("確度"), Table(("確度", "意味"), CONFIDENCE_ROWS, (1,)), Heading("状態"), Table(("状態", "意味"), STATE_ROWS, (1,)), Text(ACTIVE_NOTE)]
        masked = [Text(fixedtext.get("FT-E1")), Text(fixedtext.get("FT-E2"))] if self.views else []
        return items + [Heading("伏せた値の表記")] + masked + [Text(DETECTION_NOTE)]

    def target_items(self, operator=True):
        """診断対象: 対象・版・技術スタック・対象ファイルの数"""
        m = self.m
        items = [Field("対象", self.display_name()), Field("対象の版", self.revision_text())]
        inventory = m["tmp"]["inventory"]
        if not isinstance(inventory, dict):
            if not m["report_only"]:
                items.append(Field("対象ファイル", "記録がありません（%s）" % ("読めません" if m["tmp_status"]["inventory"] == "invalid" else "この実行では作っていません")))
            return items
        languages = [item for item in inventory.get("languages") or [] if isinstance(item, str)]
        if languages:
            items.append(Field("技術スタック", "%s（ファイルの種類から判定）" % _join(languages)))
        counts = _dict(inventory.get("counts"))
        items.append(
            Field(
                "対象ファイル",
                "%d 件（読み取り %d 件・パターンの照合 %d 件・候補 %d か所）%s"
                % (
                    _count(counts.get("files")),
                    _count(counts.get("read")),
                    _count(counts.get("scanned")),
                    _count(counts.get("candidates")),
                    "" if inventory.get("complete") is not False else "。上限で打ち切り（未完了）",
                ),
            )
        )
        if operator and _count(counts.get("claude_ide")):
            items.append(Field("Claude Code・IDE の設定", "%d ファイル" % counts["claude_ide"]))
        return items

    def method_items(self, operator=True):
        """診断方法。operator=False は、受託側の手元の記録（対話の別・検査の状態〔Claude Code の版を含む〕・権限モード）を除く（顧客に渡す HTML）"""
        m = self.m
        cov = self.coverage
        if m["report_only"]:
            kinds = "この実行では診断していません（台帳の今の状態を示します）"
        elif cov["kind"] == "retest":
            kinds = "再確認（修正の後の静的な再検査と、条件を満たすときの動的な再確認）"
        else:
            kinds = _join(AREA_TEXTS[area] for area in cov["areas"]) or "選んでいません"
        start = None
        for step in m["state"].get("steps") or []:
            if step.get("cmd") == "session start":
                start = step.get("at")
                break
        began = local_time(jsonio.parse_iso_utc(start), self.tz) if jsonio.is_time(start) else "開始の記録なし"
        items = [
            Field("診断の種類", kinds),
            Field("期間", "%s 〜 %s" % (began, local_time(m["now"], self.tz))),
            Field("使用ツール", TOOLS_TEXT),
            Field("外部への照会", self.intel_text()),
        ]
        collation = m["collation"]
        if isinstance(collation, dict) and (collation.get("sent") or collation.get("planned")):
            items += [labelled(line) for line in run_log.collation_lines(collation)]
        # 依存を診断した実行では、照合に使った侵害版の一覧の件数を出し、一致しないことの意味を添える（依存の勧告の照会は別に働く）
        deps_run = "deps" in (m["args"].get("areas") or []) or isinstance(m["tmp"]["intel_results"], dict)
        if m.get("compromised_count") == 0 and deps_run:
            items.append(labelled(COMPROMISED_EMPTY_NOTE))
        elif m.get("compromised_count") and deps_run:
            items.append(labelled(COMPROMISED_NOTE % m["compromised_count"]))
        items.append(Field("誤検知率", BENCH_NOTE))
        if operator:
            items += [
                Field("対話・非対話", run_log.ATTENDED_LABELS.get(m["attended"], "判定不能")),
                labelled(self.b2_line()),
                labelled(self.permission_text()),
            ]
        return items

    def client_version(self):
        m = self.m
        record = m["tmp"]["preflight"] or {}
        if isinstance(record.get("client_version"), str) and record["client_version"]:
            return record["client_version"]
        attended = m["state"].get("attended") if isinstance(m["state"].get("attended"), dict) else {}
        if isinstance(attended.get("client_version"), str) and attended["client_version"]:
            return attended["client_version"]
        header = m["header"] or {}
        return header.get("client_version") or run_log.CLIENT_UNKNOWN

    def b2_line(self):
        record = self.m["tmp"]["preflight"] or {}
        b2 = record.get("b2") if isinstance(record.get("b2"), dict) else {}
        if isinstance(b2.get("line"), str) and b2["line"]:
            return b2["line"]
        return plan_mod.b2_line(self.m["state"].get("hook"), self.m["permission_mode"], self.client_version())

    def permission_text(self):
        capability = self.m["capability"]
        if not isinstance(capability, dict):
            mode = self.m["permission_mode"]
            note = plan_mod.harness_note(mode)
            return "権限モードの記録: %s%s" % (mode or "記録なし", "（%s）" % note if note else "")
        permission = capability.get("permission_mode") or {}
        text = "権限モードの記録: canary %s・probe %s" % (permission.get("canary") or "記録なし", permission.get("witness") or "送信なし")
        if capability.get("harness_note"):
            text += "（%s）" % capability["harness_note"]
        return text

    def intel_text(self):
        m = self.m
        results = m["tmp"]["intel_results"]
        intel = (m["plan"] or {}).get("intel") or {}
        if isinstance(results, dict):
            summary = results.get("query_summary") or {}
            by_destination = summary.get("by_destination") or {}
            sent = ["%s %d 回" % (dest, _count(count)) for dest, count in sorted(by_destination.items())]
            counts = results.get("counts") or {}
            failed, not_approved = self._intel_failures()
            return "照会 %d 回（%s）。パッケージ %d 件（助言あり %d 件・照会の失敗 %d 件・照会の承認なし %d 件）。送ったのはパッケージの名前・版・エコシステムと公開の ID だけです" % (
                _count(summary.get("requests")),
                _join(sent) or "宛先の記録なし",
                _count(counts.get("packages")),
                _count(counts.get("with_advisories")),
                failed,
                not_approved,
            )
        if m["mode"] == "audit" and "deps" not in self.coverage.get("areas", []):
            return "依存の診断をしていないため、照会していません（0 件）"
        if intel.get("query") is False:
            return "照会していません（照会せずに実行。0 件）"
        return "照会の記録がありません"

    def _deferred_lockfiles(self):
        doc = self.m["tmp"]["intel_deps"]
        if isinstance(doc, dict):
            return _count(_dict(doc.get("counts")).get("deferred_files"))
        inventory = self.m["tmp"]["inventory"]
        if isinstance(inventory, dict):
            return _count(_dict(inventory.get("out_of_release_scope")).get("lockfile_format"))
        return 0

    def _intel_failures(self):
        doc = self.m["tmp"]["intel_results"]
        if not isinstance(doc, dict):
            return 0, 0
        counts = _dict(doc.get("counts"))
        return _count(counts.get("failed")) + _count(counts.get("partial")), _count(counts.get("not_approved"))

    # ---- 診断範囲 ----

    def revision(self):
        """(診断したコードの版, 断りか None)。開始前の対象の記録〔B06〕の HEAD のコミット。診断したのは作業ツリーの中身"""
        if self.m["report_only"]:
            return "記録なし", "この実行では診断していません"
        record = _dict(self.m["tmp"].get("tree"))
        head = _dict(record.get("git")).get("head")
        if isinstance(head, str) and _COMMIT.fullmatch(head):
            return "コミット " + head[:12], "作業ツリーの中身を診断しています。コミットしていない変更も含みます"
        return ("Git の版の記録なし", "作業ツリーの中身を診断しています") if record else ("記録なし", None)

    def revision_text(self):
        """診断したコードの版の 1 行の文"""
        text, note = self.revision()
        return "%s（%s）" % (text, note) if note else text

    def previous_text(self):
        """前回の報告書を指す文"""
        return self.m["previous_label"] or "記録なし"

    def customer_dynamic_items(self, operator=True):
        """顧客の資産の、顧客の環境への動的確認の断り: CUSTOMER_DYNAMIC_LINE・固定文 FT-M.customer・3 要素・理由コード（後の 2 つは詳細だけ）。
        自分または自社の資産は空"""
        if self.m["asset_class"] != "customer":
            return []
        items = [Heading("顧客の環境への動的確認"), Para(CUSTOMER_DYNAMIC_LINE), Text(fixedtext.get("FT-M.customer"))]
        if not operator:
            return items
        impact = consent_mod.RETEST_STATIC_ONLY_IMPACT if self.coverage["kind"] == "retest" else CUSTOMER_DYNAMIC_AUDIT_IMPACT
        stop = self.book.stop(consent_mod.CUSTOMER_DYNAMIC_CODE, impact=impact)
        return items + stop_items(stop) + [Mark("理由コード", consent_mod.CUSTOMER_DYNAMIC_CODE)]

    def area_rows(self):
        """診断の種類ごとの (種類, 状況, 判定した診断項目の数) と、数の見方の文（要らなければ None）。選んだ種類でも、判定できない観点が
        残れば「実施済み」と書かない"""
        cov = self.coverage
        rows = []
        added = 0
        for area in coverage.AREAS:
            status = cov["area_status"][area]
            total = [row for row in cov["rows"] if area in ((self.vp.get(row["viewpoint_id"]) or {}).get("areas") or []) and row["result"] not in ("unsupported", "not_applicable", "out_of_scope")]
            judged = sum(1 for row in total if row["result"] in ("clean", "finding"))
            added += judged
            count = "%d 項目のうち %d 項目" % (len(total), judged)
            if status["status"] != "performed":
                state = "未実施（%s）" % self.reason_label({"reason": status["reason"]})
                count += "（ほかの種類の診断で判定）" if judged else ""
            else:
                state = "実施済み" if judged == len(total) else "一部だけ実施"
            rows.append((AREA_TEXTS[area], state, count))
        unique = sum(1 for row in cov["rows"] if row["result"] in ("clean", "finding"))
        note = "1 つの診断項目が 2 つ以上の種類に入ることがあるため、種類ごとの数の合計は、判定した診断項目の数（%d）と一致しません。" % unique if added != unique else None
        return rows, note

    def covered_items(self):
        """診断した範囲: どこまで判定したかの文と、診断の種類ごとの状況（再確認では、再確認の対象の数）"""
        cov = self.coverage
        items = [Para(self.coverage_sentence())]
        if cov["kind"] == "retest":
            return items + [Para("この実行は再確認（retest）です。診断項目ごとの診断範囲は、診断（audit）の報告書を参照してください（前回の報告書: %s）。" % self.previous_text())]
        if self.m["audited_label"] and not self.m["report_only"]:
            items.append(Para("診断範囲は、この実行で診断した分だけです。前の診断の範囲は、その報告書を参照してください（%s）。" % self.m["audited_label"]))
        rows, note = self.area_rows()
        items.append(Table(("診断の種類", "状況", "判定した診断項目"), rows, ()))
        return items + ([Para(note)] if note else [])

    def result_items(self, operator=True):
        """項目別の結果: 診断項目の全部の結果（再確認では、再確認の対象ごとの結果）。区分の列は詳細だけに置く"""
        cov = self.coverage
        if cov["kind"] == "retest":
            if not cov["items"]:
                return [Para("再確認の対象の記録がありません。")]
            rows = [(item["id"], item["view"]["finding"]["title"] if item["view"] else "台帳に無い指摘", item["text"]) for item in cov["items"]]
            return [Table(("指摘 ID", "題名", "再確認の結果"), rows, (1,))]
        head = ("ID", "診断項目", "結果") + (("区分",) if operator else ())
        rows = [(row["viewpoint_id"], row.get("title") or row["viewpoint_id"], self.row_result(row)) + ((self.row_group(row),) if operator else ()) for row in cov["rows"]]
        return [Table(head, rows, (1,))]

    def limit_items(self, operator=True):
        """診断していない範囲と制約: 固定文 FT-R1・FT-R2 と件数の表に続けて、未実施・対象外・読み取りの注意などの内訳。operator=False は、
        理由コードと、理由の「何が起きたか」「次の手段」と、観点表の説明文を除く（顧客に渡す HTML）"""
        cov = self.coverage
        items = [Text(fixedtext.get("FT-R1")), Text(fixedtext.get("FT-R2")), Table(("範囲", "件数", "扱い"), self.outside_rows(), ())]
        items += self.undone_items(operator) + self.customer_dynamic_items(operator)
        unsupported = [row for row in cov["rows"] if row["result"] == "unsupported"]
        if unsupported and operator:
            excluded = sum(1 for row in unsupported if row.get("release") == NOT_REVIEWED_RELEASE)
            parts = "この版では未対応 %d・診断の対象としない %d" % (len(unsupported) - excluded, excluded)
            stop = self.book.stop("OUT_OF_RELEASE_SCOPE", impact="診断項目のうち %d 項目（%s）は判定していません" % (len(unsupported), parts))
            items += [Heading("対象外の診断項目")] + stop_items(stop) + [Mark("理由コード", "OUT_OF_RELEASE_SCOPE")]
        if cov["unknown"]:
            items += [Heading("診断項目の一覧に無い判定の記録"), Text(_join(cov["unknown"]) + "（一覧から消えた診断項目の記録。判定に使っていません）。")]
        items.append(Heading("リポジトリの内容から判定できない項目"))
        for row in cov["fixed_notes"]:
            name = "%s %s" % (row["viewpoint_id"], row.get("title") or row["viewpoint_id"])
            detection = (self.vp.get(row["viewpoint_id"]) or {}).get("detection")
            items.append(Field(name, detection) if operator and isinstance(detection, str) and detection else Text(name))
        return items + self.inventory_items(operator) + self.intel_items(operator)

    def inventory_items(self, operator=True):
        inventory = self.m["tmp"]["inventory"]
        items = [Heading("読み取りの注意")]
        if not isinstance(inventory, dict):
            missing = Text("対象ファイルの記録がありません（この実行では作っていません）。")
            return items + [missing, Heading("抑止の設定と記法"), missing]
        attention = [item for item in inventory.get("attention") or [] if isinstance(item, dict)]
        if not attention:
            items.append(Text("対象ファイルの範囲で、注意の記録は 0 件です。"))
        # 本プラグインの前の報告書と承諾の記録の置き場所（入れ子のリポジトリの物を含む）は、読まずに所在だけを示す
        for path in inventory_mod.own_places(inventory):
            items.append(Field(path, "報告書と承諾の置き場所の名前なので、読んでいません（中身は確認していません）"))
        for item in attention:
            detail = []
            if _count(item.get("count")):
                detail.append("%d 件" % item["count"])
            if _line_numbers(item.get("lines")):
                detail.append("行 " + _line_numbers(item.get("lines")))
            label = inventory_mod.ATTENTION_LABELS.get(item.get("kind"), "注意")
            items.append(Field(item.get("path") or "所在なし", label + ("（%s）" % _join(detail) if detail else "")))
        items.append(Heading("抑止の設定と記法"))
        suppressions = inventory.get("suppressions") or {}
        files = [item for item in suppressions.get("files") or [] if isinstance(item, dict)]
        inline_items = [item for item in suppressions.get("inline") or [] if isinstance(item, dict)]
        if not files and not inline_items:
            items.append(Text("対象ファイルの範囲で、抑止の設定ファイルと記法は 0 件です。"))
        for item in files:
            items.append(Field("抑止の設定ファイル", "%s（%s）" % (item.get("path") or "所在なし", item.get("tool") or "種類の記録なし")))
        for item in inline_items:
            where = "・行 " + _line_numbers(item.get("lines")) if _line_numbers(item.get("lines")) else ""
            items.append(Field("抑止の記法", "%s（%s・%d か所%s）" % (item.get("path") or "所在なし", item.get("tool") or "種類の記録なし", _count(item.get("count")), where)))
        external = (inventory.get("out_of_release_scope") or {}).get("seed_language") or {}
        if isinstance(external, dict) and external:
            items.append(Heading("この版で未対応の言語"))
            items += [Field(language, "%d 件（%s。%s）" % (_count(count), UNSUPPORTED, MANUAL_NOTE)) for language, count in sorted(external.items())]
            if operator:
                total = sum(_count(count) for count in external.values())
                stop = self.book.stop("OUT_OF_RELEASE_SCOPE", impact="%d 件のファイルは、パターンで照合していません" % total, detail="seed_language")
                items += stop_items(stop) + [Mark("理由コード", "OUT_OF_RELEASE_SCOPE（細目: 調べるパターンの無い言語）")]
        return items

    def intel_items(self, operator=True):
        deferred = self._deferred_lockfiles()
        deps_doc = self.m["tmp"]["intel_deps"]
        unsupported = _count(((deps_doc or {}).get("reason_counts") or {}).get("UNSUPPORTED_FORMAT")) if isinstance(deps_doc, dict) else 0
        failed, not_approved = self._intel_failures()
        if not (deferred or unsupported or failed or not_approved):
            return []
        items = [Heading("依存の記録と照会")]
        if deferred:
            stop = self.book.stop("OUT_OF_RELEASE_SCOPE", impact="%d ファイルの依存の記録は、この版では読まず、照会していません" % deferred, detail="lockfile_format")
            items.append(Entry("この版で未対応の形式の依存の記録: %d ファイル（対象外）" % deferred, stop_items(stop, operator)))
        if unsupported:
            stop = self.book.stop("UNSUPPORTED_FORMAT", impact="%d 件の依存の記録を読めず、照会していません" % unsupported)
            items.append(Entry("読めない依存の記録: %d 件" % unsupported, stop_items(stop, operator)))
        if failed:
            stop = self.book.stop("LOOKUP_FAILED", impact="%d 件のパッケージの照会に失敗し、助言の有無を判定できていません" % failed)
            items.append(Entry("照会に失敗した依存: %d 件（判定不能）" % failed, stop_items(stop, operator)))
        if not_approved:
            stop = self.book.stop("NOT_APPROVED", impact="%d 件のパッケージは照会していません" % not_approved)
            items.append(Entry("照会していない依存: %d 件（未実施）" % not_approved, stop_items(stop, operator)))
        return items

    # ---- 受容・撤回した指摘 ----

    def suppression_items(self):
        """受容した指摘（理由・承認者の役割・期限）・受容の期限切れ・撤回した指摘（元の指摘・誤検知の根拠・誤検知の理由）"""
        result = acceptance.summary([view["finding"] for view in self.views], self.today, self.m["run_id"])
        delta = result["delta"]
        items = [
            Heading("受容"),
            Field(
                "提案ファイルによる件数",
                "受容 %d 件・誤検知 %d 件（この実行での増減: 受容・誤検知に +%d 件・抑制の解除 %d 件・期限切れで未対応に戻した %d 件）"
                % (result["counts"]["accepted"], result["counts"]["false_positive"], delta["added"], delta["removed"], delta["expired"]),
            ),
        ]
        unconfirmed = None
        for event in self.m["events"]:
            if event.get("name") == "acceptance_checked" and isinstance(event.get("unconfirmed"), int):
                unconfirmed = event["unconfirmed"]
        if unconfirmed:
            items.append(Text("未確認の受容（対話で確かめるまで未対応のまま扱います）: %d 件" % unconfirmed))
        items += [self._suppressed(view, "受容") for view in self.accepted]
        if self.expired:
            items.append(Heading("受容の期限切れ（未対応に戻したもの）"))
            items += [self._suppressed(view, "受容の期限切れ") for view in self.expired]
        items.append(Heading("撤回（誤検知）"))
        if not self.withdrawn:
            items.append(Text("撤回した指摘は 0 件です。"))
        return items + [self._withdrawn(view) for view in self.withdrawn]

    @staticmethod
    def _suppressed(view, label):
        finding = view["finding"]
        suppression = finding.get("suppression") if isinstance(finding.get("suppression"), dict) else {}
        return Entry(
            "%s（%s・期限 %s）: %s" % (view["id"], label, suppression.get("expires") or "記録なし", finding["title"]),
            [Field("理由", suppression.get("reason") or "記録なし"), Field("承認者の役割", suppression.get("approver_role") or "記録なし")],
        )

    def _withdrawn(self, view):
        finding = view["finding"]
        verification = finding.get("verification") if isinstance(finding.get("verification"), dict) else {}
        suppression = finding.get("suppression") if isinstance(finding.get("suppression"), dict) else {}
        details = [
            Field("元の指摘", "%s（診断項目 %s・所在 %s）" % (finding["title"], finding["class"]["viewpoint_id"], self.finding_content.place(view))),
        ]
        evidence = [step for step in verification.get("evidence") or [] if isinstance(step, dict)]
        if evidence:
            places = _join("%s（%s〜%s 行）" % (step.get("path"), step.get("line_start"), step.get("line_end")) for step in evidence)
            details.append(Field("誤検知の根拠（所在）", places))
        elif suppression.get("kind") == "false_positive":
            details.append(Field("誤検知の根拠（所在）", "受容・誤検知の提案ファイルによる撤回（承認者の役割: %s）" % (suppression.get("approver_role") or "記録なし")))
        else:
            details.append(Field("誤検知の根拠（所在）", "記録がありません"))
        if isinstance(verification.get("note"), str) and verification["note"].strip():
            details.append(Field(WITHDRAWN_LABEL, verification["note"]))
        elif suppression.get("reason"):
            details.append(Field("誤検知の理由（提案ファイル）", suppression["reason"]))
        return Entry("%s（撤回 %s）" % (view["id"], self.local_date((finding.get("state") or {}).get("since"))), details)

    # ---- 付録 ----

    @staticmethod
    def term_items():
        """用語（重大度・確度・状態の意味は評価基準に置き、ここでは場所を示す）"""
        return [Table(("用語", "意味"), list(TERMS), (1,)), See("重大度・確度・状態の意味は", "criteria", "を参照してください。")]

    @staticmethod
    def disclaimer_items():
        """免責事項（固定文 FT-D1〜D4）"""
        return [Text(fixedtext.get(ft)) for ft in ("FT-D1", "FT-D2", "FT-D3", "FT-D4")]

    def _used_source_ids(self):
        ids = []
        views = self.listed + self.accepted + self.withdrawn
        for view in views:
            for sid in view["viewpoint"].get("source_ids") or []:
                if isinstance(sid, str) and sid not in ids:
                    ids.append(sid)
        for row in self.coverage["fixed_notes"]:
            for sid in (self.vp.get(row["viewpoint_id"]) or {}).get("source_ids") or []:
                if isinstance(sid, str) and sid not in ids:
                    ids.append(sid)
        deps_used = any(view["area"] == "deps" for view in views) or isinstance(self.m["tmp"]["intel_results"], dict)
        if deps_used:
            for sid in ("SRC-OSV", "SRC-CISA-KEV", "SRC-EPSS", "SRC-FIRST-CVSS"):
                if sid not in ids:
                    ids.append(sid)
            aliases = []
            for view in views:
                source = view["finding"].get("source") or {}
                aliases += [source.get("advisory_id") or ""] + list(source.get("aliases") or [])
            if any(isinstance(item, str) and item.startswith("GHSA-") for item in aliases) and "SRC-GHSA" not in ids:
                ids.append("SRC-GHSA")
        return ids

    def source_items(self):
        """参照資料（記録の規則 1〜3）: 資料の確認日の 1 行に続けて、使った出典ごとに名称・提供者・版・確認日・URL を 1 件 1 行で出し、
        IPA の資料には AI 要約の注記（FT-C3）、各出典の表示の条件（sources.json の report_notice。CVSS・EPSS・GitHub Advisory・OSV・KEV・
        警察庁の統計など）を続ける"""
        dated = labelled(reference_dates_text(self.m["freshness"]))
        by_id = dict((item.get("id"), item) for item in self.m["sources"] if isinstance(item, dict))
        ids = [sid for sid in self._used_source_ids() if sid in by_id]
        if not ids:
            return [dated, Text("この報告書が参照した出典の記録はありません。")]
        items = [dated]
        for sid in ids:
            item = by_id[sid]
            facts = tuple(item.get(key) or "記載なし" for key in ("publisher", "version", "last_reviewed"))
            url = links.readable(item["url"]) if isinstance(item.get("url"), str) and item["url"].startswith("https://") else None
            items.append(Links(sid, ((item.get("title") or sid, url), ("提供者 %s・版 %s・確認日 %s" % facts, None))))
        notices = []
        if any(by_id[sid].get("publisher") == "IPA" for sid in ids):
            notices.append(IPA_SOURCE_NOTE + fixedtext.get("FT-C3"))
        for sid in ids:
            notice = by_id[sid].get("report_notice")
            if isinstance(notice, str) and notice.strip():
                notices.append(notice)
        if notices:
            items += [Heading("出典の表示")] + [Text(text) for text in notices]
        dates = self.fetch_dates()
        if dates:
            items += [Heading("照会の取得日")] + [Text(line) for line in dates]
        return items

    def fetch_dates(self):
        out = []
        stamps = []
        epss_days = []
        for view in self.listed + self.accepted + self.withdrawn:
            source = view["finding"].get("source") or {}
            if isinstance(source.get("fetched_at"), str):
                stamps.append(source["fetched_at"])
            epss = source.get("epss") if isinstance(source.get("epss"), dict) else {}
            if isinstance(epss.get("date"), str) and epss["date"]:
                epss_days.append(epss["date"])
        if stamps:
            out.append("依存の助言（OSV ほか）: %s 〜 %s" % (min(stamps), max(stamps)))
        results = self.m["tmp"]["intel_results"]
        kev = ((results or {}).get("sources") or {}).get("kev") if isinstance(results, dict) else None
        if isinstance(kev, dict) and kev.get("catalog_version"):
            out.append("KEV: カタログ %s（公開 %s）" % (kev["catalog_version"], kev.get("date_released") or "記載なし"))
        models = []
        packages = results.get("packages") if isinstance(results, dict) and isinstance(results.get("packages"), list) else []
        for package in packages:
            advisories = package.get("advisories") if isinstance(package, dict) and isinstance(package.get("advisories"), list) else []
            for advisory in advisories:
                epss = advisory.get("epss") if isinstance(advisory, dict) and isinstance(advisory.get("epss"), dict) else {}
                if isinstance(epss.get("date"), str) and epss["date"]:
                    epss_days.append(epss["date"])
                if isinstance(epss.get("model_version"), str) and epss["model_version"] and epss["model_version"] not in models:
                    models.append(epss["model_version"])
        if epss_days:
            # EPSS の出典の表示の条件（SRC-EPSS）: FIRST と Empirical Security・スコアの日付・版
            out.append(
                "EPSS（FIRST と Empirical Security）: スコアの日付 %s 〜 %s・モデルの版 %s"
                % (min(epss_days), max(epss_days), "・".join(sorted(models)) if models else "この実行の照会の記録なし")
            )
        return out
