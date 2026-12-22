# Case 11　フラグ混在の拒否

## 入力

`--dry-run --yes` と `--yes --dry-run` を試す。

## 期待動作

順番に関係なく `--yes` は拒否する。

## 期待出力

いずれも終了コード 1。候補なし。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
