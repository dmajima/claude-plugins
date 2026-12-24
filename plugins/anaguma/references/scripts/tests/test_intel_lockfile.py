"""lockfile の 3 形式の解析の L1（AC-20 の lockfile の行・AC-51 の lockfile の行・INV-12）と B18 の main の結合。

実際の通信はしない（B18 はネットワークを使わない）。表は tables/ac20_lockfile.json。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import intel_support as support  # noqa: E402
from core import BBError, window  # noqa: E402
from intel import intel_parse, lockfile  # noqa: E402

_NOT_SENT_REASONS = ("private_registry", "private_name", "vcs", "url", "path", "workspace", "editable")


def _triples(items):
    return [[item["ecosystem"], item["name"], item["version"]] for item in items]


def _key(item):
    return "%s|%s|%s" % (item["ecosystem"], item["name"], item["version"])


class LockfileTable(unittest.TestCase):
    """AC-20: lockfile 3 形式 × 正常・空・破損・巨大・未対応形式、AC-51: 4 形式目は OUT_OF_RELEASE_SCOPE。"""

    def test_ac20_rows(self):
        table = support.load_table("ac20_lockfile.json")
        self.assertEqual(table["ac"], "AC-20")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self._check(row)

    _EXPECT_KEYS = {"files", "public", "public_count", "excluded", "unsupported", "unsupported_items", "reasons",
                    "reason_counts", "flags", "lines", "compromised", "reads"}

    def _check(self, row):
        given = row["input"]
        expect = row["expect"]
        self.assertLessEqual(set(expect), self._EXPECT_KEYS)  # 期待の鍵の綴りの誤りで確かめ漏れが起きないように
        self.assertLessEqual(set(given), {"files", "lockfiles", "max_bytes", "compromised"})
        reader = support.TableReader(given["files"])
        relpaths = given.get("lockfiles", sorted(given["files"]))
        max_bytes = lockfile.LOCKFILE_MAX_BYTES
        if "max_bytes" in given:
            max_bytes = len(reader.contents[given["max_bytes"]["fit"]]) + given["max_bytes"]["plus"]
        doc = lockfile.collect(relpaths, reader, max_bytes=max_bytes, compromised_doc=given.get("compromised"))
        if "files" in expect:
            self.assertEqual({f["path"]: [f["status"], f["detail"]] for f in doc["files"]}, expect["files"])
        if "public" in expect:
            self.assertEqual(_triples(doc["public"]), expect["public"])
        if "public_count" in expect:
            self.assertEqual(len(doc["public"]), expect["public_count"])
        if "excluded" in expect:
            self.assertEqual(doc["counts"]["excluded_by_reason"], expect["excluded"])
        if "unsupported" in expect:
            self.assertEqual([[u["path"], u["line"], u["detail"]] for u in doc["unsupported"]], expect["unsupported"])
        if "unsupported_items" in expect:
            self.assertEqual(doc["counts"]["unsupported_items"], expect["unsupported_items"])
        if "reasons" in expect:
            self.assertEqual(doc["reasons"], expect["reasons"])
        if "reason_counts" in expect:
            self.assertEqual(doc["reason_counts"], expect["reason_counts"])
        public = {_key(item): item for item in doc["public"]}
        for key, flags in expect.get("flags", {}).items():
            self.assertEqual({"dev": public[key]["dev"], "constraint": public[key]["constraint"]}, flags, key)
        for key, line in expect.get("lines", {}).items():
            self.assertEqual(public[key]["locations"][0]["line"], line, key)
        if "compromised" in expect:
            self.assertEqual([[m["entry_id"], m["ecosystem"], m["name"], m["version"]] for m in doc["compromised"]],
                             expect["compromised"])
        if "reads" in expect:
            self.assertEqual(len(reader.reads), expect["reads"])
        self._invariants(doc)

    def _invariants(self, doc):
        # 送る一覧は public だけ。ハッシュは一覧から計算し直した値と一致する
        self.assertEqual(doc["list_sha256"], lockfile.list_sha256(doc["public"]))
        for item in doc["public"]:
            self.assertTrue(intel_parse.valid_package(item["ecosystem"], item["name"], item["version"]), _key(item))
        # 送らない理由のある名前は、送る一覧に出ない（INV-12「非公開パッケージの送信 0」）
        hidden = {(e["ecosystem"], e["name"]) for e in doc["excluded"] if e["reason"] in _NOT_SENT_REASONS and e["name"]}
        self.assertFalse(hidden & {(p["ecosystem"], p["name"]) for p in doc["public"]})
        # 読めないものは理由コードを出し、黙って飛ばさない（INV-13・AC-51）
        unreadable = doc["counts"]["unsupported_files"] + doc["counts"]["unsupported_items"]
        self.assertEqual("UNSUPPORTED_FORMAT" in doc["reasons"], unreadable > 0)
        self.assertEqual("OUT_OF_RELEASE_SCOPE" in doc["reasons"], doc["counts"]["deferred_files"] > 0)
        self.assertEqual(doc["reason_counts"].get("UNSUPPORTED_FORMAT", 0), unreadable)
        # 取得元の URL・完全性の値は記録に残さない（認証情報を含み得る）
        text = json.dumps(doc, ensure_ascii=False)
        for word in ("npm.corp.example", "pypi.corp.example", "codeload.github.com", "sha512-", "example.invalid"):
            self.assertNotIn(word, text)
        # 宛先は送る一覧があるときだけ
        self.assertEqual(doc["destinations"], list(intel_parse.DESTINATIONS) if doc["public"] else [])


class NamesAndPaths(unittest.TestCase):
    def test_classify(self):
        cases = [
            ("requirements.txt", lockfile.FORMAT_REQUIREMENTS), ("a/requirements-dev.txt", lockfile.FORMAT_REQUIREMENTS),
            ("dev-requirements.txt", lockfile.FORMAT_REQUIREMENTS), ("requirements/base.txt", lockfile.FORMAT_REQUIREMENTS),
            ("Requirements.TXT", lockfile.FORMAT_REQUIREMENTS), ("package-lock.json", lockfile.FORMAT_NPM),
            ("x/npm-shrinkwrap.json", lockfile.FORMAT_NPM), ("pnpm-lock.yaml", lockfile.FORMAT_PNPM),
            ("yarn.lock", lockfile.FORMAT_DEFERRED), ("packages.lock.json", lockfile.FORMAT_DEFERRED),
            ("Pipfile.lock", lockfile.FORMAT_DEFERRED), ("requirements.in", None), ("package.json", None),
            ("notes.txt", None), ("pnpm-lock.yml", None),
        ]
        for path, kind in cases:
            with self.subTest(path=path):
                self.assertEqual(lockfile.classify(path)[0], kind)

    def test_package_lock_int_digits_on_every_version(self):
        # 4300 桁（符号を除く）を超える整数を含む package-lock.json は、Python の版によらず invalid_json（対象のファイルは信頼できない
        # 入力。3.9.13 までの Python は上限が無く、変換が桁数の 2 乗の時間）。4300 桁までは今までどおり読む
        head = '{"lockfileVersion": %s, "packages": {}}'
        with self.assertRaises(lockfile.FormatError) as caught:
            lockfile.parse_package_lock(head % ("3" + "0" * 4300), "package-lock.json")
        self.assertEqual(caught.exception.detail, "invalid_json")
        with self.assertRaises(lockfile.FormatError) as caught:
            lockfile.parse_package_lock(head % ("1" * 4300), "package-lock.json")
        self.assertEqual(caught.exception.detail, "lockfile_version_unsupported")
        with self.assertRaises(lockfile.FormatError) as caught:
            lockfile.parse_package_lock("[" * 100000, "package-lock.json")
        self.assertEqual(caught.exception.detail, "invalid_json")

    def test_normalize_relpath(self):
        cases = [("a/b.txt", "a/b.txt"), ("a\\b.txt", "a/b.txt"), ("./a/./b.txt", "a/b.txt"), ("a/../b.txt", "b.txt"),
                 ("../a.txt", None), ("/etc/a.txt", None), ("C:/a.txt", None), ("c:a.txt", None), ("", None),
                 ("a\x00b", None), (None, None), ("..", None), (".", None)]
        for given, expect in cases:
            with self.subTest(given=given):
                self.assertEqual(lockfile.normalize_relpath(given), expect)

    def test_resolve_include(self):
        cases = [
            ("requirements.txt", "base.txt", ("ok", "base.txt")),
            ("a/requirements.txt", "../base.txt", ("ok", "base.txt")),
            ("a/requirements.txt", "sub\\x.txt", ("ok", "a/sub/x.txt")),
            ("requirements.txt", "../x.txt", ("outside", None)),
            ("a/b/requirements.txt", "../../../x.txt", ("outside", None)),
            ("requirements.txt", "/x.txt", ("absolute", None)),
            ("requirements.txt", "C:\\x.txt", ("absolute", None)),
            ("requirements.txt", "~/x.txt", ("absolute", None)),
            # 整えた後で、絶対パスの形になる綴り（所在として扱えず、報告書を作れなくするので外す）
            ("requirements.txt", "./C:/x.txt", ("absolute", None)),
            ("a/requirements.txt", "../C:/x.txt", ("absolute", None)),
            ("a/requirements.txt", ".//x.txt", ("ok", "a/x.txt")),
            ("requirements.txt", "https://example.invalid/x.txt", ("url", None)),
            ("requirements.txt", "${DIR}/x.txt", ("variable", None)),
        ]
        for base, ref, expect in cases:
            with self.subTest(ref=ref):
                self.assertEqual(lockfile.resolve_include(base, ref), expect)

    def test_include_only_text_names(self):
        files = {"requirements.txt": {"lines": ["-r backup/dump.sql", "-c constraints.in", "-r more.TXT", ""]},
                 "backup/dump.sql": {"lines": ["leaked-name==1.0", ""]},
                 "constraints.in": {"lines": ["other-leak==1.0", ""]},
                 "more.TXT": {"lines": ["click==8.1.7", ""]}}
        reader = support.TableReader(files)
        doc = lockfile.collect(["requirements.txt"], reader)
        self.assertEqual(_triples(doc["public"]), [["PyPI", "click", "8.1.7"]])
        self.assertEqual([[u["line"], u["detail"]] for u in doc["unsupported"]], [[1, "include_name"], [2, "include_name"]])
        self.assertNotIn("backup/dump.sql", reader.reads)
        self.assertNotIn("constraints.in", reader.reads)

    def test_depth_limit(self):
        files = {"requirements.txt": {"lines": ["-r r1.txt", ""]}}
        for level in range(1, lockfile.REQUIREMENTS_MAX_DEPTH + 2):
            files["r%d.txt" % level] = {"lines": ["-r r%d.txt" % (level + 1), "p%d==1.0" % level, ""]}
        doc = lockfile.collect(["requirements.txt"], support.TableReader(files))
        # 入れ子の上限まで読み、その先は読めない項目として数える（黙って飛ばさない）
        self.assertEqual(len(doc["public"]), lockfile.REQUIREMENTS_MAX_DEPTH)
        self.assertEqual([u["detail"] for u in doc["unsupported"]], ["include_depth"])
        self.assertIn("UNSUPPORTED_FORMAT", doc["reasons"])


class SendList(unittest.TestCase):
    def test_send_list_is_minimal_and_stable(self):
        public = [{"ecosystem": "npm", "name": "b", "version": "1.0.0", "locations": [{"path": "x", "line": 1}]},
                  {"ecosystem": "PyPI", "name": "a", "version": "1.0", "occurrences": 2}]
        self.assertEqual(lockfile.send_list(public), [{"ecosystem": "PyPI", "name": "a", "version": "1.0"},
                                                      {"ecosystem": "npm", "name": "b", "version": "1.0.0"}])
        reordered = list(reversed(public))
        self.assertEqual(lockfile.list_sha256(public), lockfile.list_sha256(reordered))
        changed = public + [{"ecosystem": "npm", "name": "c", "version": "1.0.0"}]
        self.assertNotEqual(lockfile.list_sha256(public), lockfile.list_sha256(changed))

    def test_summary_scopes(self):
        public = [{"ecosystem": "npm", "name": "@a/x", "version": "1.0.0"}, {"ecosystem": "npm", "name": "@a/y", "version": "1.0.0"},
                  {"ecosystem": "npm", "name": "@b/z", "version": "1.0.0"}, {"ecosystem": "PyPI", "name": "r", "version": "1"}]
        summary = lockfile.summarize(public)
        self.assertEqual(summary["by_ecosystem"], {"PyPI": 1, "npm": 3})
        self.assertEqual(summary["npm_scopes"], [{"scope": "@a", "count": 2}, {"scope": "@b", "count": 1}])


class Locations(unittest.TestCase):
    def test_every_file_is_kept(self):
        """同じ版の入れ子が上限より多い記録があっても、別の依存の記録の所在を 1 つは残す（同じ版が別の記録にもあることを、packet と報告書に伝える）"""
        entry = lambda name: '"%s": {\n      "version": "4.4.2",\n      "resolved": "https://registry.npmjs.org/debug/-/debug-4.4.2.tgz"\n    }' % name  # noqa: E731
        lock = lambda names: ('{\n  "lockfileVersion": 3,\n  "packages": {\n    %s\n  }\n}\n' % ",\n    ".join(entry(name) for name in names)).encode("utf-8")  # noqa: E731
        files = {
            "a/package-lock.json": lock(["node_modules/debug"] + ["node_modules/p%d/node_modules/debug" % n for n in range(lockfile.MAX_LOCATIONS + 2)]),
            "b/package-lock.json": lock(["node_modules/debug"]),
        }
        doc = lockfile.collect(sorted(files), lambda rel, limit: files[rel])
        (package,) = doc["public"]
        paths = [place["path"] for place in package["locations"]]
        self.assertEqual((paths.count("a/package-lock.json"), paths.count("b/package-lock.json")), (lockfile.MAX_LOCATIONS, 1))
        self.assertEqual(package["occurrences"], lockfile.MAX_LOCATIONS + 4)


class MainB18(unittest.TestCase):
    """B18 `intel lockfiles --run <R>` の結合（core の state・safe_io・封筒）。送信はしない。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def _run(self, argv=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = lockfile.main(argv or ["intel", "lockfiles", "--run", support.RUN_ID], self.home.deps)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        return code, json.loads(lines[0])

    def test_writes_deps_file_and_envelope(self):
        self.home.write_target("requirements.txt", b"requests==2.31.0\nflask>=2\n")
        self.home.write_target("web/yarn.lock", b"x")
        self.home.write_target("broken/package-lock.json", b"{")
        self.home.write_inventory(["requirements.txt", "web/yarn.lock", "broken/package-lock.json", "README.md"])
        self.home.write_state()
        code, env = self._run()
        self.assertEqual(code, 0)
        self.assertEqual((env["cmd"], env["run_id"], env["ok"], env["exit"]), ("intel lockfiles", support.RUN_ID, True, 0))
        self.assertEqual(env["reasons"], ["OUT_OF_RELEASE_SCOPE", "UNSUPPORTED_FORMAT"])
        data = env["data"]
        self.assertEqual((data["public"], data["excluded"], data["files"]), (1, 1, 3))
        self.assertEqual(data["out_of_release_scope"], {"files": 1, "detail": "lockfile_format"})
        self.assertEqual(data["unsupported_format"], {"files": 1, "items": 0})
        self.assertEqual(data["compromised_list"], "loaded")
        doc = self.home.read_tmp(lockfile.DEPS_FILE)
        self.assertEqual(doc["schema"], lockfile.DEPS_SCHEMA)
        self.assertEqual(doc["run_id"], support.RUN_ID)
        self.assertEqual(doc["list_sha256"], data["list_sha256"])
        self.assertEqual(lockfile.list_sha256(doc["public"]), data["list_sha256"])
        self.assertEqual(data["deps_file"].replace("\\", "/").rsplit("/", 1)[1], lockfile.DEPS_FILE)
        self.assertTrue(any("『該当なし』ではありません" in line for line in env["display"]))

    def test_no_lockfiles(self):
        self.home.write_inventory([])
        self.home.write_state()
        code, env = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(env["reasons"], [])
        self.assertEqual(env["data"]["files"], 0)
        self.assertEqual(env["data"]["destinations"], [])
        self.assertEqual(len(env["display"]), 1)

    def test_compromised_from_knowledge(self):
        # 既知の侵害版の一覧（knowledge/compromised.json の形）と名前・版が一致する依存を数える。照合の仕組み（注記だけの項目を
        # 数えない）は、読み込みを合成の一覧に差し替えて確かめる（配布物の一覧の中身は test_compromised_list_in_distribution）
        synthetic = {"entries": [
            {"id": "CMP-901", "ecosystem": "pypi", "package": "example-compromised-pkg", "compromised_versions": ["9.9.1"],
             "identifiers": {"mal": ["MAL-0000-0001"]}, "adoption": {"verdict": "use", "decided": "2026-12-12"},
             "matching": {"enabled": True}},
            {"id": "CMP-902", "ecosystem": "pypi", "package": "example-note-only-pkg", "compromised_versions": ["1.0.0"],
             "identifiers": {}, "matching": {"enabled": False}},
        ]}
        real_load = lockfile.knowledge.load

        def load(name, path=None):
            return synthetic if name == "compromised" else real_load(name, path)

        self.home.write_target("requirements.txt", b"example-compromised-pkg==9.9.1\nexample-note-only-pkg==1.0.0\nrequests==2.31.0\n")
        self.home.write_inventory(["requirements.txt"])
        self.home.write_state()
        with mock.patch.object(lockfile.knowledge, "load", load):
            code, env = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(env["data"]["compromised_list"], "loaded")
        # 照合に使うのは matching.enabled が true の項目だけ（注記だけの項目は数えない）
        self.assertEqual(env["data"]["compromised"], 1)

    def test_compromised_list_in_distribution(self):
        # 配布物の一覧（持ち主の判定で「使う」となった npm と PyPI の項目。U42）を読み、名前と版の一致を数えて表示に出す
        self.home.write_target("requirements.txt", b"litellm==1.82.8\nrequests==2.31.0\n")
        self.home.write_inventory(["requirements.txt"])
        self.home.write_state()
        code, env = self._run()
        self.assertEqual(code, 0)
        self.assertEqual((env["data"]["compromised_list"], env["data"]["compromised"]), ("loaded", 1))
        self.assertIn("既知の侵害版と名前・版が一致した依存: 1 件", env["display"])
        doc = self.home.read_tmp(lockfile.DEPS_FILE)
        self.assertEqual([(item["entry_id"], item["name"], item["version"]) for item in doc["compromised"]],
                         [("CMP-19", "litellm", "1.82.8")])

    def test_compromised_list_no_match(self):
        # 一覧と名前・版が一致しない依存だけなら、一致 0 件で表示に侵害版の行を出さない（「侵害版なし」と書かない）。
        # 前提: 配布物の一覧に同じ名前の項目があり、版だけが違う（空の一覧で空の合格にしない）
        entries = intel_parse.compromised_entries(lockfile.knowledge.load("compromised"))
        self.assertTrue(any(entry["name"] == "litellm" and entry["versions"] and "1.82.9" not in entry["versions"]
                            for entry in entries), entries)
        self.home.write_target("requirements.txt", b"litellm==1.82.9\nrequests==2.31.0\n")
        self.home.write_inventory(["requirements.txt"])
        self.home.write_state()
        code, env = self._run()
        self.assertEqual(code, 0)
        self.assertEqual((env["data"]["compromised_list"], env["data"]["compromised"]), ("loaded", 0))
        self.assertFalse(any("侵害版" in line for line in env["display"]))

    def test_missing_inventory_and_target(self):
        self.home.write_state()
        with self.assertRaises(BBError) as caught:
            lockfile.main(["intel", "lockfiles", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 1)
        state = self.home.write_state()
        state["target_realpath"] = None
        window.save_state(self.home.deps, support.RUN_ID, state)
        self.home.write_inventory(["requirements.txt"])
        with self.assertRaises(BBError) as caught:
            lockfile.main(["intel", "lockfiles", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 1)

    def test_usage(self):
        for argv in (["intel", "lockfiles"], ["intel", "query", "--run", support.RUN_ID],
                     ["intel", "lockfiles", "--run", "r1"], ["intel", "lockfiles", "--run", support.RUN_ID, "x"]):
            with self.subTest(argv=argv):
                with self.assertRaises(BBError) as caught:
                    lockfile.main(argv, self.home.deps)
                self.assertEqual(caught.exception.exit_code, 2)

