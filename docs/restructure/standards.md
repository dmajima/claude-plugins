# 固定した規格と、参照した資料

## 1. 規格

| 規格 | 版 | 固定したコミット | 取得日 | 使い方 |
|---|---|---|---|---|
| [Agent Plugins](https://github.com/agentplugins/agent-plugins-spec) | v1.0.0 | `3d00b03add3144cf21697ece5b233cb2af41d886` | 2026-12-25 | 標準版・Codex 版・Copilot CLI 版の manifest と `mcp.json` |
| [Agent Skills](https://agentskills.io/specification) | 版の表示なし | [`217be548739f21d6008915c29aefe320ea1a90af`](https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx)（`docs/specification.mdx` の最終変更。公開の頁と同じ内容） | 2026-12-25 | `SKILL.md` の frontmatter とディレクトリ |
| [Model Context Protocol](https://modelcontextprotocol.io/specification/2026-07-28) | 2026-07-28 | —（版ごとに頁が固定されている） | 2026-12-25 | 同梱するサーバーと、模擬のクライアント |

v1.1.0 を採らない理由は [ADR 0001](../adr/0001-plugin-format.md) にある。

## 2. 固定した Schema

正本は `sources/extension-toolkit/core/scripts/native/schemas/`、写しは `tooling/schemas/`。読み込むときに、ネットワークへ出ない。

| ファイル | SHA-256 | ライセンス |
|---|---|---|
| `agent-plugins-1.0.0/plugin.schema.json` | `0a4aad95ce337878ad38802ebf0daa3fde76abe3f65400c86bcbb1ec0b3ab883` | Apache-2.0 |
| `agent-plugins-1.0.0/mcp.schema.json` | `6539175bfcdf43085855183e86da40ea94b166547a72b47ae9a0a390516d3acb` | Apache-2.0 |

検証は、依存を持たない自作の検証器（`schema.mjs`）で行う。使っていない書き方が Schema に現れたら、合格にせず止まる。
写しの一致と要約値は、`tests/v100/tooling/` が確かめる。

## 3. 試験データ

| 場所 | 内容 |
|---|---|
| `tests/fixtures/example/` | 1〜6 章の内容を持つ検体のプラグイン。4 つの配布先で生成する |
| `tests/fixtures/specs/` | 規格の正常例と不正例。期待は規格の本文から決めた |
| `tests/v100/` | 試験の本体と、参照用の読込器、模擬の MCP クライアントとサーバー、実機の道具 |

期待値は、設計と規格の文面から先に決める。生成器の出力から作らない。

## 4. ホストの資料

動作の根拠にした公式の資料とソース。実測との差は [互換表](compatibility.md) に書く。

| ホスト | 資料 | 固定したコミット |
|---|---|---|
| Claude Code | [Hooks](https://code.claude.com/docs/en/hooks)、[Plugins reference](https://code.claude.com/docs/en/plugins-reference)、[Skills](https://code.claude.com/docs/en/skills) | —（公開の資料。2026-12-25 に参照） |
| Codex | [openai/codex](https://github.com/openai/codex) のソース、[Hooks](https://learn.chatgpt.com/docs/hooks) | `f70b6e7ccc663fff004ce597cfd863d7c40590d1` |
| GitHub Copilot CLI | [Plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference)、[Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference) | —（公開の資料。2026-12-25 に参照） |

## 5. 実行環境

| 用途 | 版 |
|---|---|
| 生成器・検査器・共通処理・フックの入口 | Node.js 24 以上 |
| CI | Node.js 24.24.0 に固定。別のジョブで 26 系でも同じ出力になることを確かめる |
| 実測 | Windows 11（Git Bash あり）と Linux。macOS は対象外（未実測） |
