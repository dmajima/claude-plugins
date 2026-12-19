# usage-report

Claude Code と Codex で現在または指定したセッションの利用量を表示します。コピーと再集計は利用者が個別に選択します。ログ原本を別ホストに移しません。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 利用方法

Claude Code では `/session-usage:usage-report`、Codex では `$session-usage:usage-report` を指定します。

「このセッションの利用量を確認」と依頼すると、取得可能なトークン使用量とモデル別内訳を表示します。対象が不明な場合はセッション ID を確認します。

[導入](../../README.md)・[集計の手順と数値の定義](references/procedures.md)・[匿名 CSV の共通集計](../local-usage/SKILL.md) を参照してください。旧 Claude Code 用 `references/scripts/aggregate/` は既存利用者用です。現行の両ホストの手順は Node.js で動作します。
