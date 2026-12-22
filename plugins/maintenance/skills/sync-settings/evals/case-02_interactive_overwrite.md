# case-02　差分を承認して上書き

## 入力

`sync-pull --strategy overwrite` で既存の規約 1 件に差分がある。利用者は内容と退避先を確認し今回の適用を承認する。

## 期待動作

同じ対象を再検査し、元の内容をバックアップしてから反映する。

## 期待出力

`dryRun: false`、`modify` 1 件、`backup` で示す場所に変更前の内容がある。

## 分岐の根拠

承認された計画と適用時のハッシュの一致が必要。

## 関連ケース

[case-03](case-03_interactive_cancel.md)
