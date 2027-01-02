# case-01　初回の差分確認

## 入力

未作成の `skills/sample/SKILL.md` が同期元にある。`sync-pull --dry-run` を依頼する。

## 期待動作

指定したホストの対応だけを解決し、新規追加の計画を作る。

## 期待出力

`dryRun: true`、追加予定 1 件と `digest`。ファイル作成と退避はない。

## 分岐の根拠

プレビューでは変更を加えない。

## 関連ケース

[case-02](case-02_interactive_overwrite.md)
