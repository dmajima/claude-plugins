# local-usage

匿名の CSV に記録したトークン使用量を集計します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

[導入方法](../../README.md) と [入力例](../../references/local-usage.md) を確認してください。Node.js 22 以上を使用します。

Codex は `$session-usage:local-usage`、Claude Code は `/session-usage:local-usage` で、対象プロジェクト、作業 ID、匿名数値表のファイル名を指定します。既に用意した表の集計だけを行い、結果を画面に表示します。

例えば「指定した作業の `inputs/usage.csv` を集計して」と依頼します。入力例の2行を使うと、合計180トークンと内訳が表示されます。
