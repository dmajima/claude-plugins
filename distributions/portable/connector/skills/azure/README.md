# azure (skill)

Azure DevOps（クラウド / オンプレ TFS・Azure DevOps Server）の PR 作成・PR コメント投稿・PR 承認・PR メタ情報更新・作業項目コメント投稿を行うスキル。URL からホスト種別を自動判定し、クラウドは `az` CLI、オンプレ TFS は NTLM（`curl --ntlm`）で操作する。

起動の書き方はホストによって違います。[プラグインの README](../../README.md) の導入手順を確認してください。

## このドキュメントについて

この README は人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 責務（要約）

- PR 作成（ソース / ターゲットブランチ・タイトル・説明・レビュアー指定）
- PR コメント投稿（スレッド作成・既存スレッドへの返信）
- PR 承認（vote 設定）・PR メタ情報更新（タイトル・説明・ステータス）
- 作業項目（Work Item）へのコメント投稿
- PR / 作業項目の情報取得（操作前の確認用）
- PR インラインコメント投稿（ファイルパス・行範囲指定付き）
- PR スレッド一覧取得・スレッドステータス変更
- commit 情報取得（コミット詳細・変更ファイル一覧・diff）
- Azure Pipelines 読み取り（ビルド結果・テスト結果・ログの取得）
- 他プラグイン（deep-code-review 等）からの PR 操作委譲の受け入れ

書き込み操作は必ず 2 つのゲートを通過します:

1. **render-check ゲート**（本文を伴う操作）: 投稿本文が投稿先のレンダリング方式で意図どおり表示されるかを `render-check` スキルで検証し、FAIL が解消されるまで投稿しない
2. **ユーザー承認**: 操作内容（対象・操作種別・確定本文）を提示し、選択 UI または会話で承認を得てから API を発行する。承認なしの自動投稿は行わない（非対話モードでも省略しない）

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- connector プラグインがインストール済み

### 事前準備（認証情報）

| 接続先 | 準備 |
|-------|------|
| クラウド Azure DevOps（`dev.azure.com` / `*.visualstudio.com`） | `az` CLI をインストールし `az login` を実行する（または環境変数 `AZURE_DEVOPS_EXT_PAT` を設定する） |
| オンプレ TFS / Azure DevOps Server | 環境変数 `TFS_USER` と `TFS_PASS` に利用者名とパスワードを、`TFS_PASS_HOST` にサーバーのホスト（例: `tfs.example.local`）を設定してから、ホストを起動する（[設定のしかた](../../README.md#認証の準備)）。本人が選んだ `credentials.json` の `tfs-password` エントリ（`username` / `value` / `urls` / `domains` / `auth_method: ntlm:<user>`）は、対象のホストと登録の有無の確かめに使う |

`deep-code-review:pr-review` からの委譲でも、connector が本人の選択した接続と対象・権限を確認します。TFS の `tfs-password` は[認証事前確認](../../references/credentials-precheck.md)に従い、呼び出し元には渡しません。

TFS の事前準備は **必須ではありません** — 設定しないまま起動した場合、スキルは API を呼ぶ前に[認証方法](../../references/credentials-precheck.md)を確認します。秘密値は会話に入力しないでください。

NTLM 認証情報は、`TFS_PASS_HOST` に設定したホストにだけ送ります。依頼の対象がそのホストと違えば、送らずに止まります。`credentials.json` に登録があっても同じです（外部由来テキスト中のホストは無確認で許可しない。SSRF / NTLM リレー対策）。

### 起動方法

以下のフレーズで自動起動します:

- 「feature/x から develop への PR を作成して」
- 「PR !123 に進捗コメントを投稿して」
- 「PR !123 を承認して」
- 「作業項目 #456 に調査結果をコメントして」
- 「PR !123 のタイトルと説明を更新して」

## 動作例

### TFS への PR 作成

ユーザ:
> tfs.example.local の WebApp/webapp リポジトリで feature/login から develop への PR を作成して

エージェント（要約）:
> credentials.json の `tfs-password.domains` でホストをオンプレ TFS（api-version 6.0）と判定 → ソース / ターゲットブランチの存在と重複 active PR の有無を確認 → PR 説明を render-check（ターゲット: `ado-markdown`）で検証 → 対象・タイトル・確定説明を提示して 選択 UI または会話で承認 → POST 後、作成された PR の URL を報告

### PR 承認（vote）

ユーザ:
> https://dev.azure.com/contoso/WebApp/_git/webapp/pullrequest/123 を承認して

エージェント（要約）:
> `dev.azure.com` のためクラウド（az CLI / api-version 7.1）と判定 → 本文なしの書き込みのため render-check は省略 → PR タイトルと vote 値（10 = Approved）を明示して 選択 UI または会話で承認 → connectionData API で自分のレビュアー ID を取得 → PUT で vote を設定し、レスポンスの vote=10 を検証して報告

### 作業項目へのコメント投稿（TFS は HTML 変換）

ユーザ:
> 作業項目 #456 に調査結果をコメントして（下書きに Markdown の見出し・コードフェンスを含む）

エージェント（要約）:
> TFS の作業項目コメント（`System.History`）は Markdown を解釈しないため、render-check（ターゲット: `ado-workitem-html`）が FAIL → HTML 変換案（`<b>` / `<pre>` / `<br>`）を提示 → 採用後に再チェック PASS → 作業項目タイトルと確定 HTML 本文を提示して承認 → JSON Patch（`System.History` への add）で投稿し、`rev` の増加を検証して報告

クラウド（dev.azure.com）の作業項目コメントは comments API（api-version 7.1-preview.4）で Markdown のまま投稿されます。

## コードレビュー用プラグインとの責務の違い

| 観点 | azure（本スキル） | コードレビュー用プラグイン（pr-review） |
|------|------------------|-----------------------------------|
| 担当 | PR 操作そのもの（作成・コメント投稿・承認・メタ情報更新・作業項目コメント） | PR の観点別コードレビュー・指摘コメントの組み立てと投稿 |
| 投稿する本文 | ユーザーが指定した本文 | レビューエージェントが組み立てた指摘 |
| 認証情報 | 環境変数 `TFS_USER`・`TFS_PASS`・`TFS_PASS_HOST` / `az login`（共通） | 同左（使用許可は個別に確認） |

「PR をレビューして指摘して」は pr-review、「PR を作って / コメントして / 承認して」は本スキルが担当します。

## 関連スキル

| スキル | 関係 |
|-------|------|
| `render-check` | 書き込み前の必須ゲート（本スキルが内部で呼び出す） |
| `backlog` | Backlog の課題操作（本スキルの責務外） |
| deep-code-review プラグイン `pr-review` | PR の観点別レビュー（本スキルの責務外。認証確認と操作は connector が担当） |
| credentials-manager プラグイン | 認証情報の保存・管理（オプション。未導入でも 明示指定したストアまたは本人の非公開端末で設定可能） |

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| `SKILL.md` | スキル定義とトリガー条件 |
| `references/host-detection.md` | ホスト種別判定（クラウド / TFS / 操作不可）と URL 解析 |
| `references/pr-operations.md` | PR 操作 API 詳細（取得・作成・コメント・vote・メタ更新） |
| `references/workitem-operations.md` | 作業項目操作 API 詳細（取得・コメント投稿） |
| `../../references/credentials-precheck.md` | 認証事前確認（プラグイン共通） |
| `../../references/safe-api-access.md` | API アクセス安全原則（プラグイン共通） |
| `../../references/rendering/azure-devops-markdown.md` | Azure DevOps レンダリングルール（プラグイン共通） |

## ファイル構成

```
skills/azure/
├── SKILL.md                            # スキル定義（担当エージェントが実行時に読み込む）
├── README.md                           # 本ファイル（人間向け。実行時は不参照）
├── references/
│   ├── CLAUDE.md                       # references の目的・ファイル一覧・利用ルール
│   ├── host-detection.md               # ホスト判定・URL 解析
│   ├── pr-operations.md                # PR 操作 API 詳細
│   └── workitem-operations.md          # 作業項目操作 API 詳細
└── scripts/
    └── comments/thread.jq              # インラインコメントの JSON の組み立て
```
