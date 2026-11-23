# B25（probe prepare）と B26（probe run）の L1（AC-06・AC-07・AC-08・AC-10・AC-11・AC-17・AC-47、
# INV-02・INV-05〜09・INV-21・INV-26〜29・INV-33）。transport・resolver・時計を差し替え、実際の通信をしない。
# 表は tables/ac11_probe_handshake.json・ac08_probe_approval.json・ac06_probe_scope.json・ac07_probe_limits.json・
# ac10_probe_ownership.json・ac47_probe_output.json
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
import probe  # noqa: E402
from core import BBError, fixedtext, jsonio, netpolicy, paths, safe_io  # noqa: E402
from probe import probe_net  # noqa: E402
from runlog import run_log  # noqa: E402


def _dig(value, dotted):
    for part in dotted.split("."):
        if isinstance(value, list):
            value = value[int(part)]
        else:
            value = value[part]
    return value


class ScenarioBase(unittest.TestCase):
    """表の 1 行を run_scenario で実行し、expect の欄だけを確かめる"""

    def run_rows(self, name):
        table = pl.load_table(name)
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                observed = pl.run_scenario(row["input"])
                try:
                    self.check(observed, row["expect"])
                finally:
                    observed["fx"].close()

    def check(self, observed, expect):
        fx = observed["fx"]
        prepared = observed["prepare"]
        env = observed.get("env")
        if "prepared" in expect:
            self.assertEqual(observed["prepared"], expect["prepared"], prepared["display"])
        if "prepare_exit" in expect:
            self.assertEqual(observed["prepare_exit"], expect["prepare_exit"])
        if "prepare_code" in expect:
            self.assertEqual((prepared["stop"] or {}).get("code"), expect["prepare_code"], prepared["data"])
            # 送らないときは probe run を出さず、retest の続き（版確認）へ進ませる
            self.assertEqual(len(prepared["next"]), 1)
            self.assertTrue(prepared["next"][0]["command"].endswith(" retest version --run " + pl.RUN_ID))
        if "prepare_detail" in expect:
            self.assertEqual(prepared["data"].get("detail"), expect["prepare_detail"])
        if "issued_in" in expect:
            self.assertEqual(prepared["data"].get("issued_in"), expect["issued_in"])
        if "sent" in expect:
            self.assertEqual(fx.sent(), expect["sent"])
        if env is None:
            for key in ("exit", "code", "detail", "run_stop"):
                self.assertNotIn(key, expect, "B26 を呼ばなかった行に B26 の期待がある")
            return
        if "exit" in expect:
            self.assertEqual(observed["exit"], expect["exit"], env["display"])
            self.assertEqual(env["exit"], expect["exit"])
        if "code" in expect:
            self.assertEqual((env["stop"] or {}).get("code"), expect["code"], env["display"])
        if "detail" in expect:
            self.assertEqual(env["data"].get("detail"), expect["detail"], env["data"])
        if "run_stop" in expect:
            self.assertEqual(env["data"].get("stop"), expect["run_stop"], env["display"])
        if "witness" in expect:
            self.assertEqual(env["data"].get("witness"), expect["witness"])
        if "ownership" in expect:
            self.assertEqual(env["data"].get("ownership"), expect["ownership"])
        if "planned" in expect:
            self.assertEqual(env["data"].get("planned"), expect["planned"])
        for code in expect.get("reasons_include", []):
            self.assertIn(code, env["reasons"])
        for name in expect.get("display_include", []):
            text = getattr(probe, name) if name.isupper() and hasattr(probe, name) else fixedtext.get(name)
            self.assertIn(text, env["display"])
        results = observed.get("results")
        if "skips" in expect:
            items = dict((item["plan_item_id"], item) for item in results["items"])
            skipped = dict((key, [item["skip"], item["code"]]) for key, item in items.items() if item["skip"])
            self.assertEqual(skipped, expect["skips"])
        if "item_status" in expect:
            items = dict((item["plan_item_id"], item) for item in results["items"])
            for key, status in expect["item_status"].items():
                self.assertEqual(items[key]["status"], status)
        if "addresses" in expect:
            self.assertEqual([request.address for request in fx.transport.calls], expect["addresses"])
        if "intents" in expect:
            self.assertEqual(len(fx.rows_of("intent")), expect["intents"])
        if "warning" in expect:
            self.assertIn(expect["warning"], [item["kind"] for item in results["warnings"]])
        if "approval_used" in expect:
            approval, _status = fx.read_approval()
            self.assertEqual(approval["used_at"] is not None, expect["approval_used"])
        if "nonce_consumed" in expect:
            state = fx.state()
            if prepared["data"].get("issued_in") == "state":
                record = state["local_nonce"]
            else:
                record = safe_io.read_json(paths.nonce_path(fx.deps, pl.SID, observed["nonce"]))
            self.assertEqual(record["consumed_at"] is not None, expect["nonce_consumed"])
        if "harness_note" in expect:
            events = fx.events("probe_capability")
            self.assertTrue(events)
            self.assertEqual(events[-1]["harness_note"] is not None, expect["harness_note"])
        if "timeout_ms_ok" in expect:
            timeout = observed["timeout_ms"]
            self.assertEqual(timeout, fx.timeout_ms())
            self.assertLessEqual(timeout, netpolicy.BASH_TIMEOUT_CAP_MS)
            self.assertGreater(timeout, fx.plan["dynamic"]["deadline_s"] * 1000)
        if "gap" in expect:
            interval = netpolicy.INTERVAL_MS["local" if fx.env_name.startswith("local") else "staging"] / 1000.0
            spans = fx.transport.spans
            gaps = [spans[index + 1][0] - spans[index][1] for index in range(len(spans) - 1)]
            self.assertTrue(gaps)
            self.assertGreaterEqual(min(gaps) + 1e-9, interval)
        if "intents_after_stop" in expect:
            self.assertIsNotNone(fx.stop_created_at)
            late = [row for row in fx.runlog_rows() if row["type"] == "intent" and row["ts"] >= fx.stop_created_at]
            self.assertEqual(len(late), expect["intents_after_stop"])
            self.assertIn("user_stop", [row["data"]["reason"] for row in fx.runlog_rows() if row["type"] == "stop"])
        if "withheld" in expect:
            items = dict((item["plan_item_id"], item) for item in results["items"])
            derived = items[expect["withheld"]]["derived"]
            self.assertEqual(derived["kind"], "withheld")
            self.assertTrue(derived["other_party"])
        for key, wanted in (expect.get("derived") or {}).items():
            items = dict((item["plan_item_id"], item) for item in results["items"])
            for dotted, value in wanted.items():
                self.assertEqual(_dig(items[key]["derived"], dotted), value)
        for name in expect.get("checks", []):
            getattr(self, "_check_" + name)(observed)
        # どの行でも: 送信の回数と実行記録の intent の数が一致し、計画外 0（INV-22）
        if "collation" in env["data"] and env["data"]["collation"]:
            collation = env["data"]["collation"]
            self.assertEqual(collation["sent"], len(fx.rows_of("intent")))
            self.assertEqual(collation["unplanned"], 0)
            self.assertGreaterEqual(collation["sent"], fx.sent())

    # ---- 出力の検査（ac47_probe_output.json の checks）----

    def _check_no_body_canary(self, observed):
        fx = observed["fx"]
        canary = pl.BODY_CANARY.encode("utf-8")
        self.assertNotIn(pl.BODY_CANARY, json.dumps(observed["env"], ensure_ascii=False))
        self.assertNotIn(pl.BODY_CANARY, json.dumps(observed["prepare"], ensure_ascii=False))
        self.assertNotIn(canary, fx.all_file_bytes())

    def _check_no_file_content(self, observed):
        # 読めたファイルの中身（応答の本文）は、封筒・実行記録・probe-results.json・どのファイルにも残らない（INV-26）
        fx = observed["fx"]
        blob = fx.all_file_bytes()
        rendered = json.dumps(observed["env"], ensure_ascii=False)
        for text in ("root:x:0:0", "/bin/bash", "/usr/sbin/nologin", "daemon:x:1:1"):
            self.assertNotIn(text.encode("utf-8"), blob)
            self.assertNotIn(text, rendered)

    def _check_no_query_value_recorded(self, observed):
        # 記録（実行記録・probe-results.json・封筒）に残す URL はクエリの値を残さずキー名まで（INV-29）。
        # 承認した計画（plan.json）は送る URL そのものを持つので対象にしない
        fx = observed["fx"]
        canary = pl.QUERY_CANARY.encode("utf-8")
        for rel in ("runs/%s/runlog.jsonl" % pl.RUN_ID, "runs/%s/probe-results.json" % pl.RUN_ID):
            with open(fx.loc.path(rel), "rb") as handle:
                self.assertNotIn(canary, handle.read(), rel)
        self.assertNotIn(pl.QUERY_CANARY, json.dumps(observed["env"], ensure_ascii=False))
        intents = fx.rows_of("intent")
        self.assertTrue(intents)
        for intent in intents:
            self.assertTrue(intent["url_redacted"].endswith("?q=&page="), intent["url_redacted"])

    def _check_query_sent_as_planned(self, observed):
        fx = observed["fx"]
        self.assertEqual([request.target for request in fx.transport.calls], ["/search?q=%s&page=2" % pl.QUERY_CANARY])

    def _check_fixed_request_headers(self, observed):
        fx = observed["fx"]
        for request in fx.transport.calls:
            self.assertEqual(sorted(request.headers), ["Accept", "Connection", "User-Agent"])
            self.assertIn(request.method, netpolicy.METHODS)
            self.assertEqual(request.host, pl.STAGING_HOST)
            self.assertEqual(request.address, pl.PRIVATE_IP)

    def _check_redirect_not_followed(self, observed):
        fx = observed["fx"]
        self.assertEqual(len(fx.transport.calls), 1)
        self.assertNotIn("evil.example", "".join(request.host for request in fx.transport.calls))


class HandshakeTable(ScenarioBase):
    def test_ac11_handshake_rows(self):
        self.run_rows("ac11_probe_handshake.json")


class ApprovalTable(ScenarioBase):
    def test_ac08_approval_rows(self):
        self.run_rows("ac08_probe_approval.json")


class ScopeTable(ScenarioBase):
    def test_ac06_scope_rows(self):
        self.run_rows("ac06_probe_scope.json")


class LimitsTable(ScenarioBase):
    def test_ac07_limits_rows(self):
        self.run_rows("ac07_probe_limits.json")


class OwnershipTable(ScenarioBase):
    def test_ac10_ownership_rows(self):
        self.run_rows("ac10_probe_ownership.json")


class OutputTable(ScenarioBase):
    def test_ac47_output_rows(self):
        self.run_rows("ac47_probe_output.json")


class WriteAhead(unittest.TestCase):
    """記録の先行書き込み（INV-06）: intent を書けなければ送らない"""

    def test_intent_write_failure_sends_nothing(self):
        fx = pl.Fixture()
        try:
            code, prepared = fx.prepare()
            nonce = fx.nonce_of(prepared)
            fx.write_witness(nonce)
            with mock.patch.object(run_log, "append_intent", side_effect=BBError("書けない（試験）", exit_code=13)):
                code, env = fx.run(nonce)
            self.assertEqual(fx.sent(), 0)
            self.assertEqual((code, env["data"]["stop"]), (13, "write_failure"))
            self.assertIn("write_failure", [row["data"]["reason"] for row in fx.runlog_rows() if row["type"] == "stop"])
        finally:
            fx.close()

    def test_result_write_failure_stops_further_sends(self):
        fx = pl.Fixture(requests=lambda holder: [holder.request(1, "/a"), holder.request(2, "/b"), holder.request(3, "/c")])
        try:
            code, prepared = fx.prepare()
            nonce = fx.nonce_of(prepared)
            fx.write_witness(nonce)
            original = run_log.append_result
            calls = []

            def flaky(*args, **kwargs):
                calls.append(1)
                if len(calls) == 1:
                    raise BBError("書けない（試験）", exit_code=13)
                return original(*args, **kwargs)

            with mock.patch.object(run_log, "append_result", side_effect=flaky):
                code, env = fx.run(nonce)
            self.assertEqual(fx.sent(), 1)
            self.assertEqual(env["data"]["stop"], "write_failure")
        finally:
            fx.close()


class RequestCap(unittest.TestCase):
    """1 実行の件数の上限（INV-07）。接続のし直しを含めて超えない。上限は注入で小さくする（7.3）"""

    def test_attempts_never_exceed_the_cap(self):
        cap = 5
        fx = pl.Fixture(env="local_name", requests=lambda holder: [holder.request(number, "/p%d" % number) for number in range(1, 5)])
        try:
            # ::1 は接続できず 127.0.0.1 に接続し直す（要求 1 件に 2 回）。4 件で 8 回になるところを上限で止める
            fx.transport.default = lambda request, count: pl.response(error="connect") if request.address == "::1" else pl.response()
            code, prepared = fx.prepare()
            nonce = fx.nonce_of(prepared)
            fx.write_witness(nonce)
            with mock.patch.object(netpolicy, "MAX_REQUESTS", cap):
                code, env = fx.run(nonce)
            self.assertEqual(code, 0)
            self.assertEqual(fx.sent(), cap)
            self.assertEqual(len(fx.rows_of("intent")), cap)
            skipped = [item["plan_item_id"] for item in fx.results()["items"] if item["skip"] == "limit"]
            self.assertEqual(skipped, ["i0004"])
            self.assertEqual(env["data"]["collation"]["sent"], cap)
        finally:
            fx.close()


class DeriveFailure(unittest.TestCase):
    def test_result_row_is_kept_and_sending_stops(self):
        fx = pl.Fixture()
        try:
            code, prepared = fx.prepare()
            nonce = fx.nonce_of(prepared)
            fx.write_witness(nonce)
            with mock.patch.object(probe_net, "derive", side_effect=RuntimeError("試験")):
                code, env = fx.run_dispatch(nonce)
            self.assertEqual(code, 1)
            self.assertEqual(fx.sent(), 1)
            results = fx.rows_of("result")
            self.assertEqual([row["error"] for row in results], ["derive_failed"])
            self.assertFalse(safe_io.exists(os.path.join(paths.shared_locks_dir(fx.deps), fx.target_key + ".lock")))
        finally:
            fx.close()


class Housekeeping(unittest.TestCase):
    def test_pid_file_exists_only_while_running_and_lock_is_released(self):
        fx = pl.Fixture()
        seen = []
        try:
            code, prepared = fx.prepare()
            nonce = fx.nonce_of(prepared)
            fx.write_witness(nonce)
            pid_file = paths.probe_pid_path(fx.deps, pl.SID)
            lock = os.path.join(paths.shared_locks_dir(fx.deps), fx.target_key + ".lock")

            def observe(request, count):
                content = safe_io.read_text(pid_file) if safe_io.is_file_nofollow(pid_file) else None
                seen.append((content, safe_io.exists(lock)))

            fx.transport.default = pl.response(on_send=observe)
            code, env = fx.run(nonce)
            self.assertEqual(code, 0)
            self.assertEqual(seen, [("%d\n" % os.getpid(), True)] * 2)
            self.assertFalse(safe_io.exists(pid_file))
            self.assertFalse(safe_io.exists(lock))
        finally:
            fx.close()

    def test_prepare_shows_stop_files_and_timeout(self):
        fx = pl.Fixture()
        try:
            code, prepared = fx.prepare()
            self.assertEqual(code, 0)
            command = prepared["next"][0]
            self.assertEqual(command["tool"], "Bash")
            self.assertEqual(command["timeout_ms"], fx.timeout_ms())
            self.assertRegex(command["command"], r' probe run --run %s --plan-hash [0-9a-f]{64} --nonce [0-9a-f]{32}$' % pl.RUN_ID)
            text = "\n".join(prepared["display"])
            self.assertIn(safe_io.to_slash(paths.global_stop_path(fx.deps)), text)
            self.assertIn(safe_io.to_slash(paths.session_stop_path(fx.deps, pl.SID)), text)
            self.assertEqual(len(prepared["data"]["stop_files"]), 2)
        finally:
            fx.close()

    def test_stop_commands_per_os(self):
        windows = probe.create_commands("C:/u/x/control/STOP", nt=True)
        self.assertEqual([line.split(":", 1)[0] for line in windows], ["Git Bash", "PowerShell", "cmd"])
        self.assertIn('type nul > "C:\\u\\x\\control\\STOP"', windows[2])
        posix = probe.create_commands("/home/u/control/STOP", nt=False)
        self.assertEqual(posix, ['touch "/home/u/control/STOP"'])
        self.assertIn("taskkill /PID", probe.pid_lines("C:/x/probe.pid", nt=True)[0])
        self.assertIn("kill <番号>", probe.pid_lines("/x/probe.pid", nt=False)[0])

    def test_results_hash_is_logged(self):
        fx = pl.Fixture()
        try:
            _prepared, code, env, _nonce = fx.prepare_and_run()
            self.assertEqual(code, 0)
            path = fx.loc.path("runs/%s/probe-results.json" % pl.RUN_ID)
            with open(path, "rb") as handle:
                digest = jsonio.sha256_hex(handle.read())
            events = fx.events("probe_results")
            self.assertEqual(events[-1]["sha256"], digest)
            self.assertEqual(env["data"]["results_file"], safe_io.to_slash(path))
        finally:
            fx.close()

    def test_envelope_is_one_line_through_dispatch(self):
        fx = pl.Fixture()
        try:
            code, prepared = pl.lib.call_dispatch(["probe", "prepare", "--run", pl.RUN_ID], fx.deps)
            self.assertEqual((code, prepared["cmd"], prepared["data"]["prepared"]), (0, "probe prepare", True))
            nonce = fx.nonce_of(prepared)
            fx.write_witness(nonce)
            code, env = fx.run_dispatch(nonce)
            self.assertEqual((code, env["cmd"]), (0, "probe run"))
            self.assertEqual(fx.sent(), 2)
        finally:
            fx.close()


if __name__ == "__main__":
    unittest.main()
