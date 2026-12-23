"""seed 走査（inventory/seed.py）の L1（AC-51・LD-37・LD-51・LD-60・INV-16）。

表は tables/ac51_seed_scan.json。規則は知識資産の viewpoints-seeds.json の実物を使う（規則を試験に書き写さない）。
秘密の形の値は試験の中で組み立てる（inventory_support.expand）。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import inventory_support as support  # noqa: E402
from core import knowledge  # noqa: E402
from intel import lockfile  # noqa: E402
from inventory import inventory, seed, work  # noqa: E402

_RULESET = []


def ruleset():
    if not _RULESET:
        _RULESET.append(seed.RuleSet())
    return _RULESET[0]


def _text(row):
    return row.get("newline", "\n").join(support.expand(line) for line in row["lines"]) + row.get("newline", "\n")


class SeedTable(unittest.TestCase):
    """AC-51・LD-37: 3 言語と uses_rules_of・.vue の script だけ・テンプレートは seed の外・globs・flags・CRLF・上限。"""

    def test_ac51_rows(self):
        table = support.load_table("ac51_seed_scan.json")
        self.assertEqual(table["ac"], "AC-51")
        self.assertTrue(table["rows"])
        rules = ruleset()
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self.assertLessEqual(set(row["expect"]), {"hits", "line_truncated", "capped"})
                limits = row.get("limits", {})
                text = _text(row)
                language = rules.language_of(row["path"])
                result = rules.scan_text(row["path"], text, language,
                                         line_max=limits.get("line_chars", seed.LINE_MAX_CHARS),
                                         hit_max=limits.get("hits_per_rule", seed.MAX_HITS_PER_RULE_FILE))
                self.assertEqual([[hit["line"], hit["rule_id"]] for hit in result["hits"]], row["expect"]["hits"])
                self.assertEqual(result["line_truncated"], row["expect"].get("line_truncated", []))
                self.assertEqual(result["capped"], row["expect"].get("capped", {}))
                for hit in result["hits"]:
                    rule = rules.by_id[hit["rule_id"]]
                    self.assertEqual(hit["kind"], rule.kind)
                    self.assertGreaterEqual(hit["column"], 1)
                    self.assertGreaterEqual(hit["length"], 0)


class KnowledgeRules(unittest.TestCase):
    """知識資産の seed が全部読め、版の範囲の観点を持ち、言語の表が LD-37・LD-51 のとおりであること。"""

    def test_all_rules_load(self):
        rules = ruleset()
        self.assertEqual(rules.errors, [])
        self.assertEqual(rules.excluded, [])
        self.assertTrue(rules.rules)
        for rule in rules.rules:
            with self.subTest(rule=rule.rule_id):
                self.assertTrue(rule.viewpoints)
                for vid in rule.viewpoints:
                    self.assertTrue(rules.viewpoints[vid]["in_release"])
                self.assertIn(rule.kind, seed.KINDS)

    def test_languages_and_uses(self):
        rules = ruleset()
        self.assertEqual([language for language, _g, _s in rules.languages],
                         ["python", "javascript", "typescript", "vue", "csharp"])
        self.assertEqual(rules.uses["typescript"], ["typescript", "javascript"])
        self.assertEqual(rules.uses["vue"], ["vue", "javascript", "typescript"])
        self.assertEqual(rules.uses["javascript"], ["javascript"])

    def test_out_of_release_viewpoints_excluded(self):
        # 版の範囲の観点を 1 つも持たない seed は当てない（理由つきで残す）
        self.assertFalse(ruleset().viewpoints["VP-ASW-08"]["in_release"])
        doc = json.loads(json.dumps(ruleset().seeds_doc))
        doc["seeds"]["items"][0]["viewpoints"] = ["VP-ASW-08"]  # 0.1.x の観点
        doc["seeds"]["file_items"][0]["flags"] = "x"
        doc["seeds"]["file_items"][1]["pattern"] = "("
        rules = seed.RuleSet(seeds_doc=doc)
        first = doc["seeds"]["items"][0]["id"]
        self.assertNotIn(first, rules.by_id)
        self.assertIn({"rule_id": first, "reason": "viewpoints_out_of_release"}, rules.excluded)
        errors = dict((item["rule_id"], item["error"]) for item in rules.errors)
        self.assertEqual(errors[doc["seeds"]["file_items"][0]["id"]], "flags")
        self.assertEqual(errors[doc["seeds"]["file_items"][1]["id"]], "pattern")

    def test_prefilter_equivalence(self):
        # 合わせた式に一致 ⇔ どれかの規則に一致（前の絞り込みで候補を落とさない）
        rules = ruleset()
        lines = []
        for row in support.load_table("ac51_seed_scan.json")["rows"]:
            lines.extend(support.expand(line) for line in row["lines"])
        lines.extend(["", "plain text", "x = 1", "EXECUTE(", "fetch(req.body)", "USER  root"])
        groups = [rules.language_rules(language) for language in rules.uses] + [
            [rule for rule in rules.rules if rule.globs is not None]]
        for group in groups:
            combined = rules._prefilter(group)
            self.assertIsNotNone(combined)
            for line in lines:
                with self.subTest(line=line[:40], group=len(group)):
                    self.assertEqual(combined.search(line) is not None,
                                     any(rule.regex.search(line) for rule in group))

    def test_only_rules_for_retest(self):
        # B24（retest static）は保存した規則だけを当て直す
        rules = ruleset()
        text = "os.system(a)\ncur.execute(f\"x{y}\")\n"
        result = rules.scan_text("a.py", text, "python", only=["SEED-PY-SQLI-01"])
        self.assertEqual([hit["rule_id"] for hit in result["hits"]], ["SEED-PY-SQLI-01"])

    def test_viewpoint_seed_links(self):
        # 観点の seeds の欄と seed の viewpoints の欄が互いに一致する（片方だけを足さない。LD-60 の (3)）
        forward = {}
        for item in knowledge.items("viewpoints"):
            for sid in item.get("seeds") or []:
                forward.setdefault(item["id"], set()).add(sid)
        backward = {}
        for group in ("items", "file_items"):
            for entry in ruleset().seeds_doc["seeds"][group]:
                for vid in entry.get("viewpoints") or []:
                    backward.setdefault(vid, set()).add(entry["id"])
        self.assertEqual(forward, backward)


class StaticRedirectAndHeader(unittest.TestCase):
    """LD-60・LD-61: 開放リダイレクト（VP-ST-03）とヘッダ注入（VP-ASW-07）は audit の静的の観点で、3 言語の seed が候補を作る。
    設定の packet の観点ではない。能動の確認のクラスの観点（dynamic-classes.json。台帳の手掛かりの照合）に静的の観点が入っている。
    U25: IPA「ウェブ健康診断仕様」は参考のみで、観点表に健康診断の観点（VP-WHC-*）を持たない（retest の回帰は同じ観点で行う）"""

    def test_static_packet_viewpoints(self):
        rules = ruleset()
        static = work.area_viewpoints(rules, "static")
        config = work.area_viewpoints(rules, "config")
        classes = dict((knowledge.field("dynamic-classes", item, "class_id"), item.get("viewpoints") or [])
                       for item in knowledge.items("dynamic-classes"))
        for class_id, vid in (("DYN-A-REDIRECT", "VP-ST-03"), ("DYN-A-HDRINJ", "VP-ASW-07")):
            with self.subTest(viewpoint=vid):
                self.assertIn(vid, static)
                self.assertNotIn(vid, config)
                self.assertIn(vid, classes[class_id])  # 台帳が static の手掛かりを捨てない
                self.assertIn("retest", rules.viewpoints[vid]["areas"])  # 回帰も同じ観点で行う
                self.assertEqual(classes[class_id], [vid])

    def test_seeds_in_three_languages(self):
        rules = ruleset()
        for vid in ("VP-ST-03", "VP-ASW-07"):
            with self.subTest(viewpoint=vid):
                languages = set(rule.language for rule in rules.rules if vid in rule.viewpoints)
                self.assertTrue({"python", "javascript", "csharp"} <= languages, languages)
        self.assertFalse([rule.rule_id for rule in rules.rules if any(vid.startswith("VP-WHC") for vid in rule.viewpoints)])

    def test_redirect_standards(self):
        # LD-61 の (5): CWE-601 と A01:2025 が VP-ST-03 を指し、VP-ST-03 の根拠がその 2 つを持つ
        entries = dict((knowledge.field("standards", item, "id"), item) for item in knowledge.items("standards"))
        viewpoints = dict((item["id"], item) for item in knowledge.items("viewpoints"))
        self.assertEqual(entries["CWE-601"]["viewpoints"], ["VP-ST-03"])
        self.assertEqual(entries["CWE-601"]["ipa_items"], [])
        self.assertIsNone(entries["CWE-601"]["top25_2025_rank"])
        self.assertIn("VP-ST-03", entries["A01:2025"]["viewpoints"])
        self.assertIn("CWE-601", knowledge.field("viewpoints", viewpoints["VP-ST-03"], "cwe"))
        self.assertIn("A01:2025", knowledge.field("viewpoints", viewpoints["VP-ST-03"], "owasp"))
        for item in viewpoints.values():  # 観点の根拠の基準の ID は standards.json にある
            for logical in ("cwe", "owasp", "asvs"):
                for sid in knowledge.field("viewpoints", item, logical, default=[]) or []:
                    with self.subTest(viewpoint=item["id"], standard=sid):
                        self.assertIn(sid, entries)

    def test_whc_reference_only(self):
        # U25（2026-12-12 の出典の利用条件の確認）: ウェブ健康診断仕様は参考のみ。観点表・動的確認のクラス・基準対応・付表に、
        # 健康診断の観点（VP-WHC-*）・項目（IPA-WHC-*）・出典（SRC-IPA-WHC）・記号の欄（health_check・whc）・危険度の欄を持たない
        sources = dict((item["id"], item) for item in knowledge.items("sources"))
        self.assertEqual(sources["SRC-IPA-WHC"]["use"], "reference_only")
        self.assertEqual(sources["SRC-IPA-WHC"]["affects"], [])
        for name in ("viewpoints", "viewpoints-incidents", "standards", "dynamic-classes"):
            with self.subTest(asset=name):
                data = knowledge.load(name)
                text = json.dumps(dict((key, value) for key, value in data.items() if key != "notices"), ensure_ascii=False)
                for word in ("VP-WHC", "IPA-WHC", "SRC-IPA-WHC", '"health_check"', '"whc"', '"ipa_risk"', '"ipa_attack_type"', "健康診断"):
                    self.assertNotIn(word, text)
        viewpoints = dict((item["id"], item) for item in knowledge.items("viewpoints"))
        # 開放リダイレクトの上流の考え方の参照（方式 1）は VP-ST-03 が持つ（出典台帳の行も VP-ST-03）
        self.assertEqual([item["path"] for item in viewpoints["VP-ST-03"]["upstream"]], ["skills/hunt-open-redirect/SKILL.md"])
        # 受動の確認の観点の表（台帳の PASSIVE_RULES・probe の VIEWPOINT_RULES）は観点表にある観点だけを指す
        from ledger import ledger as ledger_mod
        from probe import probe_net
        for table in (ledger_mod.PASSIVE_RULES, probe_net.VIEWPOINT_RULES):
            for vid in table:
                with self.subTest(viewpoint=vid):
                    self.assertIn(vid, viewpoints)


class Candidates(unittest.TestCase):
    def test_no_values_and_symbols(self):
        # 一致した値（秘密など）を候補に載せない。所在・規則・種別・長さ・観点・囲むシンボルだけ
        rules = ruleset()
        planted = support.secret_value("AWS_KEY")
        text = "class Svc:\n    def run(self):\n        key = \"%s\"\n        os.system(cmd)\n" % planted
        result = rules.scan_text("svc.py", text, "python")
        made = rules.candidates("svc.py", text, "python", result["hits"], 7)
        self.assertEqual([item["id"] for item in made], ["c0007", "c0008"])
        self.assertNotIn(planted, json.dumps(made))
        by_rule = dict((item["rule_id"], item) for item in made)
        self.assertEqual(by_rule["SEED-SEC-01"]["kind"], "secret")
        self.assertEqual(by_rule["SEED-SEC-01"]["length"], len(planted))
        self.assertEqual(by_rule["SEED-SEC-01"]["symbol"], "Svc.run")
        self.assertEqual(by_rule["SEED-PY-CMD-02"]["areas"], ["static"])
        self.assertEqual(sorted(by_rule["SEED-SEC-01"]["areas"]), ["config", "static"])
        self.assertEqual(set(by_rule["SEED-PY-CMD-02"]),
                         {"id", "path", "line", "column", "length", "rule_id", "kind", "language", "viewpoint_ids",
                          "areas", "symbol"})

    def test_seed_external_language_has_empty_symbol(self):
        rules = ruleset()
        planted = support.secret_value("AWS_KEY")
        text = "<?php\nfunction run() {\n  $k = \"%s\";\n}\n" % planted
        result = rules.scan_text("a.php", text, None)
        made = rules.candidates("a.php", text, None, result["hits"], 1)
        self.assertEqual([(item["rule_id"], item["symbol"]) for item in made], [("SEED-SEC-01", "")])


class Globs(unittest.TestCase):
    def test_glob_semantics(self):
        rows = [
            ("x/.github/workflows/a.yml", ".github/workflows/*.yml", True),
            (".github/workflows/a.yml", ".github/workflows/*.yml", True),
            ("a.yml", ".github/workflows/*.yml", False),
            ("workflows/a.yml", ".github/workflows/*.yml", False),
            ("deploy/DOCKERFILE", "Dockerfile", True),
            ("a/b/web.config", "web.config", True),
            ("a/b/web.config.bak", "web.config", False),
            ("appsettings.Production.json", "appsettings*.json", True),
            ("anything", "*", True),
        ]
        for path, glob, expected in rows:
            with self.subTest(path=path, glob=glob):
                self.assertEqual(seed.glob_match(path, glob), expected)


class LockfileNames(unittest.TestCase):
    def test_same_as_intel_classify(self):
        # 在庫の lockfile の見分けは intel/lockfile.py の classify と同じ（在庫が見落とした lockfile は照会されない）
        names = ["requirements.txt", "requirements-dev.txt", "dev-requirements.txt", "requirements/base.txt",
                 "REQUIREMENTS.TXT", "requirements.in", "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml",
                 "package.json", "Pipfile", "constraints.txt", "a/b/requirements_test.txt", "x.txt"]
        names.extend(inventory.DEFERRED_LOCKFILES)
        names.extend(lockfile.DEFERRED_LOCKFILES)
        mapping = {lockfile.FORMAT_REQUIREMENTS: inventory.LOCKFILE_REQUIREMENTS, lockfile.FORMAT_NPM: inventory.LOCKFILE_NPM,
                   lockfile.FORMAT_PNPM: inventory.LOCKFILE_PNPM, lockfile.FORMAT_DEFERRED: inventory.LOCKFILE_DEFERRED,
                   None: None}
        for name in names:
            with self.subTest(name=name):
                kind, _format = lockfile.classify(name)
                self.assertEqual(inventory.lockfile_format(name), mapping[kind])
        self.assertEqual(sorted(inventory.DEFERRED_LOCKFILES), sorted(lockfile.DEFERRED_LOCKFILES))


if __name__ == "__main__":
    unittest.main()
