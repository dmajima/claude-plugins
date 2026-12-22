# project-harness

対象プロジェクトに AI エージェントの足場となる `.agent` ハーネス（`project.md` + `references/` 配下の仕様・設計・検証環境ドキュメント体系）を初期構築し、開発・修正で生じたコード変更を随時ドキュメントへ同期する環境整備プラグイン。プログラム実態がない状態からの要件定義・仕様先行作成（spec-first）にも対応する。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

Claude Code と Codex で共通して Node.js 22 以上と Git が必要です。

## Codex CLI

このリポジトリのルートで実行します。

```sh
codex plugin marketplace add .
codex plugin add project-harness@dmajima-codex-plugins
```

作成先で新しいセッションを開き、`$project-harness:harness-project` に「共通索引の作成をプレビュー」「同期の鮮度を確認」「同じ Git 作業ツリーで作業 ID `20261219_01_docs` を再開」と依頼します。Claude Code でも `/project-harness:harness-project` から[同じ手順](references/project.md)を使えます。新しい骨格と進捗管理、明示的な検査に対応します。既存コードの調査は `harness-init`、仕様先行は `harness-define`、コードの差分を文書に反映するには `harness-update` を使います。Codex の `$project-harness:harness-update` と Claude Code の `/project-harness:harness-update` は同じ手順を読みます。両ホストとも SessionStart の鮮度通知を提供します。Codex はフックの信頼状態を確認してください。

どちらのホストでも旧配置の診断を明示的に依頼された場合のみ、[移行候補の確認手順](references/legacy-preview.md)で指定した旧ハーネスやタスクを読み取ります。移行や削除は実施せず、基準 SHA と閾値を維持してください。自動探索は行いません。

## Claude Code の提供機能

| 機能 | 種別 | 説明 |
|-----|------|------|
| `harness-project` | 共通スキル | ハーネスの骨格作成、鮮度検査、作業進捗の記録・再開 |
| `harness-init` | スキル | プロジェクトを解析（サブエージェント並列調査）して `.agent` ハーネスを初期構築し、`.sync-state.json` を初期化 |
| `harness-define` | スキル | プログラム実態がない状態で、対話・提供資料から要件定義書・仕様設計書（`status: draft` / `agreed`）とハーネス骨格を作成（spec-first） |
| `harness-update` | スキル | 最終同期コミットと HEAD の差分から影響ドキュメントを特定し、記載・索引・同期状態を最新化。spec-first で作成した仕様への実装の紐付け（実装追随）も担う（`--full` で全量監査） |
| `/project-harness:init` | コマンド | `harness-init` への薄いラッパー |
| `/project-harness:define` | コマンド | `harness-define` への薄いラッパー |
| `/project-harness:update` | コマンド | `harness-update` への薄いラッパー |
| 鮮度検知フック | フック（SessionStart） | 最終同期からの乖離コミット数が閾値（既定 10。spec-first 構築時は 30）に達したとき `/project-harness:update` の実行を推奨通知 |
| ハーネス検証スクリプト | スクリプト | 索引一致・frontmatter・行数・プレースホルダ・秘匿値・到達性・`status` 妥当値を機械検証（各スキルの検証フェーズが実行） |

## 構築されるハーネス構成

対象プロジェクトに以下が生成されます（詳細仕様は `references/structure-spec.md`）:

```text
<target-repo>/
├── AGENTS.md                      # Codex の入口（選択時）
├── CLAUDE.md                      # ハーネス入口（@.agent/project.md の import。既存があれば追記）
└── .agent/
    ├── project.md                  # プロジェクト概要・技術スタック（常時読込・100 行以内）
    └── references/
        ├── README.md              # ドキュメント索引・整理ルール
        ├── .sync-state.json       # 同期状態（仕様バージョン・最終同期コミット・閾値）
        ├── requirements/          # 要件定義書（任意。spec-first 運用時に harness-define が生成）
        ├── specs/                 # 仕様設計書（画面遷移・画面構成・業務ルール・アプリ動作）
        ├── system-designs/        # 詳細設計書（specs 対応・実装で詳細化すべき設計情報）
        ├── flows/                 # 画面位置・アクセス手順
        ├── environments/          # ビルド・テスト・起動・検証コマンド（検証ハーネス）
        ├── conventions/           # コーディング規約・命名・配置・コミット/PR 規約
        ├── architecture/          # システム構成・モジュール依存・データモデル
        ├── decisions/             # ADR（設計判断記録）
        └── glossary.md            # ドメイン用語集
```

各ドキュメントは frontmatter の `sources`（対応ソースパスのグロブ）を持ち、`harness-update` が git 差分と照合して影響ドキュメントだけを更新します。spec-first で作成した未実装の仕様は `status: draft` / `agreed` と `sources: []` を持ち、実装が始まると `harness-update` が実装パスの紐付け（実装追随）を提案します。大規模・モノレポではパッケージ単位のサブ名前空間（`specs/<package>/<feature>.md`）を適用できます。

## Claude Code の導入手順

### 前提

- Claude Code または Codex がインストール済み
- 依存プラグインなし

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install project-harness@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

公開マーケットプレイスにアクセスできない環境では、リポジトリをローカルに複製してから登録します。

```bash
# 1. リポジトリを複製
git clone https://github.com/dmajima/claude-plugins.git <local-path>

# 2. ブランチ・タグを切り替える場合
cd <local-path>
git checkout main
```

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add <local-path>

# 4. プラグインをインストール
/plugin install project-harness@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時にマーケットプレイス + インストール済みプラグインが自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": {
        "source": "github",
        "repo": "dmajima/claude-plugins"
      },
      "autoUpdate": true
    }
  }
}
```

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

### D. 依存関係のインストール

依存プラグインはありません。

**外部ツール依存（利用者環境に必要なもの）**

| ツール | 用途 |
|-------|------|
| Node.js 22 以上 | 両ホストのハーネス作成・進捗管理・検証・鮮度通知に必須 |
| git 2.30+ | 同期基準にコミット SHA を使用するため必須 |
| bash | SessionStart フックと検証スクリプトの実行に必要（Windows は Git Bash 同梱のもので可） |

### 動作確認

インストール後に Claude Code を再起動し、`/project-harness:` まで入力して `init` / `define` / `update` が補完候補に表示されることを確認します。

## 使い方

### 初期構築

対象プロジェクト（git リポジトリ）で実行します:

```text
/project-harness:init
```

別のリポジトリを対象にする場合はパスを渡します（**独立した git リポジトリのルート** を指定してください。既存リポジトリのサブフォルダは対象外です）:

```text
/project-harness:init ../another-repo
```

大規模プロジェクトでは並列調査とドキュメント生成に数分かかる場合があります。

1. 既存資産（ルート CLAUDE.md・README・docs/）の取り込み方針を確認
2. サブエージェントがプロジェクトを並列調査（技術スタック / 機能・画面 / アーキテクチャ / 規約・用語）
3. 生成範囲（全機能 / 主要機能のみ / 個別選択）を選択
4. `environments/` に記載する検証コマンドの実行可否を確認（対象リポジトリのコード実行を伴うため）
5. ハーネス一式が生成され、検証スクリプトが実行され、`.sync-state.json` が初期化される

### 要件定義・仕様の先行作成（spec-first）

コードが存在しない（またはこれから作る）プロジェクトでは、解析ベースの `init` の代わりに対話ベースの `define` を使います:

```text
/project-harness:define
```

1. git 未初期化なら `git init` の実施可否を確認（コミット 0 件でも実行可能）
2. 提供資料（要件メモ・議事録等）があれば取り込み方針を確認（原本は変更されない）
3. 対話で要件をヒアリング（目的 → 機能一覧 → 画面・フロー → ルール・用語 → 非機能・制約）
4. `requirements/` + `specs/` 等の仕様先行ドキュメント（`status: draft`）とハーネス骨格が生成される
5. 合意確認で承認したドキュメントが `status: agreed` になる
6. コミット 0 件の場合、`.agent/` 配下の初回コミット（承認制）で同期基準が確立される

実装が始まったら `/project-harness:update` を実行すると、未実装仕様と実装ファイルの対応が照合され、`sources` の紐付けと `status: implemented` への昇格が提案されます（実装追随）。以後は通常の同期サイクルに合流します。構築済みハーネスがあるプロジェクトでも、未実装機能の仕様を先行作成する用途で `define` を使えます。

### 開発変更の同期

```text
/project-harness:update
```

最終同期コミット以降の変更が反映計画（更新 / ソース移動 / 新規 / 整理候補）として提示され、承認した対象がドキュメントへ反映されます。

用語集・規約など対応ソースを持たないドキュメントも含めて棚卸しする場合は全量監査モードを使います:

```text
/project-harness:update --full
```

同期を忘れて開発が進んだ場合は、SessionStart フックがセッション開始時に乖離を検知して update 実行を推奨します（閾値は対象プロジェクトの `.sync-state.json` の `threshold_commits` で調整可能。通知を止めたい場合は十分大きい値を設定します）。

### 自然言語

| 発話例 | 起動 |
|-------|-----|
| 「プロジェクトの Claude 環境を整備して」「仕様・設計ドキュメント体系を作って」 | `harness-init` |
| 「要件定義から始めたい」「実装前に仕様を作って」「新機能の仕様を先行作成して」 | `harness-define` |
| 「ハーネスを更新して」「変更をドキュメントに反映して」「実装を仕様に紐付けて」 | `harness-update` |

### 他機能との関係

| 対象 | 関係 |
|------|------|
| Claude Code 組み込みの `/init` | 別機能です。組み込み `/init` はリポジトリルートの `CLAUDE.md` を生成します。`/project-harness:init` は `.agent/` 配下のドキュメント体系を構築し、ルート `CLAUDE.md` には `@.agent/project.md` の import 行を追記して入口をつなぎます（既存記述は削除しません） |
| `/maintenance:update`（maintenance プラグイン） | 無関係です。あちらはプラグイン自体の更新、`/project-harness:update` は対象プロジェクトのドキュメント同期です |
| `coding` プラグイン | `.agent/references/conventions/README.md` に規約文書への参照を登録して、両ホストから読めるようにします。 |

## ファイル構成

```text
plugins/project-harness/
├── .codex-plugin/plugin.json
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── LICENSE
├── commands/
│   ├── init.md                     # /project-harness:init
│   ├── define.md                   # /project-harness:define
│   └── update.md                   # /project-harness:update
├── adapters/
│   ├── claude-code.json                  # Claude Code の SessionStart
│   └── codex.json                        # Codex の SessionStart
├── references/
│   ├── README.md                   # references/ の人間向けインデックス
│   ├── CLAUDE.md                   # エージェント向け原則・ナビゲーション
│   ├── structure-spec.md           # ハーネス構成仕様（SSOT）
│   ├── authoring-spec.md           # 作成・検証の共通規則（SSOT）
│   ├── sync-spec.md                # 同期仕様（SSOT）
│   ├── project.md                  # 共通の操作手順
│   ├── scripts/
│   │   ├── harness.mjs
│   │   ├── work.mjs
│   │   ├── CLAUDE.md
│   │   ├── hooks/
│   │   │   ├── codex_freshness.sh  # Codex 用の通知の入口
│   │   │   ├── freshness_check.sh  # 鮮度検知スクリプト
│   │   │   └── read-state.mjs      # 通知用の同期基準と閾値の検査
│   │   └── validate/
│   │       └── validate_harness.sh # ハーネス健全性の検証スクリプト
│   └── templates/                  # 対象プロジェクトへ配るドキュメント雛形 12 種
│       └── CLAUDE.md
└── skills/
    ├── harness-project/            # 共通の入口
    ├── harness-init/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── references/             # procedures.md / agents.md
    │   └── evals/                  # 動作例と期待結果
    ├── harness-define/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── references/             # procedures.md / agents.md
    │   └── evals/                  # 動作例と期待結果
    └── harness-update/
        ├── SKILL.md
        ├── README.md
        ├── references/             # procedures.md / agents.md
        └── evals/                  # 動作例と期待結果
```

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|--------------|---------|
| ハーネスのフォルダ構成・frontmatter と sources 記法・`status` ライフサイクル・骨格生成順序・モノレポ適用 | `references/structure-spec.md`（SSOT。追加時の更新対象は節 9.1） |
| 記載の原則（根拠種別）・秘匿情報の扱い・検証項目 | `references/authoring-spec.md`（SSOT） |
| 同期の仕組み（state スキーマ・検出フロー・実装追随・フック挙動） | `references/sync-spec.md`（SSOT） |
| 生成ドキュメントの雛形 | `references/templates/` 配下 |
| 鮮度通知の閾値（プロジェクトごと） | 対象プロジェクトの `.agent/references/.sync-state.json` の `threshold_commits` |
| フックの動作診断 | 環境変数 `PROJECT_HARNESS_DEBUG` を設定して起動すると、判定経路が stderr に出力されます |

## ライセンス

[MIT License](LICENSE) の下で配布されています。
