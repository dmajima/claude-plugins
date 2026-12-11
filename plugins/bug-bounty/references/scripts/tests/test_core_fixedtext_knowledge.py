# core/fixedtext と core/knowledge の試験（固定文は逐語・部分と版、知識資産の読み込みと鮮度の欄）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import shutil
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import fixedtext, knowledge  # noqa: E402

SAMPLE = {
    "schema": "bb.fixed-texts/1",
    "texts": {
        "FT-SC1": "一行目です。",
        "FT-SC2": "二行目です。",
        "FT-B2.status": "検査の状態: フック〈有効 / 未確認 / 無効の可能性〉",
        "FT-B2.hook": "未確認・無効の場合、ローカル以外の動的確認は実行しません。",
        "FT-I": "本番用の文",
    },
    "composites": {"FT-B2": ["FT-B2.status", "FT-B2.hook"]},
    "since": {"FT-I": "0.2.0"},
}


class TempFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-ft-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, obj):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            if isinstance(obj, str):
                handle.write(obj)
            else:
                json.dump(obj, handle, ensure_ascii=False)
        return path


class FixedTexts(TempFiles):
    def test_verbatim_ids_and_parts(self):
        book = fixedtext.load(self.write("ft.json", SAMPLE))
        self.assertEqual(fixedtext.get("FT-SC1", book), "一行目です。")
        self.assertEqual(fixedtext.get("SC1", book), "一行目です。")
        self.assertEqual(fixedtext.get("FT-B2.hook", book), SAMPLE["texts"]["FT-B2.hook"])
        self.assertEqual(fixedtext.parts("FT-B2", book), ["FT-B2.status", "FT-B2.hook"])
        self.assertEqual(fixedtext.parts("FT-SC1", book), ["FT-SC1"])
        for bad in ("FT-I", "FT-ZZ", "ft-sc1", "FT-SC1!", None):
            with self.subTest(bad=bad):
                with self.assertRaises(fixedtext.FixedTextError):
                    fixedtext.get(bad, book)

    def test_strict_shape(self):
        # T1-10 の形: {"schema": "bb.fixed-texts/1", "source", "note", "texts", "composites", "since"}。未知の欄は拒む
        cases = [
            ("broken.json", "{"),
            ("list.json", [1]),
            ("flat.json", {"FT-SC1": "x"}),
            ("noschema.json", {"texts": {"FT-SC1": "x"}}),
            ("empty.json", {"schema": fixedtext.SCHEMA, "texts": {}}),
            ("extra.json", dict(SAMPLE, extra=1)),
            ("badid.json", {"schema": fixedtext.SCHEMA, "texts": {"SC1": "x"}}),
            ("nonstr.json", {"schema": fixedtext.SCHEMA, "texts": {"FT-SC1": 1}}),
            ("dangling.json", {"schema": fixedtext.SCHEMA, "texts": {"FT-SC1": "x"}, "composites": {"FT-B2": ["FT-B2.hook"]}}),
        ]
        for name, obj in cases:
            with self.subTest(name=name):
                with self.assertRaises(fixedtext.FixedTextError):
                    fixedtext.load(self.write(name, obj))

    def test_real_file(self):
        # 配布物の資産が無いときは skip せず失敗にする（LD-63 の (2)。壊れた配布物を selftest で通さない）
        self.assertTrue(os.path.isfile(fixedtext.default_path()), "fixed-texts.json がありません（配布物の欠け）")
        book = fixedtext.load()
        for ft_id in ("FT-SC1", "FT-SC2", "FT-L", "FT-H4"):
            with self.subTest(ft_id=ft_id):
                self.assertTrue(fixedtext.get(ft_id, book))
        with self.assertRaises(fixedtext.FixedTextError):
            fixedtext.get("FT-I", book)


FRESH = {
    "version": "1",
    "last_reviewed": "2026-11-22",
    "next_review_due": "2026-12-27",
    "source_urls": ["https://example.invalid/"],
    "tier": "monthly",
    "review_interval_days": 35,
}


class Knowledge(TempFiles):
    def test_items_and_lint(self):
        # LD-51: 鮮度の 6 欄（version・last_reviewed・next_review_due・source_urls・tier・review_interval_days）
        data = {
            "items": [
                dict(FRESH, id="VP-1"),
                dict(FRESH, id="VP-2", tier="multi_year"),
                dict(FRESH, id="VP-3", review_interval_days="35"),
                {"id": "VP-4", "version": "", "source_urls": []},
            ]
        }
        loaded = knowledge.load("viewpoints", self.write("viewpoints.json", data))
        self.assertEqual(len(knowledge.items("viewpoints", loaded)), 4)
        self.assertEqual(
            knowledge.lint("viewpoints", loaded),
            [("VP-2", ["tier"]), ("VP-3", ["review_interval_days"]), ("VP-4", list(knowledge.FRESHNESS_FIELDS))],
        )
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.items("viewpoints", {"entries": []})
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.asset_path("unknown")
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.load("viewpoints", self.write("bad.json", "["))

    def test_seeds_and_tables(self):
        data = {"seeds": dict(FRESH, items=[dict(FRESH, id="SEED-1", lang="python")], file_items=[dict(FRESH, id="SEED-F1")])}
        self.assertEqual([item["id"] for item in knowledge.items("viewpoints-seeds", data)], ["SEED-1", "SEED-F1"])
        self.assertEqual(knowledge.lint("viewpoints-seeds", data), [])
        broken = {"seeds": {"items": [], "file_items": []}}
        self.assertEqual(knowledge.lint("viewpoints-seeds", broken), [("seeds", list(knowledge.FRESHNESS_FIELDS))])
        self.assertEqual(knowledge.items("viewpoints-incidents", {"incidents": {}}), [])

    def test_logical_names(self):
        # LD-51: 5.14 の論理名を成果物の欄から引く（値も 5.14 の形に直すもの: in_release・method・static_only・fetch）
        viewpoint = dict(FRESH, id="VP-1", title="SQL", basis={"cwe": ["CWE-89"]}, release="0.1.0", areas=["static", "retest"], means=["静的", "回帰"])
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "name"), "SQL")
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "cwe"), ["CWE-89"])
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "checked_at"), "2026-11-22")
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "next_check"), "2026-12-27")
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "source_url"), ["https://example.invalid/"])
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "area"), ["static", "retest"])
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "method"), ["static", "regression"])
        self.assertIs(knowledge.field("viewpoints", viewpoint, "in_release"), True)
        for release in ("0.1.x", "0.2.0", "範囲外", "対象外"):
            with self.subTest(release=release):
                self.assertIs(knowledge.field("viewpoints", dict(viewpoint, release=release), "in_release"), False)
        self.assertIsNone(knowledge.field("viewpoints", viewpoint, "owasp"))
        self.assertEqual(knowledge.field("viewpoints", viewpoint, "owasp", default=[]), [])
        seed = dict(FRESH, id="SEED-PY-1", lang="python", hint="兆候")
        self.assertEqual([knowledge.field("viewpoints-seeds", seed, name) for name in ("rule_id", "language", "note")], ["SEED-PY-1", "python", "兆候"])
        source = dict(FRESH, id="SRC-1", fetch_method="api")
        self.assertEqual(knowledge.field("sources", source, "fetch"), "api_json")
        self.assertEqual(knowledge.field("sources", dict(source, fetch_method="html"), "fetch"), "html")
        self.assertEqual(knowledge.field("sources", source, "interval_days"), 35)
        entry = {"package": "x", "compromised_versions": ["1.0.0"]}
        self.assertEqual((knowledge.field("compromised", entry, "name"), knowledge.field("compromised", entry, "versions")), ("x", ["1.0.0"]))
        klass = {"id": "STATIC-01", "mode": "static_only", "methods": []}
        self.assertEqual(
            [knowledge.field("dynamic-classes", klass, name) for name in ("class_id", "kind", "static_only", "derive")],
            ["STATIC-01", "static_only", True, None],
        )
        # U25: ウェブ健康診断仕様は参考のみ。5.14 の health_check を資産の欄（whc・health_check）に対応させない
        self.assertIsNone(knowledge.field("dynamic-classes", dict(klass, whc=["H"]), "health_check"))
        self.assertNotIn("health_check", knowledge.LOGICAL["viewpoints"])
        self.assertNotIn("health_check", knowledge.LOGICAL["dynamic-classes"])
        # U25: 出典の 5.14 の terms_ok は使わず、許容する用途（use）を引く
        self.assertEqual(knowledge.field("sources", dict(source, use="reference_only"), "use"), "reference_only")
        self.assertNotIn("terms_ok", knowledge.LOGICAL["sources"])

    def test_rule_languages(self):
        data = {
            "seeds": {
                "languages": {
                    "python": {"globs": ["*.py"]},
                    "javascript": {"globs": ["*.js"]},
                    "typescript": {"globs": ["*.ts"], "uses_rules_of": ["javascript"]},
                    "vue": {"globs": ["*.vue"], "uses_rules_of": ["javascript", "typescript"]},
                }
            }
        }
        self.assertEqual(knowledge.rule_languages("vue", data), ["vue", "javascript", "typescript"])
        self.assertEqual(knowledge.rule_languages("typescript", data), ["typescript", "javascript"])
        self.assertEqual(knowledge.rule_languages("python", data), ["python"])
        self.assertEqual(knowledge.rule_languages("php", data), [])
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.seed_languages({"seeds": {}})

    def test_dynamic_classes_wording(self):
        # 動的確認のクラス表は今の振る舞いだけを書く（将来の版の予定〔0.2.0〕を書かない）。資産の区分は画面の区分の名
        # （「自分または自社の資産」「受託開発先の顧客の資産」）で書き、旧い名（自身・自社）を使わない。本番の扱いの鍵は production
        data = knowledge.load("dynamic-classes")
        text = json.dumps(data, ensure_ascii=False)
        for word in ("0.2.0", "自身・自社", "production_0_2_0"):
            self.assertNotIn(word, text)
        self.assertIn("自分または自社の資産", data["common_preconditions"][0])
        for item in knowledge.items("dynamic-classes", data):
            if item.get("mode") in ("passive", "active"):
                with self.subTest(class_id=item.get("id")):
                    self.assertTrue(isinstance(item.get("production"), str) and item["production"].startswith("本番"))

    def test_todokede_without_severity_table(self):
        # LD-134 の (3): 届出状況の付表 2 は書誌だけ（深刻度の表を持たない）。対応表と CWE の IPA 項目にも深刻度の語（高・中・低）を書かない
        data = knowledge.load("standards")
        self.assertNotIn("ipa_todokede_severity", data)
        self.assertFalse(set(("high", "medium", "low")) & set(data["ipa_todokede_ref"]))
        self.assertEqual(knowledge.lint("standards", data), [])
        severity = re.compile(r"（(?:高|中|低)）")
        for row in data["ipa_crosswalk"]["rows"]:
            self.assertFalse(severity.search(row.get("todokede") or ""), row)
        for item in knowledge.items("standards", data):
            for value in item.get("ipa_items") or []:
                with self.subTest(standard=item["id"]):
                    self.assertFalse(value.startswith("届出: ") and severity.search(value), value)

    def test_real_assets(self):
        for name in knowledge.ASSETS:
            with self.subTest(name=name):
                # 配布物の資産が無いときは skip せず失敗にする（LD-63 の (2)）
                self.assertTrue(os.path.isfile(knowledge.asset_path(name)), "知識資産がありません（配布物の欠け）: " + name)
                data = knowledge.load(name)
                if name == "compromised":
                    # 既知の侵害版の一覧は、持ち主の判定で「使う」となった項目だけで、0.1.0 は 0 件（U26）。配列があることだけを確かめる
                    self.assertIsInstance(data.get("entries"), list)
                else:
                    self.assertTrue(knowledge.items(name, data) or knowledge.tables(name, data))
                self.assertEqual(knowledge.lint(name, data), [])
                if name == "viewpoints-seeds":
                    self.assertTrue(set(knowledge.seed_languages(data)) <= set(knowledge.SEED_LANGUAGES))
                    self.assertTrue(all(item.get("lang") in knowledge.SEED_LANGUAGES for item in data["seeds"]["items"]))


if __name__ == "__main__":
    unittest.main()
