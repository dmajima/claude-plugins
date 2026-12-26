# 対象表（プラグイン × 配布先）

main の `56618a56` にある 13 プラグインを、変換器（`import`）で読んだ結果から作った。extension-toolkit だけは、フェーズ 1 で作り替えた後の値である。
ほかの 12 件の分類は目標で、取り込むときに `targets.json` に書いて確定する。

## 1. Skill

| プラグイン | 件数 | Claude Code 版 | Codex 版 | Copilot CLI 版 | 標準版 |
|---|---|---|---|---|---|
| `anaguma` | 8 | 必須 8 | 対象外の見込み（未決定）。8 件とも、内部用の指定を表せない | 必須 6、未対応 2 | 対象外の見込み（未決定）。8 件とも、内部用の指定を表せない |
| `coding` | 11 | 必須 11 | 必須 11 | 必須 11 | 必須 11 |
| `connector` | 9 | 必須 9 | 必須 9 | 必須 9 | 必須 9 |
| `convert-doc` | 6 | 必須 6 | 必須 6 | 必須 6 | 必須 6 |
| `credentials-manager` | 3 | 必須 3 | 必須 3 | 必須 3 | 必須 3 |
| `deep-code-review` | 10 | 必須 10 | 必須 10 | 必須 10 | 必須 10 |
| `deep-test` | 15 | 必須 15 | 必須 15 | 必須 15 | 必須 15 |
| `extension-toolkit` | 13 | 必須 13 | 必須 13 | 必須 13 | 必須 13 |
| `maintenance` | 3 | 必須 3 | 必須 3 | 必須 3 | 必須 3 |
| `meeting-minutes` | 6 | 必須 6 | 必須 6 | 必須 6 | 必須 6 |
| `project-harness` | 7 | 必須 7 | 必須 7 | 必須 7 | 必須 7 |
| `session-usage` | 2 | 必須 2 | 必須 2 | 必須 2 | 必須 2 |
| `skill-router` | 2 | 必須 2 | 必須 2 | 必須 2 | 必須 2 |

- 分類は、必須・任意・未対応の 3 つ。任意に当たる Skill は、今は無い。
- 未対応になるのは、制限の指定（直接起動させない、道具を禁止する）を表す項目が、その配布先に無い場合である。anaguma の 8 件は全て内部用の指定を持ち、うち 2 件（`maintain-references`・`orchestrator-audit`）は道具の禁止も持つ。
- anaguma の扱い（配布先から外すか、例外とするか）は決まっていない。外す場合は、移行の完了の定義（既存 2 ホストの全プラグインが新しい配布物を参照すること）も改める。

## 2. フック

| プラグイン | 機能の数（今の登録） | Claude Code 版 | Codex 版 | Copilot CLI 版 | 標準版 |
|---|---|---|---|---|---|
| `extension-toolkit` | 3 | 必須 3（助言） | 必須 3（助言） | 未対応 3（未実測） | 未対応 3（固有機能を持たない） |
| `anaguma` | 4 | 未決定 | 未決定（今は意図的に何もしない入口） | 未決定。守りは未対応 | 対象外 |
| `credentials-manager` | 3 | 未決定 | 未決定 | 未決定。守りは未対応 | 対象外 |
| `project-harness` | 1 | 未決定 | 未決定 | 未決定 | 対象外 |
| `skill-router` | 2 | 未決定 | 未決定 | 未決定。文脈の追加は届かないので未対応の見込み | 対象外 |

extension-toolkit を除く 4 プラグインの必須機能・種類・時間切れは、それぞれを切り替える前に、利用者が決める。

## 3. コマンド・役割定義・MCP

| 部品 | Claude Code 版 | ほかの配布先 |
|---|---|---|
| コマンド（main の 55 件と、extension-toolkit に足した `restructure`） | 維持する | 出さない。同じ入口を Skill が担う（[移行対応表](migration.md) の 4 章） |
| 役割定義（extension-toolkit 4、coding 4、deep-code-review 13、deep-test 9、anaguma 4） | 本文と付与情報 | 本文だけを `agents/` に同梱し、Skill が読む |
| MCP サーバー | 今の 13 件には無い。検証用の `example` だけが持つ | 同じ |

## 4. 掲載先

| カタログ | ID | 載せるもの |
|---|---|---|
| `.claude-plugin/marketplace.json` | `dmajima-claude-plugins`（維持） | 切り替えたプラグインの Claude Code 版。切替の前は `./plugins/<名前>` のまま |
| `.agents/plugins/marketplace.json` | `dmajima-codex-plugins`（維持） | 同じく Codex 版 |
| `.github/plugin/marketplace.json` | `dmajima-copilot-plugins`（新設。フェーズ 1 では作らない） | Copilot CLI 版 |
| なし | — | 標準版は、`distributions/portable/<名前>/` をディレクトリとして公開する |
