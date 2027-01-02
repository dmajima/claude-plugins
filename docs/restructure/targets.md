# 対象表（プラグイン × 配布先）

main の `b6e8cfa4` のカタログに載る 14 プラグインの、配布先と分類。正本は `sources/<名前>/targets.json`・`core/features.json` と `client-adapters/<対象>/<名前>/hooks.json` で、1 章と 2 章の表は、そこから作った。

## 1. Skill

| プラグイン | 版 | 件数 | Claude Code 版 | Codex 版 | Copilot CLI 版 | 標準版 |
|---|---|---|---|---|---|---|
| `anaguma` | 1.0.0 | 8 | 必須 8 | 出さない | 出さない | 出さない |
| `coding` | 3.0.0 | 11 | 必須 11 | 必須 11 | 必須 11 | 必須 11 |
| `connector` | 4.0.0 | 9 | 必須 9 | 必須 9 | 必須 9 | 必須 9 |
| `convert-doc` | 6.0.0 | 6 | 必須 6 | 必須 6 | 必須 6 | 必須 6 |
| `credentials-manager` | 4.0.0 | 3 | 必須 3 | 必須 3 | 必須 3 | 必須 3 |
| `deep-code-review` | 3.0.0 | 10 | 必須 10 | 必須 10 | 必須 10 | 必須 10 |
| `deep-test` | 4.0.0 | 15 | 必須 15 | 必須 15 | 必須 15 | 必須 15 |
| `extension-toolkit` | 3.0.0 | 13 | 必須 13 | 必須 13 | 必須 13 | 必須 13 |
| `investigation` | 1.0.0 | 2 | 必須 2 | 必須 2 | 必須 2 | 必須 2 |
| `maintenance` | 2.0.0 | 3 | 必須 3 | 必須 3 | 必須 2、未対応 1 | 必須 2、未対応 1 |
| `meeting-minutes` | 3.0.0 | 6 | 必須 6 | 必須 6 | 必須 6 | 必須 6 |
| `project-harness` | 5.0.0 | 7 | 必須 7 | 必須 7 | 必須 7 | 必須 7 |
| `session-usage` | 4.0.0 | 2 | 必須 2 | 必須 2 | 必須 2 | 必須 2 |
| `skill-router` | 3.0.0 | 2 | 必須 2 | 必須 2 | 必須 1、未対応 1 | 必須 1、未対応 1 |

- 分類は、必須・任意・未対応の 3 つ。任意に当たる Skill は、今は無い。
- `anaguma` は、Claude Code 版だけを出す（利用者の決定）。8 件とも内部用の指定（直接起動させない）を、うち 2 件（`maintain-references`・`orchestrator-audit`）は道具の禁止も持ち、ほかの配布先では表せない。移行の完了は、既存の 2 ホストのうち、出すと決めた分が新しい配布物を参照することで数える。
- `maintenance` の `plugin-updater` と `skill-router` の `skill-router` は、Copilot CLI 版と標準版では未対応にした。扱うもの（更新の手順、自動推薦）が、その 2 つに無いため。

## 2. フック

| プラグイン | 機能 | 種類 | Claude Code 版 | Codex 版 | Copilot CLI 版 | 標準版 |
|---|---|---|---|---|---|---|
| `anaguma` | `window-guard` | 守り | 必須（`PreToolUse`、30 秒） | 出さない | 出さない | 出さない |
| `anaguma` | `answer-record` | 状態の管理 | 必須（`PostToolUse`、30 秒） | 出さない | 出さない | 出さない |
| `anaguma` | `session-end` | 状態の管理 | 必須（`SessionEnd`、10 秒） | 出さない | 出さない | 出さない |
| `anaguma` | `session-start` | 状態の管理 | 必須（`SessionStart`、10 秒） | 出さない | 出さない | 出さない |
| `credentials-manager` | `start-notice` | 文脈の追加 | 必須（`SessionStart`、10 秒） | 必須（`SessionStart`、10 秒） | 未対応 | 未対応 |
| `credentials-manager` | `prompt-check` | 文脈の追加 | 必須（`UserPromptSubmit`、10 秒） | 必須（`UserPromptSubmit`、10 秒） | 未対応 | 未対応 |
| `credentials-manager` | `tool-check` | 助言 | 必須（`PreToolUse`、10 秒） | 必須（`PreToolUse`、10 秒） | 未対応 | 未対応 |
| `extension-toolkit` | `start-check` | 状態の管理 | 必須（`SessionStart`、15 秒） | 必須（`SessionStart`、15 秒） | 未対応 | 未対応 |
| `extension-toolkit` | `edit-advice` | 助言 | 必須（`PreToolUse`、15 秒） | 必須（`PreToolUse`、15 秒） | 未対応 | 未対応 |
| `extension-toolkit` | `commit-check` | 助言 | 必須（`PreToolUse`、15 秒） | 必須（`PreToolUse`、15 秒） | 未対応 | 未対応 |
| `extension-toolkit` | `stop-check` | 助言 | 必須（`Stop`、15 秒） | 必須（`Stop`、15 秒） | 未対応 | 未対応 |
| `project-harness` | `sync-notice` | 文脈の追加 | 必須（`SessionStart`、15 秒） | 必須（`SessionStart`、15 秒） | 未対応 | 未対応 |
| `skill-router` | `build-index` | 状態の管理 | 必須（`SessionStart`、360 秒） | 必須（`SessionStart`、360 秒） | 未対応 | 未対応 |
| `skill-router` | `recommend` | 文脈の追加 | 必須（`UserPromptSubmit`、30 秒） | 必須（`UserPromptSubmit`、30 秒） | 未対応 | 未対応 |

- 種類・必須かどうか・時間切れは、利用者が決めた。フックを持つほかの 4 プラグインは、今の動作のまま引き継いだ。
- 助言・文脈の追加・状態の管理（索引や記録を作る）は、失敗しても止めずに通す。守りは、判定できなければ止める。
- Copilot CLI 版は、文がモデルに届くことを実測していないので、未対応にした。標準版は、ホスト固有のフックを持たない。

## 3. コマンド・役割定義・MCP

| 部品 | Claude Code 版 | ほかの配布先 |
|---|---|---|
| コマンド（main の 56 件と、extension-toolkit に足した `restructure`） | 維持する | 出さない。同じ入口を Skill が担う（[移行対応表](migration.md) の 4 章） |
| 役割定義（extension-toolkit 4、coding 4、deep-code-review 13、deep-test 9、investigation 3、anaguma 4） | 本文と付与情報 | 本文だけを `agents/` に同梱し、Skill が読む |
| MCP サーバー | 今の 14 件には無い。検証用の `example` だけが持つ | 同じ |

## 4. 掲載先

| カタログ | ID | 載せるもの |
|---|---|---|
| `.claude-plugin/marketplace.json` | `dmajima-claude-plugins`（維持） | 切り替えたプラグインの Claude Code 版。切替の前は `./plugins/<名前>` のまま |
| `.agents/plugins/marketplace.json` | `dmajima-codex-plugins`（維持） | 同じく Codex 版。`anaguma` は、切替のときに外す |
| `.github/plugin/marketplace.json` | `dmajima-copilot-plugins`（新設。フェーズ 1 では作らない） | Copilot CLI 版 |
| なし | — | 標準版は、`distributions/portable/<名前>/` をディレクトリとして公開する |
