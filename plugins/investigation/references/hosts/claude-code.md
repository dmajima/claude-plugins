# Claude Code での操作

| 操作 | 方法 |
|---|---|
| 起動 | `/investigation:investigate 調べたいこと`、または `/investigation:orchestrator-investigation`、`/investigation:recheck-findings` |
| 台帳スクリプトの場所 | スキル起動時に示される基準フォルダから `../../references/scripts/ledger.mjs`。`${CLAUDE_PLUGIN_ROOT}/references/scripts/ledger.mjs` と同じ |
| notes を書く | `Write` ツールで作業フォルダの `workspace/` に置く。シェルのヒアドキュメントより安全で、引用符の問題が起きない |
| 担当を起動する | `Agent` ツールの `subagent_type` に `investigation:claim-refuter`、`investigation:rival-analyst`、`investigation:source-researcher` を指定する。徹底で 2 名に頼むときは、1 つのメッセージで並べて起動する |
| 利用者に聞く | `AskUserQuestion`。選択肢にしにくいことは会話で聞く |
| チケットを読む | `connector` があれば `Skill` ツールで、読み取りのみと書いて頼む |

- 担当が見つからなければ、名前空間なしの名前か、汎用の担当に役割定義の本文を渡す。source-researcher の代わりに汎用の担当を使うときは、「ファイルを読まない」と書く
- 汎用の検索用担当（`Explore`）は、広い範囲の探索に使ってよい。反証には使わない
- 担当には、このホストが利用者の設定やリポジトリの指示ファイルを自動で渡すことがある。Web の担当に渡す文章には、社内の名称を入れない
