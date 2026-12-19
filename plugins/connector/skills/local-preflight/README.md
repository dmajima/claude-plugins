# local-preflight

外部サービスに接続せず、指定した操作に必要な確認事項を調べます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 利用方法

Node.js 22 以上が必要です。

Codex では `$connector:local-preflight`、Claude Code では `/connector:local-preflight` を選び、「GitHub でスレッドを解決する前に必要な確認は何か」と依頼します。連携先に接続せず、対象差分・スレッドと書き込み承認の確認が必要だと報告します。

[操作一覧](../../references/local-preflight.md) と [評価例](evals/README.md) を参照してください。
