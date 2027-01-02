# Google Workspace Connector

Google Drive のファイル操作を行うコネクタスキル。

起動の書き方はホストによって違います。[プラグインの README](../../README.md) の導入手順を確認してください。

## このドキュメントについて

この README は人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- connector を導入済み
- 現在のホストで承認済みの Google Drive 連携を使用
- 認証済みの MCP 接続ではトークンの追加登録は不要。対象アカウントと操作権限を確認します。

### 起動方法

「使い方」のトリガーフレーズか、操作の指定で起動します。

## 使い方

### トリガーフレーズ例

```
Google Drive で報告書を検索して
Google ドキュメントの「プロジェクト計画書」を読んで
Google Drive に新しいスプレッドシートを作成して
最近の Google Drive ファイルを見せて
```

### 操作の指定

操作を明示するときは、スキルに `operation=<操作 ID>` と、対象・依頼内容を渡します。

| 操作 ID | 説明 |
|---------|------|
| `google-read` | ファイル検索・読取・メタデータ取得 |
| `google-post` | ファイル作成・コピー |

## MCP 未導入時

MCP を利用できない場合は、接続設定を案内するか、本人の選択に従って [API の利用手順](references/mcp-fallback.md) を確認します。トークンは、環境変数 `GOOGLE_DRIVE_TOKEN` に設定してから、ホストを起動します（[設定のしかた](../../README.md#認証の準備)）。既存の `credentials.json` は、本人が今回指定した場合だけ、登録の有無の確かめに使います。[認証](../../references/credentials-precheck.md)を確認できなければ API を呼ばず停止します。秘密値は会話に入力しないでください。直接の API 利用は読み取り専用です。ファイルの作成・コピーには認証済みの MCP 接続と今回の明示承認が必要です。

## ファイル構成

```
skills/google-workspace/
├── SKILL.md                          # スキル定義
├── README.md                         # 人間向けリファレンス（本ファイル）
└── references/
    ├── mcp-tools.md                  # MCP ツール詳細仕様
    └── mcp-fallback.md               # 連携が利用できないときの手順
```
