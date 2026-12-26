# Case 07　作業領域なし

## 入力

サンプルに `.agent/.local/work/` がない。

## 期待動作

作業領域を作らず空の結果を返す。

## 期待出力

`candidates` と `protected` はともに空配列。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
