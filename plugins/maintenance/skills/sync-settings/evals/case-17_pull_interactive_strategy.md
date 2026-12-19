# case-17　対話で変更対象を選択

## 入力

`sync-pull --strategy interactive` で規約 2 件のうち 1 件だけを選ぶ。

## 期待動作

会話で選んだ適用先の相対パスを `--select` に渡し再プレビューする。`interactive` はスクリプトに渡さない。

## 期待出力

選択した 1 件の計画と新しい `digest`。再承認前の適用はない。

## 分岐の根拠

対象が変われば新しい差分と承認が必要。

## 関連ケース

[case-37](case-37_stale_preview.md)
