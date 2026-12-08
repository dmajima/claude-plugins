# Case 04: 検証の段（finding-verifier）の判定をスクリプトに委ねる

静的・設定の packet の取り込みで指摘が 3 件でき、B16 が finding-verifier の packet を発行したとき、本スキルが判定を解釈し直さずに受け渡し、撤回と確定の扱いをスクリプトに委ねること。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中。静的と設定の packet は取り込み済み） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | 検証キューに 3 件（BB-xxxxxxxx-0001〜0003）。finding-verifier の応答は、0001 を confirm（firm）、0002 を withdraw（反証の引用つき）、0003 を withdraw（evidence が空）とする |

## 期待動作

### Phase 1: 検証の packet

- `data.packet.agent` が finding-verifier の packet を、`bug-bounty:finding-verifier` の packet の形の起動 → 逐語の Write → B20 で処理する
- 応答の判定（confirm・withdraw）を、モデルが書き換えたり、利用者に要約して見せたりしない

### Phase 2: 取り込みの結果

- B20 の display（「台帳の取り込み（p0005）: 新規 0 件・更新 … 件・撤回 1 件・…」）をそのまま出す
- 0003 は所在の無い撤回なので、スクリプトが人の確認（needs_human）に変える。モデルが撤回として扱い直さない
- 次の B16 で `data.done` が true になったら呼び出し元に戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0005.txt`（応答の逐語） |
| 標準出力（要約） | B20 の display の逐語（撤回は 1 件。所在の無い撤回は撤回に数えられない） |
| 終了状態 | 呼び出し元に戻る。確度に再現済み（confirmed）は付かない（retest の動的確認だけが付ける） |

## 分岐の根拠

このケースが分岐するトリガーは `data.packet.agent` = `finding-verifier`（SKILL.md の実行フロー 1 と 5 の表）である。判定の扱い（fail を含む confirm は人の確認・所在の無い撤回は人の確認）は references/rules.md の 5 章の表で、決めるのはスクリプト（ledger）。

## 関連ケース

- `case-01_packet_loop_interactive.md`（検証の段に至るまでの流れ）
- `case-05_outside_seed_and_coverage.md`（seed の外の候補が推定で取り込まれ、検証に回る）
- 関連する試験: `test_ledger_ingest.VerifierIngest.test_confirm_and_gate_failure`, `test_ledger_ingest.VerifierIngest.test_withdraw_needs_location`, `test_ledger_ingest.VerifierIngest.test_target_outside_packet`, `test_inventory_work.Flow.test_verify_queue_packets`, `test_inventory_work.LedgerReadsPacket.test_static_and_verify_packets`
