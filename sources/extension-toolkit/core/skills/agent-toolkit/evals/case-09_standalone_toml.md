# case-09 Codex 向けの単体定義を作成

## 入力

隔離したプロジェクトで quality という役割を単体 TOML として依頼する。

## 期待動作

name、description、developer_instructions を非空の文字列にし、役割・制約・終了条件を明記する。個人設定に登録しない。

## 期待出力

対象案件内の `.codex/agents/quality.toml` の案。モデルや権限は指定がない限り固定しない。

## 分岐の根拠

[単体定義](../../../references/authoring.md) でホストと成果物の形式を区別する。

## 関連ケース

[case-01 単体エージェント新規作成](case-01_single_agent.md)
