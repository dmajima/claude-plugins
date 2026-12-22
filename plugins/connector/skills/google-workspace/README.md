# Google Workspace Connector

Google Drive のファイル操作を行うコネクタスキル。

Claude Code では `/connector:google-workspace`、Codex では `$connector:google-workspace` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Claude Code または Codex に connector を導入済み
- 現在のホストで承認済みの Google Drive 連携を使用
- 認証済みの MCP 接続ではトークンの追加登録は不要。対象アカウントと操作権限を確認します。

### 起動方法

「使い方」のトリガーフレーズ / コマンドで自動起動します。

## 使い方

### トリガーフレーズ例

```
Google Drive で報告書を検索して
Google ドキュメントの「プロジェクト計画書」を読んで
Google Drive に新しいスプレッドシートを作成して
最近の Google Drive ファイルを見せて
```

### Claude Code のコマンド

| コマンド | 説明 |
|---------|------|
| `/connector:google-read` | ファイル検索・読取・メタデータ取得 |
| `/connector:google-post` | ファイル作成・コピー |

## MCP 未導入時

MCP を利用できない場合は、接続設定を案内するか、本人の選択に従って [API の利用手順](references/mcp-fallback.md) を確認します。既存の `credentials.json` は本人が今回指定した場合だけ使います。[認証](../../references/credentials-precheck.md)を確認できなければ API を呼ばず停止します。秘密値は会話に入力しないでください。直接の API 利用は読み取り専用です。ファイルの作成・コピーには認証済みの MCP 接続と今回の明示承認が必要です。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
skills/google-workspace/
├── SKILL.md                          # スキル定義
├── README.md                         # 人間向けリファレンス（本ファイル）
├── references/
│   └── mcp-tools.md                  # MCP ツール詳細仕様
└── evals/                            # 動作例と期待結果
```
