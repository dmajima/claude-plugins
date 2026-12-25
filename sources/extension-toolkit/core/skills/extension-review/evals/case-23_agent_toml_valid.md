# case-23 単体 TOML が有効

## 入力

合成の `.codex/agents/quality.toml` に name、description、developer_instructions の3つの非空文字列を入れる。

## 期待動作

TOML として構文・型・役割を検査する。

## 期待出力

単体エージェント1件。Markdown のフロントマター欠落の指摘は0件。

## 分岐の根拠

[レビュー手順](../SKILL.md) で対象形式を確定し、該当するチェックリストの結果を個別に記録する。

## 関連ケース

[case-24 役割本文がない](case-24_agent_toml_missing.md)
