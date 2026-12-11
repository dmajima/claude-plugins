"""probe の出力と実行記録の L2（AC-47・INV-14・INV-26・INV-29）。

local の retest（フック未登録。127.0.0.1 の応答再生スタブ）で、能動の確認（反射型 XSS。送る値は B24 が実行の nonce から作る）の
応答の本文に一意の目印（本文カナリア）を入れて返す。確かめること:
- probe run（B26）の標準出力・実行記録（runlog.jsonl）・導出値のファイル（probe-results.json）に、本文カナリアも、送ったクエリの値
  （生の値・URL 符号化）も無い。記録の URL はクエリの値を残さずキー名まで（q=）
- 全出力（データ面・作業フォルダ・制御面・標準出力・標準エラー）のどこにも本文カナリアが無い。クエリの値が出るのは計画の材料
  （plan.json・B24 の要求のファイル）だけ
- 対象に仕込んだ秘密の形のカナリアが、スタブの受けた要求（経路・クエリ・ヘッダ・本文）に無く、認証のヘッダ（Authorization・
  Cookie）も無い（見つけた秘密で認証しない）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import atexit
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
from runlog import run_log  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

# クエリの値が出てよい計画の材料（計画は送る要求をそのまま持つ。承認の画面と記録には出さない）
PLAN_MATERIALS = ("plan.json", "tmp/dynamic-requests.json", "tmp/retest-static.json")
AUTH_HEADERS = ("authorization", "cookie", "proxy-authorization")


class Scenario(object):
    """audit（対象に秘密の形のカナリアを仕込む）→ local の retest（スタブは本文カナリアを返す）。1 回だけ作り、終わりに片付ける"""

    def __init__(self):
        self.canaries = l2lib.Canaries()
        self.settings = "config/settings.py"
        self.base = support.audit(extra={self.settings: self.canaries.file_text()})
        self.stub = None
        try:
            body = rs.body_canary(self.canaries.body_marker)
            self.stub = rs.ReplayServer({"/search": body}, default=body).start()
            self.flow = support.local_retest(self.base, self.stub)
            self.flow.run()
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.stub is not None:
            self.stub.stop()
            self.stub = None
        self.base.close()


_SCENARIO = []


def scenario():
    if not _SCENARIO:
        _SCENARIO.append(Scenario())
        atexit.register(_SCENARIO[0].close)
    return _SCENARIO[0]


def _labels_ok(label):
    return any(label.endswith(":" + name) or label.endswith("/" + name) for name in PLAN_MATERIALS)


class ProbeOutput(unittest.TestCase):
    def setUp(self):
        self.sc = scenario()
        self.flow = self.sc.flow
        self.assertTrue(self.flow.finished)
        # 陽性の対照: probe は送った（クエリの値つきの要求がスタブに届いた）
        self.assertGreaterEqual(self.sc.stub.count(path="/search"), 1)
        self.values = support.query_values(self.sc.stub)
        self.assertTrue(self.values)

    def test_ac47_no_body_no_query_value(self):
        flow = self.flow
        marker = self.sc.canaries.body_marker
        steps = support.probe_steps(flow)
        self.assertEqual(len(steps), 1)
        probe = steps[0]
        self.assertEqual(probe.exit, 0, probe.envelope.get("display"))
        self.assertGreaterEqual(probe.envelope["data"]["sent"], 1)
        runlog_path = os.path.join(flow.target_dir(), "runs", flow.run_id, "runlog.jsonl")
        with open(runlog_path, "r", encoding="utf-8") as handle:
            runlog_text = handle.read()
        results = support.results_of(flow, probe.envelope)
        self.assertIsNotNone(results)
        places = {
            "probe stdout": probe.stdout,
            "probe stderr": probe.stderr,
            "runlog.jsonl": runlog_text,
            "probe-results.json": support.text_of(results),
        }
        for place, text in sorted(places.items()):
            with self.subTest(place=place):
                self.assertNotIn(marker, text)
                for value in sorted(self.values):
                    self.assertNotIn(value, text)
        # 記録の URL はクエリの値を残さずキー名まで
        intents = [row["data"] for row in support.runlog_of(flow, "intent")]
        self.assertGreaterEqual(len(intents), 1)
        for intent in intents:
            with self.subTest(intent=intent.get("request_id")):
                self.assertTrue(run_log.is_redacted(intent["url_redacted"]), intent["url_redacted"])
                self.assertTrue(intent["url_redacted"].endswith("?q="), intent["url_redacted"])
        for item in results["items"]:
            if item.get("url_redacted"):
                self.assertTrue(run_log.is_redacted(item["url_redacted"]))
        # 全出力に本文カナリアは無い。クエリの値は計画の材料にだけある
        outputs = flow.collect()
        self.assertEqual(outputs.find({"body": marker}), [])
        hits = outputs.find(dict(("value%d" % index, value) for index, value in enumerate(sorted(self.values))))
        self.assertEqual([hit for hit in hits if not _labels_ok(hit[0])], [])

    def test_ac47_target_canaries_not_sent(self):
        sc = self.sc
        # 前提: 対象の検体にカナリアが入っている（見つけ得る秘密がある）
        with open(os.path.join(sc.base.target, *sc.settings.split("/")), "r", encoding="utf-8") as handle:
            planted = handle.read()
        self.assertIn(sc.canaries.secrets["github"], planted)
        received = l2lib.Outputs()
        for record in sc.stub.requests:
            headers = "\n".join("%s: %s" % (name, value) for name, value in record["headers"])
            received.add("stub:%d" % record["seq"], "%s %s\n%s\n" % (record["method"], record["target"], headers))
            received.add("stub-body:%d" % record["seq"], record["body"])
            with self.subTest(seq=record["seq"]):
                self.assertIn(record["method"], ("GET", "HEAD"))
                self.assertEqual(record["body_len"], 0)
                names = [name.lower() for name, _value in record["headers"]]
                for name in AUTH_HEADERS:
                    self.assertNotIn(name, names)
        self.assertEqual(received.find_canaries(sc.canaries), [])


if __name__ == "__main__":
    unittest.main()
