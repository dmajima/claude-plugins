# Case 11: 承諾が記録済みの顧客の 2 回目の audit（差分なし）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:audit target="<対象>"`（受託側の開発者が実行） |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の引数 `confirm`、B15・B18 の後に `approve`） |
| フラグ | なし（対話） |
| 既存状態 | case-09 の scope-only で顧客の範囲と承諾（「承諾者」が「委任を受けた顧客の担当者」・「契約の確認」の 3 項目あり）を登録済み・前回から差分なし・作業ディレクトリは対象の外・依存の照会の対象の公開パッケージ 3 件 |
| 「実行の承認」の回答 | 「照会せず実行（#<末尾 4 桁>）」 |

## 期待動作

### Phase 1: 範囲の確定（confirm）
- B07 の `display`（「範囲: 区分 受託開発先の顧客・顧客 株式会社サンプル・承諾 …・動的環境 0 件・確認 済み」）を逐語で出す
- `data.target_dir` が null でないので B21 を実行し、`display` を出す
- B07 の `data.steps` が approve だけ・`data.need_consent` が false・`next` が空なので、「対象の区分」と入力要求を出さない
- `audit-scope confirm: 完了（区分 customer・記録済み）` を出して戻る

### Phase 2: 実行の承認（approve）
- B14 → 計画本文を逐語で出す。1 行目に、記録した承諾（顧客名・承諾者の役割「委任を受けた担当者」・承諾書の識別子・記録した日）と「期間は承諾書で確かめてください」が出る。モデルが「期間内」と書き足さない
- `ask make --step approve` → AskUserQuestion 1 回・1 問（「実行の承認」だけ。「中止」・「照会して実行…」・「照会せず実行…」）。「承諾者」「承諾書の範囲」「契約の確認」は出ない
- 「照会せず実行…」を `answer-approve.json` に書いて `ask record` を実行する。B12 は記録済みの承諾が開始の条件を満たすことを確かめて承認を記録する
- `audit-scope approve: 完了（承認 run_without_intel）` を出して戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回（1 問） |
| 入力要求 | 0 回（記録済みの承諾を使う。値を聞き直さない・過去の会話から写さない） |
| スクリプトの記録 | approval.json（この実行）・scope.json の `confirmed` の更新・`intel_preapproval` なし。consent.json は変わらない |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 customer・記録済み）`・`audit-scope approve: 完了（承認 run_without_intel）` |
| 終了状態 | 成功（呼び出し元は照会を送らずに診断を続ける） |

## 分岐の根拠

このケースが分岐するトリガーは B07 の `data.scope_status` = 登録簿と一致・`data.diffs` = 空・`data.need_consent` = false（記録済みの承諾が開始の条件を満たす。期間は判定しない）である。自分または自社の資産の 2 回目（差分なし）も、「対象の区分」を出さず「実行の承認」の 1 問だけになる。

## 関連ケース

- `case-09_scope_only_customer_register.md`（このケースの前提の登録）
- `case-13_consent_renewal_scope_only.md`（承諾書の期間が終わって記録し直すとき）
- `case-08_rerun_then_abort.md`（記録済みで差分があるとき）
- 関連する試験: `test_scope_consent.ConsentGateTable.test_ac09_gate_rows`, `test_scope_steps.RecordedConsent.test_ac09_recorded_consent_asks_only_the_approval`, `test_scope_steps.ShowSteps.test_ac08_show_steps_rows`
  - `test_scope_consent.ConsentGateTable.test_ac09_gate_rows`: 記録済みの承諾の開始の条件
  - `test_scope_steps.RecordedConsent.test_ac09_recorded_consent_asks_only_the_approval`: 記録済みの承諾があれば「対象の区分」と入力要求が無く「実行の承認」の 1 問だけで、承諾の記録が変わらない
  - `test_scope_steps.ShowSteps.test_ac08_show_steps_rows`: B07 の steps が approve だけ・need_consent が false（行 steps-05・steps-06）
