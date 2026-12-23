# Codex での操作

| 操作 | 方法 |
|---|---|
| 起動 | `$investigation:orchestrator-investigation 調べたいこと`、`$investigation:recheck-findings 作業 ID` |
| 台帳スクリプトの場所 | 選んだ `SKILL.md` のフォルダから `../../references/scripts/ledger.mjs`。絶対パスに直して使う |
| notes を書く | ファイル編集の機能で作業フォルダの `workspace/` に置く。PowerShell のリダイレクトで作ると文字コードが変わるが、スクリプトは UTF-8、UTF-16、Shift_JIS を読める |
| 担当を起動する | 許可された委譲の機能を使う。同名の担当が登録されていなければ、`agents/<担当>.md` の本文と、依頼書のパス（source-researcher には依頼書の本文）を渡す |
| 利用者に聞く | 使える質問の機能か会話 |

- 役割定義の `model` と `tools` は Claude Code の設定例。Codex では道具の制限が効くかを確かめていないため、依頼文に「ファイルを変更しない」「コマンドを実行しない」「外部に接続しない」を必ず書く。source-researcher には「ファイルを読まない」と書く
- 委譲の機能がなければ、反証は未実施とする。確度は有力までになる
- Windows では、パスを二重引用符で囲む。`node "C:/…/ledger.mjs" show --root "C:/…" --task "…"`
