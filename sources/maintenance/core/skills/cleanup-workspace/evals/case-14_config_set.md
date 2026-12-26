# Case 14　設定保存の拒否

## 入力

`--set-days 90` を指定。別の実行では `--days 90` を使う。

## 期待動作

前者は拒否し、後者は今回の判定にだけ使う。

## 期待出力

設定の作成や更新なし。次回は既定の 30 日を使用。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
