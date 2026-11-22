# scope_guard の所有確認（AC-10・INV-21）と B10 `scope token`
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import jsonio, netpolicy, safe_io  # noqa: E402
from scope import scope_guard  # noqa: E402

HOST = "staging.example.com"
NONCE = "0123456789abcdef0123456789abcdef"


def token_body(spec, today):
    issued = today + timedelta(days=spec["issued"])
    expires = issued + timedelta(days=spec["period"])
    values = {"host": spec.get("host", HOST), "env": spec.get("env", "e1"), "issued": issued.isoformat(), "expires": expires.isoformat()}
    values["nonce"] = NONCE if spec.get("nonce", "match") == "match" else "f" * 32
    lines = ["%s=%s" % (key, values[key]) for key in ("host", "env", "issued", "expires", "nonce") if key != spec.get("missing")]
    if spec.get("duplicate"):
        lines.append("%s=%s" % (spec["duplicate"], values[spec["duplicate"]]))
    lines.extend(spec.get("extra", []))
    text = ("\r\n" if spec.get("crlf") else "\n").join(lines) + "\n"
    if spec.get("pad"):
        text += "#" * spec["pad"]
    data = text.encode("utf-8")
    if spec.get("bom"):
        data = b"\xef\xbb\xbf" + data
    return data


class OwnershipTable(unittest.TestCase):
    def test_ac10_mode_rows(self):
        table = lib.load_table("ac10_scope_ownership.json")
        for row in table["modes"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                mode, code = scope_guard.ownership_mode(spec["kind"], spec["asset"], spec["token"], spec["consent"], spec["confirmed"])
                self.assertEqual((mode, code), (row["expect"]["mode"], row["expect"]["code"]))

    def test_ac10_token_rows(self):
        table = lib.load_table("ac10_scope_ownership.json")
        today = lib.NOW.date()
        for row in table["tokens"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                body = None if "body" in spec and spec["body"] is None else token_body(spec, today)
                problem = scope_guard.verify_token_response(spec["status"], body, HOST, "e1", jsonio.sha256_hex(NONCE), today)
                self.assertEqual(problem, row["expect"]["problem"])

    def test_token_record_validity_boundaries(self):
        # 記録したトークンの期限: 発行から 89・90 日は有効、91 日は無効。今日が発行日より前（未来の発行日）も無効
        today = lib.NOW.date()
        for period, expected in ((89, True), (90, True), (91, False)):
            token = {"issued": (today - timedelta(days=1)).isoformat(), "expires": (today - timedelta(days=1) + timedelta(days=period)).isoformat()}
            self.assertEqual(scope_guard.token_valid(token, today), expected, period)
        self.assertFalse(scope_guard.token_valid({"issued": (today + timedelta(days=1)).isoformat(), "expires": (today + timedelta(days=5)).isoformat()}, today))
        self.assertFalse(scope_guard.token_valid(None, today))


class TokenCommand(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home(mode="retest")
        self.home.set_target()

    def tearDown(self):
        self.home.close()

    def _scope(self, url, asset="self"):
        import scope as common

        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class=asset, customer_name="株式会社サンプル" if asset == "customer" else None, create=True)
        block = scope_guard.customer_block("株式会社サンプル") if asset == "customer" else None
        doc = scope_guard.new_scope(self.home.deps, state, asset, block, None)
        target = netpolicy.parse_url(url)
        doc["environments"].append(
            {
                "env_id": "e1",
                "class": "staging",
                "base_urls": [target.url],
                "allow": {"hosts": [target.host], "cidrs": [] if target.host_kind == "name" else ["%s/32" % target.address], "ports": [target.port]},
                "local_declaration": None,
                "condition": {"answer": "yes", "at": jsonio.iso_utc(lib.NOW)},
                "admin_can_change": "yes",
                "layers": [],
                "edge_present": None,
                "ownership": {"method": "well_known", "token": None, "verified_at": None},
                "version_source": None,
                "consent_ref": "consent.json",
                "answers_valid_until": (lib.NOW.date() + timedelta(days=90)).isoformat(),
            }
        )
        scope_guard.save_scope(self.home.deps, loc, doc, lib.RUN_ID)

    def test_public_env_gets_five_line_token(self):
        self._scope("https://staging.example.com/")
        code, env = lib.call(scope_guard, ["scope", "token", "--run", lib.RUN_ID, "--env", "e1"], self.home.deps)
        self.assertEqual(code, 0)
        self.assertTrue(env["data"]["issued"])
        self.assertEqual(env["data"]["url"], "https://staging.example.com" + netpolicy.OWNERSHIP_PATH)
        lines = [line for line in env["display"] if "=" in line and not line.startswith("所有確認")]
        self.assertEqual([line.split("=", 1)[0] for line in lines], ["host", "env", "issued", "expires", "nonce"])
        self.assertIn("承諾の代わりではありません", env["display"][0])
        doc, status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        token = doc["environments"][0]["ownership"]["token"]
        nonce = lines[-1].split("=", 1)[1]
        self.assertEqual(token["nonce_sha256"], jsonio.sha256_hex(nonce))
        self.assertTrue(scope_guard.token_valid(token, lib.NOW.date()))
        body = safe_io.read_bytes(env["data"]["token_file"], max_bytes=4096)
        self.assertIsNone(scope_guard.verify_token_response(200, body, "staging.example.com", "e1", token["nonce_sha256"], lib.NOW.date()))
        self.assertNotIn("@", body.decode("utf-8"))

    def test_private_env_needs_no_token(self):
        self._scope("https://10.1.2.3/")
        code, env = lib.call(scope_guard, ["scope", "token", "--run", lib.RUN_ID, "--env", "e1"], self.home.deps)
        self.assertEqual((code, env["data"]["issued"]), (0, False))

    def test_customer_is_not_supported(self):
        self._scope("https://staging.example.com/", asset="customer")
        code, env = lib.call(scope_guard, ["scope", "token", "--run", lib.RUN_ID, "--env", "e1"], self.home.deps)
        self.assertEqual((code, env["reasons"], env["data"]["issued"]), (0, ["CUSTOMER_DYNAMIC_UNSUPPORTED"], False))

    def test_unknown_env(self):
        self._scope("https://staging.example.com/")
        code, env = lib.call(scope_guard, ["scope", "token", "--run", lib.RUN_ID, "--env", "e7"], self.home.deps)
        self.assertEqual((code, env["reasons"]), (0, ["NO_ENV"]))


if __name__ == "__main__":
    unittest.main()
