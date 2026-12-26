# templates/

写して使う雛形の索引。

| 場所 | 使うもの | 用途 |
|---|---|---|
| `source/agent.md.tmpl`・`source/command.md.tmpl`・`source/eval.md.tmpl`・`source/feature.mjs.tmpl`・`source/plugin-readme.md.tmpl`・`source/procedures.md.tmpl`・`source/run.mjs.tmpl`・`source/serve.mjs.tmpl`・`source/skill.md.tmpl`・`source/skill-readme.md.tmpl` | 生成器（`create`・`add-*`） | 新構成の正本。置き換える箇所は `{{名前}}`。手で写さない |
| [plugin/LICENSE](plugin/LICENSE) | 生成器と `mit-license-toolkit` | MIT の本文。場所と内容を変えない |
| [plugin/README.md](plugin/README.md) | `plugin-toolkit`・`readme-toolkit` | プラグインの README（共通の部分）。差し込み位置を持つ |
| [plugin/readme-claude-code.md](plugin/readme-claude-code.md) | 同上 | Claude Code のアダプターに書く導入手順（ADR-018・028） |
| [skill/SKILL.md](skill/SKILL.md)・[skill/README.md](skill/README.md)・[skill/references/procedures.md](skill/references/procedures.md)・[skill/references/setup.md](skill/references/setup.md) | `skill-toolkit` | Claude Code だけで使う、単独の Skill。`setup.md` は Python を使うときだけ写す。README は `readme-toolkit` も使う |
| [skill/evals/README.md](skill/evals/README.md)・[skill/evals/case-template.md](skill/evals/case-template.md)・[skill/evals/demo.sh](skill/evals/demo.sh) | `skill-toolkit` | 評価例と実演。プラグインの Skill でも使う |
| [command/command.md](command/command.md) | `command-toolkit` | Claude Code のコマンド |
| [agent/agent.md](agent/agent.md)・[agent/team.md](agent/team.md) | `agent-toolkit` | 役割定義の本文、チームの定義 |
| [hook/hooks.json](hook/hooks.json)・[hook/README.md](hook/README.md) | `hook-toolkit` | Claude Code の設定ファイルに足すフック。プラグインに同梱するフックには使わない |
| [marketplace/README.md](marketplace/README.md)、`marketplace/.claude-plugin/marketplace.json`・`marketplace/.agents/plugins/marketplace.json`・`marketplace/.github/plugin/marketplace.json` | `marketplace-toolkit` | カタログの置かれたリポジトリの README と、空のカタログ |
| [readme/README.md](readme/README.md) | `readme-toolkit` | そのほかの README |

- `{名前}` は、写すときに埋める。埋め残しは、機械検査が見つける。
- 雛形の中の相対リンクは、写した先で解決する。ここでは切れていてよい。
- 雛形を変えたら、使う Skill の手順と評価例も確かめる。`source/` を変えたら、生成器の試験を通す。
