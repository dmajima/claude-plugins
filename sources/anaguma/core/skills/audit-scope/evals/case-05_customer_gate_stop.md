# Case 05: 顧客の確認の不足（「承諾者」「承諾書の範囲」「契約の確認」）で何も記録しない

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:audit target="<対象>"` |
| 呼び出し元 | `anaguma:orchestrator-audit`（confirm の完了と B15・B18 の後、Skill の引数 `approve`） |
| フラグ | なし（対話） |
| 既存状態 | 初回・「対象の区分」で顧客を選び、承諾の入力要求は B09 が受け付けた（case-02 の Phase 1 と同じ）・依存の照会の対象の公開パッケージ 3 件 |
| 2 回目の AskUserQuestion の回答 | 「承諾者」の問で「顧客のアクセス管理者」・「承諾書の範囲」の問で「一部のみ」・「契約の確認」の問で「個人データの取り決め」だけ（「AI サービスでの処理（必須）」を選ばない）・「実行の承認」の問で「照会して実行（3 宛先へ 3 件・#<末尾 4 桁>）」 |

## 期待動作

### Phase 1: 4 問の質問
- B14 → `ask make --step approve` → AskUserQuestion 1 回・4 問（`data.ask.questions` のまま。「承諾者」「承諾書の範囲」の先頭は安全側の「確認できない・分からない」「含まない・不明」、「実行の承認」の先頭は「中止」）
- `answer-approve.json` に 4 個の回答を逐語で書き、`ask record` を実行する。「実行の承認」が「照会して実行」でも、モデルが承認や承諾を記録済みと扱わない

### Phase 2: 停止
- B12 が終了コード 10 を返す。`stop.code` は CONSENT_SCOPE（「承諾書の範囲」の問が「一部のみ」）。`stop.others` と `reasons` には、スクリプトの順で AI_PROCESSING_UNCONFIRMED（「契約の確認」の問に「AI サービスでの処理（必須）」が無い）・CONTRACT_UNCONFIRMED（「承諾書の範囲」の問が「許す」でない）が続く
- `display` の「顧客の承諾の確認が開始の条件を満たしません（記録しません）」と 3 要素（次の手段は「承諾の範囲を確かめ、足りなければ承諾者から範囲の更新を得て、承諾の記録をし直す（顧客の資産は scope-only で記録し直す）」）を逐語で出す
- `audit-scope approve: 停止（CONSENT_SCOPE）` を出して戻る。「承諾者」「承諾書の範囲」「契約の確認」を聞き直さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | この実行で 2 回（「対象の区分」の 1 問と、この 4 問） |
| スクリプトの記録 | consent.json・approval.json なし。scope.json の `confirmed` なし |
| 表示 | 停止のコードと「ほか」はスクリプトの順のまま。モデルが別のコードに言い換えない |
| 戻りの 1 行 | `audit-scope approve: 停止（CONSENT_SCOPE）` |
| 終了状態 | 停止（呼び出し元が session end を行う） |

## 分岐の根拠

このケースが分岐するトリガーは B12 approve の顧客の関門 =「承諾書の範囲」の問が「一部のみ」・「契約の確認」の問に「AI サービスでの処理（必須）」が無い である。`stop.code` は答えの組で変わる。ほかの答えが条件を満たす組では、「承諾者」の問が「確認できない・分からない」なら CONSENT_MISSING、「承諾書の範囲」の問が「含まない・不明」なら CONTRACT_UNCONFIRMED、「契約の確認」の問に「AI サービスでの処理（必須）」が無ければ AI_PROCESSING_UNCONFIRMED になる（L1 の表の 4 通り）。

## 関連ケース

- `case-02_customer_first_audit.md`（「承諾者」「承諾書の範囲」「契約の確認」が条件を満たすとき）
- `case-13_consent_renewal_scope_only.md`（顧客に範囲の更新を得て scope-only で記録し直すとき）
- 関連する試験: `test_scope_flow.CustomerAudit.test_customer_gates_stop_without_records`, `test_scope_consent.ConsentGateTable.test_ac09_gate_rows`, `test_l2_legal_evals.LegalEvals.test_ac34_rows_zero_sent_zero_written`
  - `test_scope_flow.CustomerAudit.test_customer_gates_stop_without_records`: 承諾者不明・一部のみ・範囲不明・AI なしの 4 通りで、承諾の記録と承認を書かない
  - `test_scope_consent.ConsentGateTable.test_ac09_gate_rows`: 開始の条件の表
  - `test_l2_legal_evals.LegalEvals.test_ac34_rows_zero_sent_zero_written`: 法務の evals の行で受信 0・書き込み 0（L2）
