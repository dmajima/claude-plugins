# 分かれた形の試験の共通の偽物の試験（tests/split_support.py。12-desktop-cowork-design の 5.1・13-desktop-contracts の 7 章）
# - SplitTree: 2 通りの綴りの置き換え（境目で一致する接頭辞だけ・外の綴りは ValueError・兄弟の名前を下に数えない）・実体パス・
#   基点の作成・--base work の pending の形
# - OneWayFolder: 片方向だけ見える（遅れて見える・見えない）・追記の写し・消すことの写し・偽の時計の sleep
# - FakeClock と、面の表の差し替え（profiles_with・set_fact。実物の今の値に依らない）
# - フォルダのリンクの部品（make_dir_link・remove_dir_link・is_dir_link。Windows は junction）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import split_support as ss  # noqa: E402
from core import jsonio, schema, surface  # noqa: E402

RUN = "r20261129T000000Z-1a2b3c4d"
NONCE = "0123456789abcdef" * 2


class Clock(unittest.TestCase):
    def test_clock(self):
        clock = ss.FakeClock()
        start = clock.epoch()
        self.assertEqual(clock.monotonic(), 0.0)
        clock.advance(1.5)
        self.assertEqual(clock.monotonic(), 1.5)
        self.assertEqual(clock.epoch(), start + 1)
        self.assertEqual(jsonio.iso_utc(clock.now()), "2026-11-29T00:00:01.500Z")
        with self.assertRaises(ValueError):
            clock.advance(-1)


class SplitTreeSpellings(unittest.TestCase):
    def setUp(self):
        self.tree = ss.SplitTree()

    def tearDown(self):
        self.tree.close()

    def test_two_spellings_read_the_same_folder(self):
        host_base, vm_base = self.tree.make_base()
        self.assertEqual(vm_base, "/sessions/s/mnt/W/.claude/.local/plugins/bug-bounty")
        self.assertTrue(os.path.isdir(os.path.join(host_base, "pending")))
        self.assertEqual(self.tree.to_host(vm_base), host_base)
        self.assertEqual(self.tree.to_vm(host_base), vm_base)
        self.assertEqual(self.tree.to_host(self.tree.vm_root), self.tree.host_root)
        self.assertEqual(self.tree.to_vm(self.tree.host_root), self.tree.vm_root)
        path = self.tree.vm(".claude", ".local", "plugins", "bug-bounty", "control", "x.txt")
        os.makedirs(os.path.dirname(self.tree.to_host(path)), exist_ok=True)
        with open(self.tree.to_host(path), "w", encoding="utf-8") as handle:
            handle.write("x")
        with open(os.path.join(host_base, "control", "x.txt"), "r", encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "x")
        self.assertEqual(self.tree.vm_realpath(path), path)

    def test_outside_spellings_are_refused(self):
        for bad in ("/sessions/s/mnt/W-other/x", "/sessions/s/mnt", "/var/x", "W/x", "", None):
            with self.subTest(vm=bad):
                with self.assertRaises(ValueError):
                    self.tree.to_host(bad)
        for bad in (self.tree.host_root + "-other", os.path.dirname(self.tree.host_root), None):
            with self.subTest(host=bad):
                with self.assertRaises(ValueError):
                    self.tree.to_vm(bad)

    def test_entry_is_outside_w(self):
        entry = self.tree.entry()
        self.assertTrue(entry.endswith("/references/scripts/entry/bb.sh"))
        self.assertTrue(entry.startswith(self.tree.vm_plugin_root + "/"))
        with self.assertRaises(ValueError):
            self.tree.to_host(entry)
        self.assertEqual(self.tree.entry("/x/bug-bounty/0.2.0"), "/x/bug-bounty/0.2.0/references/scripts/entry/bb.sh")

    def test_pending_has_the_work_shape(self):
        clock = ss.FakeClock()
        record = self.tree.write_pending(RUN, NONCE, clock=clock)
        self.assertEqual(schema.validate(record, schema.PENDING_WORK), [])
        path = os.path.join(self.tree.base_host(), "pending", jsonio.sha256_hex(NONCE) + ".json")
        with open(path, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), record)
        self.assertEqual(record["base_vm"], self.tree.base_vm())
        self.assertEqual(record["entry"], self.tree.entry())
        self.assertEqual(surface.os_family(record["uname"]), "linux")

    def test_close_removes_the_folder(self):
        tree = ss.SplitTree()
        parent = tree.parent
        with tree:
            self.assertTrue(os.path.isdir(tree.host_root))
        self.assertFalse(os.path.exists(parent))


class OneWay(unittest.TestCase):
    def test_host_to_vm_visible_vm_to_host_never(self):
        with ss.OneWayFolder(delay_to_vm=0.0, delay_to_host=None) as folder:
            folder.write("host", "control/s/hook.jsonl", "a\n")
            self.assertEqual(folder.read("vm", "control/s/hook.jsonl"), b"a\n")
            folder.write("vm", "pending/p.json", "{}")
            self.assertEqual(folder.read("vm", "pending/p.json"), b"{}")
            folder.sleep(3600)
            self.assertIsNone(folder.read("host", "pending/p.json"))
            self.assertFalse(folder.exists("host", "pending/p.json"))

    def test_delayed_append_and_remove(self):
        with ss.OneWayFolder(delay_to_vm=1.0, delay_to_host=0.0) as folder:
            folder.append("host", "control/s/hook.jsonl", "a\n")
            self.assertEqual(folder.read("host", "control/s/hook.jsonl"), b"a\n")
            self.assertIsNone(folder.read("vm", "control/s/hook.jsonl"))
            folder.sleep(0.5)
            folder.append("host", "control/s/hook.jsonl", "b\n")
            self.assertIsNone(folder.read("vm", "control/s/hook.jsonl"))
            folder.sleep(0.5)
            self.assertEqual(folder.read("vm", "control/s/hook.jsonl"), b"a\n")
            folder.sleep(0.5)
            self.assertEqual(folder.read("vm", "control/s/hook.jsonl"), b"a\nb\n")
            folder.remove("host", "control/s/hook.jsonl")
            self.assertFalse(folder.exists("host", "control/s/hook.jsonl"))
            self.assertTrue(folder.exists("vm", "control/s/hook.jsonl"))
            folder.sleep(1.0)
            self.assertFalse(folder.exists("vm", "control/s/hook.jsonl"))
            # 仮想マシン → 端末は遅れ 0（すぐ見える）
            folder.write("vm", "pending/p.json", b"{}")
            self.assertEqual(folder.read("host", "pending/p.json"), b"{}")

    def test_retry_loop_with_fake_sleep(self):
        # 読み直しの待ち（200 ミリ秒おきに最長 2 秒）の偽物: 1.5 秒の遅れは見つかり、3 秒の遅れは見つからない
        limit_ms = surface.load_profiles().value("cowork", "read_retry_ms")
        for delay, found in ((1.5, True), (3.0, False)):
            with self.subTest(delay=delay):
                with ss.OneWayFolder(delay_to_vm=delay) as folder:
                    folder.write("host", "control/s/canary.json", "{}")
                    seen = None
                    waited = 0
                    while True:
                        seen = folder.read("vm", "control/s/canary.json")
                        if seen is not None or waited >= limit_ms:
                            break
                        folder.sleep(surface.READ_RETRY_INTERVAL_MS / 1000.0)
                        waited += surface.READ_RETRY_INTERVAL_MS
                    self.assertEqual(seen is not None, found)

    def test_paths_and_sides(self):
        with ss.OneWayFolder() as folder:
            self.assertEqual(ss.OneWayFolder.other("host"), "vm")
            self.assertEqual(ss.OneWayFolder.other("vm"), "host")
            self.assertTrue(folder.path("host", "a/b").endswith(os.path.join("host", "a", "b")))
            with self.assertRaises(ValueError):
                folder.path("cloud", "a")
            self.assertEqual(folder.now(), folder.clock.now())


class DirLinks(unittest.TestCase):
    """フォルダのリンクの部品（Windows は junction、ほかの OS はシンボリックリンク）"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-dirlink-"))
        self.target = os.path.join(self.tmp, "target")
        os.makedirs(self.target)
        with open(os.path.join(self.target, "x.txt"), "w", encoding="utf-8") as handle:
            handle.write("x")

    def tearDown(self):
        link = os.path.join(self.tmp, "link")
        if ss.is_dir_link(link):
            ss.remove_dir_link(link)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_make_and_remove(self):
        link = os.path.join(self.tmp, "link")
        kind = ss.make_dir_link(self.target, link)
        if kind is None:
            self.skipTest("環境: フォルダのリンクを作れない")
        self.assertEqual(kind, "junction" if os.name == "nt" else "symlink")
        self.assertTrue(ss.is_dir_link(link))
        self.assertTrue(os.path.isfile(os.path.join(link, "x.txt")))
        if kind == "junction":
            # os.path.islink は junction に偽を返す（本体がリンクの検出を islink だけに頼ると素通りする形）
            self.assertFalse(os.path.islink(link))
        ss.remove_dir_link(link)
        self.assertFalse(os.path.lexists(link))
        self.assertTrue(os.path.isfile(os.path.join(self.target, "x.txt")))

    def test_is_dir_link_on_plain_paths(self):
        self.assertFalse(ss.is_dir_link(self.target))
        self.assertFalse(ss.is_dir_link(os.path.join(self.target, "x.txt")))
        self.assertFalse(ss.is_dir_link(os.path.join(self.tmp, "missing")))


class ProfileChanges(unittest.TestCase):
    def test_profiles_with(self):
        # 実物の今の値と違う値を入れる（実物の印に依らない）
        real = ss.profiles_data()["surfaces"]["cowork"]["egress_tls_relay"]["value"]
        other = [value for value in surface.EGRESS_VALUES if value != real][0]
        p = ss.profiles_with(("cowork", "egress_tls_relay", other), ("cowork", "vm_plugin_root_pattern", "/sessions/s/mnt/.remote-plugins/.*"))
        self.assertEqual(p.value("cowork", "egress_tls_relay"), other)
        self.assertEqual(p.status("cowork", "egress_tls_relay"), "observed")
        self.assertEqual(p.fact("cowork", "egress_tls_relay")["observed"], ss.TEST_OBSERVED)
        data = ss.set_fact(ss.profiles_data(), "cowork", "skew_tolerance_s", 3, "decided")
        self.assertEqual(data["surfaces"]["cowork"]["skew_tolerance_s"], {"value": 3, "status": "decided", "decided": ss.TEST_DECIDED})
        self.assertEqual(surface.profile_errors(data), [])
        # 写しを変えても実物の読み込み（キャッシュ）は変わらない
        self.assertEqual(surface.load_profiles().value("cowork", "egress_tls_relay"), real)


if __name__ == "__main__":
    unittest.main()
