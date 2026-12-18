# dmajima-claude-plugins

dmajima 個人用 Claude Code プラグインマーケットプレイス。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code が動作中に参照することはありません。マーケットプレイス本体の定義は `.claude-plugin/marketplace.json` にあります。

## プラグイン一覧

各プラグインの詳細は `plugins/{plugin-name}/README.md` を参照してください。

| プラグイン | 説明 | バージョン | インストール |
|----------|------|----------|----------|
| `anaguma` | 自分・自社と、書面の承諾がある顧客の資産を防御的にセキュリティ診断（第三者・報奨金制度は対象外。deep-code-review・deep-test とは別） | 0.1.0 | `/plugin install anaguma@dmajima-claude-plugins` |
| `coding` | 多言語対応の実装・設計ワークフロープラグイン（言語スキル8種+SSOT規約管理・自動検出・プロジェクト規約優先） | 1.0.1 | `/plugin install coding@dmajima-claude-plugins` |
| `connector` | 7サービス対応の外部連携プラグイン（安全ゲート・レンダリングチェック・承認付き） | 2.5.1 | `/plugin install connector@dmajima-claude-plugins` |
| `convert-doc` | Markdown と HTML / PDF / PPTX を相互変換するドキュメント変換プラグイン（PPTX 取り込み・デザイン追加対応） | 5.0.0 | `/plugin install convert-doc@dmajima-claude-plugins` |
| `credentials-manager` | 認証情報の参照(reader)/管理(manager)/対話UI(/manage)を分離した責務特化型セキュリティプラグイン | 2.3.0 | `/plugin install credentials-manager@dmajima-claude-plugins` |
| `deep-code-review` | 観点別マルチエージェントでコード変更・PR をレビュー（Anthropic 公式 code-review とは別）。Azure DevOps/オンプレTFS・GitHub PR 対応、8言語+主要FW・信頼度スコアで統合サマリと判定を返す | 1.1.0 | `/plugin install deep-code-review@dmajima-claude-plugins` |
| `deep-test` | テスト設計→環境構築→実施→報告→再テストを支援。8レベル・Playwright実動作・手動/探索的・YAML実績管理。コードレビュー（deep-code-review）の差分テストとは別 | 2.0.0 | `/plugin install deep-test@dmajima-claude-plugins` |
| `design-bridge` | Markdown 画面設計書とモック HTML を claude.ai/design へ同期し未反映を Stop フックで防止 | 0.2.1 | `/plugin install design-bridge@dmajima-claude-plugins` |
| `extension-toolkit` | Claude Code 拡張要素（プラグイン/スキル/コマンド/エージェント/フック）の作成・レビュー・公開を統括支援 | 1.12.2 | `/plugin install extension-toolkit@dmajima-claude-plugins` |
| `maintenance` | Claude Code 環境のメンテナンス統合プラグイン（プラグイン一括更新 / 古い作業フォルダ整理 / Git 経由設定同期） | 1.0.0 | `/plugin install maintenance@dmajima-claude-plugins` |
| `meeting-minutes` | 会議の文字起こし・録画データから構造化議事録を作成し Markdown / docx 出力 | 1.3.0 | `/plugin install meeting-minutes@dmajima-claude-plugins` |
| `project-harness` | .claude ハーネス（仕様・設計・検証環境の文書体系）の構築と開発変更の同期を担う環境整備プラグイン。要件定義からの仕様先行作成にも対応 | 2.0.0 | `/plugin install project-harness@dmajima-claude-plugins` |
| `session-usage` | セッションのトークン消費量をJSONLから集計し、AskUserQuestion対話メニューで操作する診断プラグイン | 2.0.0 | `/plugin install session-usage@dmajima-claude-plugins` |
| `skill-router` | プロンプト送信時に available-skills を自動スコアリングし、フック注入で適合スキルを推奨。完全ローカルの埋め込み意味判定をオプトインで搭載（既定無効・外部送信なし） | 1.0.1 | `/plugin install skill-router@dmajima-claude-plugins` |

## マーケットプレイスの追加方法

利用者環境に応じて以下のいずれかでマーケットプレイスを Claude Code に登録します。

### A. リモート URL 経由で追加（推奨）

公開リポジトリへのアクセスがある環境向け。

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
```

### B. ローカル複製で追加（オフライン・企業内環境向け）

公開リポジトリにアクセスできない環境では、リポジトリをローカルに複製してから登録します。

```bash
# 1. リポジトリを複製
git clone https://github.com/dmajima/claude-plugins <local-path>

# 2. リリースタグ（推奨）またはブランチに切替
cd <local-path>
git checkout v{x.y.z}   # 推奨: 特定リリースタグを指定（最新タグは plugins/extension-toolkit/.claude-plugin/plugin.json の version、または `git tag --sort=-v:refname | head -1` を参照）
# 厳密な再現性が必要な場合はコミット SHA を直接指定: git checkout <commit-sha>
# または: git checkout main   # 最新版を追従（上流変更を取り込みます）
```

企業内・オフライン環境では、`main` 追従よりも検証済みリリースタグ + 自動更新無効化（後述）の組み合わせが安全です。

`v{x.y.z}` はリポジトリ全体のリリースタグです。プラグインによっては、プラグインごとのタグ（`<プラグイン名>--v<版>`。ハイフンは 2 つ。Claude Code の `claude plugin tag` が作る形。例: `anaguma--v0.1.0`）を付けます。そのプラグインの公開した版に固定するときは、プラグインごとのタグを checkout してください（タグの有無と使い方は各プラグインの README）。

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add <local-path>
```

両方式とも、登録後は `/plugin install {plugin-name}@dmajima-claude-plugins` で個別プラグインをインストールできます。

## 自動更新の有効化（推奨）

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、Claude Code セッション起動時にマーケットプレイス + インストール済みプラグインが自動更新されます。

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

ローカル複製で登録した場合は `source` を `{ "source": "directory", "path": "<local-path>" }` の形に置換してください（環境に応じた設定は Claude Code のドキュメントを参照）。Windows のパスは、JSON の中では `\` を 2 つ重ねるか `/` で書きます。

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

## 依存マーケットプレイス

`marketplace.json` で `allowCrossMarketplaceDependenciesOn: ["anthropic-agent-skills", "claude-plugins-official"]` を宣言しています。これにより本マーケットプレイス内のプラグインが以下のマーケットプレイスのプラグインを `dependencies` として宣言可能です。

| 依存マーケットプレイス | 用途 | 利用プラグイン | 個別追加（自動解決不可時） |
|------------------|-----|------------|----------------------|
| `anthropic-agent-skills` | スキル雛形・ドキュメント生成系の参考実装 | `extension-toolkit`（`example-skills` / `document-skills` を依存宣言） | `/plugin marketplace add https://github.com/anthropics/skills` |
| `claude-plugins-official` | GitHub MCP / C#・TS LSP / Microsoft Docs 連携 | `deep-code-review`（`github` / `csharp-lsp` / `typescript-lsp` / `microsoft-docs` を依存宣言） | `/plugin marketplace add anthropics/claude-plugins-official` |

依存マーケットプレイスは `allowCrossMarketplaceDependenciesOn` で許可されていても、**利用者が `/plugin marketplace add` 済みでなければ Claude Code 公式仕様により依存は未解決のまま放置されます**（自動マーケ追加機構なし）。詳細は ADR-028（[`plugins/extension-toolkit/references/architecture/decisions-021-033.md`](plugins/extension-toolkit/references/architecture/decisions-021-033.md)）参照。

### 依存マーケットプレイスの自動更新有効化（推奨）

依存マーケットプレイスの `extraKnownMarketplaces` 登録（`autoUpdate: true`）も併せて行うと、依存先プラグインもセッション起動時に自動更新されます。本マーケットプレイス自身の登録（前述「自動更新の有効化」節）と並べて記述します。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    },
    "anthropic-agent-skills": {
      "source": { "source": "github", "repo": "anthropics/skills" },
      "autoUpdate": true
    }
  }
}
```

## プラグイン追加手順（メンテナ向け）

1. `plugins/{plugin-name}/` ディレクトリを作成し、プラグインを配置する（`plugin-toolkit` を利用推奨）
2. `.claude-plugin/marketplace.json` の `plugins[]` にエントリを追加する（`marketplace-toolkit` を利用推奨）
3. **本 README のプラグイン一覧テーブルを同一コミットで更新する**（ADR-019 準拠、`marketplace-toolkit` で自動同期可能）
4. コミット・push して反映する

更新時も同様に、`marketplace.json` の編集と本 README のテーブル更新を **同一コミットで行う** ことを必須とします（ADR-019）。

## 構成

```text
dmajima-claude-plugins/
├── .claude-plugin/
│   └── marketplace.json    # マーケットプレイス定義（プラグイン一覧の正典）
├── README.md               # このファイル（マーケットプレイス README）
└── plugins/                # プラグイン格納先
    ├── anaguma/
    ├── coding/
    ├── connector/
    ├── convert-doc/
    ├── credentials-manager/
    ├── deep-code-review/
    ├── deep-test/
    ├── design-bridge/
    ├── extension-toolkit/
    ├── maintenance/
    ├── meeting-minutes/
    ├── project-harness/
    ├── session-usage/
    └── skill-router/
```

## ライセンス・連絡先

| 項目 | 内容 |
|-----|-----|
| メンテナ | `dmajima` |
| リポジトリ | https://github.com/dmajima/claude-plugins |
