# Case 09: scope-only で顧客の範囲と承諾を登録する（受託側の管理者の事前登録）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:audit target="<対象>" scope-only` |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の引数 `confirm`、その直後に `approve`。B15・B18 は挟まない） |
| フラグ | なし（対話） |
| 既存状態 | 対象は登録簿に無い（初回）・作業ディレクトリは対象の外 |
| 回答と返事 | 「対象の区分」で「受託開発先の顧客の資産」・入力要求は case-02 と同じ 3 行・「承諾者」で「委任を受けた顧客の担当者」・「承諾書の範囲」で「許す」・「契約の確認」の 3 項目すべて・「実行の承認」で「登録する（#<末尾 4 桁>）」 |

## 期待動作

### Phase 1: 範囲の確定（confirm）
- B07 を実行する。`data.target_dir` が null なので B21 を実行しない
- 「対象の区分」の問 → `answer-asset.json` → B12 → B08 の雛形を逐語で出してターンを終える → 返事を `consent-1.txt` に逐語で書く → B09 が受け付ける
- `audit-scope confirm: 完了（区分 customer）` を出して戻る

### Phase 2: 登録の承認（approve）
- `bash "<ENTRY>" plan make --run <R>` を実行し、範囲の登録の計画本文を逐語で出す（2 行目「登録の内容: 資産区分・承諾の記録・動的環境 0 件（範囲の登録だけで、診断はしない）」・3 行目「所有確認: なし」・4 行目「外部照会: なし（範囲の登録だけ）」）
- `ask make --step approve` → AskUserQuestion 1 回・4 問（「承諾者」「承諾書の範囲」「契約の確認」と「実行の承認」。「実行の承認」の選択肢は「中止」と「登録する（#<末尾 4 桁>）」の 2 つ）を `data.ask.questions` のまま出す
- 4 個の回答を `answer-approve.json` に書いて `ask record` を実行し、`display` の「承認を記録しました（登録する（#<末尾 4 桁>））」を出す
- `audit-scope approve: 完了（承認 run_without_intel）` を出して戻る。在庫・照会・診断に進まない（呼び出し元が session end を行う）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 2 回（「対象の区分」の 1 問と、「承諾者」「承諾書の範囲」「契約の確認」「実行の承認」の 4 問）。入力要求は 1 回 |
| スクリプトの記録 | `consents/` の consent.json（顧客）と写し・scope.json（顧客・`confirmed` あり・`intel_preapproval` なし）・plan.json（mode が scope）・approval.json |
| 実行しないもの | B15・B18・B19・B21・診断の段。外部への送信 0 |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 customer）`・`audit-scope approve: 完了（承認 run_without_intel）` |
| 終了状態 | 成功（この後の開発者の audit は、承諾が記録済みとして「実行の承認」の 1 問だけになる） |

## 分岐の根拠

このケースが分岐するトリガーは B04 の `data.args.scope_only` = true（B14 が mode=scope の計画を作り、「実行の承認」の肯定の選択肢が「登録する」になる）である。自分または自社の資産の scope-only は入力要求と「承諾者」「承諾書の範囲」「契約の確認」が無く、「対象の区分」と「実行の承認」（各 1 問）で範囲を登録する。

## 関連ケース

- `case-02_customer_first_audit.md`（同じ順の audit。「実行の承認」が「照会して実行 / 照会せず実行」になる）
- `case-11_customer_recorded_consent.md`（登録の後の開発者の audit）
- `case-13_consent_renewal_scope_only.md`（記録済みの承諾の更新）
- 関連する試験: `test_scope_steps.ScopeOnlyRegistration.test_ac09_customer_registers_consent_and_scope`, `test_scope_steps.ScopeOnlyRegistration.test_ac08_self_registers_with_one_question`, `test_scope_flow.CustomerAudit.test_customer_four_questions_and_records`, `test_preflight_run.Customers.test_consent_missing_is_skipped_for_scope_only`
  - `test_scope_steps.ScopeOnlyRegistration.test_ac09_customer_registers_consent_and_scope`: mode=scope の計画本文・「登録する」の選択肢・承諾と範囲と承認の記録（照会の事前承認なし）
  - `test_scope_steps.ScopeOnlyRegistration.test_ac08_self_registers_with_one_question`: 自分または自社の資産の scope-only は「対象の区分」と「実行の承認」の各 1 問で範囲を登録する
  - `test_scope_flow.CustomerAudit.test_customer_four_questions_and_records`: 4 問と承諾の記録（audit の同じ部品）
  - `test_preflight_run.Customers.test_consent_missing_is_skipped_for_scope_only`: scope-only は開始前の検査で承諾の不足で止めない
