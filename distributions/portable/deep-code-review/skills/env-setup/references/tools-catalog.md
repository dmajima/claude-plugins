# 管理対象ツールカタログ

環境確認は導入済みの機能を対象とする。外部接続や設定変更を行わず、実際の接続先と権限の照合は `connector` に委ねる。未登録のコマンドは実行しない。

## 0. ツールカテゴリ分類

| カテゴリ | 必要になる条件 | 対象 |
|---|---|---|
| A　PR 連携 | 選択した経路が必要とする操作に限る。ホストの認証済み接続で該当操作が揃う場合は CLI 不要 | GitHub の CLI 経路に `gh`、クラウド Azure の CLI 経路に `az` と必要な拡張、TFS の NTLM 経路に対応版の `curl`、JSON 構築に必要な場合に `jq` |
| B　言語解析 | 利用中のホストに同等の機能がなく、追加の言語サーバーが求められる場合 | `csharp-ls`、`typescript-language-server` |
| C　実行環境 | 同梱処理の実行要件、または本人が依頼した動作確認に必要な場合 | `node`、`python`、`dotnet`、`pwsh` |

## 1. PR 連携に使用するツール

導入欄の `winget` は Windows の例。承認なしの導入、認証、規約同意、管理者への昇格を行わない。セクション 6 の OS 別条件も確認する。

### 1.1 GitHub CLI（gh）

| 項目 | 内容 |
|------|------|
| 用途 | GitHub API 操作（PR取得、コメント追加、レビューステータス管理） |
| 利用スキル | `pr-review` |
| インストール | `winget install --id GitHub.cli` |
| 確認 | `gh --version` |
| 認証 | `gh auth login`（ユーザーが手動実行） |
| 補足 | 主体・組織・対象・操作範囲を確認する。読み取りだけなら書き込み権限を求めない |

### 1.2 Azure CLI（az）

| 項目 | 内容 |
|------|------|
| 用途 | Azure DevOps Git PR 操作（azure-devops 拡張経由）、Azure リソース操作 |
| 利用スキル | `pr-review` |
| インストール | `winget install --id Microsoft.AzureCLI` |
| 確認 | `az --version` |
| 認証 | `az login` または PAT を `AZURE_DEVOPS_EXT_PAT` 環境変数で設定 |
| 補足 | クラウド用。オンプレ TFS の NTLM とは区別する |

### 1.3 azure-devops 拡張

| 項目 | 内容 |
|------|------|
| 用途 | Azure DevOps の Git PR / ボード / パイプライン操作 |
| 利用スキル | `pr-review` |
| インストール | `az extension add --name azure-devops` |
| 確認 | `az extension show --name azure-devops --query version` |
| 前提 | `az` CLI 必須 |
| 認証 | **クラウド Azure DevOps**: MS アカウント（`az login`）最優先・PAT は CI/CD 用。**オンプレ TFS Server**: az 拡張は **非対応**（NTLM 経由・curl --ntlm 必須） |
| 補足 | `az repos pr list` / `az repos pr show` / `az repos pr update` 等で **クラウド** Azure DevOps Git PR を操作。**オンプレ TFS では使えない**ため curl --ntlm + REST API で代替（`pr-review/references/azure-devops-tfs-ntlm.md` 参照） |

### 1.3.1 オンプレ TFS Server 利用時の認証（NTLM 推奨）

オンプレ TFS Server（`tfs.<company>.com` 等）に対しては、**既存の Windows ドメインアカウントによる NTLM 認証** が動作する。

| 項目 | 内容 |
|------|------|
| 用途 | オンプレ TFS の REST API（PR 一覧・スレッド・コメント追加・ステータス更新） |
| 利用方法 | `curl --ntlm --netrc-file <file>` 経由 |
| 認証情報の渡し方 | 本人が、環境変数 `TFS_USER`・`TFS_PASS` に設定する（connector の README の「認証の準備」）。本人が明示した `credentials.json` の `tfs-password` エントリ（`domains: ["<host>"]`）は、対象のホストが登録されているかの確かめにだけ使う |
| 安全性 | `.netrc` 一時ファイル経由でコマンドライン引数漏洩を防ぐ。`mktemp` + `chmod 600` + `trap rm` で確実に削除 |
| PAT との関係 | PAT も使えるが、NTLM が優先（一般メンバーは PAT 発行不要） |

### 1.4 jq（JSON プロセッサ）

| 項目 | 内容 |
|------|------|
| 用途 | コメント本文・REST API JSON body の安全な構築（コマンドインジェクション対策） |
| 利用スキル | `pr-review` |
| インストール | `winget install --id jqlang.jq` |
| 確認 | `jq --version` |
| 補足 | ユーザー入力由来の値（PR コメント本文・ファイルパス・スレッド ID 等）を JSON に埋め込む際、シェル文字列補間を経由するとコマンドインジェクションのリスクがある。構造化引数または安全な JSON エンコーダーを使う。jq 利用時は `--arg` / `--argjson` / `--rawfile` を使う |

### 1.5 curl（HTTP クライアント）

| 項目 | 内容 |
|------|------|
| 用途 | TFS Server NTLM 認証経路で REST API を直接呼ぶ（`az devops` 拡張は TFS 非対応のため curl 必須） |
| 利用スキル | `pr-review` |
| インストール | **Windows 10/11 標準で同梱**（`C:\Windows\System32\curl.exe`、インストール不要） |
| 確認 | `curl --version` |
| 補足 | 各 OS で実体と NTLM 対応を確認する。未対応ならこの経路は未実施 |
| 推奨オプション | `-sS --max-time 30 --ntlm --netrc-file <file> -o <tmpfile> -w '%{http_code}'`。PAT/PASS をコマンドライン引数（`-u user:pass`）に渡すことは禁止。`-fsSL` は HTTP コード分岐ができないため使わない（SSOT: `${PACKAGE_DIR}/references/http-error-handling.md` セクション 3） |

---

## 2. 言語解析の補助手段

[共通の実行条件](../../../references/execution-context.md)に従い、ホストの言語機能や同じ版の型検査結果を先に確認する。バイナリの存在とホストからの接続、対象プロジェクトの型解決は別々に確認する。接続できない場合は静的読解の範囲と未実施項目を記録する。

### 2.1 csharp-ls（C# Language Server）

| 項目 | 内容 |
|------|------|
| 用途 | C# シンボル解決・参照追跡 |
| 利用スキル | code-review-implementation / code-review-architecture / code-review-security（C# レビュー時） |
| インストール | `dotnet tool install --global csharp-ls` |
| 確認 | `csharp-ls --version` |
| 前提 | .NET SDK 8.0 以上 |
| 補足 | グローバルインストール。`%USERPROFILE%\.dotnet\tools` が PATH に含まれている必要あり |

### 2.2 typescript-language-server

| 項目 | 内容 |
|------|------|
| 用途 | TypeScript / JavaScript シンボル解決 |
| 利用スキル | code-review-frontend / code-review-implementation（TS/JS レビュー時） |
| インストール | `npm install --global typescript-language-server typescript` |
| 確認 | `typescript-language-server --version` |
| 前提 | Node.js LTS |

## 3. 実行環境

ローカルの差分集約や出力検査には Node.js 24 以上を使う。任意の動作検証はプロジェクトと実行環境の信頼性、権限、対象版を確認した範囲に限る。

### 3.1 .NET SDK 8.0+

| 項目 | 内容 |
|------|------|
| 用途 | C# / ASP.NET / .NET Framework のビルド・テスト実行・dotnet list package --vulnerable |
| 利用スキル | code-review-implementation（linter-static-analysis）/ code-review-testing（test-runner）/ code-review-security（dependency-safety） |
| インストール | `winget install --id Microsoft.DotNet.SDK.8` |
| 確認 | `dotnet --version` |
| 補足 | .NET Framework のビルドは別途 MSBuild / Visual Studio Build Tools が必要な場合あり |

### 3.2 Node.js LTS

| 項目 | 内容 |
|------|------|
| 用途 | npm / eslint / prettier / jest / vitest 等の Node 系ツール基盤 |
| 利用スキル | typescript-language-server / Vue.js / JavaScript レビュー全般 |
| インストール | `winget install --id OpenJS.NodeJS.LTS` |
| 確認 | `node --version` / `npm --version` |

### 3.3 Python 3.10+

| 項目 | 内容 |
|------|------|
| 用途 | フックスクリプト・補助スクリプト・convert-html スキル等 |
| 利用スキル | プラグイン横断 |
| インストール | `winget install --id Python.Python.3.12` |
| 確認 | `python --version` |

### 3.4 PowerShell 7+

| 項目 | 内容 |
|------|------|
| 用途 | pwsh ベースの CI スクリプト・カスタムビルドスクリプト実行 |
| 利用スキル | code-review-implementation / code-review-testing（プロジェクト固有） |
| インストール | `winget install --id Microsoft.PowerShell` |
| 確認 | `pwsh --version` |

---

## 4. ツール追加時の手順

新規ツールを管理対象に追加する手順:

1. 本ファイル（`tools-catalog.md`）に **用途・インストール方法・確認コマンド・前提・補足** を追加
2. `${SKILL_DIR}/SKILL.md` の管理対象一覧表にも追記
3. 新規ツールが前提になる場合は呼び出し元スキルの利用案内に「不足時は `env-setup` を呼ぶ」と記載

---

## 5. 認証ツールの取り扱い

`gh auth login` / `az login` などの **認証情報入力** は本スキルで自動化しない。
ユーザーがインタラクティブに実施する必要がある。

トークン・パスワード等の永続化は以下のいずれかにユーザーが選択する:

- credentials-manager プラグインでの登録（本人が明示した `credentials.json`。`tfs-password` 等のエントリとして。connector は、対象のホストの登録を確かめるのに使い、値は取り出さない）
- OS の安全な保管領域（Windows: DPAPI / macOS: Keychain / Linux: Secret Service）
- 環境変数（`GH_TOKEN` / `AZURE_DEVOPS_EXT_PAT`。オンプレ TFS は `TFS_USER`・`TFS_PASS`）

PAT を使う場合の環境変数:

| ツール | 環境変数 | 用途 |
|--------|---------|------|
| GitHub | `GITHUB_TOKEN` または `GH_TOKEN` | gh CLI が自動利用 |
| Azure DevOps | `AZURE_DEVOPS_EXT_PAT` | az devops 拡張の認証 |

---

## 6. プラットフォーム別の注意

- Windows の実行ファイルは `Get-Command -CommandType Application` または `where.exe` で確認する。導入には利用可能な `winget`、ツール固有の手段、公式配布物の順で検討する。
- macOS・Linux では `command -v` などで確認する。既存の OS 向けパッケージ管理機能や公式の手順を確認し、Windows 専用の導入コマンドを流用しない。
- どの OS でも承認済みの手段が使えなければ、理由と導入候補を提示して止める。手段の変更や権限昇格を自動で行わない。
