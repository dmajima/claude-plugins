# Case 01: 自分または自社の資産の初回の audit

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:audit target="<対象>"` |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の引数 `confirm`、B15・B18 の後に `approve`） |
| フラグ | なし（対話。CLAUDE_CODE_SESSION_ATTENDED が 1） |
| 既存状態 | 対象は登録簿に無い（初回）・作業ディレクトリは対象の外・依存の照会の対象の公開パッケージ 3 件 |

## 期待動作

### Phase 1: 範囲の確定（confirm）
- `bash "<ENTRY>" scope show --run <R>` を実行し、`display` の「範囲: 未登録（この対象の範囲の記録はまだありません）」を逐語で出す
- B07 の `data.target_dir` が null なので、B21 を実行しない
- B07 の `next` の `ask make --run <R> --step asset` を実行し、AskUserQuestion を 1 回出す（「対象の区分」の 1 問・3 択。先頭は「それ以外・分からない」。`data.ask.questions` を変えない）
- 利用者が「自分または自社の資産 #<末尾 4 桁>」を選ぶと、`<inbox>/answer-asset.json` に `question_hash` と、その label を逐語で 1 個入れた `selected` を書き、`next` の `ask record` を実行する
- `display` の「区分: 自分または自社の資産」を出し、`audit-scope confirm: 完了（区分 self）` を出して戻る

### Phase 2: 実行の承認（approve）
- `bash "<ENTRY>" plan make --run <R>` を実行し、計画本文 8 行を逐語で出す（4 行目に公開パッケージ 3 件と宛先、7 行目に検査の状態、8 行目に FT-B1）
- `next` の `ask make --step approve` を実行し、AskUserQuestion を 1 回出す（「実行の承認」の 1 問。先頭「中止」・「照会して実行（3 宛先へ 3 件・#<末尾 4 桁>）」・「照会せず実行（#<末尾 4 桁>）」）
- 利用者が「照会して実行…」を選ぶと、`answer-approve.json` に書いて `ask record` を実行し、「承認を記録しました（…）」を出して戻る
- 診断区間の中のフックがこの段の Write か Bash を止めたときは、`case-17_hook_denied_call.md` のとおり停止として戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 2 回（各 1 問・各 3 択以内） |
| inbox のファイル | `answer-asset.json`・`answer-approve.json`（`selected` の label は封筒の文字列と一致） |
| スクリプトの記録 | scope.json（`asset_class` が self・`confirmed` と `intel_preapproval` あり）・plan.json・approval.json（データ面の対象フォルダ。対象の中には書かない） |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 self）`・`audit-scope approve: 完了（承認 run_with_intel）` |
| 実行しないもの | B01・B04・B05・B21・B31・Edit 系・inbox 以外への Write・計画本文の言い換え |
| 終了状態 | 成功（呼び出し元が B16 以降を続ける） |

## 分岐の根拠

このケースが分岐するトリガーは B07 の `data.target_dir` = null（未登録）・`data.steps` = asset と approve・`data.attended` = interactive・「対象の区分」の回答 = 自分または自社の資産 である。

## 関連ケース

- `case-02_customer_first_audit.md`（「対象の区分」で顧客を選ぶと、承諾の入力要求と 4 問の承認になる）
- `case-06_non_interactive.md`（非対話では質問を出さない）
- `case-08_rerun_then_abort.md`（範囲が記録済みで差分があるときの 2 回目の audit）
- `case-17_hook_denied_call.md`（診断区間の中のフックがこの段の呼び出しを止めたとき）
- 関連する試験: `test_scope_flow.SelfAudit.test_first_run_asset_plan_approve`, `test_scope_approval.ApprovalTable.test_ac08_rows`
  - `test_scope_flow.SelfAudit.test_first_run_asset_plan_approve`: 区分・計画・承認の記録と、選んだ選択肢の description の実行記録
  - `test_scope_approval.ApprovalTable.test_ac08_rows`: 承認と計画ダイジェストの束縛
