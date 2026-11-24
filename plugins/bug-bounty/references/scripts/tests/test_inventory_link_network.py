"""在庫のネットワークや装置の場所を指すリンクと、診断を始める前の確かめ（B15・B16・B17）の停止の試験（LD-96 の (1)(2)）。

- (1) inventory.link_destination は、リンクの文字列がネットワークや装置の場所の綴りなら "network" を返す（拡張長の接頭辞の付いた
  UNC を「対象の中」と分類しない）。在庫は所在を links・注意・packet に残さず、counts.links_network と、path が null の
  注意 1 件（kind は link_network）だけを出す。リンクの下を一覧・open しない
- (2) 事前の記録（作業フォルダの tree-before.json）の link_network.count が 1 以上なら、B15・B16・B17 は TARGET_LINK_NETWORK で
  止まる（在庫も packet も作らない）。記録が無い・0・読めないときは止めない
- リンクは os.lstat と os.readlink の偽物で見せる（実物は通常のファイルかフォルダ）。綴りは区切りの文字から組み立てる。
  ホスト名は予約のドメインだけ。実際のネットワーク・名前解決は使わない
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import datetime
import os
import stat
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import inventory_support as support  # noqa: E402
from core import jsonio, output, paths, safe_io  # noqa: E402
from inventory import inventory, seed, work  # noqa: E402
from tree import tree_guard  # noqa: E402

RUN = support.RUN_ID
B = chr(92)
F = "/"
HOST = "attacker.example"
UNC_DIR = B + B + HOST + B + "s"
EXT_UNC = B + B + "?" + B + "UNC" + B + HOST + B + "s"
NT_UNC = B + "??" + B + "UNC" + B + HOST + B + "s"
SLASH_HOST = F + F + HOST + F + "s"
CODE = "TARGET_LINK_NETWORK"
FILES = {"app/db.py": "def find(pk):\n    os.system(pk)\n"}


def _fold(path):
    return os.path.normcase(os.path.abspath(path))


class _LinkStat(object):
    st_mode = stat.S_IFLNK | 0o777
    st_file_attributes = 0
    st_reparse_tag = 0
    st_size = 0
    st_mtime_ns = 0


class Followed(AssertionError):
    """リンクかその下を一覧・open・stat・realpath・read_bytes した"""


@contextlib.contextmanager
def fake_links(spellings):
    """spellings のパス（実物は通常のファイルかフォルダ）を、os.lstat と os.readlink の偽物でリンクに見せる。そのパスかその下で
    os.listdir・os.scandir・os.open・os.stat・os.path.realpath・safe_io.read_bytes が呼ばれたら失敗にする"""
    links = dict((_fold(path), text) for path, text in spellings.items())
    calls = []
    real_lstat = os.lstat
    real_readlink = os.readlink

    def under(path):
        text = _fold(os.fsdecode(os.fspath(path)))
        return any(text == link or text.startswith(link + os.sep) for link in links)

    def lstat(path, *args, **kwargs):
        if isinstance(path, (str, bytes, os.PathLike)) and _fold(os.fsdecode(os.fspath(path))) in links:
            return _LinkStat()
        return real_lstat(path, *args, **kwargs)

    def readlink(path, *args, **kwargs):
        key = _fold(os.fsdecode(os.fspath(path)))
        if key in links:
            return links[key]
        return real_readlink(path, *args, **kwargs)

    def guarded(original):
        def fake(*args, **kwargs):
            path = args[0] if args else kwargs.get("path")
            if isinstance(path, (str, bytes, os.PathLike)) and under(path):
                calls.append(_fold(os.fsdecode(os.fspath(path))))
                raise Followed(path)
            return original(*args, **kwargs)

        return fake

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(os, "lstat", lstat))
        stack.enter_context(mock.patch.object(os, "readlink", readlink))
        for module, name in ((os, "listdir"), (os, "scandir"), (os, "open"), (os, "stat"), (os.path, "realpath"),
                             (safe_io, "read_bytes")):
            stack.enter_context(mock.patch.object(module, name, guarded(getattr(module, name))))
        yield calls


def scan_doc(home):
    rules = seed.RuleSet()
    scan = inventory.InventoryScan(home.target_real, rules, inventory.load_do_not_read())
    doc, _candidates = scan.run()
    return doc


def record_path(home):
    return os.path.join(paths.work_dir(home.deps, RUN), tree_guard.BEFORE_NAME)


def write_record(home, record=None, raw=None):
    """作業フォルダの tree-before.json を書く（record は辞書、raw はバイト列のまま）。形の合う記録は TempHome.write_tree_record"""
    if raw is not None:
        safe_io.write_bytes(record_path(home), raw, home.roots)
    else:
        safe_io.write_json(record_path(home), record, home.roots)


class LinkDestination(unittest.TestCase):
    def setUp(self):
        self.home = support.TempHome()
        self.link = os.path.join(self.home.target_real, "docs")
        os.makedirs(self.link)

    def tearDown(self):
        self.home.close()

    def dest(self, text):
        with mock.patch.object(os, "readlink", side_effect=lambda path: text):
            return inventory.link_destination(self.link, self.home.target_real)

    def test_network_spellings(self):
        # 拡張長の接頭辞の付いた UNC は、接頭辞を外した後の相対パスとして「対象の中」と分類しない
        for row_id, text in (("ext-unc", EXT_UNC), ("unc", UNC_DIR), ("nt", NT_UNC), ("slash-host", SLASH_HOST)):
            with self.subTest(id=row_id):
                self.assertEqual(self.dest(text), "network")

    def test_local_spellings_keep_inside_and_outside(self):
        self.assertEqual(self.dest("sub"), "inside")
        self.assertEqual(self.dest(safe_io.realpath(self.home.outside)), "outside")
        if os.name == "nt":
            # Windows の readlink がローカルの絶対パスに付ける拡張長の接頭辞（ドライブ文字の形）は、従来どおり内外で分ける
            self.assertEqual(self.dest(B + B + "?" + B + safe_io.realpath(self.home.outside)), "outside")
            self.assertEqual(self.dest(B + B + "?" + B + os.path.join(self.home.target_real, "sub")), "inside")


class ScanNetworkLinks(unittest.TestCase):
    def setUp(self):
        self.home = support.TempHome()
        self.home.write_files({"app/main.py": "x = 1\n", "docs/readme.md": "docs\n", "remote.txt": "r\n",
                               "local/inside.py": "y = 2\n"})

    def tearDown(self):
        self.home.close()

    def path(self, rel):
        return os.path.join(self.home.target_real, *rel.split("/"))

    def test_network_links_are_counted_not_recorded(self):
        spellings = {self.path("docs"): EXT_UNC, self.path("remote.txt"): UNC_DIR, self.path("local"): "app"}
        with fake_links(spellings) as calls:
            doc = scan_doc(self.home)
        self.assertEqual(calls, [])
        # ローカルのリンクは従来どおり links と注意に出る。ネットワークのリンクは所在を残さない
        self.assertEqual([(item["path"], item["dest"]) for item in doc["links"]], [("local", "inside")])
        self.assertEqual(doc["counts"]["links"], 1)
        self.assertEqual(doc["counts"]["links_network"], 2)
        network_notes = [note for note in doc["attention"] if note["kind"] == "link_network"]
        self.assertEqual(network_notes, [{"path": None, "kind": "link_network", "detail": "network", "count": 2, "lines": []}])
        self.assertEqual(doc["counts"]["attention"], len(doc["attention"]))
        self.assertEqual(doc["counts"]["attention_by_kind"]["link_network"], 1)
        self.assertFalse(any(note.get("path") in ("docs", "remote.txt") for note in doc["attention"]))
        self.assertFalse(any(entry["path"].startswith(("docs", "remote.txt")) for entry in doc["files"]))
        self.assertNotIn(HOST, jsonio.jsonl_line(doc).decode("utf-8"))
        lines = inventory.display_lines(doc)
        self.assertIn("ネットワークや装置の場所を指すリンク: 2 件（リンクの文字列だけで判定し、先を読まず、所在を記録していません）", lines)
        self.assertIn(inventory.ATTENTION_LABELS["link_network"] + " 1", lines[[i for i, line in enumerate(lines) if line.startswith("読めなかった・注意")][0]])

    def test_without_network_links_nothing_changes(self):
        doc = scan_doc(self.home)
        self.assertEqual(doc["counts"]["links_network"], 0)
        self.assertFalse(any(note["kind"] == "link_network" for note in doc["attention"]))
        self.assertFalse(any(line.startswith("ネットワークや装置の場所を指すリンク") for line in inventory.display_lines(doc)))

    def test_real_network_symlink_posix(self):
        if os.name == "nt":
            self.skipTest("環境: Windows ではネットワークの綴りのリンクを作らない（たどると名前解決と SMB が起き得る。偽物の行で確かめる）")
        try:
            os.symlink(UNC_DIR, self.path("net"))
            os.symlink(SLASH_HOST, self.path("net2"))
        except (OSError, NotImplementedError):
            self.skipTest("環境: シンボリックリンクを作れない")
        doc = scan_doc(self.home)
        self.assertEqual(doc["counts"]["links_network"], 2)
        self.assertFalse(any(item["path"] in ("net", "net2") for item in doc["links"]))


class GateRecord(unittest.TestCase):
    """(2): 事前の記録の link_network.count が 1 以上なら B15・B16・B17 を止める。LD-98 の (4): その実行の記録が無い・読めない・
    形が違うときも止める（TempHome.write_state は、B06 を経た実行と同じく数 0 の記録を置く）"""

    def setUp(self):
        self.home = support.TempHome()
        self.home.write_files(FILES)
        self.home.write_state()

    def tearDown(self):
        self.home.close()

    def scan(self):
        return support.capture(inventory.main, ["inventory", "scan", "--run", RUN], self.home.deps)

    def next_cmd(self):
        return support.capture(work.main, ["work", "next", "--run", RUN], self.home.deps)

    def retry_cmd(self, packet_id):
        return support.capture(work.main, ["work", "retry", "--run", RUN, "--packet", packet_id], self.home.deps)

    def assert_link_stop(self, code, env, stage, detail="network"):
        self.assertEqual((code, env["exit"]), (10, 10))
        self.assertEqual(env["stop"]["code"], CODE)
        self.assertEqual(env["reasons"], [CODE])
        self.assertEqual(env["data"]["gate"], {"stage": stage, "code": CODE, "detail": detail, "basis": "tree_before"})
        messages = inventory._LINK_MESSAGES if detail == "network" else inventory._RECORD_MESSAGES
        self.assertEqual(env["display"][0], messages[stage])
        self.assertEqual(env["stop"]["impact"], inventory._LINK_IMPACT[stage])
        self.assertEqual(env["display"][1:4], ["何が起きたか: " + env["stop"]["what"], "影響: " + env["stop"]["impact"],
                                               "次の手段: " + env["stop"]["next"]])
        self.assertTrue(env["next"][0]["command"].endswith('" session end --run ' + RUN))
        self.assertIsNone(env["data"]["packet"])

    def approve(self, inventory_sha256):
        plan = self.home.register_plan(areas=("static",), inventory_sha256=inventory_sha256, approve=False)
        planned = jsonio.parse_iso_utc(plan["created_at"])
        self.home.register_approval(plan, created=planned + datetime.timedelta(seconds=30))

    def test_constants_match_tree_guard(self):
        self.assertEqual(inventory.TREE_BEFORE_FILE, tree_guard.BEFORE_NAME)
        self.assertEqual(inventory.TREE_SCHEMA, tree_guard.SCHEMA)
        self.assertEqual(inventory.LINK_NETWORK_CODE, tree_guard.LINK_NETWORK_CODE)

    def test_b15_stops(self):
        self.home.write_tree_record(count=2)
        code, env = self.scan()
        self.assert_link_stop(code, env, "inventory")
        self.assertFalse(os.path.exists(self.home.tmp_path(inventory.INVENTORY_FILE)))

    def test_b15_passes_with_this_runs_record(self):
        self.home.write_tree_record(count=0)
        code, env = self.scan()
        self.assertEqual((code, env["stop"]), (0, None), env["display"])

    def test_b15_stops_without_this_runs_record(self):
        # LD-98 の (4): その実行の記録が無い・読めない・形が違うときも止める（B06 を経ずに進んだ実行）
        valid = {"schema": tree_guard.SCHEMA, "run_id": RUN, "phase": "before", "link_network": {"count": 0, "paths": [], "git": []}}
        rows = (
            ("missing", None, None, "record_missing"),
            ("not-json", None, b"{not json", "record_unreadable"),
            ("other-run", dict(valid, run_id="r20261123T050000Z-ffffffff"), None, "record_invalid"),
            ("after-phase", dict(valid, phase="after"), None, "record_invalid"),
            ("other-schema", dict(valid, schema="bb.tree/0"), None, "record_invalid"),
            ("no-link-network", dict((key, value) for key, value in valid.items() if key != "link_network"), None, "record_invalid"),
            ("bad-count", dict(valid, link_network={"count": "1"}), None, "record_invalid"),
            ("negative-count", dict(valid, link_network={"count": -1}), None, "record_invalid"),
            ("bool-count", dict(valid, link_network={"count": False}), None, "record_invalid"),
        )
        for row_id, record, raw, detail in rows:
            with self.subTest(id=row_id):
                safe_io.remove_file(record_path(self.home), self.home.roots)
                if record is not None or raw is not None:
                    write_record(self.home, record=record, raw=raw)
                code, env = self.scan()
                self.assert_link_stop(code, env, "inventory", detail)
                self.assertFalse(os.path.exists(self.home.tmp_path(inventory.INVENTORY_FILE)))

    def test_b16_b17_stop(self):
        code, env = self.scan()
        self.assertEqual(code, 0)
        self.approve(env["data"]["inventory_sha256"])
        code, env = self.next_cmd()
        self.assertEqual((code, env["data"]["packet"]["id"]), (0, "p0001"))
        # B06 の後に手順の外で進んだ（記録に数がある）ときも、次の packet を出さない
        self.home.write_tree_record(count=1)
        code, env = self.next_cmd()
        self.assert_link_stop(code, env, "packets")
        self.assertFalse(os.path.exists(os.path.join(paths.packets_dir(self.home.deps, RUN), "p0002.json")))
        code, env = self.retry_cmd("p0001")
        self.assert_link_stop(code, env, "packets")
        self.assertEqual(self.home.read_packet("p0001")["attempt"], 1)
        # 記録が消えたときも止める（LD-98 の (4)）
        safe_io.remove_file(record_path(self.home), self.home.roots)
        code, env = self.next_cmd()
        self.assert_link_stop(code, env, "packets", "record_missing")

    def test_through_b06_record(self):
        # B06 が見つけて記録した数で、B15 が止まる（B06 の止めを越えて進んだとき）
        docs = os.path.join(self.home.target_real, "docs")
        os.makedirs(docs)
        original_lstat = tree_guard._lstat
        original_readlink = tree_guard._readlink

        def lstat(path):
            if _fold(path) == _fold(docs):
                return _LinkStat(), False
            return original_lstat(path)

        def readlink(path):
            return UNC_DIR if _fold(path) == _fold(docs) else original_readlink(path)

        with mock.patch.object(tree_guard, "_lstat", lstat), mock.patch.object(tree_guard, "_readlink", readlink):
            env = tree_guard.snapshot_envelope(RUN, deps=self.home.deps)
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, CODE))
        code, env = self.scan()
        self.assert_link_stop(code, env, "inventory")
        self.assertNotIn(HOST, output.render(env))


if __name__ == "__main__":
    unittest.main()
