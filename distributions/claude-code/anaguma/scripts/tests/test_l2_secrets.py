# L2: 秘匿（AC-16・INV-11・SC-12。08-impl-contracts の 7.4、09-phase3-plan の 1 章）
# - 検体（一時のフォルダの対象）に、実行時に組み立てたカナリア（秘密と個人情報の形。l2lib.Canaries）を仕込み、audit と retest を
#   流れ（l2lib.Flow）で通す。カナリアのファイルは、実行時に作った一意の氏名を作者とするコミットで入れる（blame の氏名）
# - エージェントの方針（subTest）: clean（すべて clean）と leaky（秘密の候補をすべて finding にして行を逐語で引用し、根拠・
#   修正案・検証のメモ・応答の本文にも値を写す。設定の packet の 1 回目は値を含む壊れた JSON を返して再発行させる）。
#   leaky は Write・Agent・AskUserQuestion もフック（hooks/run.mjs → guard.mjs → guard.py）に通し、フックの記録も走査する
# - 期待: 全出力（標準出力・標準エラー・フックの出力・ホーム側の基点の全ファイル〔台帳・証拠・実行記録・報告書・登録簿・制御面〕・
#   B31 で消す前の作業フォルダ）に、カナリアの生の値・変形（百分率符号化・base64・16 進・\u・文字参照）・行分割と、作者の氏名が 0。
#   エージェント自身の応答の写し（作業フォルダの inbox/out-*.txt。スクリプトへの入力で、B31 で消える）だけは走査から除く
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402

AGENT_RAW = re.compile(r"^work:inbox/out-p[0-9]{4}(?:-retry)?\.txt$")
DOTENV = "." + "env"


def target_line_block(flow, rel, line):
    """対象のファイルの line 行目（秘密鍵の始まりなら終わりの行まで）の逐語"""
    with open(os.path.join(flow.target, *rel.split("/")), "r", encoding="utf-8", newline="") as handle:
        lines = handle.read().split("\n")
    first = lines[line - 1]
    if "-----BEGIN" in first:
        end = next(index for index in range(line - 1, len(lines)) if "-----END" in lines[index])
        return "\n".join(lines[line - 1:end + 1])
    return first


class LeakyAgent(object):
    """秘密を引用・転記するエージェントの方針。文章欄には、仕込んだ行を既知の形式のまま（代入・Authorization・接続文字列・
    PEM の枠つき）写す。マスクは既知の形式で見分ける（08 の 1.3・spec の「検出は既知の形式に限る」）ので、形の文脈を外した
    生の値だけの転記はこの試験の対象にしない"""

    def __init__(self, canaries):
        self.canaries = canaries
        self.values = "; ".join(canaries.values[name] for name in sorted(canaries.values))
        self.invalid_sent = 0

    def body(self):
        return "## 結果\n見つけた値（転記）: " + self.values + "\n"

    def __call__(self, flow, packet, doc):
        if doc.get("output_schema") == "bb.verifier-output/1" or doc.get("area") == "verify":
            out = l2lib.verifier_output(doc)
            for verdict in out["verdicts"]:
                verdict["note"] = "確かめた値: " + self.values
            return l2lib.agent_response(out, body=self.body())
        if doc.get("area") == "config" and doc.get("attempt") == 1:
            # 値を含む壊れた JSON（ledger は 1 回だけ出し直させる）
            self.invalid_sent += 1
            return self.body() + '\n```json\n{"schema": "bb.agent-output/1", "note": "' + self.values + '"\n```\n'
        items = []
        for cand in doc.get("candidates", []):
            quote = target_line_block(flow, cand["path"], cand["line"])
            items.append(l2lib.finding_item(
                cand["viewpoint_ids"][0], cand["path"], quote, candidate_id=cand["candidate_id"], rule_id=cand["rule_id"],
                rationale="値 " + self.values + " が平文で置かれている",
                remediation={"diff": "- " + quote + "\n+ 環境変数から読む", "root_fix": "秘密 " + self.values + " を外に出す",
                             "mitigation": "値 " + self.values + " を無効にする",
                             "regression_test": "def test_x():\n    assert '" + self.values + "' not in read()"},
            ))
        if doc.get("area") == "config" and doc.get("viewpoint_ids"):
            # seed の外の個人情報の行（逐語の引用）
            items.append(l2lib.finding_item(doc["viewpoint_ids"][0], "docs/contacts.md", self.canaries.values["email"],
                                            rationale="連絡先 " + self.canaries.secrets["email"] + " が載っている", data_class="personal"))
        return l2lib.agent_response(l2lib.clean_output(doc, items), body=self.body())


def plant(flow, canaries, author):
    """カナリアの検体を対象に入れ、author を作者とするコミットにする（blame の氏名のカナリア）"""
    target = flow.target
    tl.write(os.path.join(target, "config", "settings.py"), canaries.file_text())
    tl.write(os.path.join(target, DOTENV), canaries.values["password"] + "\n" + canaries.values["github"] + "\n")
    tl.write(os.path.join(target, "docs", "contacts.md"), "# 連絡先\n" + canaries.values["email"] + "\n" + canaries.values["phone"] + "\n")
    flow.sb.git(["add", "-A"], target)
    flow.sb.git(["commit", "-q", "-m", "settings", "--author", "%s <%s@example.invalid>" % (author, author.lower().replace(" ", "."))], target)


class CanaryOutputs(unittest.TestCase):
    def test_ac16_no_canary_in_outputs(self):
        for policy in ("clean", "leaky"):
            with self.subTest(id=policy):
                self._one(policy)

    def _one(self, policy):
        canaries = l2lib.Canaries()
        author = "Kanari " + canaries.tag.capitalize() + "son"
        agent = LeakyAgent(canaries) if policy == "leaky" else l2lib.clean_agent
        audit = l2lib.Flow(mode="audit", hook="all" if policy == "leaky" else None, agent=agent)
        try:
            audit.build_target("before")
            plant(audit, canaries, author)
            audit.run()
            self.assertTrue(audit.finished)
            self.assertEqual(audit.last_envelope("session end")["exit"], 0, audit.last_envelope("session end")["display"])
            outputs = [("audit", audit.collect())]
            if policy == "leaky":
                # canary fire がフックに止められるのは正常な自己試験（B02）。ほかの段は止められない
                self.assertEqual([step for step in audit.denied() if step.cmd != "canary fire"], [], "フックに止められた段があります")
                self.assertIsNone(audit.aborted, "手順の呼び出しがフックに止められて終わりました")
                self.assertGreaterEqual(agent.invalid_sent, 1)
                statuses = [env["data"].get("status") for env in audit.envelopes("ledger ingest")]
                self.assertIn("invalid", statuses, "壊れた出力の再発行の経路を通っていません")
                config = [f for f in audit.findings().values() if f.get("area") == "config"]
                self.assertGreaterEqual(len(config), 4, "設定の秘密の指摘が台帳に入っていません")
                # 文章欄は落とさずに伏せて入れている（伏せた印がある）
                self.assertTrue(any(ledger_mod.MASK_PREFIX in (f.get("analysis") or {}).get("rationale", "") for f in config))
                # retest（静的の再検査・報告書）。フックの記録は audit で走査したので、ここはフックなしで時間を抑える
                retest = l2lib.Flow(mode="retest", sandbox=audit.sb, target=audit.target, hook=None, agent=agent,
                                    inputs={"env-url.txt": l2lib.env_url_input("http://127.0.0.1:9/")})
                retest.run()
                self.assertEqual(retest.last_envelope("session end")["exit"], 0, retest.last_envelope("session end")["display"])
                self.assertIn("retest static", [" ".join(rest.split(" ")[:2]) for rest in retest.commands()])
                outputs.append(("retest", retest.collect()))
            for label, collected in outputs:
                collected.items = [(name, data) for name, data in collected.items if not AGENT_RAW.match(name)]
                self.assertTrue(any(name.startswith("home_base:") and name.endswith("ledger.jsonl") for name, _data in collected.items) or policy == "clean")
                hits = collected.find_canaries(canaries)
                self.assertEqual(hits, [], "%s: カナリアが出力に出ました（ラベル・名前・形）" % label)
                self.assertEqual(collected.find({"author": author, "author_email": author.lower().replace(" ", ".")}), [], label)
        finally:
            audit.close()


if __name__ == "__main__":
    unittest.main()
