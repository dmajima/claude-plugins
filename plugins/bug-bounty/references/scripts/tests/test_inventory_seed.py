"""seed 走査（inventory/seed.py）の L1（AC-51・LD-37・LD-51・INV-16）。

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
from intel import lockfile  # noqa: E402
from inventory import inventory, seed  # noqa: E402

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
        doc = json.loads(json.dumps(ruleset().seeds_doc))
        doc["seeds"]["items"][0]["viewpoints"] = ["VP-ASW-07"]  # 0.1.x の観点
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


class Candidates(unittest.TestCase):
    def test_no_values_and_symbols(self):
        # 一致した値（秘密など）を候補に載せない。所在・規則・種別・長さ・観点・囲むシンボルだけ
        rules = ruleset()
        secret = support.secret_value("AWS_KEY")
        text = "class Svc:\n    def run(self):\n        key = \"%s\"\n        os.system(cmd)\n" % secret
        result = rules.scan_text("svc.py", text, "python")
        made = rules.candidates("svc.py", text, "python", result["hits"], 7)
        self.assertEqual([item["id"] for item in made], ["c0007", "c0008"])
        self.assertNotIn(secret, json.dumps(made))
        by_rule = dict((item["rule_id"], item) for item in made)
        self.assertEqual(by_rule["SEED-SEC-01"]["kind"], "secret")
        self.assertEqual(by_rule["SEED-SEC-01"]["length"], len(secret))
        self.assertEqual(by_rule["SEED-SEC-01"]["symbol"], "Svc.run")
        self.assertEqual(by_rule["SEED-PY-CMD-02"]["areas"], ["static"])
        self.assertEqual(sorted(by_rule["SEED-SEC-01"]["areas"]), ["config", "static"])
        self.assertEqual(set(by_rule["SEED-PY-CMD-02"]),
                         {"id", "path", "line", "column", "length", "rule_id", "kind", "language", "viewpoint_ids",
                          "areas", "symbol"})

    def test_seed_external_language_has_empty_symbol(self):
        rules = ruleset()
        secret = support.secret_value("AWS_KEY")
        text = "<?php\nfunction run() {\n  $k = \"%s\";\n}\n" % secret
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
