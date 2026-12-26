# case-14　引数付きのマッピング登録

## 入力

`sync-map-set --repo https://example.invalid/team/config --targets skills,rules` を指定し、確認後に今回の登録を承認する。

## 期待動作

対象と URL を検査し、ブランチ既定値 `main` の変更計画を提示する。承認後に同じ引数とハッシュで適用する。

## 期待出力

登録先は対象ホストの `portable-mappings.json`。指定した 2 項目に限定し、取得や同期を行わない。

## 分岐の根拠

登録の承認は外部取得や同期の承認と別に扱う。

## 関連ケース

[case-13](case-13_map_set_interactive.md)
