# 依存の照会（B19）の Cowork の扱いの L1（12-desktop-cowork-design の 3.7・LD-119 の (2)(3)）。
# - 顧客の資産は、Cowork（面が cowork か基点が work）では外向きの経路に TLS の中継が無いと観測されるまで照会しない（何も送らず、
#   全件を未照合 out_of_release_scope・OUT_OF_RELEASE_SCOPE の細目 egress_tls_relay）。判定は core/surface.py の customer_lookup_allowed
# - 照会の失敗（LOOKUP_FAILED）の表示に、Cowork のときだけ外向きの許可先の案内の 1 行を足す
# 通信をしない（Deps.http_fetch を差し替える）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import copy
import io
import json
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import intel_support as support  # noqa: E402
from core import paths, reasons, registry, safe_io, surface, window  # noqa: E402
from intel import intel_net, intel_parse, lockfile  # noqa: E402

GHSA = "GHSA-aaaa-bbbb-cccc"
CVE = "CVE-2024-0001"

RECORDS = {
    "cowork": {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"},
    "unknown_work": {"name": "unknown", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "split_check"},
    "cli": {"name": "cli", "provisional": False, "base": "home", "topology": "same", "side": "host", "entrypoint": "cli", "reason": "host_cli"},
    "desktop": {"name": "desktop-code", "provisional": True, "base": "home", "topology": "same", "side": "host", "entrypoint": "test-desktop-entry", "reason": "host_desktop"},
}


def _material():
    records = {GHSA: support.osv_record(GHSA, [CVE], fixed="2.31.1", label="MODERATE")}
    kev = support.kev_doc([support.kev_entry(CVE)], released=support.NOW.date())
    epss = {CVE: {"cve": CVE, "epss": "0.06", "percentile": "0.93", "date": support.NOW.date().isoformat()}}
    return {("PyPI", "requests", "2.31.0"): [GHSA]}, records, kev, epss


def _egress_data(value):
    """実物の面の表の写し（辞書）の cowork の egress_tls_relay を observed の値に差し替えたもの"""
    data = copy.deepcopy(surface.load_profiles().data)
    data["surfaces"]["cowork"]["egress_tls_relay"] = {
        "value": value,
        "status": "observed",
        "observed": {"ref": "試験の観測の記録", "client_version": "2.1.330", "date": "2026-11-29"},
    }
    return data


def _profiles_with_egress(value):
    """差し替えた表を、形と不変条件を確かめて読む（0.1.0 の不変条件は relay を拒むので、読めるのは none と unknown）"""
    return surface.parse_profiles(_egress_data(value))


def _unchecked_profiles_with_egress(value):
    """差し替えた表を、形と不変条件を経ずに作る（照会の関門〔customer_lookup_allowed〕だけを確かめるため。relay の表は
    読み込みでは作れないが、関門も relay では照会しない側であることを、読み込みの拒否とは別に確かめる）"""
    return surface.Profiles(_egress_data(value))


class CoworkQuery(unittest.TestCase):
    def setUp(self):
        vulns, records, kev, epss = _material()
        self.fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        self.home = support.TempHome(http_fetch=self.fake)
        self.home.write_target("requirements.txt", b"requests==2.31.0\n")
        self.home.write_inventory(["requirements.txt"])
        # 照会のたびに空のキャッシュ（前の照会の結果で送信が 0 件にならないように）
        patcher = mock.patch.object(intel_net, "cache_for", side_effect=lambda deps, state: (intel_net.MemoryCache(), "memory"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.home.close()

    def _main(self, module, verb):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main(["intel", verb, "--run", support.RUN_ID], self.home.deps)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        return code, json.loads(lines[0])

    def _prepare(self, surface_name=None, asset_class="self"):
        state = self.home.write_state()
        if surface_name is not None:
            state["surface"] = dict(RECORDS[surface_name])
            window.save_state(self.home.deps, support.RUN_ID, state)
        code, env = self._main(lockfile, "lockfiles")
        self.assertEqual(code, 0)
        plan = {"schema": "bb.plan/1", "intel": {"query": True, "destinations": env["data"]["destinations"],
                                                 "public_count": env["data"]["public"],
                                                 "excluded_count": env["data"]["excluded"],
                                                 "list_sha256": env["data"]["list_sha256"]}}
        scope = {"schema": "bb.scope/1", "asset_class": asset_class,
                 "network": {"proxy": None, "tls_verify": True, "ca_file": None},
                 "intel_preapproval": {"destinations": list(intel_parse.DESTINATIONS),
                                       "approved_at": "2026-11-23T02:59:00.000Z", "run_id": support.RUN_ID}}
        self.home.register(scope=scope, plan=plan)

    def _assert_withheld(self, env):
        self.assertEqual(self.fake.calls, [])
        results = self.home.read_tmp(intel_net.RESULTS_FILE)
        self.assertEqual([(p["name"], p["status"], p["reasons"], p["advisory_count"]) for p in results["packages"]],
                         [("requests", "out_of_release_scope", ["OUT_OF_RELEASE_SCOPE"], None)])
        self.assertEqual(results["counts"]["out_of_release_scope"], 1)
        self.assertEqual((results["counts"]["failed"], results["counts"]["not_approved"]), (0, 0))
        self.assertEqual(results["reasons"], ["OUT_OF_RELEASE_SCOPE"])
        self.assertEqual(results["reason_counts"], {"OUT_OF_RELEASE_SCOPE": 1})
        self.assertEqual(results["release_scope"], {"code": "OUT_OF_RELEASE_SCOPE", "detail": "egress_tls_relay"})
        self.assertEqual(results["query_summary"]["requests"], 0)
        self.assertEqual(env["reasons"], ["OUT_OF_RELEASE_SCOPE"])
        self.assertEqual((env["stop"]["code"], env["stop"]["detail"]), ("OUT_OF_RELEASE_SCOPE", "egress_tls_relay"))
        self.assertEqual(env["stop"]["impact"], intel_net.EGRESS_HOLD_IMPACT % 1)
        self.assertTrue(env["stop"]["next"].endswith(intel_net.EGRESS_HOLD_NEXT))
        self.assertEqual(env["data"]["release_scope"], results["release_scope"])
        # 承認があっても送ってよい宛先は空で、送らなかった理由はこの版の範囲外
        self.assertEqual(env["data"]["approval"], {"allowed": [], "refusal": "OUT_OF_RELEASE_SCOPE"})
        self.assertEqual(results["approval"], env["data"]["approval"])
        expected = ["1 件のパッケージは照会していません（この版の範囲外。未照合で、『該当なし』ではありません）", intel_net.EGRESS_HOLD_LINE]
        self.assertEqual(env["display"], expected + reasons.display_lines(env["stop"]))
        self.assertNotIn(intel_net.COWORK_EGRESS_LINE, env["display"])

    def test_ld119_customer_on_cowork_sends_nothing(self):
        for name in ("cowork", "unknown_work"):
            with self.subTest(surface=name):
                self.fake.calls.clear()
                self._prepare(name, asset_class="customer")
                code, env = self._main(intel_net, "query")
                self.assertEqual(code, 0)
                self._assert_withheld(env)

    def test_ld119_customer_on_cli_queries_as_before(self):
        for name in (None, "cli", "desktop"):
            with self.subTest(surface=name):
                self.fake.calls.clear()
                self._prepare(name, asset_class="customer")
                code, env = self._main(intel_net, "query")
                self.assertEqual((code, env["reasons"], env["stop"]), (0, [], None))
                self.assertTrue(self.fake.calls)
                results = self.home.read_tmp(intel_net.RESULTS_FILE)
                self.assertEqual([p["status"] for p in results["packages"]], ["ok"])
                self.assertIsNone(results["release_scope"])
                self.assertEqual(results["counts"]["out_of_release_scope"], 0)

    def test_ld119_observed_egress_decides_customer(self):
        # 中継の無いことが観測されたら照会し、それ以外は照会しない（面の表の値で決まる）。relay の表は読み込みで拒まれる
        # （test_ld119_relay_table_is_refused_on_read）ので、関門だけを確かめる行は形の確かめを経ない表で渡す
        rows = (("none", _profiles_with_egress, False), ("unknown", _profiles_with_egress, True), ("relay", _unchecked_profiles_with_egress, True))
        for value, make, withheld in rows:
            with self.subTest(egress=value):
                self.fake.calls.clear()
                self._prepare("cowork", asset_class="customer")
                with mock.patch.object(surface, "load_profiles", return_value=make(value)):
                    code, env = self._main(intel_net, "query")
                self.assertEqual(code, 0)
                if withheld:
                    self._assert_withheld(env)
                else:
                    self.assertEqual((env["reasons"], env["stop"]), ([], None))
                    self.assertTrue(self.fake.calls)

    def test_ld119_relay_table_is_refused_on_read(self):
        # 0.1.0 の不変条件（core/surface.py の invariants）: relay の面の表は読み込みで SurfaceError になる。顧客の資産の B19 は
        # 表を読めないので内部エラー（終了コード 1）で止まり、何も送らない。自身の資産は表を読まずに今のまま照会する
        data = _egress_data("relay")
        with self.assertRaises(surface.SurfaceError):
            surface.parse_profiles(data)
        self._prepare("cowork", asset_class="customer")
        with mock.patch.object(surface, "load_profiles", side_effect=lambda: surface.parse_profiles(data)):
            with self.assertRaises(surface.SurfaceError) as caught:
                intel_net.main(["intel", "query", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 1)
        self.assertEqual(self.fake.calls, [])
        self._prepare("cowork", asset_class="self")
        with mock.patch.object(surface, "load_profiles", side_effect=lambda: surface.parse_profiles(data)):
            code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"], env["stop"]), (0, [], None))
        self.assertTrue(self.fake.calls)

    def test_ld119_self_on_cowork_queries_and_guides_on_failure(self):
        # 自身・自社の資産は Cowork でも今のまま照会し、届かなければ未照合と許可先の案内
        self._prepare("cowork", asset_class="self")
        code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"], env["stop"]), (0, [], None))
        self.assertTrue(self.fake.calls)
        self.assertNotIn(intel_net.COWORK_EGRESS_LINE, env["display"])
        self.fake.calls.clear()
        self.fake.failures = [{"target": "querybatch", "kind": "connect", "seen": 0, "used": 0}]
        self._prepare("cowork", asset_class="self")
        code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"]), (0, ["LOOKUP_FAILED"]))
        self.assertEqual(env["display"][-1], intel_net.COWORK_EGRESS_LINE)
        self.assertIn("1 件のパッケージが判定不能で、『該当なし』ではありません", env["display"])

    def test_ld119_failure_guidance_only_on_cowork(self):
        for name in (None, "cli", "desktop"):
            with self.subTest(surface=name):
                self.fake.calls.clear()
                self.fake.failures = [{"target": "querybatch", "kind": "connect", "seen": 0, "used": 0}]
                self._prepare(name, asset_class="self")
                code, env = self._main(intel_net, "query")
                self.assertEqual((code, env["reasons"]), (0, ["LOOKUP_FAILED"]))
                self.assertNotIn(intel_net.COWORK_EGRESS_LINE, env["display"])

    def test_ld119_base_kind_work_without_record(self):
        # 面の記録が無くても、起動した venv の場所から求めた基点の種類が work なら Cowork として扱う（paths.base_kind）
        self._prepare(None, asset_class="customer")
        with mock.patch.object(paths, "base_kind", return_value="work"):
            code, env = self._main(intel_net, "query")
        self.assertEqual(code, 0)
        self._assert_withheld(env)
        self.fake.calls.clear()
        self.fake.failures = [{"target": "querybatch", "kind": "connect", "seen": 0, "used": 0}]
        self._prepare(None, asset_class="self")
        with mock.patch.object(paths, "base_kind", return_value="work"):
            code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"]), (0, ["LOOKUP_FAILED"]))
        self.assertEqual(env["display"][-1], intel_net.COWORK_EGRESS_LINE)
        with mock.patch.object(paths, "base_kind", return_value="home"):
            code, env = self._main(intel_net, "query")
        self.assertNotIn(intel_net.COWORK_EGRESS_LINE, env["display"])

    def test_ld119_unreadable_table(self):
        # 顧客の資産で面の表を読めなければ内部エラー（終了コード 1）で送らない。自身の資産は表を読まずに今のまま
        broken = surface.SurfaceError("面の表の形が違います（試験）")
        self._prepare("cli", asset_class="customer")
        with mock.patch.object(surface, "load_profiles", side_effect=broken):
            with self.assertRaises(surface.SurfaceError) as caught:
                intel_net.main(["intel", "query", "--run", support.RUN_ID], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 1)
        self.assertEqual(self.fake.calls, [])
        self._prepare("cowork", asset_class="self")
        with mock.patch.object(surface, "load_profiles", side_effect=broken):
            code, env = self._main(intel_net, "query")
        self.assertEqual((code, env["reasons"]), (0, []))
        self.assertTrue(self.fake.calls)


class Parts(unittest.TestCase):
    def test_ld119_run_query_withheld(self):
        vulns, records, kev, epss = _material()
        fake = support.FakeHttp(vulns=vulns, records=records, kev=kev, epss=epss)
        public = [support.dep("PyPI", "requests", "2.31.0"), support.dep("npm", "left-pad", "1.3.0"), support.dep("PyPI", "", "1.0")]
        doc = intel_net.run_query(public, fake, support.clock(), withheld=True)
        self.assertEqual(fake.calls, [])
        self.assertEqual(sorted((p["name"], p["status"]) for p in doc["packages"]),
                         [("", "invalid"), ("left-pad", "out_of_release_scope"), ("requests", "out_of_release_scope")])
        self.assertEqual(doc["counts"]["out_of_release_scope"], 2)
        self.assertEqual(doc["reasons"], ["OUT_OF_RELEASE_SCOPE", "UNSUPPORTED_FORMAT"])
        self.assertEqual(doc["query_summary"]["requests"], 0)
        # withheld でなければ今のとおり（0 件の欄も持つ）
        doc = intel_net.run_query(public[:1], fake, support.clock())
        self.assertEqual((doc["counts"]["out_of_release_scope"], doc["packages"][0]["status"]), (0, "ok"))

    def test_ld119_surface_of_and_cowork(self):
        self.assertEqual(intel_net.surface_of({}), intel_net.NO_SURFACE)
        self.assertEqual(intel_net.surface_of({"surface": None}), intel_net.NO_SURFACE)
        self.assertEqual(intel_net.surface_of({"surface": {"name": "cowork"}}), intel_net.NO_SURFACE)
        self.assertTrue(intel_net.is_cowork({"surface": RECORDS["cowork"]}))
        self.assertTrue(intel_net.is_cowork({"surface": RECORDS["unknown_work"]}))
        self.assertFalse(intel_net.is_cowork({"surface": RECORDS["cli"]}))
        self.assertFalse(intel_net.is_cowork({"surface": RECORDS["desktop"]}))
        self.assertFalse(intel_net.is_cowork({}))

    def test_ld119_customer_asset_sources(self):
        # 登録簿の対象の区分か scope.json のどちらかが customer なら顧客の資産として扱う
        deps = None  # registry.load を差し替えるので使わない
        state = {"target_key": "a" * 64}
        with mock.patch.object(registry, "load", return_value={"asset_class": "customer"}):
            self.assertTrue(intel_net.customer_asset(deps, state, None))
            self.assertTrue(intel_net.customer_asset(deps, state, {"asset_class": "self"}))
        with mock.patch.object(registry, "load", return_value={"asset_class": "self"}):
            self.assertFalse(intel_net.customer_asset(deps, state, {"asset_class": "self"}))
            self.assertTrue(intel_net.customer_asset(deps, state, {"asset_class": "customer"}))
        with mock.patch.object(registry, "load", return_value=None):
            self.assertFalse(intel_net.customer_asset(deps, {}, None))

    def test_ld119_guidance_line_names_destinations(self):
        # 案内の 1 行は照会の宛先（OSV・KEV・EPSS）と点検の宛先（GitHub）の 4 つを挙げる
        for host in intel_parse.DESTINATIONS + ("api.github.com",):
            self.assertIn(host, intel_net.COWORK_EGRESS_LINE)


if __name__ == "__main__":
    unittest.main()
