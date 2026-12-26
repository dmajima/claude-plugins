# 生成先ごとの表記

ホスト固有のファイルを書くときの対応表。どのホストで動かしていても、書く内容は生成先で決まる。
生成器が作るものは、ここを見て手で書かない。アダプター（`client-adapters/`）と、単体の定義を頼まれたときに使う。

| 対象 | Claude Code | Codex | Copilot CLI | 標準版 |
|---|---|---|---|---|
| manifest（生成） | `.claude-plugin/plugin.json` | `plugin.json` と `extensions["com.openai"]` | `plugin.json` | `plugin.json` |
| カタログ | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` | `.github/plugin/marketplace.json` | 載せない |
| フックの置き場（生成） | `hooks/hooks.json`・`hooks/run.mjs` | `com.openai/hooks/` | `com.github.copilot/hooks/` | 持たない |
| フックの command（生成） | `/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" …` | Linux は `/bin/bash -p "${PLUGIN_ROOT}/…"`、Windows は絶対パスの PowerShell | `bash` と `powershell` の欄に分ける | — |
| フックのデータ領域 | `CLAUDE_PLUGIN_DATA`（キャッシュだけ） | `PLUGIN_DATA`（キャッシュだけ） | `COPILOT_PLUGIN_DATA`（キャッシュだけ） | — |
| モデルへの通知 | `hookSpecificOutput.additionalContext` | 同じ | 実測まで登録しない | — |
| 利用者への通知 | `systemMessage` | 同じ | 実測まで登録しない | — |
| MCP の設定（生成） | `.mcp.json`（変換表は [native.md](native.md) の 5 節） | `mcp.json` | `mcp.json` | `mcp.json` |
| Skill の起動 | `/<プラグイン>:<Skill>` | `$<プラグイン>:<Skill>` | `/<Skill>` | クライアントによる |
| Skill に重ねられる項目 | `allowed-tools`・`disallowed-tools`・`user-invocable`・`disable-model-invocation`・`argument-hint` など | なし | `allowed-tools`・`user-invocable`・`disable-model-invocation`・`argument-hint` | なし |
| コマンド | `commands/<名前>.md` | 使わない（Skill で用意する） | 使わない（Skill で用意する） | 使わない |
| 単体の役割定義 | `.claude/agents/<名前>.md` | `.codex/agents/<名前>.toml` | 頼まれたら、その版の資料で確かめる | — |
| 設定の場所を変える環境変数（隔離した試験に使う） | `CLAUDE_CONFIG_DIR` | `CODEX_HOME` | その版の資料で確かめる | クライアントによる |
| 利用者への質問 | `AskUserQuestion` か会話 | 使える質問機能か会話 | 会話 | 会話 |

この表の中の変数と設定ディレクトリの名前は、共通の本文（SKILL.md・`references/`・`scripts/`）には書かない。
資料の `<Claude設定名>` は `.claude`、`<Claude設定>` は明示された設定ディレクトリ、`<利用者規約>` は利用者が指定した規約の場所を指す。
