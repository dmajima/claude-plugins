# Case 10　一時ファイル探索の拒否

## 入力

`workspace/tmp/` 配下にファイルを置き `--include-tmp` を指定。

## 期待動作

引数を拒否する。通常実行でもサブディレクトリを再帰走査しない。

## 期待出力

終了コード 1。ファイルはそのまま残る。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
