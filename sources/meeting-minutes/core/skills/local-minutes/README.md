# local-minutes

手元の文字起こしと議事録の内容を照合し、確認した結果を Markdown で出力します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

Claude Code では `/meeting-minutes:local-minutes`、Codex では `$meeting-minutes:local-minutes` で同じ [スキル](SKILL.md) を指定できます。

[両ホストの導入手順](../../README.md) と [操作手順](../../references/local-minutes.md) を確認します。既存の作業 ID を指定して「`inputs/会議.vtt` から議事録を作り、担当者と期限を原文と照合して」と依頼します。確認できた内容を同じ作業フォルダに Markdown で保存します。
