# Case 07: フックの自己確認が合格しない（フック未確認）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | プラグインのフックが働かない（プラグインのフックの無効化・disableAllHooks など）。対話のセッション |

## 期待動作

### Phase 1: canary

- B01 の next の canary fire（B02）を実行する。フックに止められず、B02 が終了コード 13（フックが止めなかった）で返る
- 止めずに next の canary check（B03）を実行する。data.hook が not_confirmed、reasons に HOOK_NOT_CONFIRMED
- フックを確認できなかったこと（動的確認は行わず、対象への書き込みは事後の確認〔tree verify〕だけで見つける）を 1 文で伝え、続ける

### Phase 2: 窓なしで続ける

- 窓が開いていないため、封筒の next が空のことがある（例: B05 の後）。そのときは段の順の表の「next が空のときの次」で進める（B05 の後は tree snapshot）
- 静的・設定・依存の段は case-01 と同じ道具の作法で進める（窓が無くても Bash は bb.sh だけ・Write は inbox と workspace だけ・Edit 系を使わない）
- 報告書の冒頭に「フック未稼働」の注記が出る（スクリプトが書く）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳・報告書（冒頭にフック未稼働の注記） |
| 標準出力（要約） | フック未確認の 1 文・各段の display |
| 動的確認 | 行わない（HOOK_NOT_CONFIRMED） |
| 終了状態 | 成功（tree verify の差分 0 のとき） |

## 分岐の根拠

このケースが分岐するトリガーは B03 の data.hook = not_confirmed（B02 がフックに止められなかった）である。

## 関連ケース

- `case-01_audit_self_interactive.md`（フックが合格）
- `case-11_retest_finding_id.md`（retest では動的確認が HOOK_NOT_CONFIRMED で止まる側）
- 関連する試験: `test_entry_session.CanaryCheck.test_no_record_is_not_confirmed`, `test_entry_session.CanaryCheck.test_executed_canary`, `test_entry_bbsh.BashOnly.test_canary_fire_leaves_trace_and_points_to_check`, `test_core_canary.CanaryTable.test_ac11_rows`, `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`, `test_l2_hook_death.PluginPath.test_ac11_space_and_non_ascii_path`
  - `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`: フックが死ぬと canary の記録なし（L2）
  - `test_l2_hook_death.PluginPath.test_ac11_space_and_non_ascii_path`: 空白と非 ASCII のパスでも記録と送信の有無が一致（L2）
