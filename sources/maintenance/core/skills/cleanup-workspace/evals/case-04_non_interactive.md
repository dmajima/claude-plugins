# Case 04　自動削除の拒否

## 入力

`--yes`、`--apply`、`--non-interactive` をそれぞれ指定。

## 期待動作

未対応のオプションとして拒否する。

## 期待出力

各実行の終了コードは 1、候補なし。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
