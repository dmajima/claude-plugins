# Case 19: 承認の質問の道具が誤りを返し、範囲が確認済みなので B13 の後も非対話で続く

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit target="<対象>"` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`、B15・B18 の後に `approve`） |
| フラグ | なし（CLAUDE_CODE_SESSION_ATTENDED が 1 で、開始前の検査は対話と判定） |
| 既存状態 | 前回の対話の audit で範囲を承認済み（承認記録つきの範囲がある）・自分または自社の資産・前回からの差分なし（B07 の `data.steps` が approve だけ）・AskUserQuestion の道具が誤りを返す環境（質問の画面が出ない） |

## 期待動作

### Phase 1: confirm

- B07 の display を逐語で出す（登録済みの対象なので B21 も実行する）。「対象の区分」と「前回との差分」の質問は無く、`audit-scope confirm: 完了（区分 self・記録済み）` を出して戻る

### Phase 2: 承認の質問の失敗

- approve の段で B14 → 計画本文を逐語で出す → `ask make --step approve` → AskUserQuestion を出す → 道具が誤りを返す
- 同じ質問を出し直さない。選択肢を自分で選ばない。`answer-approve.json` を書かない。`ask record`（B12）を実行しない

### Phase 3: 切り替え

- `bash "<ENTRY>" mode downgrade --run <R>`（B13）を実行する。B13 が非対話として開始前の検査をやり直し、承認記録つきの範囲があるので、終了コード 0（reasons に MODE_UNDETERMINED）を返す
- display（以後は非対話として扱い、質問・動的確認・承認の要る照会をしない旨）を逐語で出し、`audit-scope approve: 完了（非対話・承認の質問なし）` を出して戻る。承認の記録（approval.json）は作らない
- この実行の中では対話に戻らない（呼び出し元の後の段でも質問を出さない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回（失敗。出し直しなし） |
| approve の段で実行する bb.sh の命令 | B14・B11・B13 の 3 つだけ（B12 は実行しない） |
| スクリプトの記録 | 実行の判定が非対話（MODE_UNDETERMINED）に切り替わる。この実行の承認の記録は無い（非対話の実行は、承認記録つきの範囲で進む） |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 self・記録済み）`・`audit-scope approve: 完了（非対話・承認の質問なし）` |
| 終了状態 | 非対話として続く（呼び出し元が診断に進む。照会は事前承認の宛先だけで、動的確認はしない） |

## 分岐の根拠

このケースが分岐するトリガーは、対話の判定なのに AskUserQuestion の道具が誤りを返したことと、B13 の終了コード = 0（承認記録つきの範囲があり、非対話で始める条件を満たす）である（references/procedures.md の 3 章）。範囲が無ければ、B13 は終了コード 10（SCOPE_UNCONFIRMED）で止める（case-07）。利用者が質問を退けたとき（Esc）は B13 にしない（case-18）。confirm の段の質問で切り替えたときは、戻りの 1 行が `audit-scope confirm: 完了（非対話・質問なし）` になり、続く approve は B14 の `next` が空なので、質問を出さずに `audit-scope approve: 完了（非対話・承認の質問なし）` で戻る（references/procedures.md の 2.1 の表）。

## 関連ケース

- `case-07_no_response_downgrade.md`（範囲が無く、B13 が終了コード 10 で止めるとき）
- `case-06_non_interactive.md`（初めから非対話のとき）
- `case-18_question_dismissed.md`（利用者が質問を退けたとき。B13 にしない）
- 関連する試験: `test_preflight_run.Downgrade.test_with_confirmed_scope_continues_without_dynamic`, `test_preflight_mode.Downgrade.test_sticky_after_downgrade`
  - `test_preflight_run.Downgrade.test_with_confirmed_scope_continues_without_dynamic`: 範囲が確認済みなら、B13 は終了コード 0（MODE_UNDETERMINED）で、静的の診断は続け、照会は事前承認の宛先だけ、動的確認はしない
  - `test_preflight_mode.Downgrade.test_sticky_after_downgrade`: 切り替えた実行は対話に戻らない
