# Case 08: 2 回目の audit の差分の確認と、② の中止

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit`（作業ディレクトリが対象の Git のルート） |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`、B15・B18 の後に `approve`） |
| フラグ | なし（対話） |
| 既存状態 | 前回の対話の audit（作業ディレクトリが対象の中）で ① に「自分または自社の資産」を答えて承認し、対象の Claude 設定の基準を記録済み（対象は登録簿にある）・その後に対象の `.claude/settings.json` が変わった（B07 の `data.diffs` に対象の Claude 設定の変更、`data.steps` が rerun と approve） |
| 回答 | rerun の問で「差分を確かめて続行（#<末尾 4 桁>）」、② で「中止」 |

## 期待動作

### Phase 1: 差分の確認（confirm）
- B07 の `display`（範囲の要約と「前回からの差分: …」）を逐語で出す。`data.target_dir` が null でないので B21 を実行する
- B07 の `next` の `ask make --step rerun` → AskUserQuestion 1 回（1 問。先頭は「中止」）→ `answer-rerun.json` → `ask record`
- `display` の「前回との差分を確かめました。実行の承認に進みます」を出し、`audit-scope confirm: 完了（区分 self・記録済み）` を出して戻る（区分は B07 の `data.summary.asset_class` のまま）

### Phase 2: 承認の中止（approve）
- B14 → 計画本文（5 行目に起動位置と対象の Claude 設定の基準との比較「変更あり」）を逐語で出す
- `ask make --step approve` → AskUserQuestion 1 回 → 利用者が「中止」を選ぶ → `answer-approve.json` → `ask record`
- B12 が終了コード 0・`reasons` に NOT_APPROVED・`display`「実施の承認が得られなかったため、始めません」・`next` に `session end` を返す
- `display` を出し、`next` の `session end` を実行せずに `audit-scope approve: 停止（NOT_APPROVED）` を出して戻る

### 変種
| 変種 | 期待動作 |
|---|---|
| rerun の問で「中止」 | B12 が NOT_APPROVED を返す。`audit-scope confirm: 停止（NOT_APPROVED）` で戻り、approve に進まない |
| rerun の問か ② を Esc で退けた | B13 を実行しない・回答を書かない・B12 を実行しない・同じ質問を出し直さない。利用者の次の発言を受けて `audit-scope <段>: 停止（利用者の中止）` で戻る（続行を求められても、再実行が要ると伝えるだけ） |
| ② の後に計画が変わった（B12 の display「計画が質問の後に変わったか、読めません。…」・NOT_APPROVED） | plan make と ask make をやり直さない（AskUserQuestion の回数を増やさない）。`audit-scope approve: 停止（NOT_APPROVED）` で戻る |

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 2 回（rerun の 1 問と ② の 1 問）。変種で出し直しなし |
| スクリプトの記録 | approval.json なし。scope.json の `config_baseline` は更新されない（承認でだけ更新する） |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 self・記録済み）`・`audit-scope approve: 停止（NOT_APPROVED）` |
| 実行しないもの | B31（session end。呼び出し元が行う）・同じ step の質問の出し直し |
| 終了状態 | 停止（NOT_APPROVED） |

## 分岐の根拠

このケースが分岐するトリガーは B07 の `data.steps` = rerun と approve（範囲が記録済みで対象の Claude 設定に差分）と、② の回答 = 中止 である。変種のトリガーは、rerun の問の回答 = 中止、AskUserQuestion を退けたこと、B12 の計画の不一致 である。

## 関連ケース

- `case-01_self_first_audit.md`（初回で ② を承認したとき）
- `case-11_customer_recorded_consent.md`（記録済みで差分が無い 2 回目は ① も rerun も出ない）
- `case-06_non_interactive.md`（非対話で基準と一致しないときは、このスキルの前に B05 が TARGET_CONFIG_CHANGED で止める）
- 関連する試験: `test_scope_flow.SelfAudit.test_rerun_step_when_config_changed`, `test_scope_flow.SelfAudit.test_without_intel_and_abort`, `test_scope_flow.SelfAudit.test_plan_changed_after_question`, `test_scope_steps.RerunAbort.test_ac08_rerun_abort_records_no_approval`, `test_scope_integration.RunPermission.test_interactive_inventory_then_work`
  - `test_scope_flow.SelfAudit.test_rerun_step_when_config_changed`: 設定の変更で rerun の場面が要る
  - `test_scope_flow.SelfAudit.test_without_intel_and_abort`: ② の中止は NOT_APPROVED で承認を記録しない
  - `test_scope_flow.SelfAudit.test_plan_changed_after_question`: 計画が質問の後に変わると承認しない（変種）
  - `test_scope_steps.RerunAbort.test_ac08_rerun_abort_records_no_approval`: rerun の問の「中止」は NOT_APPROVED で、② の承認に進めず承認を記録しない（変種）
  - `test_scope_integration.RunPermission.test_interactive_inventory_then_work`: 回答を書かない（Esc で退けた）ときは承認の記録が無く、診断の段に進めない（変種）
