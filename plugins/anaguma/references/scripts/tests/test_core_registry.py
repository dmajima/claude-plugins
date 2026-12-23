# core/registry の試験（INV-49・INV-50 の末尾・4.5・5.10。登録の無い・一致しない判定に効くファイルを使わない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import BBError, jsonio, paths, registry, safe_io  # noqa: E402
from core.deps import Deps  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)

    def sleep(self, seconds):
        self.t += seconds


class RegistryBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-reg-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, sleep=self.clock.sleep, local_tz=timezone.utc, home_base=self.home, env={})
        self.target = os.path.join(self.tmp, "target")
        os.makedirs(self.target)
        self.key = paths.target_key(self.target)
        self.data_root = paths.home_base(self.deps)
        self.target_dir = paths.target_dir(self.data_root, self.target, self.key)
        self.entry = registry.ensure_target(self.deps, self.key, self.target, "self", None, self.data_root, "home", self.target_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, rel, obj):
        return registry.write_registered(self.deps, self.key, self.target_dir, rel, "scope", obj, RUN)

    def raw_write(self, rel, data):
        path = os.path.join(self.target_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)


class Entry(RegistryBase):
    def test_fixed_on_first_decision(self):
        again = registry.ensure_target(self.deps, self.key, self.target, "self", None, os.path.join(self.tmp, "elsewhere"), "repo", "x")
        self.assertEqual(again["data_root"], safe_io.to_slash(self.data_root))
        self.assertEqual(registry.fixed_location(again), {"data_root": safe_io.to_slash(self.data_root), "data_root_kind": "home"})
        self.assertEqual(registry.list_target_keys(self.deps), [self.key])

    def test_set_fields_and_touch(self):
        registry.set_fields(self.deps, self.key, asset_class="company")
        self.clock.t += 10
        entry = registry.touch(self.deps, self.key)
        self.assertEqual(entry["asset_class"], "company")
        self.assertEqual(entry["updated_at"], jsonio.iso_utc(self.clock.now()))
        with self.assertRaises(ValueError):
            registry.set_fields(self.deps, self.key, files={})


class FileTable(RegistryBase):
    def test_inv49_rows(self):
        table = load_table("inv49_registry.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                case = row["input"]["case"]
                rel = "runs/%s/%s.json" % (RUN, row["id"])
                if case == "registered":
                    self.put(rel, {"v": 1})
                elif case == "one_byte_changed":
                    data = self.put(rel, {"v": 1})
                    self.raw_write(rel, data.replace(b"1", b"2"))
                elif case == "planted_unregistered":
                    self.raw_write(rel, b'{"v":1}\n')
                elif case == "missing":
                    pass
                elif case == "registered_other_path":
                    data = self.put(rel + ".other.json", {"v": 1})
                    self.raw_write(rel, data)
                elif case == "replaced_with_registered_bytes_of_other_file":
                    self.put(rel, {"v": 1})
                    other = self.put(rel + ".b.json", {"v": 2})
                    self.raw_write(rel, other)
                elif case == "rewritten_then_reregistered":
                    self.put(rel, {"v": 1})
                    self.put(rel, {"v": 2})
                obj, status = registry.read_registered(self.deps, self.key, self.target_dir, rel)
                self.assertEqual(status, row["expect"]["status"])
                self.assertEqual(obj is not None, row["expect"]["usable"])

    def test_relative_path_rules(self):
        for bad in ("/abs.json", "../x.json", "a//b.json", "a\\b.json", "", "./x.json"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    registry.register_file(self.deps, self.key, bad, "scope", b"x", RUN)
        with self.assertRaises(ValueError):
            registry.register_file(self.deps, self.key, "x.json", "ledger", b"x", RUN)


class Chains(RegistryBase):
    def test_tail(self):
        self.assertIsNone(registry.get_chain(self.deps, self.key, "ledger.jsonl"))
        registry.update_chain(self.deps, self.key, "ledger.jsonl", 3, "a" * 64)
        self.assertEqual(registry.get_chain(self.deps, self.key, "ledger.jsonl")["seq"], 3)
        for seq, tail in ((-1, "a" * 64), (True, "a" * 64), (1, "A" * 64), (1, "a" * 63)):
            with self.subTest(seq=seq, tail=tail):
                with self.assertRaises(ValueError):
                    registry.update_chain(self.deps, self.key, "ledger.jsonl", seq, tail)


class FindingIds(RegistryBase):
    def test_allocate_and_find(self):
        first = registry.allocate_finding_id(self.deps, self.key)
        second = registry.allocate_finding_id(self.deps, self.key)
        self.assertEqual(first, "BB-%s-0001" % self.key[:8])
        self.assertEqual(second, "BB-%s-0002" % self.key[:8])
        self.assertEqual(registry.find_by_finding_id(self.deps, first)["target_key"], self.key)
        self.assertEqual(registry.format_finding_id(self.key, registry.MAX_SEQ), "BB-%s-%d" % (self.key[:8], registry.MAX_SEQ))
        for seq in (0, registry.MAX_SEQ + 1):
            with self.subTest(seq=seq):
                with self.assertRaises(ValueError):
                    registry.format_finding_id(self.key, seq)

    def test_zero_and_many_matches(self):
        with self.assertRaises(registry.LookupFailed) as caught:
            registry.find_by_finding_id(self.deps, "BB-00000000-0001")
        self.assertEqual(caught.exception.reasons, ["ARG_INVALID"])
        self.assertEqual(caught.exception.candidates, [])
        prefix = "abcdef01"
        for suffix in ("0", "1"):
            key = prefix + suffix * 56
            registry.ensure_target(self.deps, key, self.target, "self", None, self.data_root, "home", os.path.join(self.data_root, "targets", "t-" + suffix))
        with self.assertRaises(registry.LookupFailed) as caught:
            registry.find_by_finding_id(self.deps, "BB-%s-0001" % prefix)
        self.assertEqual(sorted(caught.exception.candidates), ["t-0", "t-1"])
        with self.assertRaises(registry.LookupFailed):
            registry.find_by_finding_id(self.deps, "BB-zz-1")


class Corruption(RegistryBase):
    def rewrite(self, data):
        path = paths.registry_target_path(self.deps, self.key)
        with open(path, "wb") as handle:
            handle.write(data)

    def test_corrupt_is_uncheckable(self):
        cases = [
            b"{",
            jsonio.jsonl_line(dict(self.entry, extra=1)),
            jsonio.jsonl_line(dict(self.entry, target_key="f" * 64)),
            jsonio.jsonl_line(dict(self.entry, seq_next=0)),
        ]
        for data in cases:
            with self.subTest(data=data[:20]):
                self.rewrite(data)
                with self.assertRaises(registry.RegistryCorrupt) as caught:
                    registry.load(self.deps, self.key)
                self.assertEqual(caught.exception.exit_code, 12)


class TargetSpelling(RegistryBase):
    """対象の鍵が同じで、登録の実体パスの綴りが今の対象と違うときは、前の登録を返さずに止める（終了コード 12。理由コードなし）。
    Windows の Python 3.10 までの normcase（区切りを \\ にして str.lower）は、NTFS では別の名前の 2 つのフォルダ（ケルビン記号の K と
    ASCII の k）を同じ綴りにし、同じ鍵にする。その形を、3.10 までの鍵の計算で作る（どの版の試験でも同じ鍵になる）"""

    def setUp(self):
        RegistryBase.setUp(self)
        self.kelvin = os.path.join(self.tmp, chr(0x212A) + "proj")
        self.ascii_k = os.path.join(self.tmp, "kproj")
        self.old_key = self.key_up_to_310(self.kelvin)

    @staticmethod
    def key_up_to_310(path):
        """Windows の Python 3.10 までの対象の鍵（normcase は区切りを \\ にした str.lower）"""
        return jsonio.sha256_hex(path.replace("/", "\\").lower())

    def register(self, path, key):
        return registry.ensure_target(self.deps, key, path, "self", None, self.data_root, "home", paths.target_dir(self.data_root, path, key))

    def test_collision_of_keys_up_to_310(self):
        self.assertNotEqual(self.kelvin, self.ascii_k)
        self.assertEqual(self.key_up_to_310(self.kelvin), self.key_up_to_310(self.ascii_k))
        # 動いている版の鍵: Windows の 3.10 までは同じ鍵、3.11 からは別の鍵（ほかの OS の normcase は綴りを変えない）
        if os.name == "nt":
            self.assertEqual(paths.target_key(self.kelvin) == paths.target_key(self.ascii_k), sys.version_info < (3, 11))
        else:
            self.assertNotEqual(paths.target_key(self.kelvin), paths.target_key(self.ascii_k))

    def test_same_key_other_spelling_is_stopped(self):
        entry = self.register(self.kelvin, self.old_key)
        self.assertEqual(entry["target_realpath"], safe_io.to_slash(self.kelvin))
        self.assertIsNone(registry.check_target(None, self.ascii_k))
        self.assertEqual(registry.check_target(entry, self.kelvin), entry)
        calls = (
            ("ensure_target", lambda: self.register(self.ascii_k, self.old_key)),
            ("resolve_location", lambda: registry.resolve_location(self.deps, self.old_key, self.tmp, self.ascii_k)),
            ("check_target", lambda: registry.check_target(registry.load(self.deps, self.old_key), self.ascii_k)),
        )
        for label, call in calls:
            with self.subTest(call=label):
                with self.assertRaises(registry.RegistryTargetMismatch) as caught:
                    call()
                self.assertEqual((caught.exception.exit_code, caught.exception.reasons), (12, []))
                message = caught.exception.message
                self.assertEqual(message, registry.TARGET_MISMATCH_MESSAGE % self.old_key[:8])
                # 表示: 鍵の先頭の 8 文字（パスは出さない）・大文字と小文字だけを変えたときも止まること・次の手段の手順の章
                self.assertIn("先頭の 8 文字: %s）" % self.old_key[:8], message)
                self.assertIn("同じフォルダの名前の大文字と小文字だけを変えたときも止まります", message)
                self.assertIn("references/ops/incident.md の 7 章の 5 の手順", message)
                self.assertNotIn("proj", message)
                self.assertNotIn(safe_io.to_slash(self.tmp), message)
        # 前の登録は書き換えない（別の対象の登録で上書きしない）
        self.assertEqual(registry.load(self.deps, self.old_key)["target_realpath"], safe_io.to_slash(self.kelvin))

    def test_cited_procedure_exists(self):
        # 表示が示す手順（incident.md の 7 章の 5）が、配布物の文書にある（登録簿のファイルを外して始め直す手順）
        path = os.path.join(paths.references_root(), "ops", "incident.md")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        chapter = text.split("\n## 7. ", 1)[1].split("\n## ", 1)[0]
        item = [line for line in chapter.split("\n") if line.startswith("5. ")]
        self.assertEqual(len(item), 1)
        self.assertIn("登録簿のファイル", chapter.split("\n5. ", 1)[1].split("\n6. ", 1)[0])

    def test_case_only_rename_is_also_stopped(self):
        # 大文字と小文字だけ名前を変えた同じフォルダも、綴りが違うので止める（止める側）。元の綴りなら今までどおり返す
        renamed = os.path.join(os.path.dirname(self.target), "TARGET")
        with self.assertRaises(registry.RegistryTargetMismatch):
            registry.ensure_target(self.deps, self.key, renamed, "self", None, self.data_root, "home", self.target_dir)
        again = registry.ensure_target(self.deps, self.key, self.target, "self", None, self.data_root, "home", self.target_dir)
        self.assertEqual(again["target_realpath"], safe_io.to_slash(self.target))

    def test_retest_arguments_stop(self):
        # B04 の retest で target= と指摘 ID か報告 ID を併せたときの照合も、綴りの違う登録を使わずに止める（3.10 までの鍵の計算に
        # 差し替えて、2 つのフォルダを同じ鍵にする）
        from scope import args as args_mod

        self.register(self.kelvin, self.old_key)
        with mock.patch.object(paths, "target_key", lambda real: self.key_up_to_310(real)):
            with self.assertRaises(registry.RegistryTargetMismatch):
                args_mod._findings_in_target(self.deps, ["BB-%s-0001" % self.old_key[:8]], self.ascii_k)
            with self.assertRaises(registry.RegistryTargetMismatch):
                args_mod._report_in_target(self.deps, RUN, self.ascii_k)
            # 元のフォルダの綴りなら、今までどおり照合する（報告のフォルダが無いので report_other_target）
            with self.assertRaises(args_mod.ArgProblem) as caught:
                args_mod._report_in_target(self.deps, RUN, self.kelvin)
            self.assertEqual(caught.exception.problem, "report_other_target")

    def test_scope_location_does_not_inherit(self):
        # 範囲と承諾を読み書きする段（scope.location）も、綴りの違う登録を使わずに止める
        import scope as scope_common

        self.register(self.kelvin, self.old_key)
        state = {"target_realpath": safe_io.to_slash(self.ascii_k), "target_key": self.old_key,
                 "data_root": safe_io.to_slash(self.data_root), "data_root_kind": "home"}
        with self.assertRaises(registry.RegistryTargetMismatch):
            scope_common.location(self.deps, state, create=True)
        state["target_realpath"] = safe_io.to_slash(self.kelvin)
        self.assertEqual(scope_common.location(self.deps, state).target_key, self.old_key)


class Locks(RegistryBase):
    def lock_path(self):
        return os.path.join(paths.registry_locks_dir(self.deps), self.key + ".lock")

    def test_stale_lock_is_broken(self):
        with open(self.lock_path(), "wb") as handle:
            handle.write(b"{}")
        os.utime(self.lock_path(), (self.clock.t - registry.LOCK_STALE_S - 1,) * 2)
        registry.touch(self.deps, self.key)
        self.assertFalse(os.path.exists(self.lock_path()))

    def test_fresh_lock_blocks(self):
        with open(self.lock_path(), "wb") as handle:
            handle.write(b"{}")
        os.utime(self.lock_path(), (self.clock.t,) * 2)
        with self.assertRaises(registry.RegistryLockError) as caught:
            registry.touch(self.deps, self.key)
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertIsInstance(caught.exception, BBError)


if __name__ == "__main__":
    unittest.main()
