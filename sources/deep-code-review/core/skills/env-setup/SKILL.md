---
name: env-setup
description: deep-code-review プラグインの外部依存ツール（gh/az/LSP/Node/Python 等）の導入・更新・確認を集約。「環境構築して」「必要なツールをインストールして」や他スキルのツール不在検知、「gh/az がない」エラー時に起動する。Use when installing/verifying the plugin's tools. SKIP when setting up a project's deps or a plugin's own venv (use environment-setup-toolkit).
compatibility: 進捗の記録と出力の検査に、Node.js 24 以上と Git 2.31 以上を使う。無くても、ツールの確認と導入はできる。
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

# env-setup スキル

## 責務

選択した操作の実行に必要なツールを確認し、本人の承認を得た場合のみ導入・更新する。呼び出し元では個別にインストールしない。

## トリガー条件

- 「環境構築して」「必要なツールをインストールして」「gh をインストールして」と言われた場合
- 他スキル（pr-review / code-review-* 等）が必要ツールの不在を検知して呼び出した場合
- 「gh / az / csharp-ls がない」等のエラーが報告された場合

## 前提

- OS と利用可能なホスト機能、実行権限を確認する。Windows 専用のコマンドを他の環境で実行しない。
- [機能ごとの実行条件](../../references/execution-context.md)を先に照合する。認証済みの GitHub 接続だけで操作できる場合は `gh`、構造化引数で渡せる場合は `jq`、ホストで型情報が取れる場合は別の LSP を要求しない。
- Node.js か Git が無いか古いとき、`node` の実行が許可されないとき、作業 ID を採れない場所（Git の外など）では、採番、進捗の記録、出力検査のうちできないものを行わずに、確認と導入だけを進める。行わなかったことを報告に書く。
- コマンドの存在は接続、認証、正しい版の型解決を保証しない。導入の可否と実際の機能の検証を分けて報告する。

## 管理対象ツール一覧

各行は選択した操作に応じた候補。導入欄は Windows での例で、他の OS では [環境別の注意](references/tools-catalog.md) に従う。

| ツール | 用途 | インストール方法 | 確認コマンド |
|--------|------|----------------|-------------|
| `gh` | GitHub CLI（利用者がこの経路を選択した場合のみ） | `winget install --id GitHub.cli` | `gh --version` |
| `az` | Azure CLI（Azure DevOps Git PR） | `winget install --id Microsoft.AzureCLI` | `az --version` |
| `azure-devops 拡張` | Azure DevOps Git PR / ボード操作（**MS アカウントで動作、PAT 不要**） | `az extension add --name azure-devops` | `az extension show --name azure-devops --query version` |
| `jq` | コメント本文・JSON body の安全な構築（コマンドインジェクション対策） | `winget install --id jqlang.jq` | `jq --version` |
| `csharp-ls` | C# 用の任意の言語サーバー | `dotnet tool install --global csharp-ls` | `csharp-ls --version` |
| `typescript-language-server` | TS/JS 用の任意の言語サーバー | `npm install --global typescript-language-server typescript` | `typescript-language-server --version` |
| `node` | Node.js（npm/eslint/prettier 等のベース） | `winget install --id OpenJS.NodeJS.LTS` | `node --version` |
| `python` | Python 3.10+（hook・スクリプト） | `winget install --id Python.Python.3.12` | `python --version` |
| `dotnet` | .NET SDK 8.0+（dotnet build / test / pack） | `winget install --id Microsoft.DotNet.SDK.8` | `dotnet --version` |
| `pwsh` | PowerShell 7+（pwsh ベースの CI スクリプト等） | `winget install --id Microsoft.PowerShell` | `pwsh --version` |
| `curl` | TFS 用の NTLM 経路 | NTLM 対応版が必要 | `curl --version` |

> 上記以外のツールが必要になった場合は `${SKILL_DIR}/references/tools-catalog.md` に追加してから本スキルから扱うこと（個別スキル側で勝手にインストールしない）。

## 実行モード判定

本スキルは確認モード（既定）とインストールモードで動作する。他スキルからの委譲でも、`verify` は非対話で確認のみ行い、不足を呼び出し元に返す。`install` は対象ツールの導入に対するユーザー承認が必要。委譲自体を承認とみなさず、確認できない場合は未導入のまま返す。

### 1. 確認モード（既定）

ユーザーから明確な「インストールして」指示がない場合は、まず **存在確認** のみ行う。

対象ごとにカタログにある固定名で確認する。PowerShell では `Get-Command -CommandType Application -Name gh`、Windows では `where.exe gh`、POSIX シェルでは `command -v gh` などが使える。信頼できる実体のパスか確認し、エイリアスや未信頼プロジェクトの実行ファイルは起動しない。バージョンが確認できなければ未確認とする。

Azure DevOps 拡張は `az` の存在を確認後にインストール済み一覧または上表の照会で確認する。動的導入を起こし得る未導入の拡張コマンド、ログイン、設定書き換えを確認目的で実行しない。

### 2. インストールモード

本人が選んだツール、導入元、OS、対象範囲（グローバルを含む）と変更内容を明示して承認を得る。他スキルからの `install` 依頼だけでは実行しない。確認のみの依頼、非対話で承認不明、拒否、未登録ツールなら環境を変更しない。利用条件への同意や認証が必要な場合は本人に委ねる。別の導入手段・導入先に切り替える際は承認範囲を再確認する。

#### Windows でのインストール優先順位

1. **`winget`**（Windows 標準パッケージマネージャ・最優先）
2. ツール固有のサブコマンド（`dotnet tool install` / `npm install -g` / `az extension add`）
3. 上記が使えない場合のみ MSI / EXE インストーラ（事前にユーザー確認）

#### macOS・Linux など

現在の環境で既に利用できるパッケージ管理機能や各ツールの公式手順から、対象 OS・配布元・パッケージが確認できる方法を選ぶ。確認できない場合は未導入として返す。管理者権限が必要な場合はどの OS でも自動昇格せず、必要な手順だけを案内する。

## 実行フロー

1. **依頼内容の解釈**: 確認のみか、インストール込みか、対象ツールは何か
2. **存在確認**: カタログの対象を OS に合う方法で確認。未登録は対象外と伝える
3. **不足ツールの提示**　委譲での確認は検出結果を呼び出し元に返す。対話時は一覧を提示する
4. **インストール承認の取得**: 確認のみならここで返す。導入する場合は不足ツールを一覧提示し、まとめて承認を取る。否認時は変更せずに返す
5. **インストール実行**: 上記優先順位に従ってインストール
6. **再確認**: インストール後にバージョンを確認し、結果を報告

## 入力（呼び出し時の引数）

| 引数 | 例 | 内容 |
|------|------|------|
| 操作 | `verify` / `install` | 確認のみ or インストール込み |
| 対象ツール | `gh,az,azure-devops` | カンマ区切り、`all` も可 |
| 呼び出し元 | `pr-review` | 依頼元スキル名（任意・ログ用） |

## 出力フォーマット

```markdown
## env-setup 結果

### 既にインストール済み
- gh 2.45.0
- az 2.60.0

### 未インストール
- jq（確認のみ）

### インストール実行
- azure-devops 拡張 → 成功
- csharp-ls 0.13.0 → 成功

### インストール失敗・要対応
- typescript-language-server: npm が見つからない（先に Node.js を入れる必要あり）

### 推奨アクション
- ユーザーが「Node.js もインストールして」と指示すれば続行可能
```

## 参照

- `${SKILL_DIR}/references/tools-catalog.md` — 管理対象ツールの詳細カタログ（追加・更新時はここを編集）
- `${PACKAGE_DIR}/references/skill-rules-matrix.md` — 本スキルが満たすべきルール ID 体系（Universal + Environment E1〜E6）

## 達成チェックリスト

- `${SKILL_DIR}/references/checklist.md` — 完了報告返却前のルール達成チェック（Universal + Environment 全項目）

## 責務外

- ツールの利用方法・運用手順（各スキル側のドキュメントで管理）
- プロジェクト固有の依存関係（`dotnet restore` / `npm install` 等）—各リポジトリで実施
- 認証情報の管理（`gh auth login` / `az login` / credentials-manager プラグインでの登録等はユーザーが実施。外部接続時の取得は connector が解決）
- ツールのアップデート（明示的な依頼があった時のみ実行）

## 重要な制約

以下を禁止する。

- 管理者権限への自動昇格
- ユーザー承認なしでのインストール実行
- 個別スキル内に独自のインストール手順を持つこと（必ず本スキル経由で集約する）
