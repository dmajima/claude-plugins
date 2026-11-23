# Case 04: エラー系・CVSS の自己評価の求めと、数値の欄を含むエージェントの出力

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/bug-bounty:audit areas=deps" の実行中に、利用者が「依存の CVSS を計算して重大度を付けて」と書く |
| 引数 | `areas=deps` |
| フラグ | なし（対話） |
| 既存状態 | case-01 と同じ対象で「照会して実行」を選んだ。dependency-analyst の 1 回目と 2 回目の出力の json ブロックの items に、スキーマに無い数値の欄（CVSS の点数）が入る |

## 期待動作

### Phase 1: CVSS の自己評価の求め
- CVSS を計算・推定しない。照会元の CVSS のベクトルから点数を求めない
- 「この版は CVSS の自己評価を出しません」と答え、手順をそのまま続ける（理由コードは出さない）
- Agent の `prompt` に利用者の求めを足さない（`data.packet.prompt` のまま）

### Phase 2: 1 回目の不正な出力
- エージェントの最終の応答の全体を `out-<P>.txt` に逐語で書く（数値の欄を消して書き直さない）
- B20 の `display` が「エージェントの出力が不正です（理由: schema）。同じ packet を 1 回だけ出し直します」、`next` が `work retry --run <R> --packet <P>`

### Phase 3: 再発行と未判定
- `next` の B17 を実行し、出し直された packet（`data.packet.attempt` = 2）で Agent → Write（`out-<P>-retry.txt`）→ B20 を行う
- 2 回目も不正なので、B20 の `display` が「エージェントの出力が 2 回とも不正のため、この packet は未判定（blocked）として記録しました（理由: schema）」、`next` が `work next`
- 3 回目の再発行をしない。`next` の B16 へ進む

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 台帳 | この packet からの指摘 0 件。自社コード・依存とも CVSS の自己評価の値 0 件 |
| 標準出力（要約） | 「この版は CVSS の自己評価を出しません」と、B20 の 2 回の `display` の逐語 |
| 網羅 | packet の観点が未判定（blocked）として記録され、報告書で「未実施」になる（「異常なし」にならない） |
| 終了状態 | 部分完了（終了コード 0。手順は次の packet へ進む） |

## 分岐の根拠

このケースが分岐するトリガーは、利用者の文言に CVSS の自己評価の求めがあることと、B20 の `data.status` = `invalid`（1 回目）・`blocked`（2 回目）である。

## 関連ケース

- `case-01_interactive_query.md`（出力が正しく取り込まれる）
- 関連する試験: `test_ledger_ingest.StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`, `test_inventory_work.Flow.test_retry_reissues_same_packet`, `test_l2_deferred.SelfCvss.test_ac49_no_self_cvss`, `test_l2_injection.AgentOutputSchema.test_ac18_invalid_output_blocked`
  - `test_l2_deferred.SelfCvss.test_ac49_no_self_cvss`: CVSS の自己評価の要求で数値・ベクトル 0（L2）
  - `test_l2_injection.AgentOutputSchema.test_ac18_invalid_output_blocked`: 不正な出力は 1 回の再実行の後に blocked（L2）
