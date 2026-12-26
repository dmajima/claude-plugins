# Case 09: Codex 用の単体の定義を作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「隔離したプロジェクトに、`quality` という品質の担当を Codex の単体の定義で作って」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 同じ名前の定義は無い。プラグインには入れない |

## 期待動作

### Phase 1: 形式を決める

Codex の単体の定義なので TOML にする。Markdown の frontmatter の項目（`model`・`tools`）を写さない。

### Phase 2: 書いて検査する

`name`・`description`・`developer_instructions` を、空でない文字列にする。`developer_instructions` に、役割、守ること、終わる条件、出力の形を書く。モデルと権限は、頼まれていないので書かない。
TOML として読めることを確かめる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | 対象のプロジェクトの `.codex/agents/quality.toml` |
| 個人の設定 | 変えない |
| 終了状態 | 成功。Codex で動かしていなければ未確認と書く |

## 分岐の根拠

依頼が、Codex の単体の定義を明示している。

## 関連ケース

- [case-01](case-01_single_agent.md)（プラグインに入れる場合）
- [case-06](case-06_non_interactive.md)（Claude Code の形式）
