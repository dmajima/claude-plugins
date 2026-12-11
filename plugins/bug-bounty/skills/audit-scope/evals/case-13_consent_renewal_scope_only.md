# Case 13: 期限が切れた顧客の承諾を scope-only で記録し直す

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit target="<対象>" scope-only`（前回の audit が開始前の検査で CONSENT_EXPIRED で止まり、次の手段「顧客から更新を得て、scope-only で記録し直す」に従った） |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`、その直後に `approve`） |
| フラグ | なし（対話） |
| 既存状態 | 顧客の範囲は記録済み（対象は登録簿にある）・承諾の期間の終了が昨日・リモートと対象の Claude 設定の変更なし |
| 返事と回答 | 入力要求に更新後の承諾書の識別子と期間（開始 <今日の日付>・終了 <今日の 60 日後>）・「承諾者」の問で「顧客のアクセス管理者」・「承諾書の範囲」の問で「許す」・「契約の確認」の問で「AI サービスでの処理（必須）」と「個人データの取り決め」・「実行の承認」の問で「登録する（#<末尾 4 桁>）」 |

## 期待動作

### Phase 1: 範囲の確定（confirm）
- B07 の `display`（範囲の要約と「前回からの差分: consent_expired」）を逐語で出し、B21 を実行する
- B07 の `next` が `consent template` なので、「対象の区分」を出さずに B08 の雛形を逐語で出してターンを終える。前回の承諾の値（顧客名・識別子・期間）を雛形に書き込まない・推測で補わない
- 利用者の返事を `consent-1.txt` に逐語で書き、B09 が受け付ける
- `audit-scope confirm: 完了（区分 customer・記録済み）` を出して戻る

### Phase 2: 登録の承認（approve）
- B14 → 範囲の登録の計画本文を逐語で出す
- `ask make --step approve` → AskUserQuestion 1 回・4 問（この実行で承諾を入力したので「承諾者」「承諾書の範囲」「契約の確認」が付く。「実行の承認」は「中止」と「登録する（#<末尾 4 桁>）」）
- 4 個の回答を書いて `ask record` を実行し、`display` の「承認を記録しました（…）」と FT-W の警告（契約終了時の返却と削除が未確認）を逐語で出す
- `audit-scope approve: 完了（承認 run_without_intel）` を出して戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回（4 問）。入力要求は 1 回 |
| スクリプトの記録 | consent.json（更新後の識別子と期間）・scope.json の `confirmed` の更新・approval.json |
| 値の出どころ | 更新後の値は利用者の返事だけ（期限切れの記録や過去の会話から写さない） |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 customer・記録済み）`・`audit-scope approve: 完了（承認 run_without_intel）` |
| 終了状態 | 成功（次の audit は期間内の承諾で開始できる） |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の `data.need_consent` = true（記録済みの承諾が期限切れ）で `data.steps` に asset が無いこと（B07 の `next` が `consent template` になる）と、scope-only（開始前の検査が承諾の期限で止めない）である。

## 関連ケース

- `case-11_customer_recorded_consent.md`（承諾が期間内のとき）
- `case-05_customer_gate_stop.md`（「承諾者」「承諾書の範囲」「契約の確認」が条件を満たさないとき）
- 関連する試験: `test_preflight_run.Customers.test_consent_expired_non_interactive`, `test_scope_consent.ConsentGateTable.test_ac09_gate_rows`, `test_scope_steps.ConsentRenewal.test_ac09_expired_consent_is_recorded_again`, `test_scope_steps.ShowSteps.test_ac08_show_steps_rows`, `test_preflight_run.Customers.test_consent_missing_is_skipped_for_scope_only`
  - `test_preflight_run.Customers.test_consent_expired_non_interactive`: 期限切れの承諾では audit を開始しない
  - `test_scope_consent.ConsentGateTable.test_ac09_gate_rows`: 期間の開始の条件
  - `test_scope_steps.ConsentRenewal.test_ac09_expired_consent_is_recorded_again`: scope-only での承諾の更新の通し（B07 の next が承諾の入力要求・「承諾者」「承諾書の範囲」「契約の確認」と「実行の承認」の 4 問・新しい承諾の記録）
  - `test_scope_steps.ShowSteps.test_ac08_show_steps_rows`: 期限切れの承諾で B07 の steps に asset が無く、next が consent template（行 steps-07・steps-08）
  - `test_preflight_run.Customers.test_consent_missing_is_skipped_for_scope_only`: scope-only は開始前の検査で承諾で止めない
