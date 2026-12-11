"""診断を始める前の確かめ（inventory.diagnosis_gate。B15・B16・B17）の L1（AC-08 の承認の束縛・AC-09 の顧客の承諾・INV-49）。

表は tables/ac08_inventory_gate.json。承認の記録・承認記録つきの範囲・承諾の記録は scope の関数（ask・consent・scope_guard が
書く形）で一時のデータ面に作り、登録簿に登録して置く。確かめに通らないとき、在庫も packet も作らないことを確かめる。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import datetime
import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import inventory_support as support  # noqa: E402
from core import BBError, jsonio, paths, safe_io  # noqa: E402
from inventory import inventory, work  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = support.RUN_ID
CUSTOMER = "顧客A"
FILES = {"app/db.py": "def find(pk):\n    os.system(pk)\n"}


def scan(home):
    return support.capture(inventory.main, ["inventory", "scan", "--run", RUN], home.deps)


def next_cmd(home):
    return support.capture(work.main, ["work", "next", "--run", RUN], home.deps)


def retry_cmd(home, packet_id):
    return support.capture(work.main, ["work", "retry", "--run", RUN, "--packet", packet_id], home.deps)


def tamper_approval(home):
    path = home.approval_path()
    doc = safe_io.read_json(path, base=home.data_root)
    doc["choice"] = "書き換えた"
    safe_io.write_json(path, doc, home.roots)


class GateTable(unittest.TestCase):
    """AC-08・AC-09: 承認の記録（対話）・承認記録つきの範囲（非対話）・資産区分・顧客の承諾が無ければ診断を始めない。"""

    def test_ac08_rows(self):
        table = support.load_table("ac08_inventory_gate.json")
        self.assertEqual(table["ac"], "AC-08")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                home = support.TempHome()
                try:
                    self._row(home, row)
                finally:
                    home.close()

    def _setup(self, home, setup):
        self.assertLessEqual(set(setup), {"attended", "asset", "scope", "consent", "consent_input", "approval"})
        home.write_files(FILES)
        home.write_state(attended=setup["attended"], asset=setup.get("asset"))
        if setup.get("consent") == "valid":
            home.record_customer_consent(CUSTOMER)
        elif setup.get("consent") == "expired":
            home.record_customer_consent(CUSTOMER, start="2026-10-01", end="2026-11-01")
        if setup.get("scope"):
            home.confirm_scope(setup["scope"], CUSTOMER if setup["scope"] == "customer" else None)
        if setup.get("consent_input"):
            home.record_consent_input(CUSTOMER)

    def _approval(self, home, kind, digest):
        # 承認の作成の時刻は計画の created_at から決める（前か後かを作りで決め、試験の時計・実の時刻・既定の値に依らない）
        plan = home.register_plan(areas=("static",), inventory_sha256=digest, approve=False)
        planned = jsonio.parse_iso_utc(plan["created_at"])
        after = planned + datetime.timedelta(seconds=30)
        self.assertLessEqual(after, support.NOW)  # 注入した時計より未来の承認にしない
        if kind in ("ok", "tampered"):
            home.register_approval(plan, created=after)
        elif kind == "other_plan":
            home.register_approval(plan, plan_hash="d" * 64, created=after)
        elif kind == "before_plan":
            home.register_approval(plan, created=planned - datetime.timedelta(seconds=60))
        elif kind == "other_run":
            home.register_approval(plan, run_id="r20261123T040000Z-ffffffff", created=after)
        else:
            self.assertEqual(kind, "none")

    def _row(self, home, row):
        setup = row["setup"]
        expect = row["expect"]
        self._setup(home, setup)
        code, env = scan(home)
        if row["stage"] == "inventory":
            self._check(expect, code, env)
            self.assertEqual(os.path.exists(home.tmp_path(inventory.INVENTORY_FILE)), expect["code"] is None)
            return
        # 在庫を作れなかった行（非対話で範囲なし）も、B16 は在庫と計画を読む前に止まる
        self._approval(home, setup.get("approval", "none"), env["data"].get("inventory_sha256"))
        if row["stage"] == "retry":
            code, env = next_cmd(home)
            self.assertEqual((code, env["data"]["packet"]["id"]), (0, "p0001"))
            tamper_approval(home)
            code, env = retry_cmd(home, "p0001")
            self._check(expect, code, env)
            self.assertEqual(home.read_packet("p0001")["attempt"], 1)
            return
        if setup.get("approval") == "tampered":
            tamper_approval(home)
        code, env = next_cmd(home)
        self._check(expect, code, env)
        issued = os.path.exists(os.path.join(paths.packets_dir(home.deps, RUN), "p0001.json"))
        self.assertEqual(issued, expect["code"] is None)
        if expect["code"] is not None:
            self.assertFalse(os.path.exists(home.tmp_path(work.WORK_FILE)))

    def _check(self, expect, code, env):
        self.assertEqual(code, expect["exit"])
        self.assertEqual(env["exit"], expect["exit"])
        if expect["code"] is None:
            self.assertIsNone(env["stop"])
            if "packet" in expect:
                self.assertEqual(env["data"]["packet"]["id"], expect["packet"])
            return
        self.assertEqual(env["stop"]["code"], expect["code"])
        self.assertIn(expect["code"], env["reasons"])
        self.assertEqual(env["data"]["gate"]["code"], expect["code"])
        if "detail" in expect:
            self.assertEqual(env["data"]["gate"]["detail"], expect["detail"])
        self.assertIsNone(env["data"]["packet"])
        self.assertTrue(env["next"][0]["command"].endswith('" session end --run ' + RUN))
        self.assertEqual(env["display"][1:4], ["何が起きたか: " + env["stop"]["what"], "影響: " + env["stop"]["impact"],
                                               "次の手段: " + env["stop"]["next"]])


class GateFunction(unittest.TestCase):
    """確かめの関数の境界（段の名前・承認の束縛の細目）。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def test_unknown_stage(self):
        state = self.home.write_state()
        with self.assertRaises(ValueError):
            inventory.diagnosis_gate(self.home.deps, state, RUN, "probe")

    def test_approval_after_plan_passes_without_expiry(self):
        # 静的の packet の発行は長く続くので、probe の 600 秒の期限と使い捨て（used_at）では止めない
        self.home.write_files(FILES)
        state = self.home.write_state()
        code, env = scan(self.home)
        plan = self.home.register_plan(areas=("static",), inventory_sha256=env["data"]["inventory_sha256"], approve=False)
        long_ago = support.NOW - datetime.timedelta(seconds=50)
        approval = self.home.register_approval(plan, created=long_ago)
        self.assertLess(support.NOW - datetime.timedelta(seconds=3600), long_ago)
        self.assertIsNone(inventory.diagnosis_gate(self.home.deps, state, RUN, "packets"))
        self.assertEqual(approval["plan_hash"], plan["plan_hash"])

    def test_stage_names_map_to_scope(self):
        # B15 は scope の inventory の段、B16・B17 は work の段に問う
        state = self.home.write_state()
        asked = []

        def permission(deps, state_, run_id, stage):
            asked.append(stage)
            return {"ok": True, "code": None, "others": [], "basis": "this_run", "detail": None}

        with mock.patch.object(scope_guard, "run_permission", side_effect=permission):
            self.assertIsNone(inventory.diagnosis_gate(self.home.deps, state, RUN, "inventory"))
            self.assertIsNone(inventory.diagnosis_gate(self.home.deps, state, RUN, "packets"))
        self.assertEqual(asked, ["inventory", "work"])

    def test_unknown_or_malformed_result_is_refused(self):
        # 通らない結果の理由コードが一覧に無い・結果の形が違うときも通さない（fail-closed）
        state = self.home.write_state()
        rows = [({"ok": False, "code": "NO_SUCH_CODE", "others": ["ALSO_NOT"]}, "inventory", "SCOPE_UNCONFIRMED"),
                ({"ok": False, "code": None}, "packets", "NOT_APPROVED"),
                (None, "packets", "NOT_APPROVED"),
                ({"ok": "yes"}, "inventory", "SCOPE_UNCONFIRMED"),
                ({"ok": False, "code": "CONSENT_EXPIRED", "others": ["CONSENT_SCOPE", "NO_SUCH_CODE"]}, "packets",
                 "CONSENT_EXPIRED")]
        for result, stage, code in rows:
            with self.subTest(result=result, stage=stage):
                with mock.patch.object(scope_guard, "run_permission", return_value=result):
                    refused = inventory.diagnosis_gate(self.home.deps, state, RUN, stage)
                self.assertEqual(refused["code"], code)
                self.assertTrue(all(item != "NO_SUCH_CODE" for item in refused["others"]))

    def test_error_in_permission_stops_before_reading(self):
        # 確かめが例外で終わったら、対象を読まずに止める（在庫を作らない）
        self.home.write_files(FILES)
        self.home.write_state()
        with mock.patch.object(scope_guard, "run_permission", side_effect=BBError("登録簿が壊れています", exit_code=12)):
            with self.assertRaises(BBError) as caught:
                inventory.main(["inventory", "scan", "--run", RUN], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 12)
        self.assertFalse(os.path.exists(self.home.tmp_path(inventory.INVENTORY_FILE)))


if __name__ == "__main__":
    unittest.main()
