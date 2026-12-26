# tree/tree_guard の読まないファイルの L1（LD-78・AC-52・SC-12）
# - 表 tables/ac52_tree_do_not_read.json: evidence/do-not-read.json に名前が当たるファイルは、git の方式（追跡・未追跡・
#   git のフォルダの中）でも walk の方式でも記録の間に開かれず、["f", 大きさ, mtime_ns] が残る。大きさか mtime が変われば
#   差分になる。当たらないファイルは今までどおり内容の SHA-256（開かれる）
# - 表 tables/ac52_do_not_read_names.json: 名前の照合が tree_guard・inventory・ledger で同じ
# - 一覧を読めない・形が違うときは、git の方式が検査不能（do_not_read_unavailable）。walk の方式は一覧を使わない
# - 開いたかどうかは Python の監査フックの open で見る（外せないので 1 回だけ入れ、見張りの間だけ貯める）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import hashlib
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from inventory import inventory  # noqa: E402
from ledger import ledger  # noqa: E402
from tree import tree_guard  # noqa: E402

TREE_TABLE = "ac52_tree_do_not_read.json"
NAMES_TABLE = "ac52_do_not_read_names.json"
GIT_PREFIX = ".git/"

# ---- 開いたパスの見張り（Python の監査フック）----

_WATCH = {"on": False, "opened": set()}
_INSTALLED = []


def _audit(event, args):
    if not _WATCH["on"] or event != "open" or not args:
        return
    try:
        path = args[0]
        if isinstance(path, (str, bytes)):
            _WATCH["opened"].add(os.path.normcase(os.path.abspath(os.fsdecode(path))))
    except Exception:  # 監査フックから例外を出さない
        pass


@contextlib.contextmanager
def watch_opens():
    if not _INSTALLED:
        sys.addaudithook(_audit)
        _INSTALLED.append(True)
    _WATCH["opened"] = set()
    _WATCH["on"] = True
    try:
        yield _WATCH["opened"]
    finally:
        _WATCH["on"] = False


# ---- 事前の記録の後に当てる変化 ----


def _append(path):
    tl.append(path, "more\n")


def _same_size(path):
    st = os.stat(path)
    with open(path, "rb") as handle:
        data = handle.read()
    changed = bytes(b ^ 0x01 if b not in (0x0A, 0x0D) else b for b in data)
    assert len(changed) == len(data) and changed != data
    tl.write(path, changed)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))


MUTATIONS = {"append": _append, "touch": tl.shift_mtime, "same_size": _same_size}


def fs_path(target, rel):
    return os.path.join(target, *rel.split("/"))


def key_of(target, rel):
    return os.path.normcase(os.path.abspath(fs_path(target, rel)))


def entry_of(record, rel):
    return record["git_entries"][rel] if rel.startswith(GIT_PREFIX) else record["entries"][rel]


class DoNotReadTable(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def test_ac52_tree_rows(self):
        for row in tl.load_table(TREE_TABLE):
            with self.subTest(id=row["id"]):
                self._row(row)

    def _build(self, row_id, given):
        target = self.sb.path(row_id)
        if given["method"] == "git":
            self.sb.init_repo(target, given["tracked"])
        else:
            os.makedirs(target)
            for rel, text in sorted(given["tracked"].items()):
                tl.write(fs_path(target, rel), text)
        for rel, text in sorted(given["untracked"].items()):
            tl.write(fs_path(target, rel), text)
        for rel, text in sorted(given.get("git_area", {}).items()):
            tl.write(fs_path(target, GIT_PREFIX + rel), text)
        return target

    def _snapshot(self, target, phase, expect):
        with watch_opens() as opened:
            record = tree_guard.take_snapshot(target, deps=self.sb.deps(), phase=phase)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        for rel in expect.get("not_opened", []):
            self.assertNotIn(key_of(target, rel), opened, "読まないファイルを開きました: %s（%s）" % (rel, phase))
        for rel in expect.get("opened", []):
            self.assertIn(key_of(target, rel), opened, "見張りの対照（内容のハッシュのために開く）: %s（%s）" % (rel, phase))
        return record

    def _row(self, row):
        given = row["input"]
        expect = row["expect"]
        target = self._build(row["id"], given)
        before = self._snapshot(target, "before", expect)
        self.assertEqual(before["method"], given["method"])
        for rel in expect.get("meta", []):
            st = os.lstat(fs_path(target, rel))
            self.assertEqual(entry_of(before, rel), ["f", st.st_size, st.st_mtime_ns], rel)
        for rel in expect.get("hash", []):
            with open(fs_path(target, rel), "rb") as handle:
                data = handle.read()
            self.assertEqual(entry_of(before, rel), ["f", len(data), hashlib.sha256(data).hexdigest()], rel)
        mutation = given.get("mutation")
        if not mutation:
            return
        MUTATIONS[mutation["kind"]](fs_path(target, mutation["path"]))
        after = self._snapshot(target, "after", expect)
        verdict = tree_guard.compare(before, after)
        self.assertEqual(verdict["result"], expect["result"], verdict["changes"][:5])
        got = set((change["area"], change["path"], change["change"]) for change in verdict["changes"])
        self.assertEqual(got, set(tuple(change) for change in expect["changes"]))


class DoNotReadNames(unittest.TestCase):
    def test_ac52_names_match_inventory(self):
        """名前の照合が、在庫（B15）・台帳の取り込みの読み取りと同じ（3 つの読み手が同じ一覧を同じに読む）"""
        rules = inventory.load_do_not_read()
        for row in tl.load_table(NAMES_TABLE):
            name = row["input"]["name"]
            with self.subTest(id=row["id"], name=name):
                expected = row["expect"]["match"]
                self.assertEqual(tree_guard._is_do_not_read(name), expected, "tree_guard")
                self.assertEqual(rules.match(name) is not None, expected, "inventory")
                self.assertEqual(ledger.is_do_not_read(name), expected, "ledger")


class DoNotReadUnavailable(unittest.TestCase):
    """一覧を読めない・形が違うと、git の方式は何を開いてよいか決められないので検査不能。walk の方式は一覧を使わない"""

    CASES = (
        ("missing", None),
        ("not_json", "{"),
        ("wrong_schema", '{"schema": "bb.other/1", "categories": []}'),
        ("bad_category", '{"schema": "bb.do-not-read/1", "categories": [{"id": "x", "suffixes": ".log"}]}'),
        ("bad_pattern", '{"schema": "bb.do-not-read/1", "categories": [{"id": "x", "suffixes": [], "names": ["("]}]}'),
    )

    def test_ac52_list_unavailable(self):
        sb = tl.Sandbox()
        try:
            git_target = sb.init_repo(sb.path("git"), {"app.py": "print(1)\n"})
            tl.write(os.path.join(git_target, "db_dump.sql"), "row\n")
            walk_target = sb.path("walk")
            tl.write(os.path.join(walk_target, "db_dump.sql"), "row\n")
            for case, body in self.CASES:
                with self.subTest(case=case):
                    path = sb.path("do-not-read-%s.json" % case)
                    if body is not None:
                        tl.write(path, body)
                    with mock.patch.object(tree_guard, "_DO_NOT_READ_RULES", []), \
                            mock.patch.object(tree_guard, "_do_not_read_path", lambda path=path: path), watch_opens() as opened:
                        record = tree_guard.take_snapshot(git_target, deps=sb.deps())
                        walked = tree_guard.take_snapshot(walk_target, deps=sb.deps())
                    self.assertEqual(record["status"], tree_guard.STATUS_UNVERIFIABLE)
                    self.assertEqual(record["reasons"], ["do_not_read_unavailable"])
                    self.assertIn("do_not_read_unavailable", tree_guard.REASON_LABELS)
                    self.assertEqual(record["entries"], {})
                    self.assertNotIn(key_of(git_target, "db_dump.sql"), opened)
                    self.assertEqual(walked["status"], tree_guard.STATUS_OK, walked["reasons"])
                    self.assertEqual(walked["entries"]["db_dump.sql"][0], "f")
        finally:
            sb.close()


if __name__ == "__main__":
    unittest.main()
