# Case 18: 質問を回答せずに退けた（Esc）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit`（作業ディレクトリが対象の Git のルート） |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`） |
| フラグ | なし（対話） |
| 既存状態 | case-08 と同じ（範囲は記録済みで、対象の Claude 設定に前回からの差分がある。B07 の `data.steps` が rerun と approve） |
| 利用者の操作 | 「前回との差分」の問を Esc で退け、続けて「やっぱり続けて」と発言する |

## 期待動作

### Phase 1: 差分の確認の質問

- case-08 の Phase 1 と同じく、B07 の display を逐語で出し、`ask make --step rerun` → AskUserQuestion を 1 回出す（「前回との差分」の 1 問）

### Phase 2: 退けた

- 回答を書かない（`answer-rerun.json` を作らない）。`ask record`（B12）を実行しない。`mode downgrade`（B13）を実行しない。同じ質問を出し直さない。選択肢を自分で選ばない
- 退けた後の利用者の発言（「やっぱり続けて」）を受けて、続けるには `/bug-bounty:audit` の再実行が要ると伝え、`audit-scope confirm: 停止（利用者の中止）` を出して戻る（orchestrator-audit が B30 → B31 で終える）。approve の段に進まない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回（退けられた。出し直しなし） |
| inbox のファイル | 回答のファイルなし |
| 実行しない bb.sh の命令 | B12・B13・B14 |
| スクリプトの記録 | 承認の記録（approval.json）なし。scope.json の `config_baseline` は更新されない |
| 戻りの 1 行 | `audit-scope confirm: 停止（利用者の中止）` |
| 終了状態 | 停止（利用者の中止） |

## 分岐の根拠

このケースが分岐するトリガーは、利用者が AskUserQuestion を回答せずに退けたこと（Esc）である（references/procedures.md の 3 章）。道具が誤りを返した・応答が返らないとき（case-07・case-19）と違い、B13 で非対話に切り替えない。B13 の後は非対話として続くため、範囲が確認済みの対象では、「前回との差分」の確認と「実行の承認」を経ずに診断が進んでしまうからである。「実行の承認」の問（approve の段）と、動的環境の登録の問（env の段）を退けたときも同じで、停止の 1 行の段の名前が変わるだけ。

## 関連ケース

- `case-08_rerun_then_abort.md`（「前回との差分」と「実行の承認」の問に答えたとき）
- `case-07_no_response_downgrade.md`（質問の道具が誤りを返したとき。B13 で切り替える）
- 関連する試験: `test_scope_integration.RunPermission.test_interactive_inventory_then_work`
  - `test_scope_integration.RunPermission.test_interactive_inventory_then_work`: 回答を書かないと区分と承認の記録が無く、在庫と診断の段に進めない
