# Claude Code での操作

| 操作 | 方法 |
|---|---|
| 起動 | `/investigation:investigate 調べたいこと`、または `/investigation:orchestrator-investigation`、`/investigation:recheck-findings` |
| 台帳スクリプトの場所 | スキル起動時に示される基準フォルダから `../../references/scripts/ledger.mjs`。`${CLAUDE_PLUGIN_ROOT}/references/scripts/ledger.mjs` と同じ |
| 台帳スクリプトを動かす | `Bash` ツール。1 回に 1 つの操作を、変数や `cd` を使わず絶対パスで書く。命令をつなぐと、許可の確認が増える。待ち時間の上限は既定で 2 分。ファイルが 1 万を超えるリポジトリで `add`、`report`、`recheck` を動かすときは、`timeout` に 300000 を指定する |
| notes を書く | `Write` ツールで作業フォルダの `workspace/` に置く。シェルのヒアドキュメントより安全で、引用符の問題が起きない |
| 担当を起動する | `Agent` ツールの `subagent_type` に `investigation:claim-refuter`、`investigation:rival-analyst`、`investigation:source-researcher` を指定する。徹底で 2 名に頼むときは、1 つのメッセージで並べて起動する |
| 利用者に聞く | `AskUserQuestion`。選択肢にしにくいことは会話で聞く |
| チケットを読む | `connector` があれば、`Agent` ツールで起動した汎用の担当に、[handoff.md](../handoff.md) の 2 章の内容を渡す |

- 担当が見つからなければ、名前空間なしの名前か、汎用の担当に役割定義の本文を渡す。汎用の担当には道具の制限がかからないため、依頼文に次を書く
  - claim-refuter、rival-analyst の代わり: 「ファイルを変更しない。コマンドを実行しない。Web に接続しない。`.env` と秘密鍵を開かない」
  - source-researcher の代わり: 「ファイルを読まない。コマンドを実行しない」
- 汎用の検索用担当（`Explore`）は、広い範囲の探索に使ってよい。反証には使わない
- 担当には、このホストが利用者の設定やリポジトリの指示ファイルを自動で渡すことがある。Web の担当に渡す文章には、社内の名称を入れない
