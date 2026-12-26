# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| 操作 ID を指定した起動 | `$connector:<スキル名> operation=<操作 ID> <引数>`。コマンドの入口は無い |
| 質問・承認（`UserChoice`） | 質問の機能があればそれを使い、無ければ会話で尋ねる。どちらでも、秘密値は入力させない |
| スキルの起動（`invoke`、`Skill()`） | `$connector:<スキル名>` に `args` の文字列を続ける |
| サブエージェントへの委譲（`Agent()`） | 許可された委譲の機能に、受け渡し手順の雛形を埋めた文を渡す |
| 外部サービスの接続 | 認証済みの連携か、設定した MCP サーバーの道具を使う。MCP サーバーの一覧は `codex mcp list` で確かめられる。道具の名前の前に付くものは、登録した名前で決まる |
| シェル | Windows では PowerShell が使われる。`.sh` を動かすときは、Git の導入先にある `bin\bash.exe` を絶対パスで起こす。Python を PowerShell から起こすときは、[run_via_job.sh](../scripts/run_via_job.sh) を通す |
