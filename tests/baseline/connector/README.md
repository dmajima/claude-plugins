# connector 3.2.17 の基準

基準のコミットは main の `b6e8cfa4`、`plugins/connector` の tree は `e235974d`。採取は 2026-12-27。

## 発見一覧

Windows 11 と Debian 12 で、同じ結果だった。

| ホスト | Skill | コマンド | 役割定義 |
|---|---|---|---|
| Claude Code 2.1.358 | 9 件（全て） | `ailead-read`・`azure-approve-pr`・`azure-create-pr`・`azure-post`・`azure-read-pr`・`backlog-post`・`backlog-read`・`backlog-update`・`github-post`・`github-read`・`google-post`・`google-read`・`projectboard-post`・`projectboard-read`・`projectboard-sheet`・`projectboard-update`・`slack-post`・`slack-read` | 無い |
| Codex 0.180.0 | 9 件（全て） | 現れない | 無い |

## フック

どちらのホストにも、登録は無い。

## 設定と状態

保存先は [現行の保存先の一覧](../../../docs/restructure/inventory-storage.md) の 1.9 節にある。

## 未確認

- 実際のモデルで Skill を起動し、成果物ができること。見たのは、ホストが読み込んだと答えた一覧まで
- デスクトップアプリ、macOS
