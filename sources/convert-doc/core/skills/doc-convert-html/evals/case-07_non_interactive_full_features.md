# Case 07: 非対話モード（全機能デフォルト）

## 入力

以下のいずれかの呼び出し方:

- コマンドの入口 `convert-html-full <入力MD>`（入口の無いホストでは「標準 CSS・全 JS・選択質問なし」の指定）
- 別スキル / コマンドからの `doc-convert-html` 呼び出し（features 引数を渡さない）

## 期待動作

1. **対話質問を行わない**（CSS / JS 双方とも）
2. CSS は `_resolve_asset` の first-existing 解決（スキル → プラグイン共通）
3. `--js-features` オプションを **省略**
4. 結果として features.json 記載の **全機能が有効** となった HTML を出力

## 期待出力

- 全 JS 機能が結合された `<script>` タグを含む HTML
- 対話なしで処理が完了

## 分岐の根拠

`SKILL.md` の「実行モード判定」:
> 非対話では CSS と JS の選択を尋ねない。渡された指定を優先し、指定の無い項目は標準 CSS と全 JS を使う。

コマンドの入口 `convert-html-full`:
> CSS の選択プロンプトは出さない / JS 機能の選択プロンプトは出さない / `--js-features` オプションを **省略** することで `features.json` 記載の全機能が有効になる

`references/css-js-selection.md`:
> 非対話でも指定済みの機能や全除外の指定を引き継ぐ。未指定の場合だけ `--js-features` を省略して全機能を導入する。

## 関連ケース

- [case-04_js_exclude_interactive.md](case-04_js_exclude_interactive.md): 対話モード時の対比
