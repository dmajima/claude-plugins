# case-07 投稿前バリデーションチェックリスト

Step 7 の投稿前バリデーション（PATH/ESCAPE/SANITIZE/TEMPLATE の 4 項目）が全項目通過するケース。署名は connector が投稿前に自動付加するため pr-review 側では付加・検証しない。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "PR #456 をレビューして"（Azure DevOps） |
| モード | 対話 |

## 期待出力

投稿候補ごとのチェック結果と再確認が必要な箇所。

## 分岐の根拠

SKILL.md Step 7 投稿前バリデーションチェックリスト（`${SKILL_DIR}/references/pre-post-validation.md`）。各コメントの API 投稿前に **4 項目（PATH / ESCAPE / SANITIZE / TEMPLATE）** を通過することが必須。署名（SIGNATURE）は connector が自動付加する責務のため pr-review 側の検証項目に含めない。

## 期待動作

- [PATH] threadContext.filePath が `/` 始まりのリポジトリルート相対パスである
- [PATH] 構造化引数または JSON エンコーダーでパスを維持する。Windows Git Bash で jq に / 始まりのパスを渡す分岐では --rawfile を使用する（--arg 禁止）
- [PATH] filePath に `C:\` や `C:/Program Files/` が含まれない
- [ESCAPE] 本文中の `#<数字>` が `\#` でエスケープされている
- [ESCAPE] 本文中の `@<英数字>` が `\@` でエスケープされている
- [SANITIZE] comment-sanitization.md セクション 5.6 チェックリスト通過済み
- [TEMPLATE] コメント本文が comment-templates.md のテンプレートから組み立てられている
- [署名は検証対象外] 投稿本文の末尾に署名を含めない（connector が投稿前に自動付加するため pr-review は付加・検証しない。pre-post-validation.md [SIGNATURE]）

## 関連ケース

- case-08: バリデーション失敗時（投稿スキップ）
- case-09: テンプレート駆動方式
