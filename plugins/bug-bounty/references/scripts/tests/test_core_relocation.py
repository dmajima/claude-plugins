# LD-40（4.2 の 7・4.5）の試験: 登録簿に固定した保存先が条件を外れたら、今の cwd で解決し直した保存先で固定し直し、
# 範囲の確認からやり直す（files・chains を消す。元の場所は警告に出し、元のファイルは消さない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import BBError, jsonio, paths, registry, safe_io  # noqa: E402
from core.deps import Deps  # noqa: E402

if _TESTS not in sys.path:
    sys.path.append(_TESTS)
import git_marker  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
DATA_REL = (".claude", ".local", "plugins", "bug-bounty")


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class RelocationBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-ld40-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def layout(self, name):
        root = os.path.join(self.tmp, name)
        for rel in ("ws", "ws2", "tgt"):
            git_marker.make(os.path.join(root, rel))
        for rel in ("plain", "ws/sub", "ws2/sub", "tgt/src"):
            os.makedirs(os.path.join(root, rel), exist_ok=True)
        home = os.path.join(root, "home-user", *DATA_REL)
        deps = Deps(now=lambda: datetime(2026, 11, 23, 1, 2, 3, tzinfo=timezone.utc), sleep=lambda s: None, local_tz=timezone.utc, home_base=home, env={})
        target = os.path.join(root, "tgt")
        return root, deps, target, paths.target_key(target)

    def plant(self, deps, root, target, key, fixed, customer=None):
        """登録簿に固定した場所と、そこに登録済みの scope.json・連鎖の末尾・採番を作る"""
        if fixed["kind"] == "repo":
            data_root = os.path.join(safe_io.realpath(os.path.join(root, fixed["root"])), *DATA_REL)
        else:
            data_root = safe_io.realpath(os.path.join(root, fixed["home"], *DATA_REL))
        target_dir = paths.target_dir(data_root, target, key, customer)
        registry.ensure_target(
            deps, key, target, "customer" if customer else "self", paths.customer_key(customer) if customer else None, data_root, fixed["kind"], target_dir
        )
        os.makedirs(target_dir)
        data = jsonio.jsonl_line({"schema": "bb.scope/1", "v": 1})
        with open(os.path.join(target_dir, "scope.json"), "wb") as handle:
            handle.write(data)
        registry.register_file(deps, key, "scope.json", "scope", data, RUN)
        registry.update_chain(deps, key, "ledger.jsonl", 3, "a" * 64)
        registry.allocate_finding_id(deps, key)
        return registry.load(deps, key)

    def checker(self, root, states):
        def check(repo_root):
            rel = os.path.relpath(safe_io.realpath(repo_root), safe_io.realpath(root)).replace("\\", "/")
            return states.get(rel, paths.UNKNOWN)

        return check


class RelocationTable(RelocationBase):
    def test_ld40_rows(self):
        table = load_table("ac03_fixed_relocation.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                spec, expect = row["input"], row["expect"]
                root, deps, target, key = self.layout(row["id"])
                before = self.plant(deps, root, target, key, spec["fixed"], spec.get("customer")) if spec["fixed"] else None
                check = self.checker(root, spec["excluded"])
                result = registry.resolve_location(deps, key, os.path.join(root, spec["cwd"]), target, check, boundary=root)
                decision = result["decision"]
                self.assertEqual(result["relocated"], expect["relocated"])
                self.assertEqual(decision["kind"], expect["kind"])
                if expect["root"]:
                    self.assertTrue(safe_io.same_path(decision["repo_root"], os.path.join(root, expect["root"])))
                if not expect.get("entry", True):
                    self.assertIsNone(result["entry"])
                    continue
                entry = result["entry"]
                self.assertTrue(safe_io.same_path(entry["data_root"], decision["data_root"]))
                # INV-46: 保存先の実体パスが対象の配下にない
                self.assertFalse(safe_io.is_within(safe_io.realpath(entry["data_root"]), safe_io.realpath(target)))
                if not expect["relocated"]:
                    self.assertEqual(entry, before)
                    self.assertIsNone(result["previous"])
                    continue
                self.assertEqual((entry["files"], entry["chains"], entry["seq_next"]), ({}, {}, before["seq_next"]))
                self.assertEqual(entry["data_root_kind"], expect["kind"])
                self.assertEqual(
                    result["previous"],
                    {"data_root": before["data_root"], "data_root_kind": before["data_root_kind"], "target_dir": before["target_dir"]},
                )
                self.assertEqual(decision["warnings"][0], {"code": "fixed_invalid", "previous": before["data_root"]})
                parts = os.path.relpath(entry["target_dir"], entry["data_root"]).replace("\\", "/").split("/")
                self.assertEqual(parts[0], "customers" if spec.get("customer") else "targets")
                self.assertEqual(parts[-1], paths.target_dir_name(target, key))
                # 範囲の確認からやり直す: 新しい場所には登録が無く、元の場所のファイルは照合が通らない（使われない）
                self.assertEqual(registry.read_registered(deps, key, entry["target_dir"], "scope.json"), (None, registry.FILE_MISSING))
                self.assertEqual(registry.read_registered(deps, key, before["target_dir"], "scope.json"), (None, registry.FILE_UNREGISTERED))
                self.assertIsNone(registry.get_chain(deps, key, "ledger.jsonl"))
                # 元のファイルは消さない
                self.assertTrue(os.path.isfile(os.path.join(before["target_dir"], "scope.json")))
                # 2 回目は固定し直した場所をそのまま使う
                again = registry.resolve_location(deps, key, os.path.join(root, spec["cwd"]), target, check, boundary=root)
                self.assertFalse(again["relocated"])
                self.assertTrue(again["decision"]["fixed_used"])
                self.assertEqual(again["entry"]["target_dir"], entry["target_dir"])


class ApplyDecision(RelocationBase):
    def test_edges(self):
        root, deps, target, key = self.layout("edges")
        with self.assertRaises(BBError) as caught:
            registry.apply_decision(deps, key, {"kind": None, "data_root": None})
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertIsNone(registry.apply_decision(deps, key, {"kind": "home", "data_root": paths.home_base(deps)})["entry"])
        self.plant(deps, root, target, key, {"kind": "repo", "root": "ws"})
        other = {"kind": "home", "data_root": paths.home_base(deps), "warnings": [], "fixed_used": False}
        with self.assertRaises(BBError) as caught:
            registry.apply_decision(deps, key, other)
        self.assertEqual(caught.exception.exit_code, 1)
        with self.assertRaises(ValueError):
            registry.refix_location(deps, key, paths.home_base(deps), "cwd")
        with self.assertRaises(BBError) as caught:
            registry.refix_location(deps, "f" * 64, paths.home_base(deps), "home")
        self.assertEqual(caught.exception.exit_code, 12)

    def test_layout_fallback(self):
        root, deps, target, key = self.layout("fallback")
        entry = {"data_root": os.path.join(root, "a"), "target_dir": os.path.join(root, "elsewhere", "t"), "target_realpath": target, "target_key": key}
        new_root = os.path.join(root, "b")
        self.assertTrue(safe_io.same_path(registry.relocated_target_dir(entry, new_root), paths.target_dir(new_root, target, key)))


if __name__ == "__main__":
    unittest.main()
