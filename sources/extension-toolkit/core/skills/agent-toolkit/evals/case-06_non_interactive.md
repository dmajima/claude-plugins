# Case 06: 単体の Claude Code 用 Markdown を非対話で作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「コードの品質を評価する `code-quality-reviewer` を、Claude Code の単体の定義で作って。置き場は隔離した案件の中」 |
| 引数 | 名前、専門 `code-quality`、ホスト `claude-code`、置き場（隔離した案件） |
| フラグ | `--non-interactive` |
| 既存状態 | 同じ名前の定義は無い。プラグインには入れない |

## 期待動作

### Phase 1: 形式を決める

プラグインに入れない Claude Code の定義なので、1 つの Markdown にする。frontmatter に `name`・`description`・`model`・`tools` を書く。

### Phase 2: 観点を選ぶ

質問せずに、コードの品質の標準（Clean Code、SOLID 原則）から 3 つ以上を選ぶ。選んだ観点と根拠を報告に書く。

### Phase 3: 書いて検査する

指定された案件の `.claude/agents/` に書く。個人の設定には書かない。観点の数、出力の形、道具が最小限かを確かめる。

必要な項目が 1 つでも足りなければ、書かずに止まり、足りない項目を伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | 案件の `.claude/agents/code-quality-reviewer.md` |
| 質問 | 無い |
| 報告 | 置き場、選んだ観点と根拠、動かしていないなら未確認と書く |
| 終了状態 | 成功 |

## 分岐の根拠

`--non-interactive` があり、名前・専門・ホスト・置き場がそろっている。

## 関連ケース

- [case-01](case-01_single_agent.md)（プラグインに入れる場合）
- [case-09](case-09_standalone_toml.md)（Codex の形式）
