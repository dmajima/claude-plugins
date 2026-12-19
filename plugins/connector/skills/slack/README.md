# Slack Connector

Slack ワークスペースの情報取得・メッセージ送信・Canvas操作を行うコネクタスキル。

Claude Code では `/connector:slack`、Codex では `$connector:slack` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Claude Code または Codex に connector を導入済み
- 現在のホストで承認済みの Slack 連携を使用
- 認証済みの MCP 接続ではトークンの追加登録は不要。対象アカウントと操作権限を確認します。

### 起動方法

「使い方」のトリガーフレーズ / コマンドで自動起動します。

## 使い方

### トリガーフレーズ例

```
Slack で engineering に関するチャンネルを検索して
Slack の #general の最新メッセージを見せて
Slack の #dev に「デプロイ完了」と送信して
```

### Claude Code のコマンド

| コマンド | 説明 |
|---------|------|
| `/connector:slack-read` | チャンネル・メッセージ・ユーザーの検索・読取 |
| `/connector:slack-post` | メッセージ送信・リアクション・Canvas操作 |

## 動作例

### メッセージ検索

入力: `Slack で先週のデプロイに関するメッセージを検索して`

→ MCP ツール `slack_search_public` を呼び出し、結果を整形して報告

### メッセージ送信

入力: `Slack の #general に「MTGは15時から」と送信して`

1. チャンネル名 → channel_id 解決
2. 送信内容の承認確認（選択 UI または会話）
3. 承認後に送信実行
4. メッセージリンクを報告

## MCP 未導入時

MCP を利用できない場合は、接続設定を案内するか、本人の選択に従って [API の利用手順](references/mcp-fallback.md) を確認します。既存の `credentials.json` は本人が今回指定した場合だけ使います。[認証](../../references/credentials-precheck.md)を確認できなければ API を呼ばず停止します。秘密値は会話に入力しないでください。メッセージの送信には送信先と本文を示し、今回の明示承認を得る必要があります。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
skills/slack/
├── SKILL.md                              # スキル定義
├── README.md                             # 人間向けリファレンス（本ファイル）
├── references/
│   └── mcp-tools.md                      # MCP ツール詳細仕様
└── evals/                                # 動作例と期待結果
```
