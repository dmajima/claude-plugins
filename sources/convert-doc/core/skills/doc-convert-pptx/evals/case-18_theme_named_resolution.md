# Case 18: テーマ名の明示指定（一致）

## 入力

- テーマ `dark-console.json` が配置済みの状態
- 「dark-console テーマでスライドにして」（一致する名前）

## 期待動作

1. 列挙結果から名前一致するテーマ（`dark-console.json`）を解決する
2. 選択 UI を出さず、その絶対パスを `--theme` に渡して変換する

## 期待出力

- dark-console が適用された PPTX（追加の確認なし）

## 分岐の根拠

`references/theme-selection.md`「非対話時の動作」:
> ユーザーがテーマ名を明示した場合（例: 「ocean-blue テーマで変換して」）は、列挙結果から名前一致するテーマを解決して `--theme` に渡す（一致がなければ列挙結果を提示して確認）

## 関連ケース

- [case-13_theme_selection.md](case-13_theme_selection.md): 名前未指定での選択 UI
