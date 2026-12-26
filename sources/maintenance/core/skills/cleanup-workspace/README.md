# cleanup-workspace

完了した作業のうち整理できるフォルダと、保護するフォルダの理由を確認します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

[導入手順](../../README.md) に従い、対象プロジェクトで `$maintenance:cleanup-workspace`（Codex）または `/maintenance:cleanup-workspace`（Claude Code）を選択します。Node.js 22 以上が必要です。

「作業フォルダを整理したい。90 日より古い完了タスクから最新 3 件を除いた候補を見せて」と依頼します。既定は 30 日、追加の保持件数は 0 件です。対象はプロジェクトの `.agent/.local/work/` に限定します。

[共通の整理手順](../../references/cleanup-preview.md) にある保護条件を確認してください。プレビューはファイルを書き換えません。旧配置の削除処理と設定ファイルは使用しません。案件の閾値を管理する場合は `cleanup-config --show` などの操作を同じスキルに渡します。
