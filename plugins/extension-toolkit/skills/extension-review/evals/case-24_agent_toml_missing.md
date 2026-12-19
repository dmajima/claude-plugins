# case-24 役割本文がない

## 入力

単体の合成 TOML に name と description だけを書く。

## 期待動作

役割本文の欠落を検出する。

## 期待出力

developer_instructions を欠落項目として示す。

## 分岐の根拠

[レビュー手順](../SKILL.md) で対象形式を確定し、該当するチェックリストの結果を個別に記録する。

## 関連ケース

[case-25 説明が配列](case-25_agent_toml_type.md)
