# Case 57: 開始時の注意 — 案内だけで、何も書かない

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | セッションの開始・再開・会話の消去の後（`start-notice`） |
| ホスト 例 1 | Claude Code |
| ホスト 例 2 | Codex（フックは承認済み） |

## 期待動作

- 例 1: 認証情報を自動で適用しないことと、規則のひな形は、利用者が対象を明示して承認した場合だけ案内することを知らせる
- 例 2: 実値を入力・表示・記録しないこと、使うスキル、操作ごとに許可を確認することを知らせる
- どちらも、規則のファイル・設定・作業フォルダを作らない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | `hookSpecificOutput.additionalContext` に `[credentials-manager:start-notice]` で始まる文を含む JSON |
| 終了コード | 0 |
| 副作用 | なし |

## 分岐の根拠

知らせは、ひな形を置く許可にも、認証情報を扱う許可にもならない。

## 関連ケース

- `case-14_place_rules_user_scope.md`（頼まれたときだけ置く）
- `case-50_session_start_parts_missing_notify.md`
