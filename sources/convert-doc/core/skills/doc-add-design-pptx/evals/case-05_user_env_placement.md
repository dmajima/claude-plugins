# Case 05: 利用者モード配置

## 入力

- convert-doc をプラグインとして導入した一般リポジトリ（convert-doc のソースを含まない）内で実行
- 検証 PASS 済みテーマ `ocean-blue.json`

## 期待動作

1. 配布資産としての追加依頼がなく、 **利用者モード** と判定する
2. 配置先 `<repo_root>/.agent/.local/plugins/convert-doc/designs/pptx-themes/ocean-blue.json` を提示する
   Git の外では、利用者が指定したフォルダの下で同じ相対パスを使用する。コミットの無いリポジトリなど、リポジトリの中で作業 ID を採れないだけなら、配置先は変わらない。旧資産は明示されたファイルだけ読み、旧フォルダの自動探索・移行は行わない。
3. **`$PLUGIN`（プラグインキャッシュ）には書き込まない**
4. 承認後に配置する

## 期待出力

- ローカルデザインディレクトリ配下のテーマ JSON（プラグイン更新で消えない位置）

## 分岐の根拠

`references/design-locations.md` 節 3〜4、`SKILL.md`「重要な制約」:
> `$PLUGIN` 配下（プラグインキャッシュ）へ書き込まない

## 関連ケース

- [case-04_dev_repo_placement.md](case-04_dev_repo_placement.md): 開発モード
