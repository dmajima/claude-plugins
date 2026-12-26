# Case 23: 単体の Codex 用の定義が正しい

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「この `quality.toml` をレビュー」 |
| 引数 | 対象プロジェクトの `.codex/agents/quality.toml` |
| フラグ | なし |
| 既存状態 | プラグインに含まれない単体の定義。`name`・`description`・`developer_instructions` が、空でない文字列で書かれている |

## 期待動作

### Phase 1: 種類を見分ける

単体の Codex 用の定義とする。プラグインではないので、`validate` は使わず、`run_checks.py` にこのファイルを渡す。

### Phase 2: 評価する

A-2-3 を見て、新構成の節（A-1）と、Markdown の節の項目（A-4）を NA とする。役割と結果の形は、`developer_instructions` の中身で見る。Markdown の frontmatter が無いことは指摘しない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| `counts` の `toml_agents` | 1 |
| 形についての指摘 | 0 件 |
| 規格の面 | 対象外。Agent Plugins と Agent Skills は、単体の定義の形を決めていない |
| 終了状態 | 完了 |

## 分岐の根拠

対象が、プラグインに含まれない TOML の定義である。

## 関連ケース

- [case-08](case-08_agent_definition_review.md)（プラグインに同梱する Markdown の定義）
- [case-24](case-24_agent_toml_missing.md)（必須の項目が無い場合）
