# 対象の設定の基準のハッシュの表（AC-45・INV-35・U7・LD-24）
# 同じ対象のフォルダで基準を記録してから木を変え、計算し直して比べる。CRLF と LF・区切り・列挙順の違いだけなら一致し、
# 内容の 1 バイトの変更・ファイルの追加と削除・種類の変更・CLAUDE.md の変更・リンクの先の変更は不一致。変わったパスの名前だけを返す
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from core import safe_io  # noqa: E402
from preflight import baseline  # noqa: E402

import preflight_testlib as tl  # noqa: E402

CANARY = "canary-content-7f3a"
COMMON = {
    "files": {
        ".claude/settings.json": "{\"env\": {\"FOO\": \"1\"}}\n",
        ".claude/commands/a.md": "# a\nline\n",
        ".mcp.json": "{}\n",
        "CLAUDE.md": "# memo\nline 2\n",
        ".vscode/tasks.json": "{\"version\": \"2.0.0\"}\n",
        "src/app.py": "print(1)\n",
    }
}


def _path(root, rel):
    path = os.path.normpath(os.path.join(root, *rel.split("/")))
    return path


def _unlink(path):
    if os.name == "nt":
        os.rmdir(path)
    else:
        os.unlink(path)


def mutate(root, spec):
    """表の mutate を同じフォルダに当てる。リンクを作れなければ False"""
    made = True
    for rel in spec.get("delete", []):
        os.remove(_path(root, rel))
    for rel in spec.get("delete_dirs", []):
        shutil.rmtree(_path(root, rel))
    for rel in spec.get("unlink", []):
        _unlink(_path(root, rel))
    for old, new in spec.get("rename", []):
        os.rename(_path(root, old), _path(root, new))
    for rel in spec.get("dirs", []):
        os.makedirs(_path(root, rel), exist_ok=True)
    for rel, text in sorted(spec.get("set", {}).items()):
        tl.write(_path(root, rel), text)
    for link in spec.get("links", []):
        source = _path(root, link["to"])
        os.makedirs(source, exist_ok=True)
        dest = _path(root, link["link"])
        if not os.path.isdir(os.path.dirname(dest)):
            os.makedirs(os.path.dirname(dest))
        made = tl.dir_link(source, dest) and made
    return made


def recorded_from(result, kind):
    if kind == "missing":
        return None
    if kind == "corrupt":
        return {"sha256": "zz", "paths": "x"}
    record = {"sha256": result["sha256"], "paths": list(result["paths"])}
    if kind == "full":
        record["files"] = dict(result["files"])
    return record


class BaselineTable(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox(prefix="bb-t107-bl-")
        self.addCleanup(self.sb.close)

    def run_row(self, row):
        values = row["input"]
        root = os.path.join(self.sb.root, "t-" + row["id"])
        os.makedirs(root)
        root = safe_io.realpath(root)
        made = True
        if values["base"] == "common":
            made = tl.build_tree(root, COMMON) and made
        if values.get("base_extra"):
            made = tl.build_tree(root, values["base_extra"]) and made
        dirs = [root] + [os.path.join(root, *rel.split("/")) for rel in values.get("chain", [])]
        for path in dirs:
            os.makedirs(path, exist_ok=True)
        first = baseline.compute(root, dirs)
        self.assertEqual(first["status"], baseline.STATUS_OK, first)
        recorded = recorded_from(first, values["record"])
        made = mutate(root, values.get("mutate", {})) and made
        if row["expect"].get("links") and not made:
            return None
        current = baseline.compute(root, dirs, values.get("limits"))
        return recorded, current, baseline.compare(recorded, current)

    def test_ac45_baseline_rows(self):
        rows = tl.load_table("ac45_baseline.json")
        self.assertGreaterEqual(len(rows), 38)
        for row in rows:
            with self.subTest(id=row["id"]):
                result = self.run_row(row)
                if result is None:
                    self.skipTest("リンクを作れない環境")
                recorded, current, got = result
                expect = row["expect"]
                self.assertEqual(got["status"], expect["status"])
                self.assertEqual(got["changed"], expect["changed"])
                if "unlocated" in expect:
                    self.assertEqual(got["unlocated"], expect["unlocated"])
                if "reason" in expect:
                    self.assertEqual(current["reason"], expect["reason"])
                if got["status"] == baseline.MATCH:
                    self.assertEqual(recorded["sha256"], current["sha256"])

    def test_changed_result_has_names_only(self):
        root = safe_io.realpath(self.sb.path("names"))
        os.makedirs(root)
        tl.build_tree(root, {"files": {"CLAUDE.md": "# a\n", ".claude/settings.json": "{}"}})
        first = baseline.compute(root, [root])
        tl.write(os.path.join(root, "CLAUDE.md"), "# " + CANARY + "\n")
        tl.write(os.path.join(root, ".claude", "settings.json"), "{\"env\": {\"PATH\": \"" + CANARY + "\"}}")
        current = baseline.compute(root, [root])
        got = baseline.compare(recorded_from(first, "full"), current)
        self.assertEqual(got["changed"], [".claude/settings.json", "CLAUDE.md"])
        dumped = json.dumps([got, current["paths"], current["files"]], ensure_ascii=False)
        self.assertNotIn(CANARY, dumped)

    def test_compute_is_read_only(self):
        root = safe_io.realpath(self.sb.path("ro"))
        os.makedirs(root)
        tl.build_tree(root, COMMON)
        before = tl.snapshot(root)
        baseline.compute(root, [root])
        self.assertEqual(tl.snapshot(root), before)

    def test_uncomputable_never_matches(self):
        root = safe_io.realpath(self.sb.path("lim"))
        os.makedirs(root)
        tl.build_tree(root, COMMON)
        first = baseline.compute(root, [root])
        current = baseline.compute(root, [root], {"bytes": 3})
        self.assertEqual(current["status"], baseline.STATUS_UNCOMPUTABLE)
        self.assertIsNone(current["sha256"])
        self.assertEqual(baseline.compare(recorded_from(first, "full"), current)["status"], baseline.UNCOMPUTABLE)
        self.assertEqual(baseline.compare(None, current)["status"], baseline.UNRECORDED)

    def test_depth_limit(self):
        root = safe_io.realpath(self.sb.path("deep"))
        os.makedirs(root)
        tl.write(os.path.join(root, ".claude", *(["d"] * 5), "x.md"), "x")
        self.assertEqual(baseline.compute(root, [root], {"depth": 3})["reason"], "too_deep")
        self.assertEqual(baseline.compute(root, [root])["status"], baseline.STATUS_OK)


class BuildTable(unittest.TestCase):
    def test_ac45_baseline_build_rows(self):
        rows = tl.load_table("ac45_baseline_build.json")
        self.assertGreaterEqual(len(rows), 16)
        for row in rows:
            with self.subTest(id=row["id"]):
                a = baseline.build([(rel, kind, text.encode("utf-8")) for rel, kind, text in row["input"]["a"]])
                b = baseline.build([(rel, kind, text.encode("utf-8")) for rel, kind, text in row["input"]["b"]])
                self.assertEqual(a["sha256"] == b["sha256"], row["expect"]["same"])

    def test_build_rejects_bad_entries(self):
        with self.assertRaises(ValueError):
            baseline.build([("x", "d", b"")])
        with self.assertRaises(ValueError):
            baseline.build([("./", "f", b"")])

    def test_valid_recorded(self):
        good = {"sha256": "a" * 64, "paths": ["CLAUDE.md"]}
        self.assertTrue(baseline.valid_recorded(good))
        self.assertTrue(baseline.valid_recorded(dict(good, files={"CLAUDE.md": "b" * 64})))
        for bad in (None, [], {"sha256": "A" * 64, "paths": []}, {"sha256": "a" * 64}, {"sha256": "a" * 64, "paths": [1]},
                    {"sha256": "a" * 63, "paths": []}, {"sha256": "a" * 64, "paths": [""]}):
            with self.subTest(bad=bad):
                self.assertFalse(baseline.valid_recorded(bad))
        # files の形が違っても基準そのものは使う（パスごとの比較だけをやめる）
        for files in ([], {"x": 1}, {"CLAUDE.md": "f:" + "b" * 64}, {"": "b" * 64}):
            with self.subTest(files=files):
                self.assertTrue(baseline.valid_recorded(dict(good, files=files)))
                self.assertIsNone(baseline.recorded_files(dict(good, files=files)))

    def test_per_path_digests_are_plain_sha256(self):
        result = baseline.build([("CLAUDE.md", "f", b"x"), ("CLAUDE.md", "l", b"y"), (".mcp.json", "o", b"")])
        self.assertTrue(all(len(value) == 64 and all(c in "0123456789abcdef" for c in value) for value in result["files"].values()))
        as_file = baseline.build([(".claude/agents", "f", b"C:/x")])["files"][".claude/agents"]
        as_link = baseline.build([(".claude/agents", "l", b"C:/x")])["files"][".claude/agents"]
        self.assertNotEqual(as_file, as_link)

    def test_malformed_recorded_files_are_ignored(self):
        current = baseline.build([("CLAUDE.md", "f", b"new")])
        current.update({"status": baseline.STATUS_OK})
        old = baseline.build([("CLAUDE.md", "f", b"old")])
        recorded = {"sha256": old["sha256"], "paths": old["paths"], "files": {"CLAUDE.md": "f:" + "0" * 64}}
        got = baseline.compare(recorded, current)
        self.assertEqual((got["status"], got["changed"], got["unlocated"]), (baseline.CHANGED, [], True))
        recorded["files"] = dict(old["files"])
        got = baseline.compare(recorded, current)
        self.assertEqual((got["status"], got["changed"], got["unlocated"]), (baseline.CHANGED, ["CLAUDE.md"], False))


class FindItems(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox(prefix="bb-t107-fi-")
        self.addCleanup(self.sb.close)

    def test_case_insensitive_and_ordered(self):
        root = self.sb.path("fi")
        tl.build_tree(root, {"files": {"CLAUDE.MD": "x", ".mcp.json": "{}", "other.md": "y"}, "dirs": [".Claude", ".vscode"]})
        found = [(expected, actual) for expected, actual, _path, _rel in baseline.find_items(root)]
        self.assertEqual(found, [(".claude", ".Claude"), (".mcp.json", ".mcp.json"), ("CLAUDE.md", "CLAUDE.MD"), (".vscode", ".vscode")])

    def test_list_failure_is_not_empty(self):
        with self.assertRaises(baseline.ScanStop):
            baseline.find_items(self.sb.path("does-not-exist"))
