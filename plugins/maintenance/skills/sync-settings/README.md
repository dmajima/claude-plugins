# sync-settings

Claude Code と Codex それぞれの設定と、選択した Git リポジトリとの同期を行います。プレビューと退避を先に行い、適用・送信・PR 作成の許可を個別に確認します。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 利用方法

Claude Code では `/maintenance:sync-settings sync-map-list`、Codex では `$maintenance:sync-settings sync-map-list` を指定します。

「`sync-map-list` で対応を確認」と依頼すると、登録済みの同期対象を表示します。ファイルの転記や送信は行いません。

[導入方法](../../README.md)、[対応付けと差分の扱い](../../references/portable-settings.md)、[ホストの選択](SKILL.md) を参照してください。従来の references/ 内の同期スクリプトと説明は旧 Claude Code 向けで、共通手順では自動使用しません。
