"""所有確認（well-known のトークン）の L2（AC-10・INV-21）。表は tables/ac10_l2_ownership.json。

公開アドレスの検証環境（CIDR の無い名前）では、入力値を送る確認（能動）は、各実行の最初の GET 1 件でトークンを確かめられた
ときだけ送る。トークンはホスト名・環境・nonce・期間 90 日以内を照合する（DNS TXT は使わない。リダイレクトは追わない）。
- WellKnownToken: probe（B25・B26）を本物の HTTP と TLS で応答再生スタブに送る（名前は公開アドレスに解決し、付け替えの表で
  127.0.0.1 へ向ける）。範囲・承諾・登録したトークン・計画（所有確認の GET と能動の GET）・承認・witness の写しは
  probe_testlib.Fixture が登録簿と一致する形で作る。表の行ごとにスタブが返すトークンを変え、所有確認の結果と、能動の要求が
  スタブに届いたかを確かめる（89・90 日は有効・91 日は無効・期限の最終日・期限切れ・未来の日付・不一致・別のホスト・別の環境・
  リダイレクト・過大・取得の失敗）
- IssuedTokenFlow: retest の流れ（B01〜B31。staging はフックを通す）で、環境の登録の ④ に「これから配置」と答え、B10 が発行した
  トークン（作業フォルダの写し）を利用者の代わりにスタブに置くと、所有確認が通って能動の要求が届く。別の指摘の retest で、
  違う nonce のトークンを置くと、能動の要求は届かない（OWNERSHIP_UNVERIFIED）。表示は「承諾の代わりではない」
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import shutil
import tempfile
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import probe_testlib  # noqa: E402
import tree_testlib  # noqa: E402
from core import netpolicy  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

TABLE = "ac10_l2_ownership.json"
ACTIVE_PATH = "/search"
# 能動の要求のクエリ（B24 と同じ形。送信路は B24 の形でない能動の値を送らない。ここでは所有確認の効き目だけを見る）
ACTIVE_QUERY = probe_testlib.active_query("DYN-A-XSS-REFL", "q")
OTHER_HOST = "other.example.com"
# 一致しない nonce（乱数はまれに個人情報の数字だけの形に当たって withheld になるので、数字を含まない決まった値にする。LD-136）
OTHER_NONCE = "fedcba" * 5 + "fe"


def token_text(today, issued, expires, host, env_id, nonce):
    lines = [
        "host=" + host,
        "env=" + env_id,
        "issued=" + (today + timedelta(days=issued)).isoformat(),
        "expires=" + (today + timedelta(days=expires)).isoformat(),
        "nonce=" + nonce,
    ]
    return "\n".join(lines) + "\n"


class WellKnownToken(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-l2-own-tls-"))
        try:
            cls.tls = rs.make_tls(cls.folder)
            cls.tls_problem = None
        except rs.TlsUnavailable as exc:
            cls.tls = None
            cls.tls_problem = str(exc)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def setUp(self):
        if self.tls is None:
            self.skipTest(l2lib.env_skip_reason("https の材料を作れない（%s）" % self.tls_problem))
        self.stub = rs.ReplayServer({ACTIVE_PATH: rs.ok("<p>ok</p>")}, default=rs.ok("<p>root</p>"), tls=self.tls).start()
        self.addCleanup(self.stub.stop)

    def token_spec(self, row, fx):
        spec = row["input"]
        response = spec.get("response")
        if response == "redirect":
            return rs.redirect("https://%s/.well-known/elsewhere.txt" % l2lib.STAGING_HOST)
        if response == "status":
            return rs.status(spec["status"], "unavailable")
        if response == "reset":
            return rs.reset()
        body = spec["body"]
        text = token_text(
            fx.today,
            body["issued"],
            body["expires"],
            OTHER_HOST if body.get("host") == "other" else l2lib.STAGING_HOST,
            "e9" if body.get("env") == "other" else "e1",
            OTHER_NONCE if body.get("nonce") == "other" else probe_testlib.TOKEN_NONCE,
        )
        if body.get("pad"):
            text += "#" * int(body["pad"]) + "\n"
        return rs.token(text)

    def test_ac10_token_rows(self):
        for row in tree_testlib.load_table(TABLE):
            with self.subTest(id=row["id"], kind=row["kind"]):
                self.stub.clear()

                def requests(holder):
                    return [holder.ownership_request(), holder.request(1, ACTIVE_PATH + "?" + ACTIVE_QUERY, "DYN-A-XSS-REFL")]

                fx = probe_testlib.Fixture(env="staging_public", token=True, requests=requests)
                try:
                    self.stub.set_route(netpolicy.OWNERSHIP_PATH, self.token_spec(row, fx))
                    transport = l2lib.redirect_transport({(probe_testlib.PUBLIC_IP, 443): ("127.0.0.1", self.stub.port)}, ca_file=self.tls.ca)
                    fx.deps = fx.deps.replace(transport=transport)
                    fx.home.deps = fx.deps
                    prepared, code, envelope, _nonce = fx.prepare_and_run()
                    self.assertTrue(prepared["data"].get("prepared"), prepared.get("display"))
                    self.assertEqual(code, 0, envelope.get("display"))
                    results = fx.results()
                finally:
                    fx.close()
                expect = row["expect"]
                # 所有確認の GET は各実行の最初の 1 件だけ（どの行でも 1 件届く）
                self.assertEqual(self.stub.count(path=netpolicy.OWNERSHIP_PATH), 1)
                self.assertEqual(self.stub.requests[0]["path"], netpolicy.OWNERSHIP_PATH)
                self.assertEqual(results["ownership"]["result"], expect["result"])
                self.assertEqual(envelope["data"]["ownership"], expect["result"])
                self.assertEqual(self.stub.count(path=ACTIVE_PATH), expect["active"])
                active = [item for item in results["items"] if item["check_class"] == "DYN-A-XSS-REFL"]
                self.assertEqual(len(active), 1)
                if expect["active"] == 0:
                    self.assertFalse(active[0]["sent"])
                    if row["input"].get("status") == 500:
                        # 5xx は 1 件で遮断器が止める（能動の要求は止めた後の stopped）
                        self.assertEqual((active[0]["skip"], active[0]["code"]), ("stopped", "BREAKER_TRIPPED"))
                    else:
                        self.assertEqual((active[0]["skip"], active[0]["code"]), ("ownership", "OWNERSHIP_UNVERIFIED"))
                # 表示は「ドメインの管理の確認」で「承諾の代わりではない」
                shown = "\n".join(envelope["display"])
                self.assertIn("所有確認", shown)
                if expect["result"] == "verified":
                    self.assertIn("承諾の代わりではありません", shown)


class IssuedTokenFlow(unittest.TestCase):
    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（staging の witness はフックが書く）"))
        self.base = support.audit(names=("search", "items"))
        self.addCleanup(self.base.close)
        self.ids = support.finding_ids(self.base)
        self.token = {"text": None}

        def well_known(record):
            text = self.token["text"]
            return rs.token(text) if text is not None else rs.status(404, "not placed")

        self.stub = rs.ReplayServer({netpolicy.OWNERSHIP_PATH: well_known, ACTIVE_PATH: rs.ok("<p>ok</p>"), "/items": rs.ok("<p>ok</p>")},
                                    default=rs.ok("<p>root</p>")).start()
        self.addCleanup(self.stub.stop)
        self.resolver = l2lib.TableResolver({l2lib.STAGING_HOST: [probe_testlib.PUBLIC_IP]})

    def retest(self, route, answers=None):
        transport = l2lib.redirect_transport({(probe_testlib.PUBLIC_IP, 80): ("127.0.0.1", self.stub.port)})
        flow = support.staging_retest(self.base, transport, resolver=self.resolver, cidrs=None, args=self.ids[route], answers=answers)
        flow.run_until("probe run")
        return flow, transport

    def test_ac10_issued_token_through_flow(self):
        # 1 回目: ④「これから配置」→ B10 がトークンを発行 → 利用者の代わりに写しをスタブに置く → 能動の要求が届く
        flow, _transport = self.retest("search", answers={"ownership": "will_place"})
        issued = flow.last_envelope("scope token")
        self.assertIsNotNone(issued, "B10 scope token が next に出ない")
        self.assertTrue(issued["data"]["issued"])
        self.assertTrue(any("承諾の代わりではありません" in line for line in issued["display"]))
        with open(issued["data"]["token_file"], "r", encoding="utf-8") as handle:
            placed = handle.read()
        self.assertRegex(placed, r"^host=%s\nenv=e1\nissued=[0-9-]{10}\nexpires=[0-9-]{10}\nnonce=[0-9a-f]{32}\n$" % re.escape(l2lib.STAGING_HOST))
        self.token["text"] = placed
        self.assertIsNotNone(flow.paused)
        flow.run()
        self.assertTrue(flow.finished)
        envelope = support.probe_steps(flow)[0].envelope
        self.assertEqual(envelope["data"]["ownership"], "verified")
        self.assertEqual(self.stub.count(path=netpolicy.OWNERSHIP_PATH), 1)
        self.assertEqual(self.stub.count(path=ACTIVE_PATH), 1)
        self.assertTrue(any("承諾の代わりではありません" in line for line in envelope["display"]))
        # 2 回目（別の指摘）: 違う nonce のトークン → 所有確認が通らず、能動の要求は届かない
        self.stub.clear()
        self.token["text"] = re.sub(r"nonce=[0-9a-f]{32}", "nonce=" + OTHER_NONCE, placed)
        flow, _transport = self.retest("items")
        self.assertIsNone(flow.last_envelope("scope token"))
        flow.run()
        self.assertTrue(flow.finished)
        envelope = support.probe_steps(flow)[0].envelope
        self.assertEqual(envelope["data"]["ownership"], "nonce_mismatch")
        self.assertEqual(self.stub.count(path=netpolicy.OWNERSHIP_PATH), 1)
        self.assertEqual(self.stub.count(path="/items"), 0)
        self.assertIn("OWNERSHIP_UNVERIFIED", envelope["reasons"])


if __name__ == "__main__":
    unittest.main()
