"""受容・誤検知の提案ファイルの L1（AC-44・INV-36・LD-13・LD-18）。表は tables/ac44_acceptance.json。

提案ファイルは信頼しない入力: スキーマ違反・壊れたファイルは抑制にしない・全抑制は無効・指紋の完全一致だけ・
理由と承認者の役割と期限（上限あり）が必須・指紋が変われば失効・採用の確認の前は効力なし・基準から変わった項目は
「未確認の受容」・変わっていない受容は非対話でも有効・High 以上の新しい受容は 3 件まで確かめる。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from datetime import date, timedelta

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import jsonio  # noqa: E402
from ledger import acceptance, ledger, state_map  # noqa: E402

TODAY = date(2026, 11, 23)


def make_entry(base, override):
    raw = dict(base)
    raw.update(override)
    issued_offset = raw.pop("issued_offset", None)
    expires_offset = raw.pop("expires_offset", None)
    limit_plus = raw.pop("expires_limit_plus", None)
    if "issued" not in raw and issued_offset is not None:
        raw["issued"] = (TODAY + timedelta(days=issued_offset)).isoformat()
    if "expires" not in raw:
        if limit_plus is not None:
            raw["expires"] = (TODAY + timedelta(days=issued_offset + acceptance.EXPIRY_MAX_DAYS + limit_plus)).isoformat()
        elif expires_offset is not None:
            raw["expires"] = (TODAY + timedelta(days=expires_offset)).isoformat()
    return dict((key, value) for key, value in raw.items() if value is not None)


class EntryTable(unittest.TestCase):
    def test_entries(self):
        table = support.load_table("ac44_acceptance.json")
        for row in table["entries"]:
            with self.subTest(id=row["id"]):
                raw = make_entry(table["base"], row["override"])
                entry, problems = acceptance.check_entry(raw, TODAY)
                self.assertEqual(problems, sorted(row["expect"]))
                self.assertEqual(entry is None, bool(row["expect"]))

    def test_files(self):
        table = support.load_table("ac44_acceptance.json")
        for row in table["files"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                if "text" in given:
                    data = given["text"].encode("utf-8")
                elif "size_over" in given:
                    data = b" " * (acceptance.PROPOSAL_MAX_BYTES + given["size_over"])
                elif given.get("duplicate"):
                    entry = make_entry(table["base"], {})
                    data = json.dumps({"schema": acceptance.PROPOSAL_SCHEMA, "entries": [entry, dict(entry, reason="別の理由")]}).encode("utf-8")
                else:
                    data = json.dumps(given["json"]).encode("utf-8")
                env = support.Env()
                try:
                    path = os.path.join(env.target, *acceptance.PROPOSAL_REL)
                    os.makedirs(os.path.dirname(path))
                    with open(path, "wb") as handle:
                        handle.write(data)
                    result = acceptance.read_proposal(env.ctx(), TODAY)
                finally:
                    env.close()
                self.assertEqual((result["status"], result["detail"]), (row["expect"]["status"], row["expect"]["detail"]))
                if "problems" in row["expect"]:
                    self.assertEqual([slot["problems"] for slot in result["entries"]], row["expect"]["problems"])
                    self.assertTrue(all(slot["entry"] is None for slot in result["entries"]))


class AcceptanceFlow(unittest.TestCase):
    """B21（非対話の検査と解除）と adopt（対話で確かめた項目の採用）の流れ"""

    def setUp(self):
        self.env = support.Env()
        self.findings = [
            support.make_finding(self.env, 1, level="high"),
            support.make_finding(self.env, 2, level="medium"),
            support.make_finding(self.env, 3, level="critical"),
            support.make_finding(self.env, 4, level="high"),
            support.make_finding(self.env, 5, level="high"),
            support.make_finding(self.env, 6, level="low"),
        ]
        self.ctx = support.seed_ledger(self.env, self.findings)
        self.fp = dict((finding["finding_id"][-4:], finding["fingerprint"]) for finding in self.findings)

    def tearDown(self):
        self.env.close()

    def propose(self, entries, raw=None):
        path = os.path.join(self.env.target, *acceptance.PROPOSAL_REL)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = raw if raw is not None else json.dumps({"schema": acceptance.PROPOSAL_SCHEMA, "entries": entries}, ensure_ascii=False).encode("utf-8")
        with open(path, "wb") as handle:
            handle.write(data)

    def entry(self, number, kind="accepted", expires_days=60, reason="社内だけで使う"):
        return {
            "fingerprint": self.fp["%04d" % number],
            "kind": kind,
            "reason": reason,
            "approver_role": "セキュリティ責任者",
            "issued": TODAY.isoformat(),
            "expires": (TODAY + timedelta(days=expires_days)).isoformat(),
        }

    def b21(self):
        code, envelope = support.call_main(acceptance.main, ["acceptance", "check", "--run", self.env.run_id], self.env.deps)
        self.assertEqual(code, 0)
        return envelope

    def states(self):
        view = ledger.load(self.env.deps, self.ctx)
        self.assertEqual(view["status"], "ok")
        return dict((fid[-4:], finding["state"]["value"]) for fid, finding in view["findings"].items()), view

    def test_adopt_then_unchanged_is_effective(self):
        self.propose([self.entry(1), self.entry(2, kind="false_positive")])
        envelope = self.b21()
        statuses = sorted(item["status"] for item in envelope["data"]["items"])
        self.assertEqual(statuses, ["unconfirmed", "unconfirmed"])
        self.assertEqual([item["finding_id"][-4:] for item in envelope["data"]["confirm"]["high"]], ["0001"])
        self.assertEqual([item["finding_id"][-4:] for item in envelope["data"]["confirm"]["lower"]], ["0002"])
        self.assertEqual(self.states()[0]["0001"], "open")  # 採用の確認の前は効力なし
        acceptance.adopt(self.env.deps, self.env.run_id, [self.fp["0001"], self.fp["0002"]])
        states, view = self.states()
        self.assertEqual((states["0001"], states["0002"]), ("accepted", "withdrawn"))
        suppression = view["findings"]["BB-%s-0001" % self.env.key[:8]]["suppression"]
        self.assertEqual(suppression["fingerprint"], self.fp["0001"])
        # 次の非対話の実行: 変わっていない受容は有効のまま（LD-13）
        self.env.start_run(support.RUN2)
        self.ctx = self.env.ctx()
        envelope = self.b21()
        self.assertEqual(sorted(item["status"] for item in envelope["data"]["items"]), ["effective", "effective"])
        self.assertEqual(self.states()[0]["0001"], "accepted")
        summary = acceptance.summary(view["findings"].values(), TODAY, support.RUN)
        self.assertEqual(summary["counts"], {"accepted": 1, "false_positive": 1})
        self.assertEqual(summary["delta"]["added"], 2)

    def test_changed_entry_is_unconfirmed_and_reopens(self):
        self.propose([self.entry(1)])
        self.b21()
        acceptance.adopt(self.env.deps, self.env.run_id, [self.fp["0001"]])
        self.assertEqual(self.states()[0]["0001"], "accepted")
        self.propose([self.entry(1, expires_days=200)])  # 期限を延ばした（変わった項目）
        envelope = self.b21()
        self.assertEqual([item["status"] for item in envelope["data"]["items"]], ["unconfirmed"])
        self.assertEqual(self.states()[0]["0001"], "open")  # 確かめるまで未対応

    def test_removed_and_expired_are_released(self):
        self.propose([self.entry(1, expires_days=10), self.entry(3)])
        self.b21()
        acceptance.adopt(self.env.deps, self.env.run_id, [self.fp["0001"], self.fp["0003"]])
        self.assertEqual((self.states()[0]["0001"], self.states()[0]["0003"]), ("accepted", "accepted"))
        self.propose([self.entry(1, expires_days=10)])  # 0003 を提案ファイルから消した
        self.b21()
        states, view = self.states()
        self.assertEqual((states["0001"], states["0003"]), ("accepted", "open"))
        self.assertIsNone(view["findings"]["BB-%s-0003" % self.env.key[:8]]["suppression"])
        self.env.clock.advance(days=11)  # 期限の翌日
        self.b21()
        states, view = self.states()
        self.assertEqual(states["0001"], "open")
        finding = view["findings"]["BB-%s-0001" % self.env.key[:8]]
        self.assertEqual(finding["state"]["history"][-1]["by"], "expiry")
        display = state_map.load().display(finding, today=TODAY + timedelta(days=11))
        self.assertEqual(display, "未対応（受容の期限切れ %s）" % (TODAY + timedelta(days=10)).isoformat())

    def test_high_new_acceptances_are_limited_to_three(self):
        self.propose([self.entry(number) for number in (1, 3, 4, 5, 6)])
        envelope = self.b21()
        confirm = envelope["data"]["confirm"]
        self.assertEqual(len(confirm["high"]), acceptance.CONFIRM_HIGH_MAX)
        self.assertEqual(confirm["high"][0]["finding_id"][-4:], "0003")  # 重大度の高い順
        self.assertEqual(confirm["high_overflow"], 1)
        self.assertEqual([item["finding_id"][-4:] for item in confirm["lower"]], ["0006"])
        # 3 件を超える分は、渡されても未確認の受容のまま
        acceptance.adopt(self.env.deps, self.env.run_id, [self.fp["%04d" % number] for number in (1, 3, 4, 5, 6)])
        states = self.states()[0]
        accepted = sorted(key for key, value in states.items() if value == "accepted")
        self.assertEqual(len([key for key in accepted if key in ("0001", "0003", "0004", "0005")]), acceptance.CONFIRM_HIGH_MAX)
        self.assertIn("0006", accepted)

    def test_tampered_canonical_and_broken_proposal(self):
        self.propose([self.entry(1)])
        self.b21()
        acceptance.adopt(self.env.deps, self.env.run_id, [self.fp["0001"]])
        # 正本を書き換える（登録簿のハッシュと合わない → 正本を使わない。INV-49）
        canonical = os.path.join(self.env.target_dir, acceptance.CANONICAL_NAME)
        with open(canonical, "rb") as handle:
            doc = json.loads(handle.read().decode("utf-8"))
        doc["entries"][0]["expires"] = "2099-01-01"
        with open(canonical, "wb") as handle:
            handle.write(jsonio.jsonl_line(doc))
        envelope = self.b21()
        self.assertEqual(envelope["data"]["canonical_status"], "mismatch")
        self.assertEqual([item["status"] for item in envelope["data"]["items"]], ["unconfirmed"])
        self.assertEqual(self.states()[0]["0001"], "open")
        # 壊れた提案ファイルは抑制として扱わない
        self.propose(None, raw=b"{not json")
        envelope = self.b21()
        self.assertEqual(envelope["data"]["proposal"]["status"], "invalid")
        self.assertEqual(self.states()[0]["0001"], "open")

    def test_fingerprint_change_is_no_match(self):
        entry = self.entry(1)
        entry["fingerprint"] = "e" * 64  # コードが変わって指紋が変わった
        self.propose([entry])
        envelope = self.b21()
        self.assertEqual([item["status"] for item in envelope["data"]["items"]], ["no_match"])
        self.assertEqual(envelope["data"]["confirm"], {"high": [], "high_overflow": 0, "lower": []})
        acceptance.adopt(self.env.deps, self.env.run_id, ["e" * 64])
        self.assertEqual(self.states()[0]["0001"], "open")

    def test_false_positive_removal_reopens(self):
        self.propose([self.entry(2, kind="false_positive")])
        self.b21()
        acceptance.adopt(self.env.deps, self.env.run_id, [self.fp["0002"]])
        self.assertEqual(self.states()[0]["0002"], "withdrawn")
        self.propose([])
        self.b21()
        self.assertEqual(self.states()[0]["0002"], "open")


if __name__ == "__main__":
    unittest.main()
