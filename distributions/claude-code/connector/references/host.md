# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| 操作 ID を指定した起動 | `/connector:<スキル名> operation=<操作 ID> <引数>`。18 の操作には同じ名前のコマンドもあり、`/connector:<操作 ID> <引数>` で起動できる |
| 質問・承認（`UserChoice`） | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる。どちらでも、秘密値は入力させない |
| スキルの起動（`invoke`、`Skill()`） | Skill ツールで `connector:<スキル名>` を起動し、`args` の文字列を渡す |
| サブエージェントへの委譲（`Agent()`） | Agent ツールに、受け渡し手順の雛形を埋めた文を渡す |
| 外部サービスの接続 | 認証済みの連携か、設定した MCP サーバーの道具を使う。接続の状態は `/mcp` で確かめられる。claude.ai の連携では、資料にある道具の名前の前に、Slack は `mcp__claude_ai_Slack__`、Google Drive は `mcp__claude_ai_Google_Drive__` が付く |
| 認証値の環境変数 | 既定の設定では、シェルまで届く。届かないときは、本人に、`settings.json`（組織が配る設定も含む）の `env` で、同じ名前の変数を上書きしていないかを見直してもらう。代わりに、値を設定ファイルへ書かない |
| シェル | Windows では Git Bash で動かす。Git Bash の無い Windows は対象外。PowerShell ツールから Python を起こすときだけ、[run_via_job.sh](../scripts/run_via_job.sh) を通す |
