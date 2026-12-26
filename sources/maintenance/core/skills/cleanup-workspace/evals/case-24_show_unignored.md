# Case 24　除外されていない案件で閾値を表示

## 入力

`.gitignore` に `/.agent/.local/` の行が無い案件で、`cleanup-config --show` を指定。

## 期待動作

止まらずに現在の閾値を読む。除外の設定について尋ねない。

## 期待出力

閾値 3 つと `ignored: false`。終了コード 0。ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)の「Git の除外の設定に入っていないとき」。表示は読むだけで、置くものも数値 3 つだけのため。

## 関連ケース

[Case 25　除外されていない案件で閾値を変更](case-25_change_unignored.md)。
