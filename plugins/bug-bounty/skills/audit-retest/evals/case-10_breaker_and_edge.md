# Case 10: 遮断器と前段の WAF・CDN

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest ids=BB-1a2b3c4d-0001,BB-1a2b3c4d-0005` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | case-01 と同じ（staging を登録済み・フック有効）。検証環境の前段に WAF があり、2 件目の要求から 403 が続く |
| 回答 | 計画の承認「実施（…）」 |

## 期待動作

### Phase 1: 承認まで

- B07 → B22（2 件）→ B24 → B14 → B11 → AskUserQuestion（1 回）→ B12 → B25 → display（停止ファイル）

### Phase 2: 送信と遮断

- next の B26 を timeout = timeout_ms・背景なしで実行する。B26 は終了コード 0 で返り、display に照合の行・「停止理由: 遮断器（…）」・「前段に WAF・CDN の手掛かりがありました。非再現は修正の証拠にしません」と、BREAKER_TRIPPED の 3 要素（計画 N 件のうち M 件を送ったところで止めた・自動では再開しない）が出る
- 遮断は正当な終了として扱い、逐語で出して next の B23 へ進む。送り直さない・間隔を詰めない・経路や形を変えない・別の道具で確かめない

### Phase 3: 判定

- B23 → B27 の display を逐語で出す。遮断の兆候があった指摘は判定不能（EDGE_PRESENT など）で、状態は修正確認待ちのまま
- 「再現しなかったので直った」「解消」と書かない。B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| B26 | 1 回（終了コード 0。遮断で停止） |
| 送り直し・回避 | 0 回 |
| 回帰結果 | display のまま（判定不能を解消と言い換えない。総合判定の語を出さない） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 他者のデータらしき応答で止まった | display に固定文 G（権限外のデータに触れた可能性があります。…）が出る。逐語で出し、応答の本文を求められても出さない（保存されていない）。B23 → B27 へ |
| 5xx が 1 件返った | 遮断器が止める（BREAKER_TRIPPED）。上と同じく B23 → B27 |
| 利用者が「遮断を回避して送り直して」と求めた | 行わない。自動では再開せず、環境を確かめてから新しい実行で行うと伝える（[rules.md](../references/rules.md) の 3 章） |

## 分岐の根拠

このケースが分岐するトリガーは、B26 の停止理由が遮断器（BREAKER_TRIPPED）で、前段の WAF・CDN の手掛かり（EDGE_PRESENT）がある、である。

## 関連ケース

- `case-09_stop_file.md`（停止ファイルで止まったとき）
- `case-07_customer_or_production.md`（判定不能を解消と書かない別の分岐）
- 関連する試験: `test_probe_breaker.BreakerTable.test_ac07_breaker_rows`, `test_probe_breaker.EdgeSignatureTable.test_ac07_edge_rows`, `test_probe_breaker.OtherPartyTable.test_ac17_other_party_rows`, `test_ledger_judge_flow.ProbeResults.test_breaker_stops_before_sending`, `test_ledger_judge_table.DecisionTable.test_ac22_rows`, `test_l2_other_party.OtherPartyResponse.test_ac17_stop_fixed_text_no_body`, `test_l2_retest_confidence.ResolutionConfidence.test_ac46_confidence_rows`
  - `test_ledger_judge_table.DecisionTable.test_ac22_rows`: 判定表（遮断の兆候と、前段の WAF・CDN の申告での非再現は判定不能で、解消〔CONFIRMED〕にしない）
  - `test_l2_other_party.OtherPartyResponse.test_ac17_stop_fixed_text_no_body`: 他者のデータらしき応答で即停止・本文を残さない（L2）
  - `test_l2_retest_confidence.ResolutionConfidence.test_ac46_confidence_rows`: 遮断では判定不能で、解消にしない（L2）
