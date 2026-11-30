# core/reasons と core/output の試験（6.1〜6.3 の全順序・3 要素・一覧の外の拒否、2.5 の封筒）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import output, reasons  # noqa: E402


def entry(code, order, stage="item", since="0.1.0", impact=None, details=None):
    return {"code": code, "group": "g", "order": order, "stage": stage, "since": since, "what": code + " の説明", "impact": impact, "next": code + " の次の手段", "details": details}


MINI = reasons.ReasonBook(
    [
        entry("CUSTOMER_DYNAMIC_UNSUPPORTED", 1),
        entry("OUT_OF_RELEASE_SCOPE", 3, details=[{"id": "config_p2", "label": "設定監査の P2"}, {"id": "lockfile_format", "label": "lockfile 形式"}]),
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

    def test_details(self):
        self.assertEqual(MINI.stop("OUT_OF_RELEASE_SCOPE", impact="1 件", detail="lockfile_format")["detail"], "lockfile_format")
        for code, detail in (("OUT_OF_RELEASE_SCOPE", "bogus"), ("HOOK_NOT_CONFIRMED", "x")):
            with self.subTest(code=code):
                with self.assertRaises(reasons.ReasonError):
                    MINI.stop(code, impact="1 件", detail=detail)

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
        # Desktop 対応（LD-119・LD-126 の (3)）の細目: Cowork の local と動的確認・顧客の資産の照会、Cowork の対象の中の設定
        self.assertEqual(
            book.detail_ids["OUT_OF_RELEASE_SCOPE"],
            ["config_p2", "a10", "lockfile_format", "seed_language", "companion_tool", "cowork_local", "cowork_dynamic", "egress_tls_relay"],
        )
        self.assertEqual(book.detail_ids["CWD_IN_TARGET"], ["cowork_target_config"])
        stop = book.stop("OUT_OF_RELEASE_SCOPE", impact="1 件", detail="lockfile_format")
        self.assertEqual(stop["detail"], "lockfile_format")
        self.assertEqual(book.stop("CWD_IN_TARGET", detail="cowork_target_config")["detail"], "cowork_target_config")
        # LD-112 の (5): B01 がクラウドのセッションで止める実行単位のコード（作業フォルダを作る前）
        surface_stop = book.stop("SURFACE_UNSUPPORTED")
        self.assertIsNone(book.get("SURFACE_UNSUPPORTED")["order"])
        self.assertEqual(book.get("SURFACE_UNSUPPORTED")["stage"], "run")
        self.assertIn("CLAUDE_CODE_REMOTE", surface_stop["what"])
        # LD-129 の (2)(3): 入口の値が一覧に無い面と Cowork の分かれた形でも止める（細目で止めた所を分ける）。文は 0.1.0 で使える面を示し、
        # Cowork を勧めない
        self.assertEqual(book.detail_ids["SURFACE_UNSUPPORTED"], ["remote", "entrypoint", "split"])
        self.assertEqual(book.stop("SURFACE_UNSUPPORTED", detail="entrypoint")["detail"], "entrypoint")
        self.assertIn("CLAUDE_CODE_ENTRYPOINT", surface_stop["what"])
        self.assertNotIn("Cowork", surface_stop["next"])
        for code in ("PERMISSION_MODE", "CLIENT_TOO_OLD", "TOOL_MISSING"):
            with self.subTest(since=code):
                with self.assertRaises(reasons.ReasonError):
                    book.check_emittable(code)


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
