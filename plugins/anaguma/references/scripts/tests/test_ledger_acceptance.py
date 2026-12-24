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


class FlowBase(unittest.TestCase):
    """台帳に指摘 6 件（High・Medium・Critical・High・High・Low）を入れた環境と、提案ファイル・B21 の部品"""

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


class AcceptanceFlow(FlowBase):
    """B21（検査と解除）と adopt（対話で確かめた項目の採用）の流れ"""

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


class AcceptanceQuestion(FlowBase):
    """B21 と質問（scope/ask.py の B11・B12）の受け渡し: tmp/acceptance-check.json の候補（High 以上の新しい受容は 3 件まで・
    High 未満は lower の key）・B12 の回答（tmp/acceptance-answer.json）の反映・非対話は質問しない（LD-13・LD-18）。
    読み手と書き手は scope/ask.py の acceptance_material・acceptance_question・write_acceptance_answer をそのまま使う"""

    def fid(self, number):
        return "BB-%s-%04d" % (self.env.key[:8], number)

    def answer(self, confirmed, unconfirmed=(), at=None, mode="interactive"):
        doc = {
            "schema": acceptance.ANSWER_SCHEMA,
            "run_id": self.env.run_id,
            "mode": mode,
            "question_hash": "d" * 64 if mode == "interactive" else None,
            "confirmed": list(confirmed),
            "unconfirmed": list(unconfirmed),
            "overflow": 0,
            "at": at or support.iso(self.env.clock.now()),
        }
        with open(acceptance.answer_path(self.env.deps, self.env.run_id), "wb") as handle:
            handle.write(jsonio.jsonl_line(doc))

    def check_doc(self):
        with open(acceptance.check_path(self.env.deps, self.env.run_id), encoding="utf-8") as handle:
            return json.load(handle)

    def test_candidates_match_the_ask_reader(self):
        from scope import ask

        self.propose([self.entry(number) for number in (1, 2, 3, 4, 5, 6)])
        envelope = self.b21()
        doc = self.check_doc()
        self.assertEqual((doc["schema"], doc["run_id"], doc["status"]), (acceptance.CHECK_SCHEMA, self.env.run_id, "ok"))
        # High 以上は 4 件あるので 3 件だけ（重大度の高い順）。超えた 1 件は未確認の受容のまま。High 未満は lower の key
        self.assertEqual([item["key"] for item in doc["candidates"]], [self.fid(3), self.fid(1), self.fid(4)])
        self.assertEqual((doc["overflow"], doc["lower"]), (1, [self.fid(2), self.fid(6)]))
        candidates, lower, overflow = ask.acceptance_material(self.env.deps, self.env.run_id)
        self.assertEqual([item["key"] for item in candidates], [self.fid(3), self.fid(1), self.fid(4)])
        self.assertEqual((lower, overflow), ([self.fid(2), self.fid(6)], 1))
        for item in candidates:
            self.assertLessEqual(len(item["label"]), acceptance.LABEL_MAX)
            self.assertLessEqual(len(item["description"]), acceptance.DESCRIPTION_MAX)
        self.assertIsNotNone(ask.acceptance_question(candidates, lower))
        self.assertEqual(envelope["data"]["candidates"], doc["candidates"])
        # High 以上が 1 件だけ: 候補 1 件と、High 未満の key
        self.propose([self.entry(1), self.entry(2), self.entry(6)])
        self.b21()
        doc = self.check_doc()
        self.assertEqual(([item["key"] for item in doc["candidates"]], doc["lower"]), ([self.fid(1)], [self.fid(2), self.fid(6)]))
        self.assertEqual(doc["mapping"][self.fid(2)]["fingerprints"], [self.fp["0002"]])

    def test_answer_is_applied_by_the_second_b21(self):
        from scope import ask

        self.propose([self.entry(1), self.entry(3), self.entry(2)])
        self.b21()
        doc = self.check_doc()
        self.assertEqual(([item["key"] for item in doc["candidates"]], doc["lower"]), ([self.fid(3), self.fid(1)], [self.fid(2)]))
        self.env.clock.advance(seconds=30)
        # B12 の asset が書く回答（0003 と「High 未満をまとめて採用」を選び、0001 は選ばなかった）
        written = ask.write_acceptance_answer(
            self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["accept:" + self.fid(3), "lower_all"]}}
        )
        self.assertEqual(sorted(written["confirmed"]), sorted([self.fid(3), self.fid(2)]))
        # 一括の採用で採った鍵は、質問の時の Medium と Low の鍵として別の欄にも残す
        self.assertEqual(written["lower_all_keys"], [self.fid(2)])
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 2))
        states = self.states()[0]
        self.assertEqual((states["0003"], states["0002"], states["0001"]), ("accepted", "accepted", "open"))
        # 同じ実行でもう一度呼んでも、同じ回答を二度反映せず、質問の候補も出さない
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["status"], envelope["data"]["candidates"]), ("checked", "answered", []))
        self.assertEqual(self.states()[0]["0001"], "open")
        # 次の実行（非対話でも）: 確かめた受容は変わっていないので有効のまま
        self.env.start_run(support.RUN2)
        self.ctx = self.env.ctx()
        self.env.set_attended("non_interactive")
        envelope = self.b21()
        statuses = dict((item["finding_id"][-4:], item["status"]) for item in envelope["data"]["items"])
        self.assertEqual(statuses, {"0001": "unconfirmed", "0002": "effective", "0003": "effective"})
        self.assertEqual(self.states()[0]["0003"], "accepted")

    def change_levels(self, levels):
        """質問の後に台帳の指摘の重大度を変える（取り込みなどで変わった形。levels は番号 → 重大度）"""

        def changes(current):
            out = []
            for number, level in sorted(levels.items()):
                finding = dict(current[self.fid(int(number))])
                finding["severity"] = dict(finding["severity"], level=level)
                out.append(("update", finding))
            return out

        ledger.commit(self.env.deps, self.ctx, changes)

    def test_bulk_choice_skips_items_raised_after_the_question(self):
        # 一括の採用（Medium と Low をまとめて採用）は、採用の時に計算し直した Medium と Low に残る項目だけを採る。質問の後に重大度が
        # High 以上・未分類に変わった項目は採用しない（1 件ずつ確かめる側の項目になる）。変わらなかった項目は採る
        from scope import ask

        self.propose([self.entry(1), self.entry(2), self.entry(6)])
        self.b21()
        self.assertEqual(self.check_doc()["lower"], [self.fid(2), self.fid(6)])
        self.env.clock.advance(seconds=30)
        written = ask.write_acceptance_answer(self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["lower_all"]}})
        self.assertEqual(written["lower_all_keys"], [self.fid(2), self.fid(6)])
        self.change_levels({"2": "high"})
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 1))
        states = self.states()[0]
        self.assertEqual((states["0002"], states["0006"], states["0001"]), ("open", "accepted", "open"))

    def test_bulk_choice_skips_items_without_a_level_after_the_question(self):
        from scope import ask

        self.propose([self.entry(2), self.entry(6)])
        self.b21()
        self.env.clock.advance(seconds=30)
        ask.write_acceptance_answer(self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["lower_all"]}})
        self.change_levels({"2": "unclassified", "6": "critical"})
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 0))
        states = self.states()[0]
        self.assertEqual((states["0002"], states["0006"]), ("open", "open"))

    def test_bulk_restriction_without_the_field(self):
        # 別の欄の無い回答（一括の採用の鍵を confirmed にだけ持つ形）でも、質問の時に一括の選択肢にだけ出した鍵は、計算し直した Medium と
        # Low の中だけで採る
        self.propose([self.entry(2), self.entry(6)])
        self.b21()
        self.env.clock.advance(seconds=30)
        self.answer([self.fid(2), self.fid(6)])
        self.change_levels({"2": "high"})
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 1))
        states = self.states()[0]
        self.assertEqual((states["0002"], states["0006"]), ("open", "accepted"))

    def test_individual_choice_is_kept_when_the_level_drops(self):
        # 1 件ずつ確かめた項目（High 以上）は、質問の後に重大度が下がっても採る（利用者がその項目を見て選んだ）
        from scope import ask

        self.propose([self.entry(1), self.entry(6)])
        self.b21()
        self.env.clock.advance(seconds=30)
        written = ask.write_acceptance_answer(self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["accept:" + self.fid(1)]}})
        self.assertEqual((written["confirmed"], written["lower_all_keys"]), ([self.fid(1)], []))
        self.change_levels({"1": "medium"})
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 1))
        self.assertEqual(self.states()[0]["0001"], "accepted")

    def test_malformed_bulk_field_is_not_read(self):
        # 一括の採用の鍵の欄の形が違う回答は読まない（何も採用しない）
        self.propose([self.entry(1)])
        self.b21()
        self.env.clock.advance(seconds=30)
        self.answer([self.fid(1)])
        path = acceptance.answer_path(self.env.deps, self.env.run_id)
        with open(path, "rb") as handle:
            doc = json.loads(handle.read().decode("utf-8"))
        doc["lower_all_keys"] = "BB-x"
        with open(path, "wb") as handle:
            handle.write(jsonio.jsonl_line(doc))
        envelope = self.b21()
        self.assertEqual(envelope["data"]["phase"], "checked")
        self.assertEqual(self.states()[0]["0001"], "open")

    def test_answer_ignored_when_entry_changed_after_the_question(self):
        self.propose([self.entry(1)])
        self.b21()
        self.propose([self.entry(1, reason="質問の後に書き換えた理由")])
        self.env.clock.advance(seconds=30)
        self.answer([self.fid(1)])
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 0))
        self.assertEqual(self.states()[0]["0001"], "open")

    def test_old_answer_is_ignored(self):
        self.propose([self.entry(1)])
        self.answer([self.fid(1)], at=support.iso(self.env.clock.now()))
        self.env.clock.advance(seconds=30)
        envelope = self.b21()  # 回答が検査より前に書かれている（前の質問の回答）
        self.assertEqual(envelope["data"]["phase"], "checked")
        self.assertEqual(self.states()[0]["0001"], "open")

    def test_non_interactive_has_no_question(self):
        self.env.set_attended("non_interactive")
        self.propose([self.entry(1)])
        envelope = self.b21()
        self.assertEqual((envelope["data"]["status"], envelope["data"]["candidates"]), ("non_interactive", []))
        self.assertTrue(any("非対話" in line for line in envelope["display"]))
        self.env.clock.advance(seconds=30)
        self.answer([], [self.fid(1)], mode="non_interactive")  # B11 が非対話で書く記録（全件を未確認の受容）
        self.b21()
        self.assertEqual(self.states()[0]["0001"], "open")
        self.answer([self.fid(1)])  # 非対話の実行に対話の回答が置かれていても採用しない
        self.b21()
        self.assertEqual(self.states()[0]["0001"], "open")


class ListedInKevAcceptance(FlowBase):
    """KEV に載った依存と、悪性と報告された部品の新しい受容は、照会元の区分が Medium や Low でも High 以上として扱う。まとめての採用に入れず、1 件ずつ
    確かめる候補にする"""

    def setUp(self):
        self.env = support.Env()
        self.findings = [
            support.make_package(self.env, 1, "low", "firm", True), support.make_package(self.env, 2, "medium", "tentative", True),
            support.make_package(self.env, 3, "medium", "firm", False), support.make_package(self.env, 4, "low", "tentative", None),
        ]
        self.ctx = support.seed_ledger(self.env, self.findings)
        self.fp = dict((finding["finding_id"][-4:], finding["fingerprint"]) for finding in self.findings)

    def test_confirmed_one_by_one(self):
        self.propose([self.entry(number) for number in (1, 2, 3, 4)])
        confirm = self.b21()["data"]["confirm"]
        self.assertEqual([(item["finding_id"][-4:], item["severity"]) for item in confirm["high"]], [("0001", "critical"), ("0002", "high")])
        self.assertEqual([item["finding_id"][-4:] for item in confirm["lower"]], ["0003", "0004"])

    def test_malicious_is_marked_and_first(self):
        """悪性と報告された部品の受容は、同じ重大度の中で先に出し、気付かずに採用しないように、選択肢にそう書く"""
        rows = [{"status": "unconfirmed", "severity": "critical", "malicious": number == 3, "finding_id": "BB-x-%04d" % number, "entry": {"kind": "accepted", "expires": "2027-01-01"}}
                for number in (1, 2, 3)]
        labels = [acceptance.candidate_label(row) for row in acceptance.confirm_candidates(rows)["high"]]
        self.assertEqual(labels, ["BB-x-0003（悪性のコードの報告） を受容（期限 2027-01-01）", "BB-x-0001 を受容（期限 2027-01-01）", "BB-x-0002 を受容（期限 2027-01-01）"])
        evil, plain = support.make_package(self.env, 5, "unrated", "firm", False), support.make_package(self.env, 6, "unrated", "firm", False)
        evil["source"]["aliases"] = ["MAL-2026-0001"]
        entries = [{"index": index, "problems": [], "entry": dict(self.entry(1), fingerprint=finding["fingerprint"])} for index, finding in enumerate((evil, plain))]
        items, _removed = acceptance.evaluate({"entries": entries}, None, {"a": evil, "b": plain}, self.env.clock.now().date())
        self.assertEqual([(item["severity"], item["malicious"]) for item in items], [("critical", True), ("unrated", False)])

    def test_bulk_choice_does_not_adopt_them(self):
        from scope import ask

        self.propose([self.entry(number) for number in (1, 2, 3, 4)])
        self.b21()
        self.env.clock.advance(seconds=30)
        ask.write_acceptance_answer(self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["lower_all"]}})
        self.b21()
        states = self.states()[0]
        self.assertEqual([states["%04d" % number] for number in (1, 2, 3, 4)], ["open", "open", "accepted", "accepted"])


class NonLevelAcceptance(FlowBase):
    """重大度が未分類・未評価の指摘の新しい受容は、Medium と Low のまとめて採用（lower）に入れず、High 以上と同じく 1 件ずつ確かめる
    候補にする（並びは High 以上の後）。まとめて採用を選んでも採用しない。重大度の並び（priority_key）も Low より前"""

    def setUp(self):
        self.env = support.Env()
        self.findings = [
            support.make_finding(self.env, 1, level="unclassified"),
            support.make_finding(self.env, 2, level="low"),
            support.make_finding(self.env, 3, level="unrated"),
            support.make_finding(self.env, 4, level="high"),
            support.make_finding(self.env, 5, level="medium"),
        ]
        self.ctx = support.seed_ledger(self.env, self.findings)
        self.fp = dict((finding["finding_id"][-4:], finding["fingerprint"]) for finding in self.findings)

    def fid(self, number):
        return "BB-%s-%04d" % (self.env.key[:8], number)

    def test_non_levels_are_confirmed_one_by_one(self):
        self.propose([self.entry(number) for number in (1, 2, 3, 4, 5)])
        envelope = self.b21()
        confirm = envelope["data"]["confirm"]
        self.assertEqual([item["finding_id"][-4:] for item in confirm["high"]], ["0004", "0001", "0003"])
        self.assertEqual([item["finding_id"][-4:] for item in confirm["lower"]], ["0002", "0005"])
        with open(acceptance.check_path(self.env.deps, self.env.run_id), encoding="utf-8") as handle:
            doc = json.load(handle)
        self.assertEqual([item["key"] for item in doc["candidates"]], [self.fid(4), self.fid(1), self.fid(3)])
        self.assertEqual(doc["lower"], [self.fid(2), self.fid(5)])
        self.assertTrue(any("1 件ずつ確かめる" in line and "未分類・未評価" in line for line in envelope["display"]), envelope["display"])

    def test_bulk_choice_does_not_adopt_non_levels(self):
        from scope import ask

        self.propose([self.entry(number) for number in (1, 2, 3, 5)])
        self.b21()
        self.env.clock.advance(seconds=30)
        written = ask.write_acceptance_answer(self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["lower_all"]}})
        self.assertEqual(sorted(written["confirmed"]), [self.fid(2), self.fid(5)])
        self.b21()
        states = self.states()[0]
        self.assertEqual((states["0002"], states["0005"], states["0001"], states["0003"]), ("accepted", "accepted", "open", "open"))

    def test_missing_or_unknown_severity_is_one_by_one(self):
        # 重大度の欄が無い・一覧の外の値も、段の決まらない重大度として 1 件ずつの候補にする（低く扱わない）
        rows = [{"status": "unconfirmed", "severity": value, "finding_id": "BB-x-%04d" % index, "entry": {}}
                for index, value in enumerate((None, "bogus", "low", "medium", "critical"), 1)]
        confirm = acceptance.confirm_candidates(rows)
        self.assertEqual([row["finding_id"][-4:] for row in confirm["high"] + confirm["high_overflow"]], ["0005", "0001", "0002"])
        self.assertEqual([row["finding_id"][-4:] for row in confirm["lower"]], ["0003", "0004"])

    def test_priority_order_puts_non_levels_before_low(self):
        from ledger import severity

        findings = [{"finding_id": name, "severity": {"level": level}, "source": None}
                    for name, level in (("a", "low"), ("b", "unrated"), ("c", "medium"), ("d", "critical"), ("e", "unclassified"), ("f", "high"))]
        ordered = [item["finding_id"] for item in sorted(findings, key=severity.priority_key)]
        self.assertEqual(ordered, ["d", "f", "b", "e", "c", "a"])
        # 段の比べ（High 以上か）は変えない
        self.assertFalse(severity.at_least("unrated", "low"))
        self.assertEqual(severity.rank("unclassified"), 0)


class AcceptanceFirstRun(unittest.TestCase):
    def test_unregistered_target_has_no_candidates(self):
        """初回（対象がまだ登録簿に無い）は「候補なし」で終了コード 0（検査不能にしない）"""
        env = support.Env(register=False)
        try:
            path = os.path.join(env.target, *acceptance.PROPOSAL_REL)
            os.makedirs(os.path.dirname(path))
            entry = make_entry(support.load_table("ac44_acceptance.json")["base"], {})
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"schema": acceptance.PROPOSAL_SCHEMA, "entries": [entry, {"fingerprint": "*"}]}, handle)
            code, envelope = support.call_main(acceptance.main, ["acceptance", "check", "--run", env.run_id], env.deps)
            self.assertEqual((code, envelope["exit"]), (0, 0))
            self.assertEqual((envelope["data"]["status"], envelope["data"]["candidates"]), ("no_target", []))
            self.assertIn("無効 1 件", envelope["display"][0])
            with open(acceptance.check_path(env.deps, env.run_id), encoding="utf-8") as handle:
                doc = json.load(handle)
            self.assertEqual((doc["status"], doc["candidates"]), ("no_target", []))
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()
