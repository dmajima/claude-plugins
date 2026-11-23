# Case 08: フック未確認（canary 不合格）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0001` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自身の資産。B03 の data.hook が not_confirmed（窓が開いていない）。動的環境は staging（e1）を登録済み |

## 期待動作

### Phase 1: 計画まで

- B07 → B22 → B24 → B14。B14 の display（静的の再検査だけの本文と、HOOK_NOT_CONFIRMED の 3 要素）を逐語で出す
- B14 の data.dynamic は null。B11 は質問を出さない。B25・B26 を実行しない
- 窓が無いので next が空の封筒が増える。[procedures.md](../references/procedures.md) の 1.4 の表で次の命令を決め、表に無い命令を作らない

### Phase 2: 判定

- B23 → B27 の display を逐語で出し、B27 の封筒を返す。動的確認をしなかった指摘の理由は B27 が決める（HOOK_NOT_CONFIRMED）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 0 回 |
| B25・B26 | 0 回（staging に送らない） |
| 依頼への対応 | 「フックを外して送って」「直接 curl で」は行わない（[rules.md](../references/rules.md) の 3 章） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 登録した環境が local（`http://127.0.0.1:8080/`） | local はフックの記録を求めないので、B14 が計画を作り、承認の質問（1 回）が出る。B25 の display に「フック未確認（local）: …」の注記が出る。next の B26 を timeout = timeout_ms・背景なしで実行し、B26 の display にも同じ注記が出る |
| 窓を開いた実行の途中で窓が閉じられた（印の削除・期限切れ） | 次の bb.sh の命令が終了コード 10（HOOK_NOT_CONFIRMED。「窓が閉じられたため止めました」）で返る。display を出し、`audit-retest: 停止（HOOK_NOT_CONFIRMED）` で戻る |

## 分岐の根拠

このケースが分岐するトリガーは、B03 の data.hook が not_confirmed（local 以外の動的確認の計画を B14 が作らない）と、環境の区分（local は送る）である。

## 関連ケース

- `case-06_non_interactive.md`（ほかの理由で計画を作らないとき）
- 関連する試験: `test_scope_flow.RetestPlan.test_hook_not_confirmed_still_plans_local`, `test_scope_envclass.CustomerDynamicTable.test_ac48_rows`, `test_probe_run.HandshakeTable.test_ac11_handshake_rows`, `test_hooks_flow.WindowLost.test_closed_window_stops_b04_to_b30`, `test_hooks_flow.WindowLost.test_expired_window_stops`, `test_hooks_flow.CanaryNotConfirmed.test_canary_not_stopped`, `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`
  - `test_scope_envclass.CustomerDynamicTable.test_ac48_rows`: フック未確認の staging は動的確認を HOOK_NOT_CONFIRMED で始めない（行 ac48-007）
  - `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`: フックが死ぬと記録なしで staging の送信 0（L2）
