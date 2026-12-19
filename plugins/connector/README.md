# connector

Backlog / Azure DevOps / GitHub / HUE ProjectBoard / ailead / Slack / Google Workspace の操作を、**安全ゲート（投稿前レンダリングチェック・ユーザー承認）付き** で行う外部サービス連携プラグイン。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。ホストがスキル動作中に参照することはありません。

## Codex CLI

Git と Node.js 22 以上を用意し、リポジトリのルートで実行します。

```sh
codex plugin marketplace add .
codex plugin add connector@dmajima-codex-plugins
```

新しいセッションで `$connector:local-preflight` を選び、「Azure DevOps の PR 承認で確認する項目を接続せずに調べて」と依頼します。[7 サービス・18 操作の事前確認](references/local-preflight.md)では接続・送信しません。両ホストで9スキルを利用できます。実操作の例は `$connector:github operation=github-read PR #123` です。

Claude Code からも `/connector:local-preflight` で同じ手順を呼び出せます。以下のスラッシュコマンドは Claude Code の短縮形です。Codex では対応するサービススキルに操作と引数を渡します。[実行条件と作業先](references/service-context.md)を参照してください。

GitHub PR には、両ホストで対象の本人アカウントと操作に対応した GitHub 接続を使います。接続や必要機能がない場合だけ、本人の選択で `gh` を使えます。[GitHub の操作別条件](skills/github/references/pr-operations.md)に従い、下書き作成と公開送信を区別します。

## 提供スキル

| スキル | 役割 | 代表的なトリガーフレーズ |
|-------|------|-----------------------|
| `local-preflight` | 連携先へ接続せず操作の種別と確認事項を判定 | 「投稿前に必要な確認を調べて」 |
| `backlog` | Backlog の課題検索・取得・コメント投稿・ステータス等メタ情報更新 | 「Backlog で PROJ-123 を取得」「この課題にコメント投稿」 |
| `azure` | Azure DevOps の PR 作成・PR コメント投稿（インラインコメント対応）・スレッド一覧取得・スレッドステータス変更・PR 承認・作業項目コメント・commit 情報取得。他プラグインからの PR 操作委譲にも対応 | 「PR を作成して」「PR を承認して」「作業項目にコメント」 |
| `github` | GitHub の PR 情報取得・インラインコメント投稿（範囲指定対応）・Pending Review 一括投稿・レビュースレッド resolve/unresolve。他プラグインからの PR 操作委譲にも対応 | 「GitHub PR にコメント」「スレッドを resolve」 |
| `render-check` | 投稿本文のレンダリング検証（記法不一致・メンション暴発・機密情報の検出） | 「このコメントが Backlog で正しく表示されるかチェック」 |
| `projectboard` | HUE ProjectBoard の WBS タスク読み取り・追加・更新・スケジュールシート構造解析（クリティカルパス含む） | 「ProjectBoard のタスクを取得」「クリティカルパスを分析」「タスクを追加」 |
| `ailead` | ailead 外部共有リンクから文字起こし・AI会議要約・参加者情報を取得（読み取り専用） | 「ailead の共有リンクからデータを取得」 |
| `slack` | Slack のチャンネル検索・メッセージ読取/送信・スレッド・Canvas 操作（MCP 経由） | 「Slack で検索」「Slack にメッセージ送信」 |
| `google-workspace` | Google Drive のファイル検索・読取・作成・コピー（MCP 経由） | 「Drive でファイル検索」「ドキュメントを読んで」 |

## 提供コマンド（操作別の明示起動）

`{サービス}-{処理}` 形式のスラッシュコマンド。実作業はスキル側で制御され、コマンドは **行うべき作業をユーザーが明確に指定する入口**（操作種別を固定してスキルへ委譲）。

| コマンド | 操作 | 委譲先スキル |
|---------|------|------------|
| `/backlog-read` | 課題検索・課題取得・コメント取得（読み取り専用） | `backlog` |
| `/backlog-post` | 課題へのコメント投稿 | `backlog` |
| `/backlog-update` | 課題のステータス・担当者等メタ情報更新 | `backlog` |
| `/azure-read-pr` | PR 情報・スレッドの読み取り（読み取り専用） | `azure` |
| `/azure-create-pr` | PR 作成 | `azure` |
| `/azure-approve-pr` | PR 承認（vote 設定） | `azure` |
| `/azure-post` | PR / 作業項目へのコメント投稿 | `azure` |
| `/projectboard-read` | WBS タスクの読み取り・一覧 CSV 化（読み取り専用） | `projectboard` |
| `/projectboard-sheet` | スケジュールシート全体の構造解析・クリティカルパス（読み取り専用） | `projectboard` |
| `/projectboard-post` | WBS タスクの追加 | `projectboard` |
| `/projectboard-update` | WBS タスクの更新（ステータス・日付・担当者・先行タスク等） | `projectboard` |
| `/ailead-read` | ailead 共有リンクからデータ取得（読み取り専用） | `ailead` |
| `/slack-read` | Slack のチャンネル・メッセージ・ユーザー検索・読取 | `slack` |
| `/slack-post` | Slack にメッセージ送信・リアクション・Canvas 操作 | `slack` |
| `/google-read` | Google Drive のファイル検索・読取・メタデータ取得 | `google-workspace` |
| `/google-post` | Google Drive にファイル作成・コピー | `google-workspace` |
| `/github-read` | GitHub PR 情報取得・diff・スレッド一覧（読み取り専用） | `github` |
| `/github-post` | GitHub PR コメント投稿・Pending Review・スレッド resolve | `github` |

書き込み系コマンドも安全ゲート（Backlog / Azure は render-check + ユーザー承認、ProjectBoard はユーザー承認 + 実行後の反映検証）を必ず経由する（コマンド指定によってゲートが省略されることはない）。

## 中核コンセプト: 投稿前レンダリングチェック

書き込みには対象・操作・内容を示し、今回の明示承認を得ます。Backlog と Azure DevOps に投稿する本文は `render-check` で検証します。ステータス変更や PR 承認では変更前後の値や投票内容を確認します。

```mermaid
flowchart LR
    A[投稿本文の下書き] --> B[render-check<br>5 カテゴリ検証]
    B -->|FAIL| C[修正案の提示<br>採用後に再チェック]
    C --> B
    B -->|PASS / WARN| D[プレビュー提示<br>ユーザー承認]
    D -->|承認| E[API 実行<br>backlog / azure]
    D -->|中止| F[投稿しない]
```

検証カテゴリ: 記法整合（NOTATION）/ 自動リンク・メンション暴発（AUTOLINK）/ 構造崩れ（STRUCTURE）/ 機密情報（SECRET）/ サイズ（SIZE）。

これにより以下の事故を投稿前に防ぎます:

- Backlog 記法プロジェクトに Markdown を投稿して見出しやコードフェンスが素通し表示される
- TFS 作業項目コメント（Markdown 非解釈）に Markdown を投稿する
- `@メンション` や `#123` / 課題キーの自動リンクによる意図しない通知・リンク
- トークン・API キー等の機密情報の投稿

> HUE ProjectBoard の書き込み（タスク追加・更新）は記法レンダリングの対象外のため render-check は経由しないが、
> 変更内容（変更前 → 変更後）の提示 + ユーザー承認 + 実行後のシート再取得による反映検証を必須とする。

## Claude Code の導入手順

### 前提

- Claude Code がインストール済み。Codex は冒頭の「Codex CLI」を参照
- 依存プラグインなし（クロスマーケットプレイス依存なし）

### A. マーケットプレイス登録とインストール

`dmajima-claude-plugins` マーケットプレイスからインストールします。

```text
# 1. マーケットプレイスを登録（未登録の場合）
/plugin marketplace add <dmajima-claude-plugins リポジトリのローカルパス>

# 2. プラグインをインストール
/plugin install connector@dmajima-claude-plugins
```

### B. ローカル複製（リポジトリ未取得の場合）

マーケットプレイスのリポジトリをローカルに複製してから A の手順を実施します（複製済みの場合は不要）。

```text
git clone <dmajima-claude-plugins リポジトリの URL> <ローカルパス>
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時にマーケットプレイス + インストール済みプラグインが自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

### D. 依存関係

依存プラグインなし。

- `credentials-manager` は任意です。現在のホストでの認証方法と明示指定した既存ストアの扱いは[認証の事前確認](references/credentials-precheck.md)を参照してください。

**外部ツール依存**（利用者環境に導入されている前提のツール）:

- `curl` / `jq`（Backlog / TFS / ProjectBoard の REST API 呼び出しに必須。Git for Windows に同梱）
- Azure CLI `az` + `azure-devops` 拡張（**クラウド Azure DevOps を操作する場合のみ**。オンプレ TFS のみの利用なら不要）
- Python 3.9 以上（HUE ProjectBoard の整形処理と ailead の公開共有ページ取得）。ailead では作業用仮想環境に `requests` が必要です。[依存定義](references/scripts/setup/requirements.txt) と [取得手順](skills/ailead/SKILL.md) を確認してください。

### 作業用の Python 環境

[環境準備](references/scripts/setup/setup_venv.sh) を使う場合は Bash、Node.js 22 以上、Git と Python を用意します。`-WorkDir <workspace> -RequirementsPath <file>` で作業 ID の `workspace` と [依存定義](references/scripts/setup/requirements.txt) を指定します。

既存の環境は保持します。依存を再導入する場合のみ `--install-existing` を指定してください。[整理](references/scripts/setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認できます。削除には所有印と `--apply` が必要です。

ailead は公開共有リンクの読み取り専用です。[評価手順](skills/ailead/evals/README.md) には両ホストの動作例と、外部通信なしで取得処理を検査する方法を記載しています。

## 事前準備（認証情報）

現在のホストで対象と権限を照合できる認証済みの連携または CLI を優先します。既存の保管先は本人が今回明示した場合だけ、[認証の事前確認](references/credentials-precheck.md)に従って使います。秘密値を会話やログに残さず受け取れる経路がない場合は登録手順を案内し、操作を中止します。

| サービス | 準備 |
|---------|------|
| Backlog | 本人が選んだ `credentials.json` に API キーエントリを追加（下記例）。API キーは Backlog の個人設定 > API から発行 |
| クラウド Azure DevOps | `az login` を実行（または環境変数 `AZURE_DEVOPS_EXT_PAT`） |
| オンプレ TFS | 本人が選んだ `credentials.json` に `tfs-password` エントリを追加。ホストを切り替えた場合は対象と使用許可を再確認 |
| HUE ProjectBoard | 本人が選んだ `credentials.json` に `hue-projectboard` エントリを追加（type=password / username=ログインメール / value=パスワード / auth_method=form:email:password / domains にテナントホスト） |

Backlog エントリ例:

```json
{
  "credentials": {
    "backlog-apikey": {
      "type": "api_key",
      "value": "<API キー>",
      "urls": ["https://<space>.backlog.jp/*"],
      "domains": ["<space>.backlog.jp"],
      "auth_method": "query:apiKey"
    }
  }
}
```

## 使い方

### スラッシュコマンド（操作を明示する場合）

```text
/backlog-read PROJ-123
/backlog-post PROJ-123 調査結果の要約をコメントして
/backlog-update PROJ-123 ステータスを処理中に
/azure-read-pr 123
/azure-create-pr feature/login develop タイトルは「ログイン改修」
/azure-approve-pr 123 承認
/azure-post 作業項目 456 に調査結果をコメント
/projectboard-read https://<tenant>.pm.apps.worksap.com/wbs/project/<urlKey>/issue/<code> を CSV に
/projectboard-sheet 外部WBS シートのクリティカルパスを分析
/projectboard-post テストフェーズ配下に「回帰テスト実施」を追加
/projectboard-update SAMPLE-67 のステータスを実行中に
```

### 自然言語

```text
Backlog の PROJ-123 を取得して           → backlog（読み取り）
Backlog で「ログイン」の課題を検索        → backlog（読み取り）
PROJ-123 に調査結果をコメント投稿して     → backlog（render-check ゲート + 承認 → 投稿）
PROJ-123 のステータスを処理中に変更       → backlog（変更前後の提示 + 承認 → 更新）
feature/x から develop への PR を作成して → azure（render-check ゲート + 承認 → 作成）
PR !123 を承認して                       → azure（vote 値の確認 + 承認 → vote）
作業項目 #456 に調査結果をコメント        → azure（TFS は HTML 変換 + 承認 → 投稿）
このコメントが Backlog でどう見えるか確認 → render-check（単体起動・投稿なし）
ProjectBoard の外部WBS を CSV にして      → projectboard（読み取り）
このシートのクリティカルパスを出して      → projectboard（構造解析・CPM）
SAMPLE-67 の進捗を 50% にして             → projectboard（変更前後の提示 + 承認 → 更新 + 反映検証）
```

## 他プラグインからの呼び出し

### 書き込み操作の委譲

コメント投稿・承認等の書き込み操作はスキル呼び出し機能を使う。フォーマットは [`references/delegation-interface.md`](references/delegation-interface.md) を参照。

### 後続処理がある読み取り操作の委譲

他プラグインが取得結果を使って処理を続ける場合は、許可されたサブエージェントに読み取りを委譲し、ファイルで結果を受け取ります。

サブエージェントが結果をファイルに書き出し、マニフェスト（ファイルパス + 概要）を返す。呼び出し元はマニフェストを受け取り、必要なファイルを Read して後続フローを続行する。

認証情報を解決できない場合、委譲先は `credentials_missing` を返します。呼び出し元が[取得方針](references/credentials-precheck.md)を確認し、保存の同意と安全な登録を確認できた場合に限り再試行します。

詳細なプロトコル・テンプレート・復帰手順は [`references/subagent-protocol.md`](references/subagent-protocol.md) を参照。

## deep-code-review プラグインとの関係

> 同じマーケットプレイスの `deep-code-review:pr-review` がレビューを担当します。Claude Code と Codex のどちらでも、connector の単独利用にレビュー用プラグインは不要です。

| 観点 | connector（本プラグイン） | deep-code-review |
|-----|--------------------------|-------------|
| 責務 | PR / 課題の **操作そのもの**（作成・承認・任意コメント投稿・メタ情報更新） | PR の **観点別レビュー** と指摘コメントの組み立て・投稿 |
| TFS 認証 | 本人が選んだ `credentials.json` の `tfs-password` エントリを本人の明示選択時のみ使用 | connector に対象操作を依頼し、認証情報は直接扱わない |

「PR をレビューして」は deep-code-review、「PR を作成 / 承認して」は connector が担当します。

## ファイル構成

```text
plugins/connector/
├── .codex-plugin/plugin.json             # 共通スキルだけを指定
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── LICENSE
├── commands/                            # 操作別スラッシュコマンド（18 個・スキルへの明示委譲）
│   ├── backlog-read.md / backlog-post.md / backlog-update.md
│   ├── azure-read-pr.md / azure-create-pr.md / azure-approve-pr.md / azure-post.md
│   ├── github-read.md / github-post.md
│   ├── projectboard-read.md / projectboard-sheet.md / projectboard-post.md / projectboard-update.md
│   ├── ailead-read.md
│   ├── slack-read.md / slack-post.md
│   └── google-read.md / google-post.md
├── references/                          # プラグイン共通ナレッジ
│   ├── service-context.md               # 両ホストの実行条件と作業先
│   ├── local-preflight.md               # 両ホストの事前確認
│   ├── CLAUDE.md                        # references の目的・原則・ナビゲーション（scripts/ 等の各サブフォルダにも CLAUDE.md）
│   ├── credentials-precheck.md          # 認証情報の事前確認
│   ├── delegation-interface.md          # 委譲インターフェース仕様（Skill() ベース・SSOT）
│   ├── subagent-protocol.md             # サブエージェント呼び出しプロトコル（Agent() ベース・SSOT）
│   ├── safe-api-access.md               # API アクセス安全原則（ホワイトリスト・エラー分岐・書き込みゲート）
│   ├── signatures.md                    # 投稿署名
│   ├── scripts/                         # プラグイン共通スクリプト（ADR-024/025）
│   │   ├── local-preflight.mjs          # 外部接続なしの操作分類
│   │   ├── run_via_job.sh               # PowerShell ツール経由 Python 起動用 Start-Job ラッパー
│   │   ├── credentials/                 # 認証情報ストアの照合（cred_lookup.sh）・保存（cred_save.sh）
│   │   └── setup/                       # venv 構築・削除・依存統合（setup_venv.sh / teardown_venv.sh / requirements.txt）
│   └── rendering/                       # レンダリングルール（render-check が参照）
│       ├── backlog-notation.md          # Backlog 記法
│       ├── backlog-markdown.md          # Backlog Markdown
│       └── azure-devops-markdown.md     # Azure DevOps（PR / 作業項目）
└── skills/
    ├── local-preflight/                 # 共通スキル
    ├── backlog/                         # Backlog 操作スキル
    │   ├── SKILL.md / README.md
    │   ├── references/                  # api-read.md / api-write.md
    │   └── evals/                       # 動作例と期待結果、demo.sh
    ├── azure/                           # Azure DevOps 操作スキル（PR・作業項目・commit・Pipelines）
    │   ├── SKILL.md / README.md
    │   ├── references/                  # host-detection.md / pr-operations.md / workitem-operations.md
    │   └── evals/                       # 動作例と期待結果、demo.sh
    ├── github/                          # GitHub PR 操作スキル
    │   ├── SKILL.md / README.md
    │   ├── references/                  # pr-operations.md、操作経路の判定、GraphQL クエリ
    │   └── evals/                       # 動作例と期待結果、demo.sh、check-routes.mjs
    ├── render-check/                    # 投稿前レンダリング検証スキル
    │   ├── SKILL.md / README.md
    │   ├── references/                  # check-procedures.md
    │   └── evals/                       # 動作例と期待結果、demo.sh
    ├── projectboard/                    # HUE ProjectBoard 操作スキル
    │   ├── SKILL.md / README.md
    │   ├── references/                  # setup.md / api-spec.md / api-write.md / pitfalls.md / procedures.md
    │   │   └── scripts/                 # cleanup / auth / resolve / fetch / write / format（ADR-025）
    │   └── evals/                       # 動作例と期待結果、demo.sh
    ├── ailead/                          # ailead 共有リンク取得スキル（読み取り専用）
    │   ├── SKILL.md / README.md
    │   ├── references/                  # api-spec.md / procedures.md / setup.md
    │   │   └── scripts/                 # fetch/fetch_share.py、fetch/run.sh、evals/verify_offline.py（ADR-025）
    │   └── evals/                       # 14 ケースと構造検証用 demo.sh
    ├── slack/                           # Slack 操作スキル（MCP 経由）
    │   ├── SKILL.md / README.md
    │   ├── references/                  # mcp-tools.md / mcp-fallback.md
    │   └── evals/                       # 動作例と期待結果、demo.sh
    └── google-workspace/               # Google Workspace 操作スキル（MCP 経由）
        ├── SKILL.md / README.md
        ├── references/                  # mcp-tools.md / mcp-fallback.md
        └── evals/                       # 動作例と期待結果、demo.sh
```

## 依存システム（External Dependencies）

| システム | 用途 | 参照箇所 |
|---------|------|---------|
| Backlog REST API v2（`https://<space>.backlog.jp/api/v2/`） | 課題・コメント・ステータスの取得 / 更新 | `skills/backlog/references/` |
| Azure DevOps REST API（クラウド: api-version 7.1 / TFS: 6.0） | PR・作業項目の取得 / 更新 | `skills/azure/references/` |
| GitHub の認証済み接続 | PR の取得、下書き保存と公開送信、コメント・スレッド操作 | [操作別の必要機能](skills/github/references/pr-operations.md) |
| HUE ProjectBoard 内部 API（`https://<tenant>.pm.apps.worksap.com/wbs/`。Cookie セッション + XSRF） | WBS タスクの取得 / 追加 / 更新 | `skills/projectboard/references/` |
| ailead 公開共有ページ・GraphQL API（`https://dashboard.ailead.app/`） | 共有データの読み取り | [API 仕様](skills/ailead/references/api-spec.md) |

## 技術スタック

| ツール | 用途 | 必要条件 |
|-------|------|---------|
| `curl` | REST API 呼び出し（Backlog / TFS / ProjectBoard） | Git for Windows に同梱 |
| `jq` | JSON の構築・解析（インジェクション対策の `--arg` / `--rawfile` 利用） | Git for Windows に同梱 |
| GitHub CLI `gh` | GitHub PR の代替経路 | ホストに接続または必要機能がなく、本人が選んだ場合のみ |
| Azure CLI `az` + `azure-devops` 拡張 | クラウド Azure DevOps の操作 | クラウド利用時のみ。オンプレ TFS のみなら不要 |
| Python 3.9+ | ProjectBoard の urlKey 変換・CSV 整形・クリティカルパス計算（標準ライブラリのみ・外部 PyPI 依存なし） | ProjectBoard の整形時 |
| Python 3.9+ と `requests` | ailead の共有データ取得 | [環境構築](skills/ailead/references/setup.md) |

github は [経路の判定関数](skills/github/references/scripts/operations/plan.mjs)と [GraphQL クエリ](skills/github/references/scripts/graphql/review-threads.graphql)を同梱します。判定関数は認証・送信を行いません。
backlog / azure / render-check はスクリプト同梱なし（AI 実行型）。ailead / projectboard はスクリプト同梱型
（`skills/{ailead,projectboard}/references/scripts/` — データ取得・認証・書き込み・整形の再利用可能スクリプト群）。
venv 構築・削除はプラグイン共通スクリプト（`references/scripts/setup/`、ADR-024）に統合されている。

## ライセンス

[MIT License](LICENSE) の下で配布されています。
