# Codex での操作

| 操作 | 方法 |
|---|---|
| 起動 | `$investigation:orchestrator-investigation 調べたいこと`、`$investigation:recheck-findings 作業 ID` |
| 台帳スクリプトの場所 | 選んだ `SKILL.md` のフォルダから `../../references/scripts/ledger.mjs`。絶対パスに直して使う |
| 台帳スクリプトを動かす | シェル。待ち時間の上限が短いので（10 秒の場合がある）、`add`、`report`、`recheck` には 120 秒以上を指定する。途中で打ち切られたら何も保存されない。上限を延ばして同じ命令をやり直す |
| notes を書く | ファイル編集の機能で作業フォルダの `workspace/` に置く。PowerShell のリダイレクトで作ると文字コードが変わるが、スクリプトは UTF-8、UTF-16、Shift_JIS を読める |
| 担当を起動する | 許可された委譲の機能を使う。同名の担当が登録されていなければ、`agents/<担当>.md` の本文と、依頼書のパス（source-researcher には依頼書の本文）を渡す |
| 利用者に聞く | 使える質問の機能か会話 |

役割定義の `model` と `tools` は Claude Code の設定例で、Codex で道具の制限が効くかは確かめていない。Codex はファイルをシェルのコマンドで読むため、依頼文には次のように書く。

- claim-refuter、rival-analyst: 「ファイルを読み、検索するコマンドは使ってよい。ファイルの変更、対象のプログラム・ビルド・テストの実行、外部への接続はしない。`.env` と秘密鍵を開かない」
- source-researcher: 「Web の検索と取得だけを使う。ファイルを読まない。コマンドを実行しない」

委譲の機能がなければ、反証は未実施とする。確度は有力までになる。

Windows では、パスを二重引用符で囲む。`node "C:/…/ledger.mjs" show --root "C:/…" --task "…"`
