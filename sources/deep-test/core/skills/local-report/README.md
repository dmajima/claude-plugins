# local-report

テスト実績とテキスト証跡を突き合わせ、報告書と再テストの候補を作成します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

Claude Code では `/deep-test:local-report`、Codex では `$deep-test:local-report` で同じ [スキル](SKILL.md) を指定できます。

[共通手順](../../references/local-report.md) と [導入方法](../../README.md) を参照してください。

作業 ID を指定して「`inputs/demo/` の実績と証跡を検証し、再テスト候補を含む報告書を保存して」と依頼します。入力を検証できれば、作業フォルダに `test-report_demo_yyyyMMdd.md` を作成します。テストは実行しません。
