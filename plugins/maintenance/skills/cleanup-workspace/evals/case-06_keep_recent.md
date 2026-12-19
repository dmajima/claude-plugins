# Case 06　追加保持件数

## 入力

35、45、60 日前に完了した 3 件に `--keep-recent 2` を指定。

## 期待動作

進捗の更新日時の新しい順に 2 件保護する。

## 期待出力

60 日前の 1 件のみ候補。残りは `keep-recent`。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
