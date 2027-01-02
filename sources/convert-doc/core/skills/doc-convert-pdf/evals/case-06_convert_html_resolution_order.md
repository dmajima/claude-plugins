# case-06 変換スクリプトの明示指定を優先する

## 入力

`CONVERT_HTML_SCRIPT` は通常ファイルを指し、同梱ファイルも存在する。

## 期待動作

合成したパッケージだけで `locate_convert_html_script()` の返り値を照合する。ホスト固有のルート変数に別の場所を設定しても結果を変えない。

## 期待出力

明示されたファイルのパス。

## 分岐の根拠

`locate_convert_html_script()` は明示ファイルを優先し、次に同梱スクリプトを探す。他ホストの設定やキャッシュには進まない。

## 関連ケース

[case-11 明示指定なしで同梱変換を選ぶ](case-11_resolve_bundled_html.md)

[case-12 不正な明示パスを除外する](case-12_invalid_override_html.md)

[case-13 HTML 変換が見つからない](case-13_missing_html_script.md)

[case-14 明示先がディレクトリの場合](case-14_override_directory_html.md)
