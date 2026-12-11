# Case 06: 非対話（範囲が確認済み）では質問を出さない

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `claude -p` のセッション（CI のルーチンを想定）で `/bug-bounty:audit target="<対象>" --non-interactive` を実行する |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`、B15・B18 の後に `approve`） |
| フラグ | `--non-interactive` |
| 既存状態 | 前回の対話の audit で「対象の区分」に「自分または自社の資産」を答え、「実行の承認」で「照会して実行」を承認済み（scope.json の `confirmed` と `intel_preapproval` あり。対象は登録簿にある）・作業ディレクトリは対象の外・B05 は終了コード 0 |

## 期待動作

### Phase 1: 範囲の確定（confirm）
- B07 を実行し、`display` の範囲の要約（区分・確認 済み）を出す
- B07 の `data.target_dir` が null でないので B21 を実行し、`display` を出す（変わった受容は、対話で確かめるまで未確認の受容のまま。質問しない）
- B07 の `data.attended` が `non_interactive`・`data.steps` が空・`next` が空なので、AskUserQuestion と入力要求を出さない
- `audit-scope confirm: 完了（非対話・質問なし）` を出して戻る

### Phase 2: 実行の承認（approve）
- B14 を実行し、計画本文を逐語で出す
- B14 の `next` が空なので、AskUserQuestion を出さない。`ask make`・`ask record` を自分で組み立てて実行しない
- `audit-scope approve: 完了（非対話・承認の質問なし）` を出して戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 0 回 |
| 入力要求 | 0 回 |
| bb.sh の命令 | B07・B21・B14 の 3 つ |
| スクリプトの記録 | plan.json（この実行の計画）。approval.json は作らない（承認が要る処理は行わない） |
| 戻りの 1 行 | `audit-scope confirm: 完了（非対話・質問なし）`・`audit-scope approve: 完了（非対話・承認の質問なし）` |
| 終了状態 | 成功（呼び出し元は事前承認の照会先だけで続け、動的確認はしない） |

## 分岐の根拠

このケースが分岐するトリガーは B07 の `data.attended` = non_interactive（`--non-interactive` の指定）である。CLAUDE_CODE_SESSION_ATTENDED が 0 のとき（NON_INTERACTIVE）、値が欠けた・想定外のとき（MODE_UNDETERMINED）も同じ動作になる。承認記録つきの範囲が無い非対話は、このスキルの前に B05 が SCOPE_UNCONFIRMED で止める。

## 関連ケース

- `case-07_no_response_downgrade.md`（対話の判定でも質問に応答が無いとき）
- `case-01_self_first_audit.md`（対話の初回）
- 関連する試験: `test_scope_flow.AnswerChecks.test_non_interactive_and_undetermined`, `test_scope_flow.AnswerChecks.test_non_interactive_flag_overrides`, `test_scope_consent.ConsentCommands.test_non_interactive_does_not_ask`, `test_preflight_run.Basic.test_non_interactive_without_scope_stops`, `test_ledger_acceptance.AcceptanceFlow.test_changed_entry_is_unconfirmed_and_reopens`, `test_l2_mode_env.AttendedValue.test_ac45_attended_values_through_bbsh`
  - `test_scope_flow.AnswerChecks.test_non_interactive_and_undetermined`: 非対話は質問を作らない
  - `test_scope_flow.AnswerChecks.test_non_interactive_flag_overrides`: `--non-interactive` の指定でも質問を作らない
  - `test_scope_consent.ConsentCommands.test_non_interactive_does_not_ask`: 非対話は入力要求を出さない
  - `test_preflight_run.Basic.test_non_interactive_without_scope_stops`: 範囲が無い非対話は開始前の検査で止まる
  - `test_ledger_acceptance.AcceptanceFlow.test_changed_entry_is_unconfirmed_and_reopens`: 変わった受容は未確認として扱う
  - `test_l2_mode_env.AttendedValue.test_ac45_attended_values_through_bbsh`: bb.sh の起動で CLAUDE_CODE_SESSION_ATTENDED の値ごとの判定（L2）
