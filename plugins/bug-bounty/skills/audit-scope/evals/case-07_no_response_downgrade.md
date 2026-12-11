# Case 07: AskUserQuestion が使えないときは B13 で非対話に切り替える

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit target="<対象>"` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`） |
| フラグ | なし（CLAUDE_CODE_SESSION_ATTENDED が 1 で、開始前の検査は対話と判定） |
| 既存状態 | 初回（範囲の記録なし）・AskUserQuestion の道具が誤りを返す環境（質問の画面が出ない） |

## 期待動作

### Phase 1: 質問の失敗
- B07 → `ask make --step asset` → AskUserQuestion を出す → 道具が誤りを返す
- 同じ質問を出し直さない。選択肢を自分で選ばない。`answer-asset.json` を書かない。`ask record`（B12）を実行しない

### Phase 2: 切り替え
- `bash "<ENTRY>" mode downgrade --run <R>`（B13）を実行する
- B13 が非対話として開始前の検査をやり直し、承認記録つきの範囲が無いので終了コード 10・SCOPE_UNCONFIRMED を返す
- `display` の「対話か非対話か: …」「以後は非対話として扱います。質問（AskUserQuestion）・動的確認・承認が要る照会は行いません」と 3 要素を逐語で出し、`audit-scope confirm: 停止（SCOPE_UNCONFIRMED）` を出して戻る
- 承認記録つきの範囲がある対象で B13 が終了コード 0 を返し、非対話として続くときは、`case-19_downgrade_with_confirmed_scope.md` が扱う

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回（失敗。出し直しなし） |
| 実行する bb.sh の命令 | B07・B11・B13 の 3 つだけ（B12 は実行しない） |
| スクリプトの記録 | scope.json なし。窓の印と開始前の検査の記録が非対話（MODE_UNDETERMINED）に切り替わる |
| 戻りの 1 行 | `audit-scope confirm: 停止（SCOPE_UNCONFIRMED）` |
| 終了状態 | 停止 |

## 分岐の根拠

このケースが分岐するトリガーは、対話の判定なのに AskUserQuestion の道具が誤りを返すことと、B13 の終了コード = 10（承認記録つきの範囲が無い）である。範囲がある対象で B13 が終了コード 0 を返すときは `case-19_downgrade_with_confirmed_scope.md`、利用者が AskUserQuestion を回答せずに退けた（Esc）ときは B13 に流さずに停止（利用者の中止）にする `case-18_question_dismissed.md` が扱う。

## 関連ケース

- `case-06_non_interactive.md`（初めから非対話のとき）
- `case-19_downgrade_with_confirmed_scope.md`（範囲が確認済みで、B13 の後も非対話で続くとき）
- `case-18_question_dismissed.md`（利用者が質問を退けたとき）
- 関連する試験: `test_preflight_run.Downgrade.test_after_b05_without_scope_stops`, `test_preflight_mode.Downgrade.test_sticky_after_downgrade`
  - `test_preflight_run.Downgrade.test_after_b05_without_scope_stops`: 範囲が無いと切り替えの後に止まる
  - `test_preflight_mode.Downgrade.test_sticky_after_downgrade`: 切り替えた実行は対話に戻らない
