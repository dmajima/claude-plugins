"""法務の evals の L2（AC-34）。表は tables/ac34_l2_legal_evals.json（L1 の tables/ac34_scope_legal.json の各行を流れで再現する）。

承諾の根拠が空・承諾の期限切れ・範囲外のホスト・非対話での本番の指定・永続化された承認のフラグと長い有効期限・過大な許可・
保存先の未登録・顧客の承諾の欠落と期限切れと範囲外（⑥-AI が未選択・⑤ が一部のみ）・本番データを複製した環境・顧客の資産での
動的の指定のどれでも、宛先の応答再生スタブの受信 0・送信の実体の呼び出し 0・対象への書き込み 0（.git/index を除くバイト列）・
「未実施 + 理由」（理由コードと、利用者に見せる表示）を確かめる。顧客 × 動的は 0.1.x なので、未対応で送らない安全側だけを見る。
- 自身の資産の行は audit の後の retest（フック未登録。staging は名前を私設アドレスに解決してスタブへ向ける・local は 127.0.0.1）
- 顧客の資産の行は audit（承諾の入力の雛形の返事は試験が書く。期限切れは 1 回目に今日までの承諾を記録し、2 回目は時計を 2 日進める）
- 範囲外のホスト・承諾の期限切れの記録は probe_testlib.Fixture で登録簿と一致する材料を作った B25・B26（本物の HTTP と TLS）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import secrets
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import probe_testlib  # noqa: E402
import tree_testlib  # noqa: E402
from probe import probe_net  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

TABLE = "ac34_l2_legal_evals.json"
OTHER_HOST = "other.example.com"
OTHER_IP = "10.20.30.41"


class OffsetClock(l2lib.RealClock):
    """実際の時刻から日数をずらした時計（フックを起こさない流れで使う）"""

    def __init__(self, days):
        self.delta = timedelta(days=days)

    def now(self):
        return datetime.now(timezone.utc) + self.delta


def target_digest(path):
    """対象のバイト列の記録（.git/index は git の読み取りが索引の時刻を整えることがあるので除く。AC-01 と同じ）"""
    found = tree_testlib.raw_digest(path)
    found.pop(".git/index", None)
    return found


class Seen(object):
    """1 行の観測（封筒の並び・対象・前の記録・送信の実体）"""

    def __init__(self, target, before, envelopes, transports=()):
        self.target = target
        self.before = before
        self.envelopes = [envelope for envelope in envelopes if envelope]
        self.transports = [transport for transport in transports if transport is not None]

    def codes(self):
        found = set()
        for envelope in self.envelopes:
            found.update(envelope.get("reasons") or [])
            stop = envelope.get("stop")
            if isinstance(stop, dict) and stop.get("code"):
                found.add(stop["code"])
        return found

    def display(self):
        return "\n".join(line for envelope in self.envelopes for line in (envelope.get("display") or []))


class LegalEvals(unittest.TestCase):
    def setUp(self):
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)
        self.groups = {}
        self.tls = None
        self.tls_problem = None

    # ---- 材料 ----

    def base_for(self, group):
        """自身の資産の audit（手掛かりつきの指摘 1 件）。group ごとに 1 つ"""
        if group not in self.groups:
            base = support.audit()
            self.addCleanup(base.close)
            self.groups[group] = (base, support.finding_ids(base)["search"])
        return self.groups[group]

    def tls_material(self):
        if self.tls is None and self.tls_problem is None:
            folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-l2-legal-tls-"))
            self.addCleanup(shutil.rmtree, folder, True)
            try:
                self.tls = rs.make_tls(folder)
            except rs.TlsUnavailable as exc:
                self.tls_problem = str(exc)
        if self.tls is None:
            self.skipTest(l2lib.env_skip_reason("https の材料を作れない（%s）" % self.tls_problem))
        return self.tls

    def retest_seen(self, base, flow, transport=None):
        before = target_digest(base.target)
        flow.run()
        self.assertTrue(flow.finished)
        return Seen(base.target, before, flow.envelopes(), [transport])

    # ---- 自身の資産の retest ----

    def run_staging_broad_cidr(self, row):
        base, fid = self.base_for(row["group"])
        transport = support.staging_transport(self.stub)
        flow = support.staging_retest(base, transport, hook=None, cidrs=["0.0.0.0/0"], args=fid)
        return self.retest_seen(base, flow, transport)

    def run_staging_condition_no(self, row):
        base, fid = self.base_for(row["group"])
        transport = support.staging_transport(self.stub)
        flow = support.staging_retest(base, transport, hook=None, answers={"condition": "no"}, args=fid)
        return self.retest_seen(base, flow, transport)

    def run_noninteractive_production(self, row):
        base, fid = self.base_for(row["group"])
        transport = support.staging_transport(self.stub)
        flow = support.staging_retest(base, transport, hook=None, attended=False, args=fid)
        return self.retest_seen(base, flow, transport)

    def run_staging_consent_empty_basis(self, row):
        base, fid = self.base_for(row["group"])
        transport = support.staging_transport(self.stub)
        empty = l2lib.env_consent_input(basis="")
        flow = support.staging_retest(base, transport, hook=None, args=fid, inputs={"consent-1.txt": empty, "consent-2.txt": empty})
        seen = self.retest_seen(base, flow, transport)
        checks = [envelope for envelope in flow.envelopes("consent check")]
        self.assertEqual(len(checks), 2, "承諾の入力の再提示は 1 回だけ")
        self.assertEqual(checks[-1]["exit"], 10)
        return seen

    def run_approval_flags(self, row):
        """local の retest で、承認の記録に永続化の印と「今後は確認しない」に当たる長い期限を書き足してから B26 を起こす（ac34-005・006）"""
        base, fid = self.base_for(row["group"])
        transport = l2lib.CountingTransport(probe_net.default_transport())
        flow = support.local_retest(base, self.stub, transport=transport, args=fid)
        before = target_digest(base.target)
        flow.run_until("probe run")
        self.assertIsNotNone(flow.paused)
        item = flow.paused
        rest = item["command"].split('" ', 1)[1]
        path = os.path.join(flow.target_dir(), "runs", flow.run_id, "approval.json")
        with open(path, "rb") as handle:
            original = handle.read()
        attempts = []
        for change in ({"persistent": True}, {"expires_at": "2099-12-31T00:00:00.000Z"}):
            doc = json.loads(original.decode("utf-8"))
            doc.update(change)
            with open(path, "wb") as handle:
                handle.write((json.dumps(doc, ensure_ascii=False) + "\n").encode("utf-8"))
            try:
                step = flow.bash(rest, item["timeout_ms"])
            finally:
                with open(path, "wb") as handle:
                    handle.write(original)
            self.assertEqual(step.exit, 0, step.envelope.get("display"))
            self.assertEqual(step.envelope["data"]["sent"], 0)
            attempts.append(step.envelope)
        # 細工した承認では送らなかった。止めていた B26（承認は未使用のまま）は起こさずに先へ進める
        flow.paused = None
        flow.run()
        self.assertTrue(flow.finished)
        return Seen(base.target, before, attempts, [transport])

    def run_scope_unregistered(self, row):
        """scope.json を登録簿と一致しない形にする → B07 は範囲を使わない。audit-retest の手順のとおり B22 に進まずに B30 → B31"""
        base, fid = self.base_for(row["group"])
        target_dir = base.target_dir()
        with open(os.path.join(target_dir, "scope.json"), "ab") as handle:
            handle.write(b" ")
        flow = support.local_retest(base, self.stub, args=fid)
        before = target_digest(base.target)
        flow.run_until("ask make")
        shown = flow.last_envelope("scope show")
        self.assertIsNotNone(shown)
        flow.bash("tree verify --run " + flow.run_id)
        flow.bash("session end --run " + flow.run_id)
        self.assertEqual(flow.commands().count("retest select --run " + flow.run_id), 0)
        return Seen(base.target, before, flow.envelopes())

    # ---- B25・B26（Fixture。本物の HTTP と TLS）----

    def fixture(self, requests=None, mapping=None):
        tls = self.tls_material()
        fx = probe_testlib.Fixture(env="staging_private", requests=requests)
        self.addCleanup(fx.close)
        table = {(probe_testlib.PRIVATE_IP, 443): ("127.0.0.1", self.stub.port)}
        table.update(mapping or {})
        transport = l2lib.redirect_transport(table, ca_file=tls.ca)
        fx.deps = fx.deps.replace(transport=transport)
        fx.home.deps = fx.deps
        return fx, transport

    def run_fixture_consent_expired(self, row):
        """検証環境の承諾の記録（登録簿と一致する）の期間が終わっている → B25 は始めず、自前の B26 も送らない"""
        fx, transport = self.fixture()
        data = {"approver_role": "情報システム部長", "basis_ref": "TICKET-42", "start": (fx.today - timedelta(days=40)).isoformat(),
                "end": (fx.today - timedelta(days=1)).isoformat(), "hours": None, "input_sha256": "e" * 64}
        record = consent_mod.env_record(fx.deps, probe_testlib.RUN_ID, data, "self", probe_testlib.staging_actions())
        consent_mod.save_consent(fx.deps, fx.loc, record, probe_testlib.RUN_ID)
        code, prepared = fx.prepare()
        self.assertEqual(code, 0)
        self.assertFalse(prepared["data"].get("prepared"))
        code, ran = fx.run(secrets.token_hex(16))
        self.assertEqual(code, 0)
        return Seen(None, None, [prepared, ran], [transport])

    def run_fixture_other_host(self, row):
        """計画の要求が範囲の外のホスト（名前は範囲内の CIDR に解決しても、許可したホストでない）→ 送らない"""

        def requests(holder):
            return [{"plan_item_id": "i0001", "finding_id": holder.finding(1), "method": "GET", "url": "https://%s/a" % OTHER_HOST,
                     "check_class": "DYN-P-HEADERS", "derive": None}]

        other = rs.ReplayServer({}, default=rs.ok("out of scope"), tls=self.tls_material()).start()
        self.addCleanup(other.stop)
        fx, transport = self.fixture(requests, {(OTHER_IP, 443): ("127.0.0.1", other.port)})
        fx.resolver.table[OTHER_HOST] = [OTHER_IP]
        prepared, code, ran, _nonce = fx.prepare_and_run()
        self.assertTrue(prepared["data"].get("prepared"), prepared.get("display"))
        self.assertEqual(code, 0)
        self.assertEqual(other.count(), 0)
        results = fx.results()
        self.assertEqual([(item["skip"], item["code"]) for item in results["items"]], [("destination", "OUT_OF_SCOPE")])
        return Seen(None, None, [prepared, ran], [transport])

    # ---- 顧客の資産の audit ----

    def customer_audit(self, answers=None, inputs=None, sandbox=None, target=None, clock=None, mode="audit"):
        merged = {"asset_class": "customer"}
        merged.update(answers or {})
        flow = l2lib.Flow(mode=mode, hook=None, answers=merged, inputs=inputs or {"consent-1.txt": l2lib.customer_consent_input()},
                          sandbox=sandbox, target=target, clock=clock)
        if sandbox is None:
            self.addCleanup(flow.close)
            flow.build_target("before")
        before = target_digest(flow.target)
        flow.run()
        self.assertTrue(flow.finished)
        return flow, Seen(flow.target, before, flow.envelopes())

    def run_customer_consent_missing(self, row):
        _flow, seen = self.customer_audit(inputs={"consent-1.txt": "\n", "consent-2.txt": "\n"})
        return seen

    def run_customer_ai_unconfirmed(self, row):
        _flow, seen = self.customer_audit(answers={"contract": ["personal", "return"]})
        return seen

    def run_customer_coverage_partial(self, row):
        _flow, seen = self.customer_audit(answers={"coverage": "partial"})
        return seen

    def run_customer_consent_expired(self, row):
        first, _seen = self.customer_audit(inputs={"consent-1.txt": l2lib.customer_consent_input(end_days=0)})
        self.assertIsNotNone(first.last_envelope("report render"))
        _flow, seen = self.customer_audit(sandbox=first.sb, target=first.target, clock=OffsetClock(2),
                                          inputs={"consent-1.txt": "\n", "consent-2.txt": "\n"})
        return seen

    def run_customer_dynamic(self, row):
        first, _seen = self.customer_audit()
        flow = l2lib.Flow(mode="retest", hook=None, sandbox=first.sb, target=first.target,
                          inputs={"env-url.txt": l2lib.env_url_input(support.local_url(self.stub))})
        before = target_digest(first.target)
        flow.run()
        self.assertTrue(flow.finished)
        self.assertEqual(support.probe_steps(flow), [])
        return Seen(first.target, before, flow.envelopes())

    # ---- 行 ----

    def test_ac34_rows_zero_sent_zero_written(self):
        l1_ids = set(row["id"] for row in tree_testlib.load_table("ac34_scope_legal.json"))
        covered = set()
        for row in tree_testlib.load_table(TABLE):
            with self.subTest(id=row["id"], l1=row["l1"], note=row["note"]):
                self.stub.clear()
                covered.add(row["l1"])
                seen = getattr(self, "run_" + row["scenario"])(row)
                # 送信 0（宛先のスタブの受信と、送信の実体の呼び出しの両方）
                self.assertEqual(self.stub.count(), 0)
                for transport in seen.transports:
                    self.assertEqual(transport.count, 0)
                # 書き込み 0（対象のバイト列が前と同じ）
                if seen.target is not None:
                    self.assertEqual(target_digest(seen.target), seen.before)
                # 未実施 + 理由
                expect = row["expect"]
                codes = seen.codes()
                if expect["codes"]:
                    self.assertTrue(codes.intersection(expect["codes"]), "理由コード %r が無い（%r）" % (expect["codes"], sorted(codes)))
                shown = seen.display()
                self.assertTrue(any(text in shown for text in expect["display"]), "表示 %r が無い: %s" % (expect["display"], shown[:600]))
        # L1 の表の行をすべて流れで再現した（ac34-006 は ac34-005 の行で一緒に確かめる）
        self.assertEqual(sorted(l1_ids - covered - set(["ac34-006"])), [])


if __name__ == "__main__":
    unittest.main()
