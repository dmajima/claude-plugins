# Claude Code の更新手順　A-Sec の機密情報の除外

[実行順と共通の注意事項](phase-flow.md)

## A-Sec. 設定から登録名を状態別に抽出する

プレビューでも適用前の再検査でも、選択したスコープごとに次の手順を実行する。

1. 対象ホストの設定ファイルがないときは当該スコープを対象なしとする。存在する場合は XR-1 で検証した正規パスだけを [enabled-plugins.mjs](../../../references/scripts/update/enabled-plugins.mjs) に渡す。Node.js 22 以上で User は `node "<script>" --user`、Project と Local は `node "<script>" "<settings.json または settings.local.json の絶対パス>"` を実行する。
2. このローカル処理だけが設定を解析する。設定本文や検索結果を会話に出さない。設定を Read や Grep で取り込むと、同じ行や後続行の `env`、`hooks`、`permissions` なども含まれる。コマンド引数に原文を渡さない。
3. `enabledPlugins` の直下で名前と値を検証する。有効な `<plugin>@<marketplace>` の一覧 `enabled`、無効な識別名の一覧 `disabled`（false または null）、値の型が不正な識別名の一覧 `invalidValues`、不正な名前や値の総件数 `invalid` だけを使う。値の原文や形式が不正な名前を出力しない。キーがなければ対象は空。ネストした同名キーは採用しない。
4. エラー時はその場で中止し、固定の理由コードだけを記録する。代替の全文検索や再取得は行わない。

| 理由コード | 判定 |
|---|---|
| `A-Sec/unicode-escape` | 対象キーまたは対象ブロック内に Unicode エスケープがある |
| `A-Sec/forbidden-key` | 識別子以外のキーやネストした設定が混入した |
| `A-Sec/terminator-not-found` | 設定の終端までにブロックが閉じない |
| `A-Sec/max-rerange-exceeded` | ブロックが 4000 行を超えた |
| `A-Sec/duplicate-key` | 対象キーや登録名が重複した |
| `A-Sec/invalid-json`、`A-Sec/invalid-schema` | 構文または構造が不正 |
| `A-Sec/path`、`A-Sec/unreadable` | ファイル名・リンク・4 MiB 上限・UTF-8・読取権限の検査に失敗した |

[次の手順　A-1、A-2 の入力と整合性の検査](phase-validation.md)
