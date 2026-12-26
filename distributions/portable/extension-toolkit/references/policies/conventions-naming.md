# 命名とファイルの形式

名前の付け方と、コマンド・役割定義のファイルの形を定める。共通の決まりは [conventions-general.md](conventions-general.md)、置き場は [conventions-structure.md](conventions-structure.md)。

## 1. 名前の付け方

| 対象 | 形 | 例 |
|---|---|---|
| プラグイン | 英小文字で始まる kebab-case、64 文字まで。Windows の予約名は不可 | `extension-toolkit` |
| Skill | kebab-case、64 文字まで。ディレクトリ名と `name` を一致させる | `skill-toolkit` |
| コマンド | kebab-case（`.md` を除く） | `extension` |
| 役割定義・チーム | kebab-case。ファイル名と `name` を一致させる | `plugin-structure-reviewer` |
| フックの機能 ID | kebab-case。動作を表す名前 | `edit-advice` |
| 共有の正本 | kebab-case。1 つの役割 | `launch` |
| 資料 | kebab-case に用途を添える | `conventions-naming.md` |
| 評価例 | `case-<2 桁>_<snake_case>.md` | `case-01_new_skill.md` |
| 作業 ID | `yyyyMMdd_nn_作業内容`（[work.mjs](../../scripts/_shared/work/work.mjs) が付ける） | `20261226_01_資料変換` |

プラグイン・Skill・コマンドの名前は、利用者が入力する公開の名前なので、変えると互換性が無くなる。変えるときは [versioning.md](versioning.md) に従い、メジャーを上げる。

### 1.1 コマンドと Skill の名前を重ねない

同じプラグインの中で、コマンドの名前と Skill の名前を同じにしない。どちらも `<プラグイン>:<名前>` になるので、コマンドが自分自身を呼び出し続けたり、Skill が一覧から見えなくなったりする。
重なりそうなときは、利用者が入力するコマンドの名前を残し、Skill の側に語を足す。

| プラグイン | コマンド | Skill |
|---|---|---|
| project-harness | `init`・`define`・`update` | `harness-init`・`harness-define`・`harness-update` |
| coding | `coding`・`design` | `orchestrator-coding`・`orchestrator-design` |

検査では、生成器が `COMMAND_COLLISION` として不合格にする。

## 6. コマンドのファイル

Claude Code だけの部品。`client-adapters/claude-code/<名前>/commands/<コマンド>.md` に置く。

```markdown
---
description: 1 行の説明（60 文字まで）
argument-hint: "<必須> [省略可]"
---

`<プラグイン>:<Skill>` を起動し、次の引数をそのまま渡す: $ARGUMENTS
```

- 引数を取るコマンドには、`argument-hint` を必ず書く。引数の仕様の正本は、呼び出す Skill の側に置く。
- 判定や手順をコマンドに書かない。ほかのホストでは使えないので、同じ入口を Skill で用意する。

引数の決まりは [argument-policy.md](argument-policy.md)。

## 7. 役割定義のファイル

本文は `core/agents/<役割>.md` に置く。frontmatter は `name` と `description` だけにする。全ての配布物に同梱され、Skill が読んで、委譲の機能に渡す。

| 必須の節 | 内容 |
|---|---|
| ロール定義 | 立場と責任を 1〜3 文で |
| 専門性 | 見る領域と、根拠にする資料 |
| 評価観点 | 3 項目以上 |
| 出力フォーマット | 指摘の書き方、重さの段階、結論の出し方 |
| プロンプトテンプレート | 渡す文の雛形。差し替える箇所は `{{名前}}` |

Claude Code に登録するときの項目（`model`・`tools` など）は、`client-adapters/claude-code/<名前>/agents/<役割>.json` に置く。
