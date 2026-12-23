"""L2 の土台（tests/l2lib.py・tests/stubs・tests/fixtures）の自己試験（AC-39 の selftest の土台。AC-01・AC-16 の部品）。

応答再生スタブ・TLS の材料・接続先の付け替え・スナップショット・4 版の fixture・実行時のカナリアと全出力の収集・流れ（本物のフックを
通した audit 一式）が、L2 の試験の前提どおりに働くことを確かめる。外部に通信しない（127.0.0.1 のスタブだけ）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from core import envpolicy, paths, safe_io  # noqa: E402
from entry import dispatch  # noqa: E402
from fixtures import build_repos  # noqa: E402
from report import mask  # noqa: E402
from stubs import replay_server as rs  # noqa: E402
from stubs import snapshot_fetch  # noqa: E402


def _temp(test, prefix):
    folder = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    test.addCleanup(shutil.rmtree, folder, True)
    return folder


def _get(port, path, method="GET", body=None, headers=None, timeout=5):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, dict((name.lower(), value) for name, value in response.getheaders()), response.read()
    finally:
        conn.close()


class ReplayStub(unittest.TestCase):
    def test_ac39_routes_and_record(self):
        seen = []
        log = os.path.join(_temp(self, "bb-l2h-log-"), "recv.jsonl")
        stub = rs.ReplayServer(
            {
                "/a": rs.ok("hello", headers=[("X-Test", "1")]),
                "/seq": [rs.status(500), rs.ok("two")],
                "/slow": rs.slow(0.3, "late"),
                "/r": rs.reset(),
                "/edge": rs.blocked(),
                "/limit": rs.too_many(7),
                "/go": rs.redirect("https://elsewhere.example/"),
                "/fn": lambda record: rs.ok("query=" + record["query"]),
            },
            on_request=seen.append,
            log_path=log,
        ).start()
        self.addCleanup(stub.stop)
        self.assertEqual(stub.origin, "http://127.0.0.1:%d" % stub.port)
        status, headers, body = _get(stub.port, "/a")
        self.assertEqual((status, headers["x-test"], body), (200, "1", b"hello"))
        self.assertEqual(_get(stub.port, "/a", "HEAD")[2], b"")
        self.assertEqual(_get(stub.port, "/none")[0], 404)
        self.assertEqual([_get(stub.port, "/seq")[0] for _ in range(3)], [500, 200, 200])
        started = time.monotonic()
        self.assertEqual(_get(stub.port, "/slow")[2], b"late")
        self.assertGreaterEqual(time.monotonic() - started, 0.25)
        with self.assertRaises((http.client.HTTPException, ConnectionError, OSError)):
            _get(stub.port, "/r")
        status, headers, _body = _get(stub.port, "/edge")
        self.assertEqual(status, 403)
        self.assertIn("cf-ray", headers)
        status, headers, _body = _get(stub.port, "/limit")
        self.assertEqual((status, headers["retry-after"]), (429, "7"))
        status, headers, _body = _get(stub.port, "/go")
        self.assertEqual((status, headers["location"]), (302, "https://elsewhere.example/"))
        self.assertEqual(_get(stub.port, "/fn?x=1")[2], b"query=x=1")
        self.assertEqual(_get(stub.port, "/post?q=1", "POST", body=b"abc", headers={"Content-Type": "text/plain"})[0], 404)
        records = stub.requests
        self.assertEqual([record["seq"] for record in records], list(range(1, len(records) + 1)))
        post = [record for record in records if record["method"] == "POST"][0]
        self.assertEqual((post["path"], post["query"], post["body"], post["body_len"]), ("/post", "q=1", b"abc", 3))
        self.assertEqual(stub.count("/seq"), 3)
        self.assertEqual(stub.count(method="HEAD"), 1)
        self.assertEqual(len(seen), len(records))
        with open(log, "r", encoding="utf-8") as handle:
            logged = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(logged), len(records))
        self.assertNotIn("body", logged[0])
        self.assertTrue(stub.wait_for(len(records), timeout=0.1))
        self.assertFalse(stub.wait_for(len(records) + 1, timeout=0.1))
        # 止めると遅い応答の待ちを打ち切る（試験が終わらない形にしない）
        stub.set_route("/long", rs.slow(30))
        outcome = []

        def call():
            try:
                outcome.append(_get(stub.port, "/long", timeout=40)[0])
            except Exception as exc:
                outcome.append(exc.__class__.__name__)

        thread = threading.Thread(target=call)
        thread.start()
        self.assertTrue(stub.wait_for(len(records) + 1, timeout=5))
        started = time.monotonic()
        stub.stop()
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertLess(time.monotonic() - started, 10)

    def test_ac39_tls_material(self):
        try:
            tls = rs.make_tls(_temp(self, "bb-l2h-tls-"))
        except rs.TlsUnavailable as exc:
            self.skipTest(l2lib.env_skip_reason("https の材料を作れない（%s）" % exc))
        stub = rs.ReplayServer({"/": rs.ok("secure")}, tls=tls).start()
        self.addCleanup(stub.stop)
        self.assertEqual(stub.scheme, "https")
        # probe の送信の実体（http.client・ssl・元の名前での検証）を、付け替えの表でスタブへ向ける
        from probe import probe_net

        transport = l2lib.redirect_transport(l2lib.stub_route(stub), ca_file=tls.ca)
        request = probe_net.Request("GET", "https", l2lib.STAGING_HOST, 443, "/", l2lib.PRIVATE_IP, {"User-Agent": "bb-test"})
        response = transport(request)
        self.assertEqual((response.status, response.body), (200, b"secure"))
        self.assertEqual(transport.count, 1)
        self.assertEqual(transport.redirect.connects, [(l2lib.PRIVATE_IP, 443)])
        self.assertEqual(stub.requests[0]["host"], l2lib.STAGING_HOST)
        self.assertTrue(response.tls is None or isinstance(response.tls, dict))
        # 信頼しない設定（既定の CA）では握手で止まり、要求は届かない
        untrusted = probe_net.default_transport(connector=transport.redirect)
        with self.assertRaises(probe_net.TransportError) as caught:
            untrusted(request)
        self.assertEqual(caught.exception.kind, "tls_verify")
        self.assertEqual(stub.count(), 1)
        deadline = time.monotonic() + 5
        while stub.tls_failures < 1 and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertGreaterEqual(stub.tls_failures, 1)
        # 表に無い宛先には接続しない
        other = probe_net.Request("GET", "https", l2lib.STAGING_HOST, 443, "/", "10.9.9.9", {})
        with self.assertRaises(probe_net.TransportError) as caught:
            transport(other)
        self.assertEqual(caught.exception.kind, "connect")
        self.assertEqual(stub.count(), 1)


class SnapshotFetch(unittest.TestCase):
    def test_ac39_intel_and_refresh(self):
        from intel import intel_net
        from refresh import refresh_net

        version = snapshot_fetch.snapshot_version()
        self.assertEqual((version["format_version"], version["kind"]), ("1", "synthetic"))
        self.assertRegex(version["created"], r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
        self.assertEqual(l2lib.snapshot_version(), version["text"])
        fetch = snapshot_fetch.SnapshotFetch("intel", page_per_query=1)

        def batch(page_token=None):
            query = {"package": {"ecosystem": "PyPI", "name": "bb-fixture-web"}, "version": "1.2.0"}
            if page_token:
                query["page_token"] = page_token
            status, _headers, body = fetch("POST", intel_net.OSV_QUERYBATCH_URL, {}, json.dumps({"queries": [query]}).encode("utf-8"), 10, 1 << 20)
            self.assertEqual(status, 200)
            return json.loads(body.decode("utf-8"))["results"][0]

        first = batch()
        self.assertEqual(([item["id"] for item in first["vulns"]], first["next_page_token"]), (["GHSA-2f3g-4h5j-6m7p"], "p:1"))
        second = batch(first["next_page_token"])
        self.assertEqual([item["id"] for item in second["vulns"]], ["GHSA-3c4f-5g6h-7j8m"])
        self.assertNotIn("next_page_token", second)
        status, _headers, body = fetch("GET", intel_net.OSV_VULN_URL_PREFIX + "GHSA-2f3g-4h5j-6m7p", {}, None, 10, 1 << 20)
        self.assertEqual((status, json.loads(body.decode("utf-8"))["aliases"]), (200, ["CVE-2026-90001"]))
        self.assertEqual(fetch("GET", intel_net.OSV_VULN_URL_PREFIX + "GHSA-zzzz", {}, None, 10, 1 << 20)[0], 404)
        status, _headers, body = fetch("GET", intel_net.KEV_URL, {}, None, 10, 1 << 20)
        self.assertEqual([item["cveID"] for item in json.loads(body.decode("utf-8"))["vulnerabilities"]], ["CVE-2026-90001"])
        status, _headers, body = fetch("GET", intel_net.EPSS_URL + "?cve=CVE-2026-90001,CVE-2099-0001", {}, None, 10, 1 << 20)
        self.assertEqual([row["cve"] for row in json.loads(body.decode("utf-8"))["data"]], ["CVE-2026-90001"])
        self.assertEqual([fetch.count(name) for name in ("querybatch", "vuln", "kev", "epss")], [2, 2, 1, 1])
        # 故障の規則（ページング途中の失敗・遮断・429）
        failing = snapshot_fetch.SnapshotFetch("intel", failures=[
            {"target": "querybatch", "kind": "timeout", "after": 1},
            {"target": "kev", "kind": "blocked"},
            {"target": "epss", "kind": "http_429", "times": 1},
        ])
        body = json.dumps({"queries": []}).encode("utf-8")
        self.assertEqual(failing("POST", intel_net.OSV_QUERYBATCH_URL, {}, body, 10, 1 << 20)[0], 200)
        with self.assertRaises(intel_net.FetchError) as caught:
            failing("POST", intel_net.OSV_QUERYBATCH_URL, {}, body, 10, 1 << 20)
        self.assertEqual(caught.exception.args[0], "timeout")
        status, headers, _body = failing("GET", intel_net.KEV_URL, {}, None, 10, 1 << 20)
        self.assertEqual((status, "cf-ray" in headers), (403, True))
        self.assertEqual(failing("GET", intel_net.EPSS_URL + "?cve=CVE-2026-90001", {}, None, 10, 1 << 20)[0], 429)
        self.assertEqual(failing("GET", intel_net.EPSS_URL + "?cve=CVE-2026-90001", {}, None, 10, 1 << 20)[0], 200)
        with self.assertRaises(ValueError):
            snapshot_fetch.SnapshotFetch("intel", failures=[{"target": "kev", "kind": "no_such_kind"}])
        # 依存の材料（DEPS_FILES）の名前と版は、スナップショットの索引にある
        names = set((item[0], item[1], item[2]) for item in fetch.vulns)
        for line in build_repos.DEPS_FILES["requirements.txt"].splitlines():
            name, _sep, pinned = line.partition("==")
            self.assertIn(("PyPI", name, pinned), names)
        # 点検: robots.txt は 404・記録は変化なしの型・上流のコミットは出典台帳の記録・故障は refresh_net.FetchError
        web = snapshot_fetch.SnapshotFetch("refresh", provenance={"upstreams": [{"url": "https://github.com/example-org/example-repo", "commit": "a" * 40}]})
        self.assertEqual(web("GET", "https://api.osv.dev/robots.txt", {}, None, 10, 1 << 20)[0], 404)
        status, _headers, body = web("GET", "https://api.osv.dev/v1/vulns/MAL-2026-1", {}, None, 10, 1 << 20)
        self.assertEqual((status, json.loads(body.decode("utf-8"))["id"]), (200, "MAL-2026-1"))
        status, _headers, body = web("GET", "https://api.github.com/repos/example-org/example-repo/commits?per_page=1", {}, None, 10, 1 << 20)
        self.assertEqual(json.loads(body.decode("utf-8"))[0]["sha"], "a" * 40)
        self.assertEqual(web.target_of("GET", "https://api.github.com/advisories/GHSA-2f3g-4h5j-6m7p"), "ghsa_record")
        broken = snapshot_fetch.SnapshotFetch("refresh", failures=[{"target": "osv_record", "kind": "connect"}], provenance={})
        with self.assertRaises(refresh_net.FetchError):
            broken("GET", "https://api.osv.dev/v1/vulns/MAL-2026-1", {}, None, 10, 1 << 20)


class FixtureRepos(unittest.TestCase):
    def test_ac01_four_versions(self):
        sb = tree_testlib.Sandbox()
        self.addCleanup(sb.close)
        self.assertIs(tree_testlib.APP_BEFORE, build_repos.APP_BEFORE)
        self.assertEqual(tree_testlib.VERSIONS, ("before", "after", "partial", "moved"))
        expected_app = {"before": build_repos.APP_BEFORE, "after": build_repos.APP_AFTER, "partial": build_repos.APP_PARTIAL, "moved": build_repos.APP_MOVED}
        for name in tree_testlib.VERSIONS:
            with self.subTest(version=name):
                path = tree_testlib.build_version(sb, name)
                with open(os.path.join(path, "app.py"), "r", encoding="utf-8", newline="") as handle:
                    self.assertEqual(handle.read(), expected_app[name])
                commits = sb.git(["rev-list", "--count", "HEAD"], path).stdout.strip()
                self.assertEqual(commits, "1" if name == "before" else "2")
                self.assertEqual(sb.git(["status", "--porcelain", "--untracked-files=all"], path).stdout.strip(), "?? notes.txt")
                with open(os.path.join(path, "README.md"), "rb") as handle:
                    self.assertIn(b"\r\n", handle.read())
                with open(os.path.join(path, "docs", "sjis.txt"), "rb") as handle:
                    self.assertEqual(handle.read().decode("cp932"), "診断の対象（Shift-JIS）\n")
                self.assertTrue(os.path.isdir(os.path.join(path, "empty")))
                self.assertTrue(os.path.isfile(os.path.join(path, "debug.log")))
                self.assertEqual(os.path.isfile(os.path.join(path, "lib", "db.py")), name == "moved")
                walk = tree_testlib.build_version(sb, name, git=False)
                self.assertFalse(os.path.exists(os.path.join(walk, ".git")))
        extra = build_repos.build_version_at(sb.path("with-extra"), "after", git=sb.git, extra=dict(build_repos.DEPS_FILES, **build_repos.WEB_FILES))
        for rel in ("requirements.txt", "web.py"):
            self.assertTrue(os.path.isfile(os.path.join(extra, rel)))
        # demo.sh の prepare の CLI（1 行の JSON・指定の場所に作る）
        dest = sb.path("cli")
        env = envpolicy.child_env()
        done = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join(_TESTS, "fixtures", "build_repos.py"), "--dest", dest, "--versions", "before,moved", "--with-web",
             "--home", sb.path("cli-home")],
            cwd=sb.root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(sorted(report["versions"]), ["before", "moved"])
        for path in report["versions"].values():
            self.assertTrue(os.path.isdir(os.path.join(path, ".git")))
            self.assertTrue(os.path.isfile(os.path.join(path, "web.py")))
            self.assertTrue(safe_io.is_within(safe_io.realpath(path), safe_io.realpath(dest)))


class RuntimeCanaries(unittest.TestCase):
    def test_ac16_forms_masked(self):
        first = l2lib.Canaries()
        second = l2lib.Canaries()
        self.assertNotEqual(first.secrets["github"], second.secrets["github"])
        self.assertEqual(l2lib.Canaries(seed=7).secrets, l2lib.Canaries(seed=7).secrets)
        # 各カナリアは既知の形式に当たる（伏せた後の文に生の値が残らない）
        for name, text in sorted(first.values.items()):
            with self.subTest(name=name):
                masked = mask.mask(text)
                secret = first.secrets["private_key_body"] if name == "private_key" else first.secrets[name]
                self.assertNotIn(secret, masked)
                self.assertGreater(mask.count_markers(masked), 0)
        self.assertNotIn(first.body_marker, first.file_text())
        # 全出力の検出: 変形（base64）・行分割・どれも無い出力
        outputs = l2lib.Outputs()
        outputs.add("encoded", "value=" + first.forms("github")["base64"])
        secret = first.secrets["aws"]
        outputs.add("split", secret[:8] + "\r\n" + secret[8:])
        outputs.add("clean", mask.mask(first.file_text()))
        outputs.add("bytes", b"\xff\xfe" + first.forms("email")["percent_upper"].encode("ascii"))
        hits = outputs.find_canaries(first)
        self.assertIn(("encoded", "github", "base64"), hits)
        self.assertIn(("split", "aws", "line_split"), hits)
        self.assertIn(("bytes", "email", "percent_upper"), hits)
        self.assertEqual([hit for hit in hits if hit[0] == "clean"], [])
        self.assertEqual(outputs.find({"marker": first.query_marker}), [])
        folder = _temp(self, "bb-l2h-tree-")
        tree_testlib.write(os.path.join(folder, "a", "b.txt"), "x " + first.query_marker)
        tree = l2lib.Outputs()
        tree.add_tree(folder, "t")
        self.assertEqual(tree.find({"marker": first.query_marker}), [("t:a/b.txt", "marker", "raw")])


class FlowDriver(unittest.TestCase):
    def test_ac39_audit_through_hook(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない"))
        flow = l2lib.Flow(mode="audit")
        self.addCleanup(flow.close)
        target = flow.build_target("before")
        before = tree_testlib.body_digest(target, index=True)
        flow.run()
        self.assertTrue(flow.finished)
        kinds = [" ".join(rest.split(" ")[:2]) for rest in flow.commands()]
        self.assertEqual(kinds[:6], ["session start", "canary check", "args validate", "preflight run", "tree snapshot", "scope show"])
        for kind in ("inventory scan", "intel lockfiles", "plan make", "work next", "ledger ingest", "report render"):
            self.assertIn(kind, kinds)
        self.assertEqual(kinds[-2:], ["tree verify", "session end"])
        # canary fire はフックが止め（正常な自己確認）、canary check で診断区間が始まる
        fire = [step for step in flow.steps if step.rest and step.rest.startswith("canary fire")]
        self.assertEqual(len(fire), 1)
        self.assertTrue(fire[0].hook.denied)
        self.assertIsNone(fire[0].exit)
        self.assertEqual(flow.last_envelope("canary check")["data"]["hook"], "confirmed")
        # 診断区間を始めて封印を置いた実行の B31 は「新しいセッションで」の 1 行で終わる（LD-87）
        self.assertEqual(flow.last_envelope("session end")["display"][-1], dispatch.SEALED_SESSION_MESSAGE)
        # 実行した Bash の段はすべて終了コード 0 で、B01 のほかはフックを通った
        for step in flow.steps:
            if step.tool == "Bash" and step.exit is not None:
                with self.subTest(rest=step.rest):
                    self.assertEqual(step.exit, 0, (step.envelope or {}).get("display"))
                    if not step.rest.startswith("session start"):
                        self.assertEqual(step.hook.exit_code, 0)
        self.assertEqual(flow.tools().count("AskUserQuestion"), 2)
        # LD-95 の (2): AskUserQuestion の段は、hook が bash でも PreToolUse（allow.ask）→ PostToolUse（post.recorded）を同じ
        # tool_use_id で起こし、記録のフックが記録する（記録が無ければ B12 が ANSWER_NOT_BOUND で止まる）
        asks = [step for step in flow.steps if step.tool == "AskUserQuestion"]
        for step in asks:
            self.assertEqual((step.hook.exit_code, step.post_hook.exit_code), (0, 0))
        with open(paths.hook_log_path(flow.deps, flow.session_id), encoding="utf-8") as handle:
            logged = [json.loads(line) for line in handle.read().splitlines() if line]
        ask_ids = ["toolu_l2_ask_%04d" % number for number in range(1, len(asks) + 1)]
        self.assertEqual([row["tool_use_id"] for row in logged if row["code"] == "allow.ask"], ask_ids)
        self.assertEqual([row["tool_use_id"] for row in logged if row["code"] == "post.recorded"], ask_ids)
        self.assertEqual([env for env in flow.envelopes("ask record") if "ANSWER_NOT_BOUND" in (env.get("reasons") or [])], [])
        names = sorted(os.path.basename(path) for path in flow.report_files())
        self.assertEqual(names[1:], ["detail.md", "summary.md"])
        self.assertRegex(names[0], r"^Report_.+_[0-9]{8}\.html$")
        self.assertEqual(sorted(flow.own_report().values()), flow.report_files())
        self.assertFalse(os.path.exists(flow.work_dir()))
        self.assertEqual(flow.data_root(), safe_io.to_slash(flow.sb.base))
        self.assertEqual(tree_testlib.body_digest(target, index=True), before)
        # 子プロセス（フック・bb.sh）の環境に SystemRoot などを残し、cwd に %SystemDrive% の残骸を作らない
        self.assertEqual([name for name in os.listdir(flow.cwd) if "%" in name], [])
        outputs = flow.collect()
        self.assertTrue(any(label.startswith("home_base:targets/") for label in outputs.labels()))
        self.assertTrue(any(label.startswith("work:") for label in outputs.labels()))
        # 報告書は対象のリポジトリの .agent/.local の下にあり、出力の集まり（秘匿の走査の対象）に入る
        self.assertTrue(any(label.startswith("output:") and label.endswith("/detail.md") for label in outputs.labels()), sorted(outputs.labels())[:20])


if __name__ == "__main__":
    unittest.main()
