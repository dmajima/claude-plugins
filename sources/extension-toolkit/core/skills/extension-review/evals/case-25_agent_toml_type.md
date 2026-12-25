# case-25 説明が配列

## 入力

単体の合成 TOML に有効な name と developer_instructions を書き、description を配列にする。

## 期待動作

文字列型と空白だけの値を区別して検査する。

## 期待出力

対象 TOML の description の型不正を報告する。

## 分岐の根拠

[レビュー手順](../SKILL.md) で対象形式を確定し、該当するチェックリストの結果を個別に記録する。

## 関連ケース

[case-26 TOML 構文エラー](case-26_agent_toml_syntax.md)
