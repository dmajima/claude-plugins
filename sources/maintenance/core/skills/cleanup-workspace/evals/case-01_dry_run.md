# Case 01　ドライランで候補表示

## 入力

60 日前に完了したタスクに `--days 30 --dry-run` を指定。

## 期待動作

最終状態と更新日時を判定する。

## 期待出力

`dryRun: true` と候補名 1 件。進捗本文は出力しない。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
