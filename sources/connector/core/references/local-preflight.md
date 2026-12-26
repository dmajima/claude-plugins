# サービス連携の事前確認

この文書と同梱の [判定スクリプト](../scripts/local-preflight.mjs) は、どのホストでも使える。利用者設定、認証ストア、作業フォルダは不要。実操作の条件は [サービス操作の実行条件](service-context.md) にある。

## 入力

操作名は次の一覧から一つだけ選ぶ。例として、`TOOL` に判定スクリプトの絶対パスを指定して `node "$TOOL" slack-post` を実行する。対象や本文を追加しない。

| サービス | 読み取り | 書き込み | 個別に確認する事項 |
|---|---|---|---|
| Backlog | `backlog-read` | `backlog-post`、`backlog-update` | 課題、メタ情報の変更前後、本文の記法とレンダリング |
| Azure DevOps | `azure-read-pr` | `azure-create-pr`、`azure-approve-pr`、`azure-post` | PR や作業項目、本文のレンダリング。PR 承認は対象と投票値も確認 |
| GitHub | `github-read` | `github-post` | [GitHub の操作別機能](../skills/github/references/pr-operations.md)、head と取得範囲、差分と対象スレッド、公開範囲、再開時の反映状態 |
| ProjectBoard | `projectboard-read`、`projectboard-sheet` | `projectboard-post`、`projectboard-update` | シート、タスク、変更前後。別途実行した後に反映結果の確認も必要 |
| ailead | `ailead-read` | 非対応 | 外部共有リンクのみ。ログインやパスワードが必要な場合は停止 |
| Slack | `slack-read` | `slack-post` | MCP の利用可否、送信先と内容。下書き・リアクションも書き込み |
| Google Workspace | `google-read` | `google-post` | MCP の利用可否、Drive のファイル作成・コピー先 |

## 判定と停止

- `check-read-scope` は読み取りの分類。対象範囲、接続先、実行ホストでの権限は未確認。
- `requires-fresh-approval` は書き込みの分類。実行を検討する場で対象・操作・内容を提示し、その操作への明示承認が必要。本文や差分を検査していないため、確認項目に `render-check` があっても検査は未実施。
- 一覧にない操作（削除等）、追加引数、承認情報の受け渡しは `unsupported` で停止し、入力値を出力しない。失敗時にネットワークや別のツールで補完しない。
- `checks` は未実施の確認事項。すべての結果で `authorized` と `executed` は false。接続結果や承認記録を作らず、後続処理を呼び出さない。
