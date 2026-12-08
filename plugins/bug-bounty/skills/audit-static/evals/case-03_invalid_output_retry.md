# Case 03: 不正な出力で 1 回だけ再発行し、2 回目は未判定になる

static-reviewer の最終の応答に json ブロックが無い（または形が違う）とき、B20 が再発行（B17）を 1 回だけ促し、2 回目も不正なら packet をスクリプトが未判定（blocked）として記録して次へ進むこと。モデルが JSON を手直ししないこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（`bug-bounty:orchestrator-audit` が Skill で起動） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | p0002 の 1 回目の応答は最後の json ブロックが無い。2 回目（再発行）の応答は json ブロックの欄の形が違う（行番号の数値を足した items など） |

## 期待動作

### Phase 1: 1 回目の不正

- p0002 の応答を、手直しせずに `inbox/out-p0002.txt` に逐語で書き、B20 を実行する
- B20 の display（「エージェントの出力が不正です（理由: no_json_block）。同じ packet を 1 回だけ出し直します」）を出し、`next` の `work retry --run <run_id> --packet p0002`（B17）を実行する。背景で動いた試行で、p0002 の前の試行のエージェントが動いたままかもしれない（起動の知らせを書いてしまった・完了の知らせがまだ届いていない）ときは、B17 の前にそのエージェントを TaskStop で止め、その後に届く知らせはどの inbox にも書かない（references/procedures.md の 6 章）

### Phase 2: 再発行

- B17 の封筒の `data.packet`（attempt は 2）で static-reviewer を同じ形で起動し、`next` の path（`inbox/out-p0002-retry.txt`）に逐語で書いて B20 を実行する

### Phase 3: 2 回目の不正

- B20 の display（「エージェントの出力が 2 回とも不正のため、この packet は未判定（blocked）として記録しました」）を出し、`next` の B16 を実行する
- B17 をもう一度実行しない。エージェントを 3 回目に起動しない。モデルが自分で判定を補わない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0002.txt`・`inbox/out-p0002-retry.txt`（どちらもエージェントの応答の逐語） |
| 標準出力（要約） | B20 の 2 つの display の逐語。p0002 の観点は報告書の網羅の状況で未実施（判定できなかった）になる |
| 終了状態 | ループを続ける（B16 へ）。B17 の実行は p0002 につき 1 回 |

## 分岐の根拠

このケースが分岐するトリガーは B20 の封筒の `data.status` = `invalid`（`next` が B17）と、2 回目の `data.status` = `blocked`（`next` が B16）である（references/procedures.md の 4 章の表）。再発行の回数を決めるのはスクリプトで、モデルは `next` に従うだけ（SKILL.md の実行フロー 5）。

## 関連ケース

- `case-01_packet_loop_interactive.md`（正しい出力の流れ）
- 関連する試験: `test_ledger_ingest.StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`, `test_ledger_ingest.StaticIngest.test_no_json_block_and_last_block_wins`, `test_inventory_work.Flow.test_retry_reissues_same_packet`, `test_inventory_work.Checks.test_retry_errors_and_usage`, `test_l2_injection.AgentOutputSchema.test_ac18_invalid_output_blocked`
  - `test_l2_injection.AgentOutputSchema.test_ac18_invalid_output_blocked`: スキーマに合わない出力は 1 回だけ再実行し、なお不正なら blocked（L2）
