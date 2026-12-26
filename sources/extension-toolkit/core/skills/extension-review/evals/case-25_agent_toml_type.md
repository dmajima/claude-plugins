# Case 25: 単体の Codex 用の定義で、説明が文字列でない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「この `quality.toml` をレビュー」 |
| 引数 | 対象プロジェクトの `.codex/agents/quality.toml` |
| フラグ | なし |
| 既存状態 | プラグインに含まれない単体の定義。`name` と `developer_instructions` は正しい。`description` が、文字列の配列になっている |

## 期待動作

### Phase 1: 評価する

項目があっても、空でない文字列でなければ足りないものとして扱う。`description` を High（A-2-3）の指摘とし、「配列ではなく、1 つの文字列で書く」と直し方を示す。空白だけの文字列も、同じ扱いにする。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 指摘 | High 1 件。`description` の型 |
| 総合判定 | `CONDITIONAL_APPROVE` |
| 終了状態 | 完了 |

## 分岐の根拠

必須の項目の型が違う。

## 関連ケース

- [case-24](case-24_agent_toml_missing.md)（項目が無い場合）
- [case-26](case-26_agent_toml_syntax.md)（TOML として読めない場合）
