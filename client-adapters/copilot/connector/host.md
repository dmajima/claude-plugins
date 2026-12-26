# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | Copilot CLI での行い方 |
|---|---|
| 操作 ID を指定した起動 | `/<スキル名> operation=<操作 ID> <引数>`。`/skills list` で、読み込まれたスキルを確かめる。コマンドの入口は無い |
| 質問・承認（`UserChoice`） | 会話で尋ねる。秘密値は入力させない |
| スキルの起動（`invoke`、`Skill()`） | `/<スキル名>` に `args` の文字列を続ける |
| サブエージェントへの委譲（`Agent()`） | 許可された委譲の機能に、受け渡し手順の雛形を埋めた文を渡す |
| 外部サービスの接続 | 認証済みの連携か、設定した MCP サーバーの道具を使う。サーバーの一覧は `/mcp` の画面で確かめてもらう。道具の名前の前に付くものは、登録した名前で決まる |
| シェル | `.sh` は Bash で動かす。Windows では、Git の導入先にある `bin\bash.exe` を絶対パスで起こす。Python を PowerShell から起こすときは、[run_via_job.sh](../scripts/run_via_job.sh) を通す |
