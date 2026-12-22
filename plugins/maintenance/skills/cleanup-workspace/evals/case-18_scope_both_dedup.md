# Case 18　複数スコープの拒否

## 入力

`--scope both` を指定。

## 期待動作

対象プロジェクトとホームの同時探索は行わない。別コマンドに切り替えない。

## 期待出力

終了コード 1。候補なし。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
