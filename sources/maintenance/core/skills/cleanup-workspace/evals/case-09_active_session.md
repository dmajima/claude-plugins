# Case 09　直近の更新と進行中

## 入力

`--days 0` を指定。完了状態で更新が 2 分前、進行中で更新が 60 日前のものを用意する。

## 期待動作

直近 5 分以内と進行中のタスクを保護する。

## 期待出力

保護理由は `recent` と `active`。候補なし。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
