# Case 08: 役割定義のレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`code-quality-reviewer` の役割定義をレビュー」 |
| 引数 | `sources/dev-toolkit/core/agents/code-quality-reviewer.md` |
| フラグ | なし |
| 既存状態 | 新構成。本文と、Claude Code の付与情報（モデルと道具）がある。付与情報の道具に、書き込みの道具が 1 つ入っている |

## 期待動作

### Phase 1: 対象をそろえる

本文だけでなく、`client-adapters/claude-code/dev-toolkit/agents/code-quality-reviewer.json` も対象にする。`common`・`agent`・`process` のチェックリストを使い、旧構成と単体の定義の節（A-2）は使わない。

### Phase 2: 担当を決める

チームは作らず、`plugin-structure-reviewer`・`description-trigger-reviewer`・`architect` の 3 人に個別に頼む。

### Phase 3: 評価する

- 本文の frontmatter が `name` と `description` だけであることは、`validate` の結果を使う。
- 本文に `model` と `tools` が無いことを、不足と指摘しない。新構成では付与情報に置く。
- 見るだけの役割なのに、書き込みの道具を許していることを指摘する（A-5-1）。
- 担当の登録が無いホストで、本文だけを渡しても役割が分かるかを見る（A-1-3）。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 3 人 |
| 指摘 | Medium 1 件（要らない道具）。直し方は、付与情報から外すこと |
| 案内 | 直すスキルは `agent-toolkit` |
| 終了状態 | 完了 |

## 分岐の根拠

対象が役割定義で、`targets.json` がある。

## 関連ケース

- [case-09](case-09_team_definition_review.md)（チームの定義）
- [case-23](case-23_agent_toml_valid.md)（単体の Codex 用の定義）
