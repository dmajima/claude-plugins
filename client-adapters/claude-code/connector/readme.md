```text
/plugin marketplace add dmajima/claude-plugins
/plugin install connector@dmajima-claude-plugins
```

導入の後、`/connector:local-preflight` と入力すると、外部に接続せずに、投稿や更新の前に要る確認を調べられます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install connector@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

操作を決めて起動する入口です。中身はスキルと同じで、コマンドで起動しても、承認と、Backlog・Azure DevOps に投稿する本文の検査は省かれません。

| コマンド | 操作 |
|---|---|
| `/connector:backlog-read <課題キー・URL・検索語>` | 課題・コメント・共有ファイルの一覧の読み取り |
| `/connector:backlog-post <課題> <内容>` | 課題へのコメント投稿 |
| `/connector:backlog-update <課題> <変更内容>` | ステータス・担当者・期限などの更新 |
| `/connector:azure-read-pr <PR>` | PR とスレッドの読み取り |
| `/connector:azure-create-pr <元のブランチ> <先のブランチ> [指示]` | PR の作成 |
| `/connector:azure-approve-pr <PR> [投票の種別]` | PR の承認（投票） |
| `/connector:azure-post <PR か作業項目> <内容>` | PR・作業項目へのコメント投稿 |
| `/connector:github-read <PR>` | PR・差分・スレッドの読み取り |
| `/connector:github-post <PR> <操作>` | コメント・下書きのレビュー・スレッドの解決 |
| `/connector:projectboard-read <シートかタスク>` | タスクの読み取りと CSV 化 |
| `/connector:projectboard-sheet <シート>` | シート全体の構造解析とクリティカルパス |
| `/connector:projectboard-post <シート> <タスクの内容>` | タスクの追加 |
| `/connector:projectboard-update <タスク> <変更内容>` | タスクの更新 |
| `/connector:ailead-read <共有 URL>` | 共有リンクの会議データの取得 |
| `/connector:slack-read <チャンネル・検索語・利用者>` | チャンネル・メッセージ・利用者の検索と読み取り |
| `/connector:slack-post <送信先> <内容>` | メッセージ・リアクション・Canvas |
| `/connector:google-read <ファイル名か検索語>` | Google Drive の検索と読み取り |
| `/connector:google-post <題名> <種別>` | Google Drive へのファイルの作成・コピー |

スキルは `/connector:backlog` や `/connector:render-check` のように、それぞれ直接にも起動できます。
