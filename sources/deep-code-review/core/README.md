# deep-code-review

> **注記**: 本プラグインは Anthropic 公式 `claude-plugins-official` の同名だった `code-review` とは無関係の個人開発拡張です。**Azure DevOps / オンプレ TFS(NTLM) 対応・8 言語 + 主要 FW の観点プロファイル・spec-inference・Agent Teams** を独自の差別化点として持ちます。

コード変更（ブランチ差分・プルリクエスト・特定ファイル）を **観点別レビュースキル群** で多角的にレビューし、優先度付きの統合サマリと最終判定（`Ready to Merge` / `Needs Attention` / `Needs Work`）を返す協業型コードレビュープラグイン。

> **関連プラグイン**: テストの実行・検証（8 レベルの動的テスト・実施・報告・再テスト）は `deep-test` プラグインが担当します（本プラグインはコード変更・PR のレビューに特化し、テスト実行そのものは行いません）。

> 外部ツールの有無は `env-setup` で確認できます。利用中の OS と選択した操作に応じ、承認を得たものだけを導入します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。ホストがスキル動作中に参照することはありません。
スキルが実行時に参照するのは各スキル配下の `SKILL.md` と `references/` です。

> **ロードマップ・ガバナンス**: バージョン別計画・共通化昇格基準・リリース判定ルールは [`references/roadmap.md`](references/roadmap.md) を参照。

## Codex CLI

Node.js 22 以上を用意し、このリポジトリ直下で次のコマンドを実行します。

```sh
codex plugin marketplace add .
codex plugin add deep-code-review@dmajima-codex-plugins
```

対象プロジェクトで新しいセッションを開き、`$deep-code-review:local-review` を指定します。Claude Code でも `/deep-code-review:local-review` が同じ [共通手順](references/local-review.md) を使います。作業 ID と `inputs/changes.diff` を渡し、観点別レビューの根拠を中間 JSON に整理します。出力は同じタスク内の `review-summary.md` と `next-tests.md` です。

両ホストで全10スキルを使えます。`$deep-code-review:code-review mode=quick` で簡易レビュー、`$deep-code-review:pr-review` で指定 PR のレビューを依頼します。PR 連携には Codex でも同じ市場の `connector` を別途導入し、接続先と権限を確認してください。投稿・解決は個別に承認します。[実行条件と引数](references/execution-context.md)に従います。

## Claude Code の導入手順

### 前提

- Claude Code がインストール済みであること。ローカル差分の集約には Node.js 22 以上を使用します。
- 外部マーケットプレイスの追加は不要です。PR の取得・投稿には、別途 `connector` を導入してください。

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install deep-code-review@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

公開マーケットプレイスにアクセスできない環境では、リポジトリをローカルに複製してから登録します。

```bash
# 1. リポジトリを複製
git clone https://github.com/dmajima/claude-plugins <local-path>

# 2. 必要に応じてブランチ・タグ切替
cd <local-path>
git checkout <tag-or-branch>
```

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add <local-path>

# 4. プラグインをインストール
/plugin install deep-code-review@dmajima-claude-plugins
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

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

### D. PR 連携を使う場合

Claude Code では `/plugin install connector@dmajima-claude-plugins`、Codex では `codex plugin add connector@dmajima-codex-plugins` で導入します。各ホストで別々に利用可能な接続と権限を確認します。

## 使い方

### トリガーフレーズ例

```
このブランチをレビューして
PR #123 をレビューして
https://dev.azure.com/org/project/_git/repo/pullrequest/45 をレビュー
セキュリティ観点だけレビューして                     # → code-review-security 単独実行
フロントエンドの変更を見て                           # → code-review-frontend 単独実行
PR #123 の未解決コメントを確認して                   # → pr-review 内の解消判定
仕様書 docs/specs/order.md と整合性を確認して        # → spec 引数経由で仕様整合性チェック
```

### モードの違い（観点別スキル粒度）

| モード | 動員観点別スキル | 内訳エージェント（権限なければ SKIPPED） | 用途 |
|--------|----------------|-----------------------------------------|------|
| 標準 | 5種：impl / testing / security / architecture / frontend（差分内容により architecture / frontend は省略可） | 最大10種：impl + linter + perf + test + runner + sec + dep + arch + dba + web | 通常のコードレビュー（既定） |
| 簡易 | 3種：impl / testing / security の必須トリオ | 最大7種：impl + linter + perf + test + runner + sec + dep | 軽微な修正・時間 / コスト制約 |

> **粒度の注意**: モード判断は **観点別スキル単位**。各観点別スキル内のエージェント（例: `code-review-implementation` 内の linter / perf）は通常通り並列起動される。動的検証は対応する Bash 権限がなければ SKIPPED として記録される（「未実施 ≠ 問題なし」）。

非対話モード（CI/CD・SDK 経由）では **標準モード**。

### PR レビューの流れ

1. `pr-review` スキルが PR 識別子（URL or ID）を受領しホスト判定
2. `connector` が対象と権限、利用可能な操作を確認。選択した経路で必要な場合だけ `env-setup` でツールを確認
3. PR メタ情報・差分・スレッド取得
4. 未解決コメントの **解消判定 → 本人承認後のみステータス更新**（GitHub: resolveReviewThread / Azure DevOps: status=fixed）
5. `code-review` オーケストレーターへ委譲し観点別スキル並列実行
6. レビュー結果を報告し、内容と対象の本人承認がある場合だけ行範囲を指定して投稿
7. 完了報告

### 必要な認証

| ホスト | 推奨認証 | 補助認証 | 備考 |
|-------|--------|---------|------|
| GitHub | 現在のホストの認証済み GitHub 接続 | 本人が選択した `gh` 経路での認証 | 操作ごとに `connector:github` が確認 |
| クラウド Azure DevOps（dev.azure.com） | `az login`（MS アカウント） | `AZURE_DEVOPS_EXT_PAT` 環境変数 | `az devops invoke` / `az rest` が動作 |
| **オンプレ TFS Server**（自社 TFS） | **NTLM（既存ドメインアカウント）** | PAT | **`az devops` 拡張は TFS 非対応**。`curl --ntlm --netrc-file` で REST API を直接呼ぶ |

### オンプレ TFS Server の NTLM 認証セットアップ

**オンプレ TFS Server** を使う場合、PAT を発行せずに **既存のドメインアカウント** で動作可能（NTLM 認証）。

`pr-review` は `connector:azure` に認証と接続を委譲します。現在のホストで接続先と認証方法を照合してください。本人が指定した既存ストアを使う場合は `tfs-password` の対象ホストが一致することを確認します。未設定なら API を呼ばず、本人による非公開端末での登録を案内します。秘密値や別ホストのストアは自動で共有しません。

### 認証情報の扱い

現在の接続で対象と操作が確認できれば別の認証手段を要求しません。CLI を使う場合のログインや追加の認証設定は本人が非公開の端末で行います。認証情報をチャット、引数、リポジトリ、進捗、ログに残さず、別ホストの設定からも取得しません。

## クイックスタート（初回利用者向け）

1. 利用するホストでプラグインを有効化します。
2. ローカルの例は「このブランチをレビューして」。ファイルや差分を明示し、簡易レビューは `mode=quick`、標準レビューは `mode=standard` を指定できます。
3. PR の例は「PR #123 をレビューして」。対象リポジトリと `connector` の認証済み接続を確認します。投稿は個別の承認がある場合のみです。
4. 不足したツールの確認だけなら「環境を確認して」と依頼してください。明示された対象と承認の範囲でのみ導入します。

## 特徴

- **8 言語 + 主要フレームワークの観点プロファイル**: `coding@dmajima-claude-plugins` がサポートする全言語（C# / Python / JavaScript / TypeScript / HTML / CSS / PHP / SQL）の言語別レビュー観点と、主要 FW（ASP.NET Core / Blazor / WebForms / Laravel / Symfony / WordPress / Flask / Django / FastAPI / Express / NestJS / React / Next.js / Vue / Nuxt / ORM 4 種 / FE ツール 7 種 / SQL 方言 3 種）の観点を `references/languages/` + `references/frameworks/` に収録。差分から言語・FW を自動検出して該当観点を適用
- **観点別マルチエージェントレビュー**: 実装品質・テスト・セキュリティ・アーキテクチャ・フロントエンドの 5 観点スキルが最大 10 種の専門エージェントを並列動員
- **信頼度スコアによる誤検知抑制**: 全指摘に信頼度 0〜100 を付与し、信頼度 60 未満の推測ベース指摘は統合サマリから足切り（除外件数は集計に明示）
- **プロジェクト規約優先の 5 段階解決**: ユーザー指示 > 機械設定（.editorconfig 等） > 文書規約（CLAUDE.md 等） > 既存慣習 > 言語デファクトの順で評価基準を解決
- **レビュー状態の永続化**: state.yaml にブランチ単位で結果を保存し、再レビュー時に前回指摘の解消状態を自動引き継ぎ
- **PR レビュー対応**: GitHub / Azure DevOps（クラウド・オンプレ TFS の NTLM 認証）のサマリー+インラインコメント投稿・スレッド解消管理
- **仕様書ベースの整合性チェック**: inputs フォルダ / `spec=` 引数の仕様書を「あるべき姿」としてレビュー
- **コード信頼性原則**: 提出コードは誤りがある前提で評価し、コードパターンからの規約類推はユーザー承認必須

> バージョン履歴は Git コミット履歴で管理しています。今後の機能計画は [`references/roadmap.md`](references/roadmap.md) を参照。

## 提供機能

### スキル構成

| スキル | 役割 | 主要動員エージェント |
|--------|------|---------------------|
| `code-review` | オーケストレーター（モード選択・スコープ確定・**言語/FW 検出**・**Agent Teams 採用判定**・観点別スキル統合・**信頼度足切り**・Verdict 判定） | — |
| `code-review-implementation` | 実装品質観点 | implementation-engineer / linter-static-analysis / performance-reviewer |
| `code-review-testing` | テスト観点 | test-engineer / test-runner |
| `code-review-security` | セキュリティ観点 | security-engineer / dependency-safety |
| `code-review-architecture` | アーキテクチャ観点（DB含む） | architect / dba |
| `code-review-frontend` | フロントエンド観点 | web-designer |
| `code-review-spec-inference` | **期待挙動の推論支援**（PR description / コメント / 外部リンクから「あるべき姿」を推論） | `pr-review` または `code-review` からの委譲専用 |
| `pr-review` | PR レビュー（GitHub / Azure DevOps 両対応・I/O アダプタ層） | code-review に委譲 + spec-inference 連携 |
| `env-setup` | 外部依存ツールの環境構築（gh / az / csharp-ls / typescript-language-server 等） | — |

### Agent Teams パターン

差分の主たる性質に応じて、5つの事前定義パターンから最適なチームを選定する。

| パターン | 採用条件 | チーム構成 | 前段サブエージェント |
|---------|---------|-----------|--------------------|
| `quality-assurance` | 標準的な大規模レビュー（10ファイル超 or 1,000行超） | arch(リード) + impl + test + sec | linter / perf / dep / runner |
| `security-compliance` | 認証/決済/PII/外部API/OSS依存追加 | sec(リード) + impl + legal + infra | dep / linter / dba（必要時） |
| `system-design` | 大規模リファクタ・設計変更・技術選定 | arch(リード) + impl + sec + pl | linter / perf / runner |
| `data-quality-extended` | DB スキーマ・マイグ・SP・大量クエリ | arch(リード) + impl + test + sec | **dba（重点）** + linter / perf / runner |
| `frontend-quality-extended` | 大規模UI・Vue.js設計・Liquid再構築 | arch(リード) + impl + test + sec | **web-designer（重点）** + linter / runner |

**フォールバック**: 簡易モード / 軽微変更 / `TeamCreate` 不可 / 非対話モード / ユーザー却下 → 観点別スキルのサブエージェント並列方式（既定のフォールバック動作）。

詳細な選定フロー・パターン定義は `skills/code-review/references/flow/team-selection.md` を参照。

### 対応言語・フレームワーク

差分から言語・FW を自動検出し（`references/language-detection.md`）、該当する観点プロファイルをレビューエージェントに適用する。

| 区分 | 対応 |
|------|------|
| 言語（8 種） | C#（.NET / .NET Framework）/ Python / JavaScript / TypeScript / HTML / CSS（Sass 含む）/ PHP / SQL |
| .NET 系 FW | ASP.NET Core（MVC / Web API / Minimal API）/ Entity Framework Core / Blazor（Server / WASM）/ ASP.NET WebForms |
| PHP 系 FW | Laravel / Symfony / WordPress |
| Python 系 FW | Flask / Django / FastAPI |
| JS/TS 系 FW | Express 5 / NestJS / React / Next.js / Vue 3 / Nuxt |
| ORM | Prisma / Entity Framework Core / SQLAlchemy / Eloquent |
| FE ツール | Vite / Tailwind CSS / Vitest / Playwright / Jest / Sass / Bootstrap |
| SQL 方言 | MySQL・MariaDB / SQL Server（T-SQL）/ PostgreSQL |
| テンプレートエンジン | Razor（.cshtml）/ Blade / Twig / Jinja2 / Liquid / DotLiquid |

観点プロファイル未収録の言語（Go / Rust / Ruby 等）は「未対応言語」として統合サマリに明示し、プロジェクト規約と汎用観点のみで評価する（推測規約での指摘はしない）。

### カスタムコマンド

| コマンド | 動作 |
|---------|------|
| `/code-review-standard [scope]` | 標準モード（最大 10 種エージェント動員・差分内容により一部省略）でレビュー |
| `/code-review-quick [scope]` | 簡易モード（impl / test / sec のみ）でレビュー |
| `/clear-worktree` | PR レビュー用 worktree の一覧表示・対話削除（引数なし） |

### 共有エージェント（13 種）

`agents/` 配下にプラグイン共有のエージェント定義を配置。観点別スキルから `subagent_type` で起動されるものと、Agent Teams パターンでメンバーとして利用されるものを併載する。

| 用途 | エージェント |
|------|-------------|
| 観点別スキル動員（10 種） | implementation-engineer / test-engineer / security-engineer / linter-static-analysis / test-runner / performance-reviewer / dependency-safety / architect / dba / web-designer |
| Agent Teams 専用（3 種） | legal-advisor（`security-compliance`）/ infrastructure-engineer（`security-compliance`）/ project-leader（`system-design`） |

> 観点別スキル動員エージェントのうち architect / implementation-engineer / security-engineer / test-engineer / dba は Agent Teams のメンバーとしても利用される。

## 追加機能と利用条件

両ホストとも別のプラグインは自動導入しません。[共通の実行条件](references/execution-context.md) に従います。

| 操作 | 必要な機能 | 利用できない場合 |
|---|---|---|
| GitHub・Azure DevOps の PR 操作 | 別途導入した `connector` と対象の認証済み接続。GitHub では必要な操作を接続で実行できれば `gh` は不要 | 取得・投稿・変更のうち利用できない操作は未実施。手元の差分を指定された場合はその範囲でレビュー |
| C#・TypeScript・JavaScript の型や参照の確認 | ホストの言語機能、接続済み LSP、同一版の型検査結果 | 静的読解を行い、型・参照の未確認範囲を報告 |
| .NET の非推奨 API・破壊的変更の照合 | Microsoft Learn 接続または許可された公式ページの取得。公開 API 名と公開バージョンのみ送信 | 静的読解に限定し、一次情報は未照合 |

必須の確認を実施できなかった場合は完了と判定しません。

> **採用しないプラグイン**: 外部AI/SaaS にコードを送信するもの（coderabbit / sonarqube / autofix-bot 等）はプロダクト情報保護のため不採用。

### 認証情報取得モデル（connector 委譲・U12）

PR API や外部 URL へのアクセスは `connector` に委譲し、現在のホストで対象と権限を検証します。

- PR 操作は connector に委譲し、利用者が対象のホストで認可した接続だけを使います。credentials-manager は任意です。
- 保存先の指定や認証情報の登録は本人が行います。旧保管先は指定された操作だけに使用し、別ホストの設定を探索・転記しません。
- 認証情報の **値そのもの**はユーザー出力・PR コメント・ログに出さず、レビュー対象コード内の機密パターンは伏字化します。

## 動的検証コマンドの追加方法

`linter-static-analysis` / `test-runner` / `dependency-safety` は対応する Bash 権限が許可されている場合のみ実コマンドを実行する。

| エージェント | 役割 | 追加すべき Bash 権限例 |
|------------|------|-----------------------|
| `linter-static-analysis` | ビルド・Linter | `Bash(dotnet *)` / `Bash(npm *)` / `Bash(eslint *)` / `Bash(prettier *)` / `Bash(tsc *)` / `Bash(pwsh *)` 等 |
| `test-runner` | ユニットテスト実行 | `Bash(dotnet *)` / `Bash(npm *)` / `Bash(jest *)` / `Bash(vitest *)` / `Bash(pytest *)` / `Bash(pwsh *)` 等 |
| `dependency-safety` | 脆弱性スキャン | `Bash(dotnet *)` / `Bash(npm *)` / `Bash(pip-audit *)` / `Bash(osv-scanner *)` / `Bash(trivy *)` 等 |

権限が **追加されていない場合** は SKIPPED として明示し、未確認事項に記載される（「未実施」を「問題なし」と書かない設計）。

利用側プロジェクトの `.claude/settings.json` または対応する観点別スキルの `SKILL.md` の `allowed-tools` に追加。

## ファイル構成

```
plugins/deep-code-review/
├── .codex-plugin/plugin.json                  # 共通の全スキルを公開
├── .claude-plugin/
│   └── plugin.json                            # Claude Code 用マニフェスト
├── LICENSE                                    # MIT License
├── README.md                                  # 本ファイル（人間向け・現行バージョンのみ記載）
├── agents/                                    # 共有エージェント定義（観点別スキル動員 10 種 + Agent Teams 用 3 種）
│   ├── architect.md                           # 観点別スキル / Agent Teams 共通
│   ├── dba.md                                 # 観点別スキル / Agent Teams 共通
│   ├── dependency-safety.md                   # 観点別スキル
│   ├── implementation-engineer.md             # 観点別スキル / Agent Teams 共通
│   ├── infrastructure-engineer.md             # Agent Teams（security-compliance）
│   ├── legal-advisor.md                       # Agent Teams（security-compliance）
│   ├── linter-static-analysis.md              # 観点別スキル
│   ├── performance-reviewer.md                # 観点別スキル
│   ├── project-leader.md                      # Agent Teams（system-design）
│   ├── security-engineer.md                   # 観点別スキル / Agent Teams 共通
│   ├── test-engineer.md                       # 観点別スキル / Agent Teams 共通
│   ├── test-runner.md                         # 観点別スキル
│   └── web-designer.md                        # 観点別スキル
├── commands/                                  # カスタムコマンド
│   ├── code-review-standard.md
│   ├── code-review-quick.md
│   └── clear-worktree.md                      # worktree 対話削除
├── references/                                # プラグイン共通 SSOT モジュール + 選定／集約規範
│   ├── execution-context.md                   # 両ホストでの作業と再開
│   ├── local-review.md                        # 共通のローカル差分と観点別結果の受け渡し
│   ├── CLAUDE.md                              # 読み込みガイド（AI 向け原則・ナビゲーション）
│   ├── README.md                              # 共通 references の人間向けインデックス
│   ├── universal-rules.md                     # Universal Rules U1-U16 索引（全スキル共通 SSOT・300行分割）
│   ├── universal-rules-environment.md         # └ U1-U6 環境/セッション系（詳細）
│   ├── universal-rules-process.md             # └ U7-U11 プロセス系（詳細）
│   ├── universal-rules-quality.md             # └ U12-U16 品質系（詳細）
│   ├── skill-rules-matrix.md                  # スキル横断ルール ID 体系
│   ├── agents.md                              # エージェント選定・プロンプト構成
│   ├── language-detection.md                  # 言語・FW 検出手順と観点プロファイル対応表
│   ├── conventions-resolution.md              # レビュー基準（規約）の 5 段階優先順位解決
│   ├── languages/                             # 言語別レビュー観点プロファイル（8 言語）
│   │   ├── CLAUDE.md                          # 読み込みガイド
│   │   ├── csharp.md / python.md / javascript.md / typescript.md
│   │   └── html.md / css.md / php.md / sql.md # sql.md は MySQL / SQL Server / PostgreSQL 方言対応
│   ├── frameworks/                            # FW 別レビュー観点プロファイル
│   │   ├── CLAUDE.md                          # 読み込みガイド
│   │   ├── dotnet.md                          # ASP.NET Core / EF Core / Blazor / WebForms
│   │   ├── php-web.md                         # Laravel / Symfony / WordPress
│   │   ├── python-web.md                      # Flask / Django / FastAPI
│   │   ├── node.md / react.md / vue.md        # Express・NestJS / React・Next.js / Vue 3・Nuxt
│   │   ├── frontend-tooling.md                # Vite / Tailwind / Vitest / Playwright / Jest / Sass / Bootstrap
│   │   └── orm.md                             # Prisma / EF Core / SQLAlchemy / Eloquent
│   ├── comment-resolution-judge.md            # 未解決コメントの解消判定規範
│   ├── comment-sanitization.md                # コメント本文サニタイズ索引（300行分割）
│   ├── comment-sanitization-patterns.md       # └ セクション1-4 サニタイズ対策・sed パターン（詳細）
│   ├── comment-sanitization-escaping.md       # └ セクション5-5.6 予約文字エスケープ・投稿前チェック（詳細）
│   ├── common-references.md                   # 観点別 5 スキルの共通参照インデックス
│   ├── command-common-behavior.md             # コマンド（quick/standard）の共通動作定義
│   ├── http-error-handling.md                 # HTTP ステータス分岐・REST API エラー処理
│   ├── roadmap.md                             # 機能計画・共通化昇格基準・リリース判定
│   ├── safe-external-fetch.md                 # SSRF 対策・外部 URL ホワイトリスト
│   ├── scope-out-policy.md                    # 別 PR 推奨禁止・PR 外への影響禁止
│   ├── severity-ranking.md                    # 重要度付与・重複統合・信頼度足切り
│   └── scripts/                               # 自動化スクリプト
│       ├── local-review.mjs                   # ローカル変更行と根拠の照合・簡易報告書
│       ├── fetch/
│       │   └── safe_fetch.sh                  # SSRF ガード付き外部 fetch（ホワイトリスト・内部 IP 拒否・IP ピン留め）
│       └── worktree/                          # PR レビュー時の worktree 管理
│           ├── setup.sh                       # worktree 作成・更新
│           ├── teardown.sh                    # worktree 削除
│           └── list.sh                        # worktree 一覧出力
└── skills/
    ├── local-review/                          # 両ホストで共通のローカル差分レビュー
    ├── code-review/                           # オーケストレーター
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/                        # オーケストレーター固有リファレンス（フォルダ分類済み）
    │       ├── CLAUDE.md                      # 読み込みガイド
    │       ├── flow/                          # 実行フロー（flow.md 索引 + flow-steps-early.md / flow-steps-review.md / flow-steps-output.md / mode-selection.md / scope-detection.md / team-selection.md 索引 + team-selection-patterns.md / team-selection-flow.md）
    │       ├── state/                         # 状態管理（state-management.md / inputs-management.md / code-trustworthiness.md）
    │       ├── output/                        # 出力フォーマット（output-format.md 索引 + output-format-details.md / output-verdict.md）
    │       ├── template/                      # テンプレート（output/review-summary.md 索引 + review-summary-body-1.md / review-summary-body-2.md / state/state-template.yaml）
    │       └── quality/                       # 達成チェック（checklist.md）
    ├── code-review-implementation/            # 実装品質観点
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/checklist.md
    ├── code-review-testing/                   # テスト観点
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/checklist.md
    ├── code-review-security/                  # セキュリティ観点
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/checklist.md
    ├── code-review-architecture/              # アーキテクチャ観点
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/checklist.md
    ├── code-review-frontend/                  # フロントエンド観点
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/checklist.md
    ├── code-review-spec-inference/            # 期待挙動推論
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/
    │       ├── checklist.md                   # ルール ID 達成チェック
    │       └── expected-behavior.md           # 期待挙動推論ルール
    ├── pr-review/                             # PR レビュー I/O アダプタ（GitHub / Azure DevOps クラウド・オンプレ TFS）
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── evals/                             # 動作例と期待結果
    │   └── references/
    │       ├── author-identity.md             # 自著判定の集約ルール
    │       ├── azure-devops.md                # Azure DevOps 共通エントリ
    │       ├── azure-devops-cloud.md          # クラウド Azure DevOps 用 REST API
    │       ├── azure-devops-common.md         # クラウド・オンプレ共通仕様
    │       ├── azure-devops-tfs-ntlm.md       # オンプレ TFS Server NTLM 認証
    │       ├── checklist.md                   # ルール ID 達成チェック（U/P 軸）
    │       ├── comment-posting.md             # インラインコメント投稿 索引（300行分割）
    │       ├── comment-posting-inline.md      # └ セクション7.0-7.4 インライン投稿（詳細）
    │       ├── comment-posting-summary.md     # └ セクション7.5-7.7 サマリースレッド投稿（詳細）
    │       ├── comment-status.md              # コメントステータス管理（インデックス）
    │       ├── comment-status-policy.md       # コメントステータス更新ポリシー
    │       ├── completion-checklist.md        # 完了前チェックリスト索引（A〜F グループ・300行分割）
    │       ├── completion-checklist-execution.md  # └ グループA-C 実施/投稿/順守（詳細）
    │       ├── completion-checklist-reporting.md   # └ グループD-F 報告/自動チェック/未通過対応（詳細）
    │       ├── credentials-precheck.md        # 認証情報の事前確認（Step 1.5）
    │       ├── flow-control.md                # 実行フロー制御（SKILL.md 200 行制約のため分離）
    │       ├── github.md                      # GitHub 用 REST API
    │       ├── local-checkout-review.md       # worktree 利用手順
    │       ├── pr-identifier-validation.md    # PR 識別子バリデーション
    │       ├── pre-post-validation.md         # 投稿前バリデーション 5 項目
    │       ├── re-review-flow.md              # 再レビューフロー（4 パターン分岐）
    │       ├── scope-out-acknowledgment.md    # Pattern D/E 索引（スコープ外了承・修正完了確認・300行分割）
    │       ├── scope-out-pattern-d.md         # └ Pattern D スコープ外了承（詳細）
    │       ├── scope-out-pattern-e.md         # └ Pattern E 修正完了確認・マッピング永続化（詳細）
    │       └── template/comment-templates.md  # コメントテンプレート（署名・インライン冒頭）
    └── env-setup/                             # 外部依存ツールの環境構築
        ├── SKILL.md
        ├── README.md
        ├── evals/                             # 動作例と期待結果
        └── references/
            ├── checklist.md
            └── tools-catalog.md
```

## カスタマイズ

### エージェントの追加

1. `agents/<new-agent>.md` に定義を追加
2. 該当する観点別スキルの `SKILL.md` の `allowed-tools` に `Agent(<new-agent>)` を追加
3. `references/agents.md` の選定ルールを更新
4. `references/severity-ranking.md` に評価語マッピングを追加

### 観点別スキルの追加

1. `skills/code-review-<新観点>/SKILL.md` を作成
2. `skills/code-review/SKILL.md` の委譲表に追加
3. `references/agents.md` を更新

### 外部依存プラグインの追加・削除

必要な機能、任意の導入手順、アクセス先と送信範囲、利用できない場合の挙動を共通手順と README に明記します。機能ごとの任意依存をプラグイン全体の必須依存に含めません。

### 新しい PR ホスト（GitLab / Bitbucket 等）への対応

1. `pr-review/SKILL.md` の対応ホスト表に追加
2. `pr-review/references/<host>.md` を新規作成
3. `env-setup` スキルに必要 CLI を追加

## 導入手順

<!-- generated:host -->

## 動作要件

<!-- generated:requirements -->

## ライセンス

[MIT License](LICENSE)

## スコープ外

- E2E / 結合 / ブラウザ / 性能テストの実行
- バグ修正の実装（指摘・推奨対応の提示にとどめる）
- リリース可否の最終決定（Verdict は技術観点。最終判断は人間）
- 認証情報の取得・保存（取得は `connector` に委譲。登録・保存は credentials-manager プラグイン経由または `gh auth login` / `az login` / PAT 設定でユーザー側が実施。deep-code-review 自身は認証情報を保存しない）
- 外部 AI / SaaS へのコード送信（プロダクト情報保護のため意図的に避ける設計）
