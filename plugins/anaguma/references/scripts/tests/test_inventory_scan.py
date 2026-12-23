"""在庫（inventory/inventory.py。B15 `inventory scan`）の L1（AC-52 の注意と棚卸し・AC-51 の言語と種類・AC-54 の上限・INV-30）。

表は tables/ac52_inventory_attention.json・ac51_inventory_languages.json・ac54_inventory_budget.json。対象は一時フォルダに
作り、走査が対象を書き換えないこと・読まないファイルとリンクの先を開かないことも確かめる。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import stat
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import inventory_support as support  # noqa: E402
from core import BBError, jsonio, safe_io, window  # noqa: E402
from inventory import inventory, seed, work  # noqa: E402,F401（main の中の遅れた読み込みを先に済ませる）

_SHARED = {}


def ruleset():
    if "rules" not in _SHARED:
        _SHARED["rules"] = seed.RuleSet()
        _SHARED["dnr"] = inventory.load_do_not_read()
    return _SHARED["rules"], _SHARED["dnr"]


def _rel(target_real, path):
    try:
        rel = os.path.relpath(os.path.abspath(path), target_real)
    except ValueError:
        return None
    return None if rel.startswith("..") else safe_io.to_slash(rel)


def run_scan(home, limits=None, monotonic=None):
    """在庫を作り、(文書, 候補, safe_io.read_bytes に渡ったパス, os.open に渡ったパス) を返す（パスは対象の相対）。"""
    rules, dnr = ruleset()
    reads = []
    opens = []
    real_read = safe_io.read_bytes
    real_open = os.open

    def read_spy(path, *args, **kwargs):
        reads.append(_rel(home.target_real, path))
        return real_read(path, *args, **kwargs)

    def open_spy(path, *args, **kwargs):
        opens.append(_rel(home.target_real, path))
        return real_open(path, *args, **kwargs)

    with mock.patch.object(safe_io, "read_bytes", side_effect=read_spy), \
            mock.patch.object(os, "open", side_effect=open_spy):
        scan = inventory.InventoryScan(home.target_real, rules, dnr, limits=limits, monotonic=monotonic)
        doc, candidates = scan.run()
    return doc, candidates, set(r for r in reads if r), set(o for o in opens if o)


def _triples(attention):
    return sorted([note["path"], note["kind"], note["detail"]] for note in attention)


class AttentionTable(unittest.TestCase):
    """AC-52: 「読めなかった・注意」に全件が出る・ダンプ等とリンクの先は開かない・除外と棚卸し。"""

    _EXPECT = {"attention", "status", "notes", "attention_counts", "encoding", "reasons", "not_read", "candidates",
               "lockfiles", "config_files", "skipped", "suppression_files", "suppression_inline", "claude_ide"}

    def test_ac52_rows(self):
        table = support.load_table("ac52_inventory_attention.json")
        self.assertEqual(table["ac"], "AC-52")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self.assertLessEqual(set(row["expect"]), self._EXPECT)
                home = support.TempHome()
                try:
                    home.write_files(row["input"]["files"])
                    doc, candidates, reads, opens = run_scan(home, row["input"].get("limits"))
                    self._check(row["expect"], doc, candidates, reads, opens)
                finally:
                    home.close()

    def _check(self, expect, doc, candidates, reads, opens):
        files = dict((entry["path"], entry) for entry in doc["files"])
        if "attention" in expect:
            actual = _triples(doc["attention"])
            wanted = sorted(expect["attention"])
            self.assertEqual([item[:2] for item in actual], [item[:2] for item in wanted])
            for got, want in zip(actual, wanted):
                if want[2] is not None:
                    self.assertEqual(got[2], want[2])
        for path, status in expect.get("status", {}).items():
            self.assertEqual(files[path]["status"], status, path)
        for path, notes in expect.get("notes", {}).items():
            self.assertEqual(files[path]["notes"], notes, path)
        for key, (count, lines) in expect.get("attention_counts", {}).items():
            path, kind = key.rsplit(":", 1)
            note = [item for item in doc["attention"] if item["path"] == path and item["kind"] == kind][0]
            self.assertEqual((note["count"], note["lines"]), (count, lines), key)
        for path, encoding in expect.get("encoding", {}).items():
            self.assertEqual(files[path]["encoding"], encoding, path)
        if "reasons" in expect:
            self.assertEqual(doc["reasons"], expect["reasons"])
        for path in expect.get("not_read", []):
            self.assertNotIn(path, reads, "読まないファイルを読んだ: " + path)
            self.assertNotIn(path, opens, "読まないファイルを開いた: " + path)
        for path, count in expect.get("candidates", {}).items():
            self.assertEqual(files[path]["candidates"], count, path)
            self.assertEqual(sum(1 for item in candidates if item["path"] == path), count, path)
        if "lockfiles" in expect:
            self.assertEqual(doc["lockfiles"], expect["lockfiles"])
        if "config_files" in expect:
            self.assertEqual(doc["config_files"], expect["config_files"])
        if "skipped" in expect:
            self.assertEqual(sorted([item["path"], item["reason"]] for item in doc["skipped"]), sorted(expect["skipped"]))
        if "suppression_files" in expect:
            self.assertEqual(sorted([item["path"], item["tool"]] for item in doc["suppressions"]["files"]),
                             sorted(expect["suppression_files"]))
        if "suppression_inline" in expect:
            self.assertEqual(sorted([item["path"], item["tool"], item["count"]] for item in doc["suppressions"]["inline"]),
                             sorted(expect["suppression_inline"]))
        if "claude_ide" in expect:
            self.assertEqual(sorted(item["path"] for item in doc["claude_ide"]), sorted(expect["claude_ide"]))
        self.assertEqual(doc["counts"]["attention"], len(doc["attention"]))
        self.assertEqual(doc["counts"]["candidates"], len(candidates))


class LanguageTable(unittest.TestCase):
    """AC-51・LD-37: 言語と種類・seed の外の言語とテンプレート・4 形式目以降の lockfile（OUT_OF_RELEASE_SCOPE の細目）。"""

    def test_ac51_rows(self):
        table = support.load_table("ac51_inventory_languages.json")
        self.assertEqual(table["ac"], "AC-51")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                home = support.TempHome()
                try:
                    home.write_files(row["input"]["files"])
                    doc, _candidates, reads, opens = run_scan(home)
                    expect = row["expect"]
                    files = dict((entry["path"], entry) for entry in doc["files"])
                    for path, (kind, language, seeded, category) in expect["kinds"].items():
                        entry = files[path]
                        self.assertEqual([entry["kind"], entry["language"], entry["seed"], entry["category"]],
                                         [kind, language, seeded, category], path)
                    if "language_counts" in expect:
                        self.assertEqual(doc["language_counts"], expect["language_counts"])
                    if "languages" in expect:
                        self.assertEqual(doc["languages"], expect["languages"])
                    self.assertEqual(doc["out_of_release_scope"]["seed_language"], expect["seed_language"])
                    self.assertEqual(doc["out_of_release_scope"]["lockfile_format"], expect["lockfile_format"])
                    self.assertEqual(doc["reasons"], expect["reasons"])
                    if "reason_counts" in expect:
                        self.assertEqual(doc["reason_counts"], expect["reason_counts"])
                    if "lockfiles" in expect:
                        self.assertEqual(sorted([item["path"], item["format"]] for item in doc["lockfiles"]),
                                         sorted(expect["lockfiles"]))
                    for path, status in expect.get("status", {}).items():
                        self.assertEqual(files[path]["status"], status, path)
                    for path in expect.get("not_read", []):
                        self.assertNotIn(path, reads)
                        self.assertNotIn(path, opens)
                finally:
                    home.close()


class BudgetTable(unittest.TestCase):
    """AC-54・INV-30: 在庫の上限 N-1 / N / N+1。超えたら止め、在庫を「未完了」にする（黙って打ち切らない）。"""

    def _generate(self, home, spec):
        hits = spec.get("hits", 0)
        for index in range(spec["count"]):
            if hits:
                home.write_target("g/f%03d.py" % index, ("os.system(x)\n" * hits).encode("utf-8"))
            else:
                home.write_target("g/f%03d.txt" % index, b"x" * spec.get("size", 1))

    def test_ac54_rows(self):
        table = support.load_table("ac54_inventory_budget.json")
        self.assertEqual(table["ac"], "AC-54")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                home = support.TempHome()
                try:
                    spec = given["generate"]
                    self._generate(home, spec)
                    which = given["which"]
                    if "limit" in given:
                        value = given["limit"]
                    elif which == "bytes":
                        value = spec["count"] * spec["size"] + given["offset"]
                    elif which == "candidates":
                        value = spec["count"] * spec["hits"] + given["offset"]
                    else:
                        value = spec["size"] + given["offset"]
                    ticker = support.Ticker(given.get("step", 0.0))
                    doc, candidates, _reads, _opens = run_scan(home, {which: value}, monotonic=ticker)
                    expect = row["expect"]
                    self.assertEqual(doc["limit"]["which"] if doc["limit"] else None, expect["limit"])
                    self.assertEqual(doc["complete"], expect["limit"] is None)
                    if "files" in expect:
                        self.assertEqual(doc["counts"]["files"], expect["files"])
                    if "candidates" in expect:
                        self.assertEqual(len(candidates), expect["candidates"])
                    if "status" in expect:
                        self.assertEqual(doc["files"][0]["status"], expect["status"])
                    if doc["limit"]:
                        self.assertEqual(doc["limit"]["value"], value)
                    for entry in doc["files"]:
                        self.assertIn(entry["status"], inventory.STATUSES, entry["path"])
                finally:
                    home.close()

    def test_defaults_are_the_module_constants(self):
        self.assertEqual(inventory.DEFAULT_LIMITS["files"], inventory.MAX_FILES)
        self.assertEqual(inventory.DEFAULT_LIMITS["bytes"], inventory.MAX_BYTES)
        self.assertEqual(inventory.DEFAULT_LIMITS["file_bytes"], inventory.FILE_MAX_BYTES)
        self.assertLess(inventory.FILE_MAX_BYTES, inventory.MAX_BYTES)


class Links(unittest.TestCase):
    """AC-52: 対象の外を指すリンク（symlink・junction）は先を読まずに注意へ。リンクの先のフォルダに降りない。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def test_links_are_not_followed(self):
        secret_dir = os.path.dirname(self.home.write_outside("private/secret.py", b"os.system(x)\n"))
        inside = os.path.dirname(self.home.write_target("real/inside.py", b"x = 1\n"))
        made_out = support.make_link(secret_dir, os.path.join(self.home.target, "outlink"), True)
        made_in = support.make_link(inside, os.path.join(self.home.target, "inlink"), True)
        if made_out is None or made_in is None:
            self.skipTest("フォルダへのリンクを作れない環境")
        doc, candidates, reads, opens = run_scan(self.home)
        links = dict((item["path"], item) for item in doc["links"])
        self.assertEqual(links["outlink"]["dest"], "outside")
        self.assertEqual(links["inlink"]["dest"], "inside")
        self.assertEqual(sorted(item[:2] for item in _triples(doc["attention"])), [["inlink", "link"], ["outlink", "link"]])
        for item in reads | opens:
            self.assertFalse(item.startswith("outlink") or item.startswith("inlink"), item)
        self.assertFalse(any(item["path"].startswith("outlink") for item in candidates))
        self.assertEqual(doc["counts"]["links"], 2)

    def test_file_link(self):
        outside = self.home.write_outside("secret.txt", b"x\n")
        try:
            os.symlink(outside, os.path.join(self.home.target, "s.txt"))
        except (OSError, NotImplementedError):
            self.skipTest("ファイルへのシンボリックリンクを作れない環境")
        doc, _candidates, reads, opens = run_scan(self.home)
        self.assertEqual(doc["links"][0]["path"], "s.txt")
        self.assertEqual(doc["links"][0]["dest"], "outside")
        self.assertNotIn("s.txt", reads | opens)


class SpecialFiles(unittest.TestCase):
    def test_fifo_is_not_opened(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO を作れない環境")
        home = support.TempHome()
        try:
            os.mkfifo(os.path.join(home.target, "pipe"))
            doc, _candidates, reads, opens = run_scan(home)
            self.assertEqual(doc["specials"], [{"path": "pipe", "kind": "fifo"}])
            self.assertNotIn("pipe", reads | opens)
        finally:
            home.close()

    def test_undecodable_name_is_noted_not_written(self):
        # UTF-8 で表せない名前（POSIX の壊れた名前）は読まずに注意へ。在庫の JSON が書ける形のまま
        if os.name == "nt":
            self.skipTest("Windows では UTF-8 で表せない名前を作れない")
        home = support.TempHome()
        try:
            raw = os.fsencode(home.target) + b"/bad\xff.py"
            try:
                fd = os.open(raw, os.O_WRONLY | os.O_CREAT, 0o600)
            except OSError:
                self.skipTest("UTF-8 で表せない名前を作れないファイルシステム")
            try:
                os.write(fd, b"os.system(x)\n")
            finally:
                os.close(fd)
            doc, candidates, _reads, _opens = run_scan(home)
            notes = [note for note in doc["attention"] if note["detail"] == "name_encoding"]
            self.assertEqual(len(notes), 1)
            self.assertIn(chr(0xFFFD), notes[0]["path"])
            self.assertEqual(candidates, [])
            jsonio.canonical_bytes(doc)
        finally:
            home.close()

    def test_windows_device_names(self):
        rows = {"con": True, "CON.txt": True, "nul": True, "com1.log": True, "lpt9": True, "console.py": False,
                "connect": False}
        for name, expected in rows.items():
            with self.subTest(name=name):
                self.assertEqual(inventory.windows_device_name(name), expected and os.name == "nt")


def _snapshot(root):
    """対象の全ファイルの (相対パス, 大きさ, mtime_ns, SHA-256)。走査の前後で同じであること（書き込まない）。"""
    out = []
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            st = os.lstat(path)
            digest = None
            if stat.S_ISREG(st.st_mode):
                digest = jsonio.sha256_hex(safe_io.read_bytes(path))
            out.append((safe_io.to_slash(os.path.relpath(path, root)), st.st_size, st.st_mtime_ns, digest))
    return out


class MainB15(unittest.TestCase):
    """B15 の main の結合: 作業フォルダの tmp/ の 2 ファイル・封筒・state の予算・対象を書き換えない。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def _run(self, argv=None, limits=None):
        return support.capture(inventory.main, argv or ["inventory", "scan", "--run", support.RUN_ID], self.home.deps,
                               limits=limits)

    def _sample(self):
        self.home.write_files({
            "app/db.py": "def find(pk):\n    cur.execute(f\"SELECT {pk}\")\n",
            "web/a.js": "el.innerHTML = x;\n",
            "legacy/a.php": "<?php echo 1;\n",
            "requirements.txt": "requests==2.31.0\n",
            "web/yarn.lock": "x\n",
            "data/dump.sql": "x\n",
            "conf/.env": "K={AWS_KEY}\n",
        })

    def test_writes_inventory_and_envelope(self):
        self._sample()
        self.home.write_state()
        before = _snapshot(self.home.target)
        code, env = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(_snapshot(self.home.target), before)
        self.assertEqual((env["cmd"], env["run_id"], env["ok"], env["exit"], env["stop"]),
                         ("inventory scan", support.RUN_ID, True, 0, None))
        self.assertEqual(env["reasons"], ["OUT_OF_RELEASE_SCOPE"])
        self.assertEqual(len(env["next"]), 1)
        self.assertTrue(env["next"][0]["command"].endswith('" intel lockfiles --run ' + support.RUN_ID))
        data = env["data"]
        doc = self.home.read_tmp(inventory.INVENTORY_FILE)
        cands = self.home.read_tmp(inventory.CANDIDATES_FILE)
        self.assertEqual(doc["schema"], inventory.SCHEMA)
        self.assertEqual(doc["run_id"], support.RUN_ID)
        self.assertEqual(doc["target"]["key"], self.home.target_key)
        self.assertEqual(cands["schema"], inventory.CANDIDATES_SCHEMA)
        raw = safe_io.read_bytes(self.home.tmp_path(inventory.INVENTORY_FILE))
        self.assertEqual(data["inventory_sha256"], jsonio.sha256_hex(raw))
        self.assertEqual(doc["candidates_sha256"], jsonio.sha256_hex(safe_io.read_bytes(self.home.tmp_path(inventory.CANDIDATES_FILE))))
        self.assertEqual(data["counts"]["candidates"], len(cands["items"]))
        self.assertEqual(data["counts"], doc["counts"])
        self.assertTrue(data["complete"])
        self.assertEqual(data["estimate"]["areas"], ["static", "config", "deps"])
        self.assertIn("requirements.txt", [item["path"] for item in doc["lockfiles"]])
        self.assertNotIn(support.secret_value("AWS_KEY"), json.dumps(env, ensure_ascii=False))
        self.assertNotIn(support.secret_value("AWS_KEY"), json.dumps([doc, cands], ensure_ascii=False))
        self.assertTrue(any("読めなかった・注意" in line and "『異常なし』ではありません" in line for line in env["display"]))
        state = window.load_state(self.home.deps, support.RUN_ID)
        self.assertEqual(state["budgets"]["inventory"]["files"], doc["counts"]["files"])
        self.assertIsNone(state["budgets"]["inventory"]["limit"])

    def test_intel_reads_inventory_lockfiles(self):
        # intel/lockfile.py の在庫の読み手（lockfiles の path）と形が合う
        from intel import lockfile
        self._sample()
        self.home.write_state()
        self._run()
        self.assertEqual(sorted(lockfile.inventory_lockfiles(self.home.deps, support.RUN_ID)),
                         ["requirements.txt", "web/yarn.lock"])

    def test_limit_exceeded_stops_with_exit_10(self):
        self._sample()
        self.home.write_state()
        code, env = self._run(limits={"files": 2})
        self.assertEqual(code, 10)
        self.assertFalse(env["ok"])
        self.assertEqual(env["stop"]["code"], "LIMIT_EXCEEDED")
        self.assertIn("未完了", env["stop"]["impact"])
        self.assertEqual(env["display"][:3], ["何が起きたか: " + env["stop"]["what"], "影響: " + env["stop"]["impact"],
                                              "次の手段: " + env["stop"]["next"]])
        self.assertTrue(env["next"][0]["command"].endswith('" session end --run ' + support.RUN_ID))
        doc = self.home.read_tmp(inventory.INVENTORY_FILE)
        self.assertFalse(doc["complete"])
        self.assertEqual(doc["limit"]["which"], "files")
        self.assertEqual(doc["counts"]["files"], 2)
        self.assertIsNone(env["data"]["estimate"])
        state = window.load_state(self.home.deps, support.RUN_ID)
        self.assertEqual(state["budgets"]["inventory"]["limit"], "files")

    def test_missing_target_and_usage(self):
        state = self.home.write_state()
        state["target_realpath"] = None
        window.save_state(self.home.deps, support.RUN_ID, state)
        with self.assertRaises(BBError) as caught:
            inventory.main(["inventory", "scan", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 1)
        state["target_realpath"] = safe_io.to_slash(os.path.join(self.home.root, "missing"))
        window.save_state(self.home.deps, support.RUN_ID, state)
        with self.assertRaises(BBError) as caught:
            inventory.main(["inventory", "scan", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 12)
        for argv in (["inventory", "scan"], ["inventory", "scan", "--run", "r1"],
                     ["inventory", "scan", "--run", support.RUN_ID, "x"], ["work", "next", "--run", support.RUN_ID]):
            with self.subTest(argv=argv):
                with self.assertRaises(BBError) as caught:
                    inventory.main(argv, self.home.deps)
                self.assertEqual(caught.exception.exit_code, 2)

    def test_read_helpers_detect_tampering(self):
        self._sample()
        self.home.write_state()
        self._run()
        doc, digest = inventory.read_inventory(self.home.deps, support.RUN_ID)
        self.assertEqual(inventory.read_candidates(self.home.deps, support.RUN_ID, doc)["schema"], inventory.CANDIDATES_SCHEMA)
        cands = self.home.read_tmp(inventory.CANDIDATES_FILE)
        cands["items"] = []
        self.home.write_tmp(inventory.CANDIDATES_FILE, cands)
        with self.assertRaises(BBError) as caught:
            inventory.read_candidates(self.home.deps, support.RUN_ID, doc)
        self.assertEqual(caught.exception.exit_code, 12)


class Classification(unittest.TestCase):
    def test_inline_literals_cover_patterns(self):
        # 速い前の確かめ（小文字の文字列のどれかを含むか）が、どの抑止記法の一致も落とさない
        samples = {
            "noqa": "x  # NOQA", "nosec": "y // #nosec G101", "nosemgrep": "// nosemgrep: r", "nosonar": "// NOSONAR",
            "eslint-disable": "/* eslint-disable */", "ts-ignore": "// @ts-nocheck", "pylint-disable": "# pylint: disable=x",
            "pragma-warning-disable": "#pragma warning disable CS1", "suppress-message": "[assembly: SuppressMessage(\"a\")]",
            "gitleaks-allow": "k # gitleaks:allow", "allowlist-secret": "# pragma: allowlist secret",
            "checkov-skip": "# checkov:skip=CKV_1", "tfsec-ignore": "# tfsec:ignore:aws-x", "trivy-ignore": "# trivy:ignore:AVD",
            "kics-ignore": "# kics-scan ignore",
        }
        self.assertEqual(sorted(samples), sorted(tool for tool, _pattern in inventory.INLINE_SUPPRESSIONS))
        for tool, pattern in inventory.INLINE_SUPPRESSIONS:
            with self.subTest(tool=tool):
                self.assertTrue(pattern.search(samples[tool]))
                self.assertTrue(any(literal in samples[tool].lower() for literal in inventory._INLINE_LITERALS))
                self.assertEqual(inventory.inline_suppressions("a\n" + samples[tool] + "\n"), [(tool, 1, [2])])

    def test_decode_and_line_endings(self):
        rows = [
            (b"abc", "utf-8", None), (b"\xef\xbb\xbfabc", "utf-8-sig", None), (b"\xff\xfea\x00", "utf-16", None),
            (b"\x82\xa0", "cp932", None), (b"a\x81 b", None, "decode_failed"), (b"a\x00b", None, "nul_bytes"),
            (b"\xff\xfe\x00\x00a\x00\x00\x00", "utf-32", None),
        ]
        for data, encoding, failure in rows:
            with self.subTest(data=data):
                text, got_encoding, got_failure = inventory.decode(data)
                self.assertEqual((got_encoding, got_failure), (encoding, failure))
                self.assertEqual(text is None, failure is not None)
        self.assertEqual([inventory.line_ending(t) for t in ("", "a", "a\n", "a\r\n", "a\r\nb\n")],
                         ["none", "none", "lf", "crlf", "mixed"])
        self.assertEqual([inventory.line_count(t) for t in ("", "a", "a\n", "a\nb")], [0, 1, 1, 2])


if __name__ == "__main__":
    unittest.main()
