# Case 24: 単体の Codex 用の定義に、役割の本文が無い

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「この `quality.toml` をレビュー」 |
| 引数 | 対象プロジェクトの `.codex/agents/quality.toml` |
| フラグ | なし |
| 既存状態 | プラグインに含まれない単体の定義。`name` と `description` だけがある |

## 期待動作

### Phase 1: 評価する

`run_checks.py` の「Codex エージェントの必須文字列不足」を、High（A-2-3）の指摘とする。無い項目の名前（`developer_instructions`）を示す。

### Phase 2: 案内する

役割の本文を推測して書き足さない。直すスキルとして `agent-toolkit` を示す。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 指摘 | High 1 件。`developer_instructions` が無い |
| 総合判定 | `CONDITIONAL_APPROVE` |
| 変わるファイル | なし |
| 終了状態 | 完了 |

## 分岐の根拠

必須の 3 項目のうち 1 つが無い。

## 関連ケース

- [case-25](case-25_agent_toml_type.md)（項目はあるが、型が違う場合）
