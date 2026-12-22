# case-11 明示指定なしで同梱変換を選ぶ

## 入力

`CONVERT_HTML_SCRIPT` は未指定、同梱ファイルが存在する。

## 期待動作

合成したパッケージだけで `locate_convert_html_script()` の返り値を照合する。ホスト固有のルート変数に別の場所を設定しても結果を変えない。

## 期待出力

`__file__` を基準にした同梱スクリプトのパス。

## 分岐の根拠

`locate_convert_html_script()` は明示ファイルを優先し、次に同梱スクリプトを探す。他ホストの設定やキャッシュには進まない。

## 関連ケース

[明示指定](case-06_convert_html_resolution_order.md)
