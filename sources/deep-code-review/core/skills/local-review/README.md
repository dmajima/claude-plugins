# local-review（ローカル差分レビュー）

ローカルの差分を確認し、レビュー結果と次に試すテスト候補を Markdown にまとめます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

Claude Code では `/deep-code-review:local-review`、Codex では `$deep-code-review:local-review` で同じ [スキル](SKILL.md) を指定できます。

[両ホストの導入手順](../../README.md) と [入力形式](../../references/local-review.md) を確認してください。作業 ID を指定して「この差分をレビューし、次のテストをまとめて」と依頼します。成果物はレビューサマリとテスト候補の Markdown です。テストは実行しません。
