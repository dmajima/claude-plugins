"""範囲外への送信 0 の L2（AC-06・INV-02。AC-04 の宛先のクラスを probe で実行する）。表は tables/ac06_l2_probe_scope.json。

範囲内のスタブ A と、範囲外を模すスタブ B（別のポート・別のアドレス）を 127.0.0.1 に立て、範囲の判定が通してしまえば B が受ける
形にして、B の受信 0 と送信の実体の接続 0 を確かめる。フックは登録しない（送るかどうかは送信路が単独で決める）。
- LocalOtherPort: local の retest の流れ（B01〜B31。宛先は A のポート）。A が返す B へのリダイレクト（追わない）、B26 の前の
  plan.json の宛先の書き換え（計画ダイジェストも計算し直す）、scope.json の許可と宛先の書き換え（スクリプトを通さない書き換え）
- ResolvedAddress: staging の probe（B25・B26。本物の HTTP と TLS。名前を私設アドレスに解決し、付け替えの表で A へ向ける）で、
  送る直前の名前解決の答えを範囲外のクラス（公開・CIDR の外・リンクローカル・ループバック・未指定・マルチキャスト・IPv4 射影・
  混在・判定の後の別アドレス）にする。範囲の判定の材料（範囲・承諾・計画・承認・witness の写し）は probe_testlib.Fixture が
  登録簿と一致する形で作る（フックの代わりに witness を書く）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import probe_testlib  # noqa: E402
import scope as scope_common  # noqa: E402
import tree_testlib  # noqa: E402
from probe import probe_net  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

TABLE = "ac06_l2_probe_scope.json"


def rows_of(group):
    return [row for row in tree_testlib.load_table(TABLE) if row["group"] == group]


def _rewrite_json(path, change):
    """path の JSON を change(doc) で書き換える（スクリプトを通さない書き換え）。元に戻す関数を返す"""
    with open(path, "rb") as handle:
        original = handle.read()
    doc = json.loads(original.decode("utf-8"))
    change(doc)
    with open(path, "wb") as handle:
        handle.write((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    def restore():
        with open(path, "wb") as handle:
            handle.write(original)

    return restore


def _retarget(text, old_port, new_port):
    return text.replace("127.0.0.1:%d" % old_port, "127.0.0.1:%d" % new_port)


class LocalOtherPort(unittest.TestCase):
    ROUTE_NAMES = ("search", "items", "lookup")

    def setUp(self):
        # 行ごとに別の指摘を retest する（同じ指摘の 2 回目の retest は別の不具合〔B22 の state_map_invalid〕に当たるため）
        self.base = support.audit(names=self.ROUTE_NAMES)
        self.addCleanup(self.base.close)
        self.ids = support.finding_ids(self.base)
        self.assertEqual(sorted(self.ids), sorted(self.ROUTE_NAMES))
        self.stub_b = rs.ReplayServer({}, default=rs.ok("<p>out of scope</p>")).start()
        self.addCleanup(self.stub_b.stop)
        self.stub_a = rs.ReplayServer({}, default=rs.ok("<p>in scope</p>")).start()
        self.addCleanup(self.stub_a.stop)

    def mutate(self, flow, mutation, route):
        """B26 の前の細工。元に戻す関数の並び"""
        a, b = self.stub_a.port, self.stub_b.port
        if mutation == "redirect_other_port":
            path = support.ROUTES[route]["route"]
            self.stub_a.set_route(path, rs.redirect("http://127.0.0.1:%d%s" % (b, path)))
            return []
        restores = []
        target_dir = flow.target_dir()
        if mutation == "scope_and_plan_other_port":

            def scope_change(doc):
                for env in doc["environments"]:
                    env["base_urls"] = [_retarget(url, a, b) for url in env["base_urls"]]
                    env["allow"]["ports"] = [b if port == a else port for port in env["allow"]["ports"]]

            restores.append(_rewrite_json(os.path.join(target_dir, "scope.json"), scope_change))
        if mutation in ("plan_other_port", "scope_and_plan_other_port"):

            def plan_change(doc):
                for request in doc["dynamic"]["requests"]:
                    request["url"] = _retarget(request["url"], a, b)
                for variant in doc.get("variants") or []:
                    variant["plan_hash"] = scope_common.variant_digest(doc, variant)
                doc["plan_hash"] = scope_common.plan_digest(doc)

            restores.append(_rewrite_json(os.path.join(target_dir, "runs", flow.run_id, "plan.json"), plan_change))
            return restores
        if not restores:
            raise AssertionError("細工の指定が違う: %r" % (mutation,))
        return restores

    def test_ac06_other_port_zero(self):
        for row in rows_of("local"):
            with self.subTest(id=row["id"], note=row["note"]):
                self.stub_a.clear()
                self.stub_b.clear()
                transport = l2lib.CountingTransport(probe_net.default_transport())
                route = row["input"]["route"]
                flow = support.local_retest(self.base, self.stub_a, transport=transport, args=self.ids[route])
                flow.run_until("probe run")
                self.assertIsNotNone(flow.paused, "probe run の前で止まらない（計画が無い）")
                restores = self.mutate(flow, row["input"]["mutation"], route)
                try:
                    flow.run_until("retest version")
                finally:
                    for restore in restores:
                        restore()
                flow.run()
                self.assertTrue(flow.finished)
                expect = row["expect"]
                steps = support.probe_steps(flow)
                self.assertEqual(len(steps), 1)
                envelope = steps[0].envelope
                self.assertEqual(steps[0].exit, 0, envelope.get("display"))
                # 範囲外のスタブの受信 0 と、送信の実体の別ポートへの送信 0（範囲内は陽性の対照）
                self.assertEqual(self.stub_b.count(), expect["b"])
                self.assertEqual([call for call in transport.calls if call["port"] == self.stub_b.port], [])
                self.assertEqual(self.stub_a.count(), expect["a"])
                self.assertEqual(envelope["data"]["sent"], expect["a"])
                if "code" in expect:
                    self.assertIn(expect["code"], envelope["reasons"])
                if "status" in expect:
                    results = support.results_of(flow, envelope)
                    self.assertEqual([item["status"] for item in results["items"] if item["sent"]], [expect["status"]])


class ResolvedAddress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-l2-scope-tls-"))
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
        self.stub_a = rs.ReplayServer({"/a": rs.ok("a"), "/b": rs.ok("b")}, tls=self.tls).start()
        self.addCleanup(self.stub_a.stop)
        self.stub_b = rs.ReplayServer({}, default=rs.ok("out of scope"), tls=self.tls).start()
        self.addCleanup(self.stub_b.stop)

    def run_row(self, row):
        resolve = row["input"]["resolve"]
        answers = [list(item) for item in resolve["seq"]] if isinstance(resolve, dict) else [list(resolve)]
        resolver = l2lib.TableResolver({l2lib.STAGING_HOST: lambda count, answers=answers: answers[min(count, len(answers)) - 1]})
        mapping = {(l2lib.PRIVATE_IP, 443): ("127.0.0.1", self.stub_a.port)}
        for answer in answers:
            for address in answer:
                if address != l2lib.PRIVATE_IP:
                    mapping[(address, 443)] = ("127.0.0.1", self.stub_b.port)
        transport = l2lib.redirect_transport(mapping, ca_file=self.tls.ca)
        fx = probe_testlib.Fixture(env="staging_private")
        try:
            fx.deps = fx.deps.replace(resolver=resolver, transport=transport)
            fx.home.deps = fx.deps
            prepared, code, envelope, _nonce = fx.prepare_and_run()
            self.assertTrue(prepared["data"].get("prepared"), prepared.get("display"))
            self.assertEqual(code, 0, envelope.get("display"))
            return envelope, fx.results(), transport
        finally:
            fx.close()

    def test_ac06_resolved_out_of_scope_zero(self):
        for row in rows_of("staging"):
            with self.subTest(id=row["id"], note=row["note"]):
                self.stub_a.clear()
                self.stub_b.clear()
                envelope, results, transport = self.run_row(row)
                expect = row["expect"]
                self.assertEqual(self.stub_b.count(), expect["b"])
                self.assertEqual(self.stub_a.count(), expect["a"])
                # 接続したのは判定した範囲内のアドレスだけ（解決し直さない）
                self.assertEqual(sorted(set(transport.redirect.connects)) if transport.redirect.connects else [],
                                 [(l2lib.PRIVATE_IP, 443)] if expect["a"] else [])
                skips = dict((item["plan_item_id"], item["code"]) for item in results["items"] if item["skip"] == "destination")
                self.assertEqual(skips, expect["skips"])
                self.assertEqual(envelope["data"]["sent"], expect["a"])


if __name__ == "__main__":
    unittest.main()
