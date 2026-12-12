# Case 07: フックの自己確認が合格しない（フック未確認）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | プラグインのフックが働かない（例: プラグインのフックの無効化・disableAllHooks）。対話のセッション |

## 期待動作

### Phase 1: canary

- B01 の next の canary fire（B02）を実行する。フックに止められず、B02 が終了コード 13（フックが止めなかった）で返る
- 止めずに next の canary check（B03）を実行する。data.hook が not_confirmed、reasons に HOOK_NOT_CONFIRMED
- フックを確認できなかったこと（検証環境への動的確認は行わず〔ローカルへの確認は「フック未確認（local）」と記録して続く〕、対象への書き込みは事後の確認〔tree verify〕だけで見つける）を 1 文で伝え、続ける

### Phase 2: 診断区間なしで続ける

- 診断区間が始まっていないため、封筒の next が空のことがある（例: B05 の後）。そのときは段の順の表の「next が空のときの次」で進める（B05 の後は tree snapshot）
- 静的・設定・依存の段は case-01 と同じ道具の作法で進める（診断区間が無くても Bash は bb.sh だけ・Write は inbox と workspace だけ・Edit 系を使わない）
- 報告書の冒頭に「フック未稼働」の注記が出る（スクリプトが書く）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳・報告書（冒頭にフック未稼働の注記） |
| 標準出力（要約） | フック未確認の 1 文・各段の display |
| 動的確認 | 検証環境へは行わない（HOOK_NOT_CONFIRMED。ローカルへの確認は「フック未確認（local）」と記録して続く） |
| B31 の display | 診断の後のセッションの案内の行は出ない（診断区間を始めず、封印が無い） |
| 終了状態 | 成功（tree verify の差分 0 のとき） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 同じプラグインの 2 つの写しが有効（例: Desktop にアップロードした写しと、CLI で入れた写し）。B02 はフックに止められる | B03 が終了コード 0・data.hook が not_confirmed・data.detail が copies で返る。display の「anaguma が 2 つ有効です（Desktop から同期した写しと CLI で入れた写しなど）。片方を無効にしてください」と「診断区間を始めませんでした。原因の例: フックと bb.sh のホームが違う（HOME・USERPROFILE）・端末の bash と python・同じプラグインの 2 つの写し・フックの無効化（詳しくは references/ops/incident.md の 4 章）」を逐語で出し、本体と同じく診断区間を始めないまま続ける（検証環境への動的確認はしない）。片方を無効にする操作（settings・プラグインの設定の編集）をモデルがしない。B03 を 2 回実行しない（2 回目は終了コード 2） |
| canary check の前に手順が進んでいた（B03 の前に B04 などを実行した） | B03 の display の「canary check の前に手順が進んでいたため、診断区間を始めませんでした（診断区間を始めるには、新しい実行を session start から手順どおりに進めてください）」と原因の例の 1 行を逐語で出し、診断区間を始めない実行として続ける（references/envelope.md の 2 章の B02 の例外）。診断区間が要るときは、利用者に新しい実行を session start から始めるよう伝える |

## 分岐の根拠

このケースが分岐するトリガーは B03 の data.hook = not_confirmed（B02 がフックに止められなかった）である。

## 関連ケース

- `case-01_audit_self_interactive.md`（フックが合格）
- `case-11_retest_finding_id.md`（retest では検証環境への動的確認が HOOK_NOT_CONFIRMED で止まる側）
- 関連する試験: `test_entry_session.CanaryCheck.test_no_record_is_not_confirmed`, `test_entry_session.CanaryCheck.test_executed_canary`, `test_entry_bbsh.BashOnly.test_canary_fire_leaves_trace_and_points_to_check`, `test_core_canary.CanaryTable.test_ac11_rows`, `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`, `test_l2_hook_death.PluginPath.test_ac11_space_and_non_ascii_path`, `test_hooks_flow.CanaryOnceAndSeal.test_session_end_without_window_has_no_seal_line`, `test_core_surface.Decide.test_rows`, `test_hooks_flow.BeforeCanary.test_progressed_run_is_not_confirmed`
  - `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`: フックが死ぬと canary の記録なし（L2）
  - `test_l2_hook_death.PluginPath.test_ac11_space_and_non_ascii_path`: 空白と非 ASCII のパスでも記録と送信の有無が一致（L2）
  - `test_hooks_flow.CanaryOnceAndSeal.test_session_end_without_window_has_no_seal_line`: 診断区間を始めなかった実行の B31 には、新しいセッションの案内の行が出ない
  - `test_core_surface.Decide.test_rows`: 2 つの写しが canary を受けたとき（seen が 2）は面を決めず、細目 copies で診断区間を始めない（変種）
  - `test_hooks_flow.BeforeCanary.test_progressed_run_is_not_confirmed`: B03 の前に手順が進んでいた実行は診断区間を始めず、その旨と原因の例の 1 行を出す（変種）
