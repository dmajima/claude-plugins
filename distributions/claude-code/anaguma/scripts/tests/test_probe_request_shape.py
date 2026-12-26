# 送信路（B25 probe prepare・B26 probe run）の要求の形と面の照らし直し（対になる計画の段の試験は test_scope_request_binding.py）
# - 要求の形の不変条件: 計画の URL をそのまま送る前に、受動・版・所有確認はクエリなしの正規の URL（版は環境の version_source から
#   作った URL、所有確認は所有確認の URL）、能動は param がちょうど 1 つで値が B24 の形であることを確かめ、外れた要求は送らない
#   （skip は shape、理由コードは OUT_OF_SCOPE）。計画（plan.json）が別の経路で書き換えられても送らない
# - 受動・能動の要求の経路は、環境の base_url の経路に手掛かりの経路の形（% を含まない）を足したものだけ（細目 route。経路の値を送らない）
# - 版の要求にも承諾の許可された行為を当てる（検証環境で allowed_actions に VERSION が無ければ CONSENT_SCOPE）
# - static_only のクラスは OUT_OF_RELEASE_SCOPE（計画の段と同じ分け方）
# - 面: B25・B26 は、bb.sh を起動した環境の CLAUDE_CODE_REMOTE と CLAUDE_CODE_ENTRYPOINT を B01 と同じ規則で照らし直し、対応の外の面
#   （クラウドのセッション・入口の値が一覧に無い・無い）からは送らない（SURFACE_UNSUPPORTED。送信 0）
# transport・resolver・時計を差し替え、実際の通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
from core import netpolicy  # noqa: E402
from probe import probe_net  # noqa: E402

SOURCE_PATH = {"kind": "path", "name": "/version.txt", "pattern": "^([0-9a-f]{7,40})"}


class Base(unittest.TestCase):
    def run_probe(self, fx):
        code, prepared = fx.prepare()
        self.assertEqual((code, prepared["data"]["prepared"]), (0, True), prepared["display"])
        nonce = fx.nonce_of(prepared)
        fx.write_witness(nonce)
        fx.time.advance(1)
        return fx.run(nonce)

    def items(self, fx):
        return dict((item["plan_item_id"], item) for item in fx.results()["items"])

    def assert_shape_skip(self, fx, plan_item_id="i0001"):
        item = self.items(fx)[plan_item_id]
        self.assertEqual((item["sent"], item["skip"], item["code"]), (False, "shape", "OUT_OF_SCOPE"), item)


class RequestShapes(Base):
    """計画に入った要求でも、形の不変条件に外れれば送らない（送信路の側の確かめ）"""

    def test_tampered_requests_are_not_sent(self):
        rows = (
            ("passive_query", "/a?id=1", "DYN-P-HEADERS"),
            ("passive_query_marker", "/a?" + pl.active_query("DYN-A-ERROR"), "DYN-P-COOKIE"),
            ("active_sqli_value", "/s?q=1%27%20OR%20%271%27%3D%271", "DYN-A-ERROR"),
            ("active_no_marker", "/s?q=hello", "DYN-A-XSS-REFL"),
            ("active_two_params", "/s?" + pl.active_query("DYN-A-ERROR", "q") + "&p=2", "DYN-A-ERROR"),
            ("active_other_class_value", "/s?" + pl.active_query("DYN-A-ERROR", "q"), "DYN-A-XSS-REFL"),
            ("active_no_query", "/s", "DYN-A-REDIRECT"),
        )
        for name, path, check_class in rows:
            with self.subTest(case=name):
                fx = pl.Fixture(requests=lambda holder, path=path, check_class=check_class: [holder.request(1, path, check_class)])
                try:
                    code, env = self.run_probe(fx)
                    self.assertEqual((code, fx.sent()), (0, 0), env["display"])
                    self.assertEqual(fx.rows_of("intent"), [])
                    self.assert_shape_skip(fx)
                    self.assertIn("OUT_OF_SCOPE", env["reasons"])
                finally:
                    fx.close()

    def test_path_values_are_not_sent(self):
        # 束縛（計画と実行記録）が破られた想定: plan.json に経路へ値を足した要求があっても、送信路が経路の形（base_url の経路 + 手掛かりの
        # 経路の形。% を含まない）を確かめて送らない（skip は shape、細目は route。intent も書かない）
        rows = (
            ("passive_sqli", "/item/1%27%20OR%20%271%27%3D%271", "DYN-P-HEADERS"),
            ("passive_quote", "/a%22b", "DYN-P-COOKIE"),
            ("passive_tag", "/a%3Cb%3E", "DYN-P-HEADERS"),
            ("passive_semicolon", "/a%3Bb", "DYN-P-HEADERS"),
            ("passive_space", "/a%20b", "DYN-P-HEADERS"),
            ("passive_raw", "/a;b='1'(2)", "DYN-P-HEADERS"),
            ("active_path_value", "/s%27%20OR%201%3D1?" + pl.active_query("DYN-A-ERROR", "q"), "DYN-A-ERROR"),
            ("active_path_raw", "/s;x?" + pl.active_query("DYN-A-XSS-REFL", "q"), "DYN-A-XSS-REFL"),
        )
        for name, path, check_class in rows:
            with self.subTest(case=name):
                fx = pl.Fixture(requests=lambda holder, path=path, check_class=check_class: [holder.request(1, path, check_class)])
                try:
                    code, env = self.run_probe(fx)
                    self.assertEqual((code, fx.sent()), (0, 0), env["display"])
                    self.assertEqual(fx.rows_of("intent"), [])
                    self.assert_shape_skip(fx)
                    self.assertEqual(self.items(fx)["i0001"]["detail"], "route")
                finally:
                    fx.close()

    def test_path_outside_the_base_path_is_not_sent(self):
        # base_url に経路がある検証環境（/app/）: その下の経路だけを送る（/app/ の外・/app の後ろに区切りの無い経路は送らない）
        def requests(holder):
            return [holder.request(1, "/app/a", "DYN-P-HEADERS"), holder.request(2, "/other/a", "DYN-P-HEADERS"), holder.request(3, "/appx/a", "DYN-P-HEADERS")]

        fx = pl.Fixture(env="staging_app", requests=requests)
        try:
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 1), env["display"])
            items = self.items(fx)
            self.assertIsNone(items["i0001"]["skip"])
            for plan_item_id in ("i0002", "i0003"):
                self.assert_shape_skip(fx, plan_item_id)
                self.assertEqual(items[plan_item_id]["detail"], "route")
        finally:
            fx.close()

    def test_valid_shapes_are_sent(self):
        # 正の側: B24 の形の能動の要求と、クエリの無い受動の要求は今までどおり送る
        def requests(holder):
            return [holder.request(1, "/a", "DYN-P-HEADERS"), holder.request(2, "/s?" + pl.active_query("DYN-A-ERROR", "q"), "DYN-A-ERROR")]

        fx = pl.Fixture(requests=requests)
        try:
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 2), env["display"])
            self.assertEqual([item["skip"] for item in self.items(fx).values()], [None, None])
        finally:
            fx.close()

    def test_version_request_url_must_match_the_source(self):
        for name, path, sent in (("same", "/app/version.txt", True), ("other", "/app/info", False), ("query", "/app/version.txt?x=1", False)):
            with self.subTest(case=name):
                def requests(holder, path=path):
                    version = holder.request(0, path, probe_net.VERSION_CLASS, derive="version_id", finding=False)
                    return [version, holder.request(1, "/app/a", "DYN-P-HEADERS")]

                fx = pl.Fixture(env="staging_app", requests=requests, version_source=SOURCE_PATH)
                try:
                    fx.transport.default = pl.response(body=b"abc1234def\n")
                    code, env = self.run_probe(fx)
                    self.assertEqual((code, fx.sent()), (0, 2 if sent else 1), env["display"])
                    if not sent:
                        self.assert_shape_skip(fx, "i0000")
                finally:
                    fx.close()

    def test_ownership_request_url_must_be_the_token_url(self):
        def requests(holder):
            ownership = holder.ownership_request()
            ownership["url"] = netpolicy.parse_url(pl.ENVS["staging_public"]["url"]).origin() + "/.well-known/other.txt"
            return [ownership, holder.request(1, "/a", "DYN-P-HEADERS")]

        fx = pl.Fixture(env="staging_public", token=True, requests=requests)
        try:
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 1), env["display"])
            self.assert_shape_skip(fx, "i0000")
        finally:
            fx.close()


class VersionConsent(Base):
    """版の要求にも承諾の許可された行為（allowed_actions）を当てる（検証環境だけ。ローカルは承諾を求めない）"""

    def version_fixture(self, actions):
        def requests(holder):
            version = holder.request(0, "/", probe_net.VERSION_CLASS, derive="version_id", finding=False)
            return [version, holder.request(1, "/a", "DYN-P-HEADERS")]

        fx = pl.Fixture(requests=requests, version_source={"kind": "header", "name": "X-App-Version", "pattern": "^([0-9a-f]{7,40})$"})
        if actions is not None:
            pl._mutate(fx, "consent_actions", actions)
        return fx

    def test_without_version_in_the_consent(self):
        fx = self.version_fixture([action for action in pl.staging_actions() if action != probe_net.VERSION_CLASS])
        try:
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 1), env["display"])
            item = self.items(fx)["i0000"]
            self.assertEqual((item["skip"], item["code"]), ("consent", "CONSENT_SCOPE"))
        finally:
            fx.close()

    def test_with_version_in_the_consent(self):
        fx = self.version_fixture(None)
        try:
            self.assertIn(probe_net.VERSION_CLASS, pl.staging_actions())
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 2), env["display"])
        finally:
            fx.close()


class StaticOnly(Base):
    def test_static_only_classes_are_out_of_release_scope(self):
        def requests(holder):
            return [holder.request(1, "/a", "STATIC-SQLI"), holder.request(2, "/b", "STATIC-PATH")]

        fx = pl.Fixture(requests=requests)
        try:
            code, env = self.run_probe(fx)
            self.assertEqual((code, fx.sent()), (0, 0))
            for plan_item_id in ("i0001", "i0002"):
                item = self.items(fx)[plan_item_id]
                self.assertEqual((item["skip"], item["code"]), ("class", "OUT_OF_RELEASE_SCOPE"))
            self.assertNotIn("NEEDS_STATE_CHANGE", env["reasons"])
        finally:
            fx.close()


class SurfaceRecheck(Base):
    """B25・B26 の面の照らし直し（B01 の bash の段と同じ規則。前後の空白と大文字小文字によらず true のクラウドの印・入口の値の完全一致）"""

    REFUSED = (
        ("remote", {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_REMOTE": "true"}),
        ("remote_spaces_case", {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_REMOTE": " TRUE "}),
        ("no_entrypoint", {}),
        ("empty_entrypoint", {"CLAUDE_CODE_ENTRYPOINT": ""}),
        ("other_entrypoint", {"CLAUDE_CODE_ENTRYPOINT": "claude-vscode"}),
        ("entrypoint_case", {"CLAUDE_CODE_ENTRYPOINT": "CLI"}),
        ("entrypoint_spaces", {"CLAUDE_CODE_ENTRYPOINT": " cli"}),
    )
    PASSED = (
        ("cli", {"CLAUDE_CODE_ENTRYPOINT": "cli"}),
        ("sdk_cli", {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}),
        ("desktop", {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}),
        ("remote_false", {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_REMOTE": "false"}),
    )

    def with_env(self, fx, env):
        fx.deps = fx.deps.replace(env=dict(env))
        fx.home.deps = fx.deps

    def test_prepare_refuses_unsupported_surfaces(self):
        for name, env in self.REFUSED:
            with self.subTest(case=name):
                fx = pl.Fixture()
                try:
                    self.with_env(fx, env)
                    code, prepared = fx.prepare()
                    self.assertEqual((code, prepared["data"]["prepared"]), (0, False), prepared["display"])
                    self.assertEqual(prepared["stop"]["code"], "SURFACE_UNSUPPORTED")
                    self.assertTrue(prepared["data"]["detail"].startswith("surface_"))
                    self.assertFalse(any(step.get("command", "").find(" probe run ") >= 0 for step in prepared["next"]))
                    self.assertEqual(fx.sent(), 0)
                finally:
                    fx.close()

    def test_run_refuses_when_the_surface_changed_after_prepare(self):
        for name, env in self.REFUSED:
            with self.subTest(case=name):
                fx = pl.Fixture()
                try:
                    code, prepared = fx.prepare()
                    self.assertEqual(prepared["data"]["prepared"], True)
                    nonce = fx.nonce_of(prepared)
                    fx.write_witness(nonce)
                    fx.time.advance(1)
                    self.with_env(fx, env)
                    code, result = fx.run(nonce)
                    self.assertEqual((code, fx.sent()), (0, 0), result["display"])
                    self.assertEqual(result["stop"]["code"], "SURFACE_UNSUPPORTED")
                    self.assertEqual(result["data"]["sent"], 0)
                    approval, _status = fx.read_approval()
                    self.assertIsNone(approval["used_at"])
                finally:
                    fx.close()

    def test_supported_surfaces_send(self):
        for name, env in self.PASSED:
            with self.subTest(case=name):
                fx = pl.Fixture()
                try:
                    self.with_env(fx, env)
                    code, result = self.run_probe(fx)
                    self.assertEqual((code, fx.sent()), (0, 2), result["display"])
                finally:
                    fx.close()


if __name__ == "__main__":
    unittest.main()
