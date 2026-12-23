# core/reasons と core/output の試験（6.1〜6.3 の全順序・3 要素・一覧の外の拒否、2.5 の封筒）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import netpolicy, output, paths, reasons  # noqa: E402
from scope import ask  # noqa: E402


def entry(code, order, stage="item", since="0.1.0", impact=None, details=None):
    return {"code": code, "group": "g", "order": order, "stage": stage, "since": since, "what": code + " の説明", "impact": impact, "next": code + " の次の手段", "details": details}


MINI = reasons.ReasonBook(
    [
        entry("CUSTOMER_DYNAMIC_UNSUPPORTED", 1),
        entry("OUT_OF_RELEASE_SCOPE", 3, details=[{"id": "config_p2", "label": "設定監査の P2"}, {"id": "lockfile_format", "label": "lockfile 形式"},
                                                  {"id": "own_what", "label": "細目の文を持つ細目", "what": "細目の何が起きたか"}]),
        entry("PERMISSION_MODE", 11, since="0.2.0"),
        entry("HOOK_NOT_CONFIRMED", 13),
        entry("DYNAMIC_NOT_PERFORMED", 21),
        entry("ARG_INVALID", None, stage="run", impact="開始しません"),
        entry("CONSENT_MISSING", None, stage="run", impact="開始しません"),
        entry("LIMIT_EXCEEDED", None, stage="run", impact="残りは未完了です"),
    ]
)

# 6.1 の一覧（順のあるコード 27 件と実行単位のコード 13 件。SCOPE_CHANGE_AFTER_READ は LD-85、ANSWER_NOT_BOUND は LD-86、
# TARGET_LINK_NETWORK は LD-93 で足した）
ORDERED = [
    "CUSTOMER_DYNAMIC_UNSUPPORTED", "PROD_UNSUPPORTED", "OUT_OF_RELEASE_SCOPE", "CONSENT_EXPIRED", "CONSENT_SCOPE",
    "NOT_APPROVED", "OUT_OF_SCOPE", "OWNERSHIP_UNVERIFIED", "MODE_UNDETERMINED", "NON_INTERACTIVE", "PERMISSION_MODE",
    "CLIENT_TOO_OLD", "HOOK_NOT_CONFIRMED", "NO_ENV", "ENV_UNREACHABLE", "VERSION_UNVERIFIED", "AUTH_EXPIRED",
    "TOOL_MISSING", "UNSUPPORTED_FORMAT", "LOOKUP_FAILED", "DYNAMIC_NOT_PERFORMED", "NEEDS_STATE_CHANGE",
    "EDGE_PRESENT", "NO_POSITIVE_CONTROL", "BASELINE_UNSTABLE", "REMATCH_FAILED", "BREAKER_TRIPPED",
]
RUN_ONLY = [
    "ARG_INVALID", "ASSET_CLASS_UNKNOWN", "CONSENT_MISSING", "AI_PROCESSING_UNCONFIRMED", "CONTRACT_UNCONFIRMED",
    "SCOPE_UNCONFIRMED", "CWD_IN_TARGET", "TARGET_CONFIG_CHANGED", "TARGET_ENV_OVERRIDE", "LIMIT_EXCEEDED",
    "SCOPE_CHANGE_AFTER_READ", "ANSWER_NOT_BOUND", "TARGET_LINK_NETWORK", "SURFACE_UNSUPPORTED",
]


class Order(unittest.TestCase):
    def test_sort_item_then_run(self):
        codes = ["LIMIT_EXCEEDED", "DYNAMIC_NOT_PERFORMED", "HOOK_NOT_CONFIRMED", "ARG_INVALID", "CUSTOMER_DYNAMIC_UNSUPPORTED", "HOOK_NOT_CONFIRMED"]
        self.assertEqual(
            MINI.sort(codes),
            ["CUSTOMER_DYNAMIC_UNSUPPORTED", "HOOK_NOT_CONFIRMED", "DYNAMIC_NOT_PERFORMED", "ARG_INVALID", "LIMIT_EXCEEDED"],
        )

    def test_unknown_and_future_codes_refused(self):
        for code in ("NOT_A_CODE", "PERMISSION_MODE", "SELF_CVSS_UNSUPPORTED"):
            with self.subTest(code=code):
                with self.assertRaises(reasons.ReasonError):
                    MINI.sort([code])

    def test_stop_three_elements(self):
        stop = MINI.stop("CONSENT_MISSING", others=["LIMIT_EXCEEDED", "CONSENT_MISSING", "ARG_INVALID"])
        self.assertEqual(stop["what"], "CONSENT_MISSING の説明")
        self.assertEqual(stop["impact"], "開始しません")
        self.assertEqual(stop["next"], "CONSENT_MISSING の次の手段")
        self.assertEqual(stop["others"], ["ARG_INVALID", "LIMIT_EXCEEDED"])
        self.assertEqual(
            reasons.display_lines(stop),
            ["何が起きたか: CONSENT_MISSING の説明", "影響: 開始しません", "次の手段: CONSENT_MISSING の次の手段"],
        )
        self.assertEqual(MINI.stop("HOOK_NOT_CONFIRMED", impact="3 件が未実施")["impact"], "3 件が未実施")
        with self.assertRaises(reasons.ReasonError):
            MINI.stop("HOOK_NOT_CONFIRMED")
        self.assertTrue(MINI.stop("ARG_INVALID", next_extra="C:/t を絶対パスで指定").get("next").endswith("C:/t を絶対パスで指定"))
        # 場面の文は「。」で区切った別の文として足す（2 つの一覧が空白 1 つでつながって読めないようにする）
        self.assertEqual(MINI.stop("ARG_INVALID", next_extra="retest の有効な引数: x")["next"], "ARG_INVALID の次の手段。retest の有効な引数: x")

    def test_join_next(self):
        self.assertEqual(reasons.join_next("前の文", "足す文"), "前の文。足す文")
        self.assertEqual(reasons.join_next("前の文。", "足す文"), "前の文。足す文")
        # 括弧で始まる文は前の文に続ける
        self.assertEqual(reasons.join_next("前の文", "（補足）"), "前の文（補足）")
        for extra in (None, ""):
            with self.subTest(extra=extra):
                self.assertEqual(reasons.join_next("前の文", extra), "前の文")

    def test_details(self):
        self.assertEqual(MINI.stop("OUT_OF_RELEASE_SCOPE", impact="1 件", detail="lockfile_format")["detail"], "lockfile_format")
        for code, detail in (("OUT_OF_RELEASE_SCOPE", "bogus"), ("HOOK_NOT_CONFIRMED", "x")):
            with self.subTest(code=code):
                with self.assertRaises(reasons.ReasonError):
                    MINI.stop(code, impact="1 件", detail=detail)

    def test_detail_what(self):
        # 細目が what を持てば、何が起きたかはその細目の逐語（影響と次の手段は項目の文のまま）。持たない細目と細目なしは項目の what
        own = MINI.stop("OUT_OF_RELEASE_SCOPE", impact="1 件", detail="own_what")
        self.assertEqual((own["what"], own["impact"], own["next"]), ("細目の何が起きたか", "1 件", "OUT_OF_RELEASE_SCOPE の次の手段"))
        self.assertEqual(reasons.display_lines(own)[0], "何が起きたか: 細目の何が起きたか")
        for detail in ("lockfile_format", None):
            with self.subTest(detail=detail):
                self.assertEqual(MINI.stop("OUT_OF_RELEASE_SCOPE", impact="1 件", detail=detail)["what"], "OUT_OF_RELEASE_SCOPE の説明")
        self.assertEqual(MINI.detail_whats["OUT_OF_RELEASE_SCOPE"], {"own_what": "細目の何が起きたか"})
        self.assertEqual(MINI.detail_whats["HOOK_NOT_CONFIRMED"], {})

    def test_document_shape(self):
        # T1-10 の形: {"schema": "bb.reason-codes/1", "source", "note", "groups", "items"}。未知の欄は拒む
        good = entry("X_CODE", 1)
        items, groups = reasons.parse_document({"schema": reasons.SCHEMA, "source": "s", "note": [], "groups": [{"id": "g", "label": "群"}], "items": [good]})
        self.assertTrue(reasons.ReasonBook(items, groups).is_known("X_CODE"))
        for document in (
            {"codes": [good]},
            [good],
            {"schema": "bb.reason-codes/2", "items": [good]},
            {"schema": reasons.SCHEMA, "items": [good], "extra": 1},
            {"schema": reasons.SCHEMA, "items": {"X_CODE": good}},
            {"schema": reasons.SCHEMA, "items": [good], "groups": [{"label": "x"}]},
        ):
            with self.subTest(document=str(document)[:40]):
                with self.assertRaises(reasons.ReasonError):
                    reasons.parse_document(document)
        with self.assertRaises(reasons.ReasonError):
            reasons.ReasonBook([dict(good, group="zz")], ["g"])

    def test_item_validation(self):
        good = entry("X_CODE", 1)
        missing = dict(good)
        del missing["details"]
        bad_rows = [
            [good, good],
            [dict(good, stage="other")],
            [dict(good, since="0.3.0")],
            [dict(good, what="")],
            [dict(good, code="lower")],
            [dict(good, order="1")],
            [dict(good, impact=3)],
            [dict(good, extra=1)],
            [missing],
            [dict(good, details=["config_p2"])],
            [dict(good, details={"id": "config_p2"})],
            # 細目の欄は id・label（必ず）と what（任意）だけ。値は空でない文字列。ID は重ならない
            [dict(good, details=[{"id": "config_p2"}])],
            [dict(good, details=[{"id": "config_p2", "label": "x", "impact": "y"}])],
            [dict(good, details=[{"id": "config_p2", "label": "x", "what": ""}])],
            [dict(good, details=[{"id": "config_p2", "label": "x", "what": 1}])],
            [dict(good, details=[{"id": "config_p2", "label": ""}])],
            [dict(good, details=[{"id": "config_p2", "label": "x"}, {"id": "config_p2", "label": "y"}])],
        ]
        for rows in bad_rows:
            with self.subTest(rows=str(rows[0])[:60]):
                with self.assertRaises(reasons.ReasonError):
                    reasons.ReasonBook(rows)

    def test_real_book_matches_contract(self):
        # 配布物の資産が無いときは skip せず失敗にする（LD-63 の (2)）
        self.assertTrue(os.path.isfile(reasons.default_path()), "reason-codes.json がありません（配布物の欠け）")
        book = reasons.load_book()
        self.assertEqual(sorted(book.by_code), sorted(ORDERED + RUN_ONLY))
        for index, code in enumerate(ORDERED):
            with self.subTest(code=code):
                self.assertEqual(book.get(code)["order"], index + 1)
        for code in RUN_ONLY:
            with self.subTest(code=code):
                self.assertIsNone(book.get(code)["order"])
        # LD-133: Desktop 対応（LD-119・LD-126 の (3)）で足した Cowork の細目（local と動的確認・顧客の資産の照会・対象の中の設定）は外した
        self.assertEqual(book.detail_ids["OUT_OF_RELEASE_SCOPE"], ["config_p2", "a10", "lockfile_format", "seed_language", "companion_tool"])
        self.assertIsNone(book.detail_ids["CWD_IN_TARGET"])
        self.assertNotIn("Cowork", book.get("OUT_OF_RELEASE_SCOPE")["what"])
        stop = book.stop("OUT_OF_RELEASE_SCOPE", impact="1 件", detail="lockfile_format")
        self.assertEqual(stop["detail"], "lockfile_format")
        # LD-112 の (5): B01 がクラウドのセッションで止める実行単位のコード（作業フォルダを作る前）
        surface_stop = book.stop("SURFACE_UNSUPPORTED")
        self.assertIsNone(book.get("SURFACE_UNSUPPORTED")["order"])
        self.assertEqual(book.get("SURFACE_UNSUPPORTED")["stage"], "run")
        self.assertIn("CLAUDE_CODE_REMOTE", surface_stop["what"])
        # LD-129 の (2)(3): 入口の値が一覧に無い面でも止める（細目で止めた所を分ける。LD-133 で Cowork の分かれた形の細目 split を外した）。文は
        # 0.1.0 で使える面を示し、Cowork を勧めない
        self.assertEqual(book.detail_ids["SURFACE_UNSUPPORTED"], ["remote", "entrypoint", "host_codex"])
        self.assertEqual(book.stop("SURFACE_UNSUPPORTED", detail="entrypoint")["detail"], "entrypoint")
        self.assertIn("CLAUDE_CODE_ENTRYPOINT", surface_stop["what"])
        self.assertNotIn("Cowork", surface_stop["next"])
        # 何が起きたかは括弧の中も含めて 1 文（bb.sh の BB_SU_WHAT と同じ文。一致は test_entry_bbsh_surface が見る）
        self.assertNotIn("。", book.get("SURFACE_UNSUPPORTED")["what"])
        # Codex のセッション（細目 host_codex）は細目の何が起きたか（この版の Codex では診断・再確認・参照資料の点検を始めないこと・
        # 0.2.0 で対応する予定であること）を出し、影響と次の手段は項目の文のまま（作業フォルダを作っていない・Claude Code の面で実行する）。
        # ほかの細目の文は変わらない。版を約束する言い方は「0.2.0 で対応する予定」にそろえ、「次の版」と書かない（0.1 系の版を出すと誤りになる）
        codex = book.stop("SURFACE_UNSUPPORTED", detail="host_codex")
        self.assertEqual(book.detail_whats["SURFACE_UNSUPPORTED"], {"host_codex": codex["what"]})
        self.assertEqual(codex["what"], "この版（0.1.0）の Codex では、診断・再確認・参照資料の点検を始められない（Codex には 0.2.0 で対応する予定）")
        self.assertIn("参照資料の点検", codex["what"])
        self.assertNotIn("次の版", codex["what"])
        self.assertNotIn("。", codex["what"])
        self.assertNotEqual(codex["what"], surface_stop["what"])
        self.assertEqual((codex["impact"], codex["next"]), (surface_stop["impact"], surface_stop["next"]))
        for detail in ("remote", "entrypoint"):
            with self.subTest(detail=detail):
                self.assertEqual(book.stop("SURFACE_UNSUPPORTED", detail=detail)["what"], surface_stop["what"])
        for code in ("PERMISSION_MODE", "CLIENT_TOO_OLD", "TOOL_MISSING"):
            with self.subTest(since=code):
                with self.assertRaises(reasons.ReasonError):
                    book.check_emittable(code)


# 画面の 3 行（何が起きたか / 影響 / 次の手段）の各行の文字数の上限
LINE_MAX = 200
OPEN_BRACKETS = "（〔「『【(["
CLOSE_BRACKETS = "）〕」』】)]"


def top_level_sentences(text):
    """括弧の外の「。」で区切った文の数（末尾の「。」は区切りに数えない）"""
    depth = 0
    count = 1
    for index, char in enumerate(text):
        if char in OPEN_BRACKETS:
            depth += 1
        elif char in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif char == "。" and depth == 0 and index < len(text) - 1:
            count += 1
    return count


class DisplayText(unittest.TestCase):
    """x20 の UX の M11: この版で出す理由コードの 3 要素は、画面の 3 行の各 1 文に収める（長い手順は incident.md の章を示す）"""

    def setUp(self):
        self.book = reasons.load_book()
        self.items = [item for _code, item in sorted(self.book.by_code.items()) if item["since"] == reasons.RELEASE]

    def texts(self):
        for item in self.items:
            for key in ("what", "impact", "next"):
                if item[key]:
                    yield item["code"], key, item[key]

    def test_each_line_is_one_sentence(self):
        for code, key, text in self.texts():
            with self.subTest(code=code, key=key):
                self.assertEqual(top_level_sentences(text), 1, text)
                self.assertLessEqual(len(text), LINE_MAX, text)
                # 問の番号（丸数字）は画面に出さないので、理由の文でも使わない
                self.assertIsNone(re.search("[①-⑳]", text), text)
        self.assertEqual(top_level_sentences("前の文。後の文"), 2)
        self.assertEqual(top_level_sentences("前の文（補足。補足）"), 1)

    def test_incident_chapters_exist(self):
        path = os.path.join(paths.references_root(), "ops", "incident.md")
        with open(path, encoding="utf-8") as handle:
            chapters = set(re.findall(r"^## (\d+)\. ", handle.read(), re.M))
        cited = []
        for code, key, text in self.texts():
            for number in re.findall(r"references/ops/incident\.md の (\d+) 章", text):
                cited.append(number)
                with self.subTest(code=code, key=key, chapter=number):
                    self.assertIn(number, chapters)
        self.assertTrue(cited, "incident.md の章を示す次の手段がありません")

    def test_answer_not_bound_does_not_blame_the_user(self):
        item = self.book.get("ANSWER_NOT_BOUND")
        self.assertIn("利用者の操作の誤りではない", item["what"])
        self.assertIn("最初からやり直し", item["next"])
        # 診断区間を始めた実行でだけ起きる（B03 が診断区間を始めるときに封印を置く）ので、同じセッションではやり直せない
        self.assertIn("新しいセッション", item["next"])
        self.assertIn("CLI は Claude Code を起動し直し", item["next"])
        self.assertIn("Claude Desktop は新しい会話", item["next"])
        for key in ("what", "next"):
            with self.subTest(key=key):
                self.assertNotIn("inbox", item[key])

    def test_arg_invalid_names_the_audit_list(self):
        self.assertTrue(self.book.get("ARG_INVALID")["next"].startswith("audit の有効な引数: "))

    def test_lookup_failed_names_the_destinations_and_the_choice(self):
        # 依存の照会の失敗の次の手段は、続けて失敗するときの打つ手（宛先へ直接出られる環境・照会せず実行）を、本体の宛先
        # （netpolicy.INTEL_HOSTS）と承認の選択肢の名と同じ綴りで示す。0.1.0 の照会はプロキシと独自の CA に対応しないので、
        # それらの設定と証明書の検証を外すことは勧めない
        text = self.book.get("LOOKUP_FAILED")["next"]
        self.assertIn("・".join(netpolicy.INTEL_HOSTS) + " の 443 番", text)
        plan_doc = {"mode": "audit", "intel": {"query": True, "destinations": list(netpolicy.INTEL_HOSTS), "public_count": 1}}
        labels = [item["label"] for item, code in ask._approval_option_texts(plan_doc, "r0123456", False) if code == "run_without_intel"]
        self.assertEqual(len(labels), 1)
        self.assertIn("承認で「%s」を選ぶ" % labels[0].split("（", 1)[0], text)
        self.assertIn("プロキシと独自の CA に対応しない", text)
        for word in ("検証を外", "無効に", "環境変数", "設定して", "設定する"):
            with self.subTest(word=word):
                self.assertNotIn(word, text)


class Envelope(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_shape(self):
        env = output.envelope("canary check", "r1", 0, reasons=["DYNAMIC_NOT_PERFORMED", "HOOK_NOT_CONFIRMED"], display=["a"], data={"x": 1}, book=MINI)
        self.assertEqual(list(env), ["bb", "cmd", "run_id", "ok", "exit", "stop", "reasons", "display", "next", "data"])
        self.assertEqual((env["bb"], env["ok"], env["exit"]), ("1", True, 0))
        self.assertEqual(env["reasons"], ["HOOK_NOT_CONFIRMED", "DYNAMIC_NOT_PERFORMED"])
        failed = output.envelope("x y", None, 13, book=MINI)
        self.assertFalse(failed["ok"])
        with self.assertRaises(reasons.ReasonError):
            output.envelope("x y", None, 0, reasons=["NOT_A_CODE"], book=MINI)
        with self.assertRaises(reasons.ReasonError):
            output.envelope("x y", None, 10, stop={"code": "PERMISSION_MODE"}, book=MINI)

    def test_render_one_line_and_sanitizer(self):
        env = output.envelope("a b", None, 0, display=["秘密 secret-value\n二行目"], data={"n": {"s": "secret-value"}}, book=MINI)
        line = output.render(env, sanitizer=lambda text: text.replace("secret-value", "****"))
        self.assertNotIn("\n", line)
        self.assertNotIn("secret-value", line)
        self.assertIn("秘密", line)
        parsed = json.loads(line)
        self.assertEqual(parsed["data"]["n"]["s"], "****")
        stream = io.StringIO()
        output.configure(sanitizer=lambda text: text.upper())
        self.assertEqual(output.emit(output.error_envelope("a b", None, 2, "msg"), stream), 2)
        self.assertEqual(json.loads(stream.getvalue())["display"], ["MSG"])
        self.assertEqual(stream.getvalue().count("\n"), 1)

    def test_next_helpers(self):
        self.assertEqual(
            output.bash_next("C:/p/entry/bb.sh", "canary check --run R --nonce N"),
            {"tool": "Bash", "command": 'bash "C:/p/entry/bb.sh" canary check --run R --nonce N', "timeout_ms": None},
        )
        self.assertEqual(output.ask_next(), {"tool": "AskUserQuestion", "ref": "data.ask"})
        self.assertEqual(output.agent_next(), {"tool": "Agent", "ref": "data.packet"})
        self.assertEqual(output.write_next("C:/w/inbox/args.txt"), {"tool": "Write", "path": "C:/w/inbox/args.txt"})


if __name__ == "__main__":
    unittest.main()
