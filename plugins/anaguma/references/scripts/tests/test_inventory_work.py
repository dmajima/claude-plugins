"""packet の作成と発行（inventory/work.py。B16 `work next`・B17 `work retry`）の L1（AC-54・INV-30・SC-11・SC-24）。

表は tables/ac54_work_budget.json。在庫は B15（inventory.main）で一時の対象から作り、計画（plan.json）は登録簿に登録して置く
（INV-49 の照合を通す）。照会の結果と検証キューは他の担当（B19・B20）の形の写しを試験の中で書く。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import inventory_support as support  # noqa: E402
from core import BBError, names, paths, registry, safe_io, window  # noqa: E402
from entry import dispatch  # noqa: E402
from inventory import inventory, work  # noqa: E402

try:  # dispatch が中で遅れて読む封筒の秘匿の検査（T1-08）を、標準出力を差し替える前に読んでおく
    from report import mask  # noqa: E402,F401
except ImportError:
    pass

RUN = support.RUN_ID


def next_cmd(home, limits=None, settle=True):
    """B16。settle が真なら、先に、発行済みで今の試行の結果の取り込みを待つ packet の取り込みの記録（ok）を足す（H-1: B16 は取り込みの
    終わっていない packet があると次を発行しない。この試験は発行の順・packet の中身・予算を見るので、B20 の ok を写して進める。
    取り込みの待ちそのものは test_inventory_ingest_wait.py が settle=False で確かめる）"""
    if settle:
        support.settle(home)
    return support.capture(work.main, ["work", "next", "--run", RUN], home.deps, limits=limits)


def retry_cmd(home, packet_id, limits=None, settle=True):
    """B17。settle が真なら、先にその packet の今の試行の取り込みを不正（invalid。B20 の next が B17 の形）として記録する"""
    if settle:
        support.settle(home, retry=packet_id)
    return support.capture(work.main, ["work", "retry", "--run", RUN, "--packet", packet_id], home.deps, limits=limits)


def prepare(home, files, areas=("static", "config", "deps"), query=False, plan_inventory=True):
    """対象を作り、B15 で在庫を作り、計画を登録する。在庫の SHA-256 を返す。"""
    home.write_files(files)
    home.write_state(areas=areas)
    code, env = support.capture(inventory.main, ["inventory", "scan", "--run", RUN], home.deps)
    if code != 0:
        raise AssertionError("在庫を作れません: %r" % env)
    digest = env["data"]["inventory_sha256"]
    home.register_plan(areas=areas, query=query, inventory_sha256=digest if plan_inventory else None)
    return digest


SAMPLE = {
    "app/db.py": "import os\ndef find(pk):\n    cur.execute(f\"SELECT {pk}\")\n    os.system(pk)\n",
    "app/util.py": "x = 1\n",
    "Dockerfile": "FROM python:3.12\nUSER root\n",
    "Views/Index.cshtml": "@Html.Raw(Model.X)\n",
    "data/dump.sql": "x\n",
    "requirements.txt": "requests==2.0.0\n",
}


class BudgetTable(unittest.TestCase):
    """AC-54・INV-30: エージェントの起動・再試行・1 packet の再発行の上限 N-1 / N / N+1。"""

    def test_ac54_rows(self):
        table = support.load_table("ac54_work_budget.json")
        self.assertEqual(table["ac"], "AC-54")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                home = support.TempHome()
                try:
                    files = dict(("src/f%02d.py" % i, "x = %d\n" % i) for i in range(row["files"]))
                    prepare(home, files, areas=("static",))
                    limits = dict(row["limits"], packet_files=1)
                    self.assertEqual(len(row["calls"]), len(row["expect"]))
                    for call, expect in zip(row["calls"], row["expect"]):
                        if call[0] == "next":
                            code, env = next_cmd(home, limits)
                        else:
                            code, env = retry_cmd(home, call[1], limits)
                        self._check(call, expect, code, env)
                    state = home.read_tmp(work.WORK_FILE)
                    self.assertEqual(sum(1 for p in state["packets"] if p["status"] == "incomplete"), row["incomplete"])
                    budgets = window.load_state(home.deps, RUN)["budgets"]["agents"]
                    self.assertEqual(budgets["launches"], state["used"]["launches"])
                    self.assertLessEqual(state["used"]["launches"], limits["agents"])
                finally:
                    home.close()

    def _check(self, call, expect, code, env):
        self.assertEqual(code, expect["exit"], call)
        self.assertEqual(env["exit"], expect["exit"])
        data = env["data"]
        if expect["exit"] == 10:
            self.assertEqual(env["stop"]["code"], "LIMIT_EXCEEDED")
            self.assertEqual(data["limit"]["which"], expect["which"])
            self.assertIsNone(data["packet"])
            self.assertTrue(env["next"][0]["command"].endswith('" session end --run ' + RUN))
            return
        if expect.get("done"):
            self.assertTrue(data["done"])
            self.assertIsNone(data["packet"])
            return
        self.assertEqual(data["packet"]["id"], expect["packet"])
        self.assertEqual(data["packet"]["attempt"], expect["attempt"])


NO_REPORT_TEXT = "この実行の報告書は作られません"


def assert_limit_screen(case, env):
    """LIMIT_EXCEEDED の画面（3 要素の行）: 影響の行が、この実行の報告書を作らないことで終わり、次の手段の行が範囲の絞り方
    （areas= と target=）と新しいセッションでの再実行を言う"""
    case.assertEqual(env["stop"]["code"], "LIMIT_EXCEEDED")
    impact = [line for line in env["display"] if line.startswith("影響: ")]
    nexts = [line for line in env["display"] if line.startswith("次の手段: ")]
    case.assertEqual(len(impact), 1, env["display"])
    case.assertTrue(impact[0].endswith(NO_REPORT_TEXT), impact[0])
    case.assertEqual(len(nexts), 1, env["display"])
    for piece in ("areas=static", "target=", "新しいセッションで再実行"):
        case.assertIn(piece, nexts[0])


class LimitScreen(unittest.TestCase):
    """上限の停止の画面は、報告書が作られないことと、範囲の絞り方を言う。影響の文は起きた事実（使った回数・「未完了」の数）で、
    「超えます」の予告の形にしない"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def files(self, count):
        return dict(("src/f%02d.py" % i, "x = %d\n" % i) for i in range(count))

    def test_agents_limit_after_launches(self):
        prepare(self.home, self.files(3), areas=("static",))
        limits = {"agents": 3, "retries": 10, "packet_files": 1}
        self.assertEqual(next_cmd(self.home, limits)[0], 0)
        self.assertEqual(retry_cmd(self.home, "p0001", limits)[0], 0)
        self.assertEqual(next_cmd(self.home, limits)[0], 0)
        code, env = next_cmd(self.home, limits)
        self.assertEqual(code, 10)
        assert_limit_screen(self, env)
        impact = env["stop"]["impact"]
        self.assertIn("上限（3 回）に達したため", impact)
        self.assertIn("エージェントの起動 3 回・再試行 1 回", impact)
        self.assertIn("packet 1 件を「未完了」", impact)
        self.assertNotIn("超えます", impact)
        # 止めた後の呼び出し（work.json の limit が残る）も同じ画面
        code, again = next_cmd(self.home, limits)
        self.assertEqual(code, 10)
        assert_limit_screen(self, again)

    def test_plan_over_limit_issues_nothing(self):
        prepare(self.home, self.files(4), areas=("static",))
        code, env = next_cmd(self.home, {"agents": 3, "packet_files": 1})
        self.assertEqual(code, 10)
        assert_limit_screen(self, env)
        impact = env["stop"]["impact"]
        self.assertIn("計画した packet の数（4 件）", impact)
        self.assertIn("packet 4 件を「未完了」として、1 件も発行せずに止めました", impact)

    def test_retry_limits(self):
        prepare(self.home, self.files(1), areas=("static",))
        limits = {"agents": 5, "packet_files": 1}
        next_cmd(self.home, limits)
        retry_cmd(self.home, "p0001", limits)
        code, env = retry_cmd(self.home, "p0001", limits)
        self.assertEqual(code, 10)
        assert_limit_screen(self, env)
        self.assertIn("1 つの packet の再発行の回数が上限（1 回）に達したため", env["stop"]["impact"])

    def test_incomplete_inventory(self):
        self.home.write_files(SAMPLE)
        self.home.write_state()
        code, env = support.capture(inventory.main, ["inventory", "scan", "--run", RUN], self.home.deps, limits={"files": 1})
        self.assertEqual(code, 10)
        assert_limit_screen(self, env)
        self.home.register_plan(inventory_sha256=env["data"]["inventory_sha256"])
        for _ in range(2):
            code, env = next_cmd(self.home)
            self.assertEqual(code, 10)
            assert_limit_screen(self, env)
            self.assertIn("packet を発行せずに止めました", env["stop"]["impact"])


class Flow(unittest.TestCase):
    """B16 の順（静的 → 設定 → 依存 → 検証 → done）・packet の中身・next の命令。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def test_first_packet_content_and_next(self):
        prepare(self.home, SAMPLE)
        code, env = next_cmd(self.home)
        self.assertEqual(code, 0)
        packet = env["data"]["packet"]
        self.assertEqual((packet["id"], packet["agent"], packet["subagent_type"], packet["area"], packet["attempt"]),
                         ("p0001", "static-reviewer", "anaguma:static-reviewer", "static", 1))
        # LD-131 の (2): 面の判定（state の surface）の無い実行は入口の値が分からないので、run_in_background の欄を入れない
        # （入口の値ごとの形は PacketForm）
        self.assertNotIn("run_in_background", packet)
        self.assertIn(packet["path"], packet["prompt"])
        self.assertEqual(env["next"][0], {"tool": "Agent", "ref": "data.packet"})
        inbox = safe_io.to_slash(paths.inbox_dir(self.home.deps, RUN))
        self.assertEqual(env["next"][1], {"tool": "Write", "path": inbox + "/out-p0001.txt"})
        self.assertTrue(env["next"][2]["command"].endswith('" ledger ingest --run %s --inbox out-p0001.txt' % RUN))
        body = self.home.read_packet("p0001")
        self.assertEqual(body["schema"], work.PACKET_SCHEMA)
        self.assertEqual(body["packet_id"], "p0001")
        self.assertEqual(body["output_schema"], "bb.agent-output/1")
        self.assertEqual(body["target"]["root"], safe_io.to_slash(self.home.target_real))
        self.assertEqual([item["path"] for item in body["files"]], ["app/db.py", "app/util.py"])
        self.assertEqual(body["paths"], ["app/db.py", "app/util.py", "Views/Index.cshtml"])
        cand_rules = sorted(item["rule_id"] for item in body["candidates"])
        self.assertEqual(cand_rules, ["SEED-PY-CMD-02", "SEED-PY-SQLI-01"])
        allowed = body
        self.assertEqual(allowed["candidate_ids"], [item["candidate_id"] for item in body["candidates"]])
        for item in body["candidates"]:
            self.assertTrue(set(item["viewpoint_ids"]) <= set(allowed["viewpoint_ids"]))
            self.assertIn(item["rule_id"], allowed["rule_ids"])
            self.assertEqual(item["symbol"], "find")
        self.assertEqual(sorted(item["id"] for item in body["viewpoints"]), sorted(allowed["viewpoint_ids"]))
        self.assertEqual(sorted(rule["id"] for rule in body["rules"]), sorted(allowed["rule_ids"]))
        self.assertIn("VP-ASW-01", allowed["viewpoint_ids"])
        self.assertNotIn("VP-INC-FW-07", allowed["viewpoint_ids"])  # retest でだけ使う観点は audit の packet に入れない
        self.assertEqual(body["context_files"], {"items": ["Views/Index.cshtml"], "total": 1})
        # 本プラグインの報告書と承諾の置き場所も、読まない場所として渡す
        self.assertEqual(body["do_not_read"], {"items": [".agent/.local/plugins/anaguma/", "data/dump.sql"], "total": 2})
        self.assertTrue(body["instructions"])
        self.assertNotIn("pattern", json.dumps(body["rules"]))
        # 結果の渡し方（LD-80）: 呼び手に届く文（SubagentHandback の message か最終の応答）に全文を入れる指示が、instructions の
        # 最後と prompt にある。初回の packet には再発行の旨を入れない
        self.assertEqual(body["instructions"][-1], work._HANDBACK_INSTRUCTION)
        # LD-131 の補い 2 の L-a: Grep・Glob の path に target.root の下の絶対パスを入れる指示と、範囲の外で止められた所を別の綴りで
        # 読み直さない指示（対象の中を target.root の下の絶対パスで指すのはよい）が、共通の指示にある
        self.assertIn(work.READ_PATH_INSTRUCTION, body["instructions"])
        self.assertIn(work.REREAD_INSTRUCTION, body["instructions"])
        self.assertIn("Grep・Glob の path には、target.root の下の絶対パスを入れてください", work.READ_PATH_INSTRUCTION)
        self.assertIn("Grep の glob に、フォルダにも当たる形（* や **/* だけ）と、[ ] と \\ を入れないでください", work.READ_PATH_INSTRUCTION)
        self.assertIn("範囲の外で止められた所を、別の綴りで読み直さないでください", work.REREAD_INSTRUCTION)
        self.assertIn("対象の中を target.root の下の絶対パスで指すのはかまいません", work.REREAD_INSTRUCTION)
        for phrase in ("SubagentHandback の message", "全文", "「上記のとおり」", "「直前の応答のとおり」"):
            self.assertIn(phrase, packet["prompt"])
        self.assertNotIn(work._RETRY_INSTRUCTION, body["instructions"])
        self.assertNotIn("再発行", packet["prompt"])

    def test_reports_of_a_nested_repository_are_not_read(self):
        """対象の中の別のリポジトリにある、前の報告書と承諾の置き場所も、読まない場所として渡す"""
        nested = "sub/.agent/.local/plugins/anaguma/"
        prepare(self.home, dict(SAMPLE, **{nested + "sub/20261101_reports/detail.md": "x\n", nested + "sub/a.py": "eval(x)\n"}))
        self.assertEqual(next_cmd(self.home)[0], 0)
        body = self.home.read_packet("p0001")
        self.assertEqual(body["do_not_read"], {"items": [".agent/.local/plugins/anaguma/", nested, "data/dump.sql"], "total": 3})
        self.assertEqual([path for path in body["paths"] if path.startswith("sub/")], [])
        # フックが glob つきの検索を照らす一覧にも入る（区切りの無い相対）
        doc = safe_io.read_json(os.path.join(paths.tmp_dir(self.home.deps, RUN), names.OWN_PLACES_FILE))
        self.assertEqual(doc, {"schema": names.OWN_PLACES_SCHEMA, "run_id": RUN, "places": [nested.rstrip("/")]})

    def test_order_until_done(self):
        prepare(self.home, SAMPLE)
        areas = []
        for _ in range(10):
            code, env = next_cmd(self.home)
            self.assertEqual(code, 0)
            if env["data"]["done"]:
                break
            areas.append(env["data"]["packet"]["area"])
        self.assertEqual(areas, ["static", "config"])
        self.assertTrue(env["next"][0]["command"].endswith('" report render --run ' + RUN))
        phases = env["data"]["phases"]
        self.assertEqual(phases["deps"]["reason"], "no_dependency_data")
        self.assertEqual(phases["verify"]["reason"], "no_queue")
        config = self.home.read_packet("p0002")
        self.assertEqual(config["agent"], "config-auditor")
        self.assertEqual([item["path"] for item in config["files"]], ["Dockerfile"])
        self.assertEqual(sorted(item["rule_id"] for item in config["candidates"]),
                         ["SEED-CFG-DOCKER-FROM", "SEED-CFG-DOCKER-USER"])
        # done の後も同じ答え（新しい packet を作らない）
        code, again = next_cmd(self.home)
        self.assertTrue(again["data"]["done"])

    def test_deps_packets_fit_in_one_answer(self):
        """担当は、勧告と侵害版の一致を、lockfile ごとに 1 件書く。1 packet の件数が、1 回の出力の上限を超えないように分ける（依存は 1 つも落とさない）。1 つの依存だけで
        目安を超えるものは、それだけの packet にする"""
        places = lambda count: [{"path": "p%02d/package-lock.json" % n, "line": 3} for n in range(count)]  # noqa: E731
        many = [("a%02d" % n, 13, 1) for n in range(30)] + [("huge", 13, 30)] + [("z%02d" % n, 1, 1) for n in range(60)]
        deps = {"public": [{"ecosystem": "npm", "name": name, "version": "1.0.0", "locations": places(count)} for name, count, _advisories in many]}
        results = {"packages": [{"ecosystem": "npm", "name": name, "version": "1.0.0", "status": "ok", "advisories": [{"advisory_id": "GHSA-%04d" % n} for n in range(advisories)]}
                                for name, _count, advisories in many]}
        packets = work.plan_deps_packets(deps, results)
        self.assertEqual([package["name"] for packet in packets for package in packet["packages"]], sorted(name for name, _count, _advisories in many))
        for packet in packets:
            need = sum(len(package["advisories"]) * len(package["locations"]) for package in packet["packages"])
            self.assertLessEqual(len(packet["packages"]), work.DEPS_MAX_PACKAGES)
            self.assertTrue(need <= work.DEPS_MAX_ITEMS or [package["name"] for package in packet["packages"]] == ["huge"], need)
        from ledger import ledger
        self.assertLess(work.DEPS_MAX_ITEMS, ledger.MAX_ITEMS)

    def test_places_of_private_records(self):
        """侵害版の一覧に当たった版が、公開の lockfile と、照会しない記録（社内の取得元・同梱など）の両方にあれば、どちらの所在も担当に渡す"""
        name = {"ecosystem": "npm", "name": "debug", "version": "4.4.2"}
        deps = {"public": [dict(name, locations=[{"path": "a/package-lock.json", "line": 3}])],
                "compromised": [dict(name, entry_id="CMP-07", path="a/package-lock.json", line=3), dict(name, entry_id="CMP-07", path="b/package-lock.json", line=9)]}
        (packet,) = work.plan_deps_packets(deps, None)
        (package,) = packet["packages"]
        self.assertEqual((package["compromised"], package["locations"]), (["CMP-07"], [{"path": "a/package-lock.json", "line": 3}, {"path": "b/package-lock.json", "line": 9}]))

    def test_need_intel_then_deps_packet(self):
        prepare(self.home, SAMPLE, query=True)
        next_cmd(self.home)
        next_cmd(self.home)
        code, env = next_cmd(self.home)
        self.assertEqual(code, 0)
        self.assertEqual(env["data"]["need"], "intel_query")
        self.assertIsNone(env["data"]["packet"])
        self.assertTrue(env["next"][0]["command"].endswith('" intel query --run ' + RUN))
        self.assertTrue(env["next"][1]["command"].endswith('" work next --run ' + RUN))
        self.home.write_tmp(work.INTEL_DEPS_FILE, {
            "schema": work.INTEL_DEPS_SCHEMA, "run_id": RUN,
            "public": [{"ecosystem": "PyPI", "name": "requests", "version": "2.0.0",
                        "locations": [{"path": "requirements.txt", "line": 1}]}],
            "compromised": [{"entry_id": "CMP-01", "ecosystem": "npm", "name": "evil-pkg", "version": "1.0.0",
                             "path": "web/package-lock.json", "line": 3}]})
        self.home.write_tmp(work.INTEL_RESULTS_FILE, {
            "schema": work.INTEL_RESULTS_SCHEMA, "run_id": RUN,
            "packages": [
                {"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "status": "ok",
                 "advisories": [{"advisory_id": "GHSA-aaaa-bbbb-cccc", "aliases": ["CVE-2023-0001"], "detail_status": "ok",
                                 "cvss": [{"version": "3.1", "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N",
                                           "score": None, "source": "GHSA-aaaa-bbbb-cccc"}],
                                 "severity_label": None, "cwe_ids": ["CWE-20"], "fixed_versions": ["2.31.0"],
                                 "kev_status": "not_listed", "epss_status": "ok", "compromised": []}]},
                {"ecosystem": "npm", "name": "clean", "version": "1.0.0", "status": "ok", "advisories": []}]})
        code, env = next_cmd(self.home)
        packet = env["data"]["packet"]
        self.assertEqual((packet["area"], packet["agent"]), ("deps", "dependency-analyst"))
        body = self.home.read_packet(packet["id"])
        self.assertEqual(sorted(body["advisory_ids"]), ["CMP-01", "CVE-2023-0001", "GHSA-aaaa-bbbb-cccc"])
        # 並びはエコシステム・名前・版の順（PyPI が npm より前）
        self.assertEqual([(p["name"], p["compromised"]) for p in body["packages"]], [("requests", []),
                                                                                     ("evil-pkg", ["CMP-01"])])
        self.assertEqual(sorted(item["path"] for item in body["files"]), ["requirements.txt", "web/package-lock.json"])
        self.assertTrue(all(vid for vid in body["viewpoint_ids"]))
        code, env = next_cmd(self.home)
        self.assertTrue(env["data"]["done"])

    def test_verify_queue_packets(self):
        prepare(self.home, SAMPLE, areas=("static",))
        next_cmd(self.home)
        queue = {"schema": work.VERIFY_QUEUE_SCHEMA, "run_id": RUN, "updated_at": "2026-11-23T04:00:00.000Z",
                 "items": [{"target_ref": "BB-0123abcd-0001", "source_packet": "p0001", "area": "static",
                            "path": "app/db.py", "line_start": 3, "line_end": 3, "viewpoint_id": "VP-ASW-01",
                            "rule_id": "SEED-PY-SQLI-01", "advisory_ids": []},
                           {"target_ref": "BB-0123abcd-0001", "source_packet": "p0001", "area": "static",
                            "path": "app/db.py", "line_start": 3, "line_end": 3, "viewpoint_id": "VP-ASW-01",
                            "rule_id": "SEED-PY-SQLI-01", "advisory_ids": []},
                           {"target_ref": "c0002", "source_packet": "p0001", "area": "static", "path": "app/db.py",
                            "line_start": 4, "line_end": 4, "viewpoint_id": "VP-ASW-02", "rule_id": None,
                            "advisory_ids": []}]}
        self.home.write_tmp(work.VERIFY_QUEUE_FILE, queue)
        code, env = next_cmd(self.home)
        packet = env["data"]["packet"]
        self.assertEqual((packet["area"], packet["agent"]), ("verify", "finding-verifier"))
        body = self.home.read_packet(packet["id"])
        self.assertEqual(body["output_schema"], "bb.verifier-output/1")
        self.assertEqual(body["target_refs"], ["BB-0123abcd-0001", "c0002"])
        self.assertEqual([item["target_ref"] for item in body["targets"]], ["BB-0123abcd-0001", "c0002"])
        self.assertEqual(sorted(body["viewpoint_ids"]), ["VP-ASW-01", "VP-ASW-02"])
        code, env = next_cmd(self.home)
        self.assertTrue(env["data"]["done"])
        queue["items"].append({"target_ref": "BB-0123abcd-0002", "source_packet": "p0001", "area": "static",
                               "path": "app/util.py", "line_start": 1, "line_end": 1, "viewpoint_id": "VP-ASW-01",
                               "rule_id": None, "advisory_ids": []})
        self.home.write_tmp(work.VERIFY_QUEUE_FILE, queue)
        code, env = next_cmd(self.home)
        body = self.home.read_packet(env["data"]["packet"]["id"])
        self.assertEqual(body["target_refs"], ["BB-0123abcd-0002"])

    def test_out_of_area_candidates(self):
        prepare(self.home, SAMPLE, areas=("static",))
        code, env = next_cmd(self.home)
        self.assertEqual(env["data"]["packet"]["area"], "static")
        code, env = next_cmd(self.home)
        self.assertTrue(env["data"]["done"])
        self.assertEqual(env["data"]["summary"]["out_of_area"], 2)  # Dockerfile の 2 件（config の段は areas に無い）
        self.assertTrue(any("範囲外" in line for line in env["display"]))

    def test_retry_reissues_same_packet(self):
        prepare(self.home, SAMPLE)
        next_cmd(self.home)
        first = self.home.read_packet("p0001")
        code, env = retry_cmd(self.home, "p0001")
        self.assertEqual(code, 0)
        self.assertEqual((env["data"]["packet"]["id"], env["data"]["packet"]["attempt"]), ("p0001", 2))
        self.assertEqual(env["next"][1]["path"].rsplit("/", 1)[1], "out-p0001-retry.txt")
        again = self.home.read_packet("p0001")
        self.assertEqual(again["attempt"], 2)
        for key in ("viewpoint_ids", "rule_ids", "advisory_ids", "candidate_ids", "target_refs", "files", "candidates",
                    "viewpoints", "rules"):
            self.assertEqual(again[key], first[key])
        # 再発行は、前の出力が不正だった旨を instructions と prompt の先頭に足し、結果の渡し方の指示を保つ（LD-80 の (2)）
        self.assertEqual(again["instructions"], [work._RETRY_INSTRUCTION] + first["instructions"])
        prompt = env["data"]["packet"]["prompt"].split("\n")
        self.assertEqual(prompt[1], work._RETRY_INSTRUCTION + "。")
        self.assertIn("```json ブロックが無かった", prompt[1])
        self.assertIn(work._HANDBACK_INSTRUCTION, prompt[2])


def surface_record(entrypoint, name="cli", reason="host_cli", provisional=False):
    """state.json の surface（B03 の面の判定の記録。core/schema の SURFACE_RECORD の形）"""
    return {"name": name, "provisional": provisional, "entrypoint": entrypoint, "reason": reason}


# 入口の値ごとの面の判定の記録と、packet に run_in_background: false を入れるか（LD-131 の (2)。None は surface の欄が無い実行）
PACKET_FORM_ROWS = (
    ("sdk-cli", surface_record("sdk-cli"), True),
    ("cli", surface_record("cli"), False),
    ("claude-desktop", surface_record("claude-desktop", name="desktop-code", reason="host_desktop", provisional=True), False),
    ("entrypoint-null", surface_record(None, name="unknown", reason="no_record"), False),
    ("other-entrypoint", surface_record("sdk-ts", name="unknown", reason="entrypoint"), False),
    ("no-surface", None, False),
)


class PacketForm(unittest.TestCase):
    """LD-131 の (2): data.packet の run_in_background は、診断区間を始めた実行の入口の値（B03 が記録した state の surface の entrypoint）
    が sdk-cli（-p）のときだけ false を入れ、対話のセッション（cli・claude-desktop）と入口の値が分からないときは入れない。B16 の
    初回と B17 の再発行で同じ。packet のほかの欄（next の Agent が使う subagent_type・description・prompt）は変わらない"""

    def run_row(self, record):
        home = support.TempHome()
        self.addCleanup(home.close)
        prepare(home, SAMPLE)
        if record is not None:
            state = window.load_state(home.deps, RUN)
            state["surface"] = record
            window.save_state(home.deps, RUN, state)
        code, first = next_cmd(home)
        self.assertEqual(code, 0)
        code, again = retry_cmd(home, "p0001")
        self.assertEqual(code, 0)
        return first["data"]["packet"], again["data"]["packet"]

    def test_entrypoints(self):
        for name, record, foreground in PACKET_FORM_ROWS:
            with self.subTest(entrypoint=name):
                first, again = self.run_row(record)
                for packet in (first, again):
                    if foreground:
                        self.assertIs(packet["run_in_background"], False)
                    else:
                        self.assertNotIn("run_in_background", packet)
                    self.assertEqual((packet["id"], packet["subagent_type"]), ("p0001", "anaguma:static-reviewer"))
                    self.assertEqual(packet["description"], "anaguma packet p0001（static-reviewer）")
                    self.assertIn(packet["path"], packet["prompt"])
                self.assertEqual((first["attempt"], again["attempt"]), (1, 2))

    def test_foreground_packet_shapes(self):
        # 入口の値の読み方: surface の entrypoint を形の確かめ（surface.clean_entrypoint）に通してから sdk-cli と完全一致で比べる。
        # state・surface・entrypoint が無い・形が違う・似た値（大文字・空白・接尾辞・bb.sh の環境の値〔attended の entrypoint〕
        # だけがある）ときは入れない
        for name, record, foreground in PACKET_FORM_ROWS:
            with self.subTest(row=name):
                state = {} if record is None else {"surface": record}
                self.assertIs(work.foreground_packet(state), foreground)
        rows = (
            ("state-none", None),
            ("state-list", ["sdk-cli"]),
            ("surface-none", {"surface": None}),
            ("surface-string", {"surface": "sdk-cli"}),
            ("entrypoint-missing", {"surface": {"name": "cli"}}),
            ("entrypoint-upper", {"surface": surface_record("SDK-CLI")}),
            ("entrypoint-space", {"surface": surface_record("sdk-cli ")}),
            ("entrypoint-suffix", {"surface": surface_record("sdk-cli2")}),
            ("entrypoint-list", {"surface": surface_record(["sdk-cli"])}),
            ("entrypoint-bytes", {"surface": surface_record(b"sdk-cli")}),
            ("attended-only", {"surface": surface_record("cli"), "attended": {"value": "interactive", "entrypoint": "sdk-cli"}}),
        )
        for name, state in rows:
            with self.subTest(shape=name):
                self.assertIs(work.foreground_packet(state), False)


class Checks(unittest.TestCase):
    """計画の照合（INV-49）・在庫の変化・在庫の未完了・使い方の誤り。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def test_plan_must_be_registered(self):
        # 対話: 計画が無ければ承認の確かめで止まる（NOT_APPROVED）。非対話（承認記録つきの範囲あり）: 計画の照合で検査不能（12）
        self.home.write_files(SAMPLE)
        self.home.write_state()
        support.capture(inventory.main, ["inventory", "scan", "--run", RUN], self.home.deps)
        code, env = next_cmd(self.home)
        self.assertEqual((code, env["stop"]["code"]), (0, "NOT_APPROVED"))
        state = window.load_state(self.home.deps, RUN)
        state["attended"] = {"value": "non_interactive", "reason": "試験"}
        window.save_state(self.home.deps, RUN, state)
        self.home.confirm_scope()
        with self.assertRaises(BBError) as caught:
            work.main(["work", "next", "--run", RUN], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 12)

    def test_tampered_plan_is_not_used(self):
        prepare(self.home, SAMPLE)
        path = os.path.join(self.home.target_dir, "runs", RUN, "plan.json")
        plan = safe_io.read_json(path, base=self.home.data_root)
        plan["areas"] = ["static", "config", "deps", "extra"]
        safe_io.write_json(path, plan, self.home.roots)
        self.assertEqual(registry.verify_file(self.home.deps, self.home.target_key, "runs/%s/plan.json" % RUN,
                                              safe_io.read_bytes(path)), registry.FILE_MISMATCH)
        code, env = next_cmd(self.home)
        self.assertEqual((code, env["stop"]["code"]), (0, "NOT_APPROVED"))
        self.assertFalse(os.path.exists(os.path.join(paths.packets_dir(self.home.deps, RUN), "p0001.json")))
        state = window.load_state(self.home.deps, RUN)
        state["attended"] = {"value": "non_interactive", "reason": "試験"}
        window.save_state(self.home.deps, RUN, state)
        self.home.confirm_scope()
        with self.assertRaises(BBError) as caught:
            work.main(["work", "next", "--run", RUN], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 12)

    def test_inventory_changed_after_plan(self):
        prepare(self.home, SAMPLE)
        doc = self.home.read_tmp(inventory.INVENTORY_FILE)
        doc["counts"]["files"] += 1
        self.home.write_tmp(inventory.INVENTORY_FILE, doc)
        with self.assertRaises(BBError) as caught:
            work.main(["work", "next", "--run", RUN], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 12)

    def test_incomplete_inventory_stops(self):
        self.home.write_files(SAMPLE)
        self.home.write_state()
        code, env = support.capture(inventory.main, ["inventory", "scan", "--run", RUN], self.home.deps,
                                    limits={"files": 1})
        self.assertEqual(code, 10)
        self.home.register_plan(inventory_sha256=env["data"]["inventory_sha256"])
        code, env = next_cmd(self.home)
        self.assertEqual(code, 10)
        self.assertEqual(env["data"]["limit"]["which"], "inventory")
        self.assertEqual(env["stop"]["code"], "LIMIT_EXCEEDED")

    def test_retry_errors_and_usage(self):
        prepare(self.home, SAMPLE)
        with self.assertRaises(BBError) as caught:
            work.main(["work", "retry", "--run", RUN, "--packet", "p0001"], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 2)
        next_cmd(self.home)
        with self.assertRaises(BBError) as caught:
            work.main(["work", "retry", "--run", RUN, "--packet", "p0009"], self.home.deps)
        self.assertEqual(caught.exception.exit_code, 2)
        for argv in (["work", "next"], ["work", "next", "--run", "r1"], ["work", "retry", "--run", RUN],
                     ["work", "retry", "--run", RUN, "--packet", "x1"], ["work", "next", "--run", RUN, "--packet", "p0001"],
                     ["work", "retry", "--run", RUN, "--pkt", "p0001"]):
            with self.subTest(argv=argv):
                with self.assertRaises(BBError) as caught:
                    work.main(argv, self.home.deps)
                self.assertEqual(caught.exception.exit_code, 2)


class LedgerReadsPacket(unittest.TestCase):
    """packet の形が ledger（B20。T1-03）の読み手と合う: 候補の candidate_id・観点・規則・勧告・検証の対象の一覧。"""

    def setUp(self):
        # 配布物のモジュールが無いときは skip せず失敗にする（LD-63 の (2)）。一時のフォルダを作る前に確かめる
        try:
            from ledger import ledger as ledger_mod
        except ImportError as exc:
            self.fail("ledger がありません（配布物の欠け）: %s" % exc.__class__.__name__)
        self.ledger = ledger_mod
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def test_static_and_verify_packets(self):
        prepare(self.home, SAMPLE, areas=("static",))
        next_cmd(self.home)
        body = self.home.read_packet("p0001")
        packet = self.ledger.load_packet(self.home.deps, RUN, "p0001")
        self.assertEqual(packet.agent, "static-reviewer")
        self.assertEqual(packet.attempt, 1)
        self.assertEqual(sorted(packet.candidates), sorted(body["candidate_ids"]))
        self.assertEqual(packet.viewpoint_ids, set(body["viewpoint_ids"]))
        self.assertEqual(packet.rule_ids, set(body["rule_ids"]))
        self.home.write_tmp(work.VERIFY_QUEUE_FILE, {
            "schema": work.VERIFY_QUEUE_SCHEMA, "run_id": RUN, "updated_at": "2026-11-23T04:00:00.000Z",
            "items": [{"target_ref": "BB-0123abcd-0001", "source_packet": "p0001", "area": "static", "path": "app/db.py",
                       "line_start": 3, "line_end": 3, "viewpoint_id": "VP-ASW-01", "rule_id": "SEED-PY-SQLI-01",
                       "advisory_ids": ["GHSA-aaaa-bbbb-cccc"]}]})
        code, env = next_cmd(self.home)
        verifier = self.ledger.load_packet(self.home.deps, RUN, env["data"]["packet"]["id"])
        self.assertEqual(sorted(verifier.targets), ["BB-0123abcd-0001"])
        self.assertEqual(verifier.advisory_ids, {"GHSA-aaaa-bbbb-cccc"})


class ThroughDispatch(unittest.TestCase):
    """bb.sh の後の python の段（entry/dispatch.py）からの B15・B16・B17（担当のモジュールの表と main の形が合う）。"""

    def setUp(self):
        self.home = support.TempHome()

    def tearDown(self):
        self.home.close()

    def _dispatch(self, argv):
        stdout = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = dispatch.main(argv, deps=self.home.deps, out=errors)
        lines = (stdout.getvalue() + errors.getvalue()).splitlines()
        self.assertEqual(len(lines), 1, lines)
        return code, json.loads(lines[0])

    def test_b15_b16_b17(self):
        self.home.write_files(SAMPLE)
        self.home.write_state()
        code, env = self._dispatch(["inventory", "scan", "--run", RUN])
        self.assertEqual((code, env["cmd"]), (0, "inventory scan"))
        self.home.register_plan(inventory_sha256=env["data"]["inventory_sha256"])
        code, env = self._dispatch(["work", "next", "--run", RUN])
        self.assertEqual((code, env["cmd"], env["data"]["packet"]["id"]), (0, "work next", "p0001"))
        support.settle(self.home, retry="p0001")  # B20 の 1 回目の不正（next が B17）の写し（H-1）
        code, env = self._dispatch(["work", "retry", "--run", RUN, "--packet", "p0001"])
        self.assertEqual((code, env["cmd"], env["data"]["packet"]["attempt"]), (0, "work retry", 2))
        code, env = self._dispatch(["work", "retry", "--run", RUN, "--packet", "p0009"])
        self.assertEqual((code, env["exit"], env["ok"]), (2, 2, False))
        steps = [step["cmd"] for step in window.load_state(self.home.deps, RUN)["steps"]]
        self.assertEqual(steps, ["inventory scan", "work next", "work retry"])


class Planning(unittest.TestCase):
    """packet の区切り方と段の選び方（純粋関数）。"""

    def test_chunks_respect_limits(self):
        inventory_doc = {"files": [{"path": "a%02d.py" % i, "status": "scanned", "kind": "code", "seed": True,
                                    "bytes": 100, "category": None} for i in range(5)]}
        candidates = [{"id": "c%04d" % (i + 1), "path": "a00.py", "kind": "code", "areas": ["static"],
                       "viewpoint_ids": ["VP-ASW-02"]} for i in range(3)]
        rows = [({"packet_files": 2}, [["a00.py", "a01.py"], ["a02.py", "a03.py"], ["a04.py"]]),
                ({"packet_bytes": 250}, [["a00.py", "a01.py"], ["a02.py", "a03.py"], ["a04.py"]]),
                ({"packet_candidates": 2}, [["a00.py"], ["a01.py", "a02.py", "a03.py", "a04.py"]])]
        for limits, expected in rows:
            with self.subTest(limits=limits):
                planned = work.plan_file_packets(inventory_doc, candidates, ["static"], limits)
                self.assertEqual([item["files"] for item in planned["packets"]], expected)
                self.assertEqual(sum(len(item["candidate_ids"]) for item in planned["packets"]), 3)

    def test_candidate_area_preference(self):
        rows = [
            ({"kind": "code", "areas": ["static", "config"]}, ["static", "config"], "static"),
            ({"kind": "code", "areas": ["static", "config"]}, ["config"], "config"),
            ({"kind": "secret", "areas": ["static", "config"]}, ["static", "config"], "config"),
            ({"kind": "secret", "areas": ["static", "config"]}, ["static"], "static"),
            ({"kind": "config", "areas": ["config"]}, ["static"], None),
            ({"kind": "code", "areas": ["static"]}, ["deps"], None),
        ]
        for candidate, areas, expected in rows:
            with self.subTest(candidate=candidate, areas=areas):
                self.assertEqual(work.candidate_area(candidate, areas), expected)

    def test_estimate_uses_state_areas(self):
        inventory_doc = {"files": [{"path": "a.py", "status": "scanned", "kind": "code", "seed": True, "bytes": 1,
                                    "category": None},
                                   {"path": "Dockerfile", "status": "scanned", "kind": "config", "seed": False,
                                    "bytes": 1, "category": "container"}]}
        self.assertEqual(work.estimate(inventory_doc, [], {"args": {"areas": ["static"]}}),
                         {"areas": ["static"], "static_packets": 1, "config_packets": 0,
                          "agents_max": work.AGENTS_MAX, "over_limit": False})
        self.assertEqual(work.estimate(inventory_doc, [], {"args": None})["areas"], ["static", "config", "deps"])
        self.assertTrue(work.estimate(inventory_doc, [], {}, {"agents": 1})["over_limit"])


if __name__ == "__main__":
    unittest.main()
