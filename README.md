# dmajima-claude-plugins

[Claude Code 用カタログ](.claude-plugin/marketplace.json) と [Codex 用カタログ](.agents/plugins/marketplace.json) は同じプラグインディレクトリを参照します。それぞれ独立して導入できます。

全13プラグインが両ホストで89スキルの定義を共有します。委譲専用の `code-review-spec-inference` は `code-review` または `pr-review` から利用します。操作名は [Claude Code の57コマンドと Codex の対応表](docs/commands.md)、作業の引き継ぎは [プラグインの役割と再開手順](docs/continuity.md) を参照してください。

[認証情報管理](plugins/credentials-manager/references/local-vault.md) は本人の端末での明示操作、[設計資料の受け渡し](plugins/design-bridge/references/local-design.md) はローカルファイルの版管理に対応します。既存の認証ストアを自動探索しません。外部の設計サービスと同期する場合は、[連携先と操作](plugins/design-bridge/references/connection.md)を確認します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。カタログごとに掲載済みのプラグインと導入コマンドを示します。

## Codex プラグイン一覧

このリポジトリ直下で `codex plugin marketplace add .` を実行し、下表から必要なものを選びます。使い方は [Markdown → HTML](plugins/convert-doc/README.md#codex-cli) と [プラグイン生成・検査](plugins/extension-toolkit/README.md#codex-cli) を参照してください。

| プラグイン | 説明 | バージョン | インストール |
|----------|------|----------|----------|
| `coding` | 規約確認、8言語の実装と設計 | 2.0.16 | `codex plugin add coding@dmajima-codex-plugins` |
| `connector` | 7サービスの取得と承認付き操作、レンダリング確認 | 3.2.15 | `codex plugin add connector@dmajima-codex-plugins` |
| `convert-doc` | Markdown から HTML・PDF・PowerPoint への変換、PowerPoint の取り込みとデザイン追加 | 5.3.2 | `codex plugin add convert-doc@dmajima-codex-plugins` |
| `credentials-manager` | 認証情報の有無の照会、本人による保管と更新、入力時の注意喚起 | 3.1.14 | `codex plugin add credentials-manager@dmajima-codex-plugins` |
| `deep-code-review` | コードと PR の観点別レビュー、指摘の確認と報告 | 2.3.1 | `codex plugin add deep-code-review@dmajima-codex-plugins` |
| `deep-test` | テスト分析・設計・環境準備・実行・証跡の確認と再テスト | 3.2.6 | `codex plugin add deep-test@dmajima-codex-plugins` |
| `design-bridge` | 画面設計書とモックの作成・版管理・明示した連携先との同期 | 0.4.28 | `codex plugin add design-bridge@dmajima-codex-plugins` |
| `extension-toolkit` | プラグイン・コマンド・スキル・エージェント・フックの作成、検査、公開支援 | 2.3.1 | `codex plugin add extension-toolkit@dmajima-codex-plugins` |
| `maintenance` | プラグイン更新、設定同期、作業フォルダの整理 | 1.2.15 | `codex plugin add maintenance@dmajima-codex-plugins` |
| `meeting-minutes` | 文字起こし・字幕または取得を許可された ailead 共有リンクから議事録を作成し、原文と突合して Markdown または Word に出力する | 2.0.27 | `codex plugin add meeting-minutes@dmajima-codex-plugins` |
| `project-harness` | `.agent` を正本とする案件仕様の作成、鮮度の確認、コード変更の文書反映と進捗管理 | 3.1.22 | `codex plugin add project-harness@dmajima-codex-plugins` |
| `session-usage` | セッション別の使用量分析と匿名 CSV 集計 | 3.1.10 | `codex plugin add session-usage@dmajima-codex-plugins` |
| `skill-router` | ローカル推薦・索引更新・キャッシュと自動推薦の管理 | 2.2.3 | `codex plugin add skill-router@dmajima-codex-plugins` |

## Claude Code プラグイン一覧

各プラグインの詳細は `plugins/{plugin-name}/README.md` を参照してください。

| プラグイン | 説明 | バージョン | インストール |
|----------|------|----------|----------|
| `coding` | 多言語対応の実装・設計ワークフロープラグイン（言語スキル8種+SSOT規約管理・自動検出・プロジェクト規約優先） | 2.0.16 | `/plugin install coding@dmajima-claude-plugins` |
| `connector` | 7サービスの取得と承認付き操作、レンダリング確認 | 3.2.15 | `/plugin install connector@dmajima-claude-plugins` |
| `convert-doc` | Markdown から HTML・PDF・PowerPoint への変換、PowerPoint の取り込みとデザイン追加 | 5.3.2 | `/plugin install convert-doc@dmajima-claude-plugins` |
| `credentials-manager` | 認証情報の有無の照会、本人による保管と更新、入力時の注意喚起 | 3.1.14 | `/plugin install credentials-manager@dmajima-claude-plugins` |
| `deep-code-review` | コードと PR の観点別レビュー、指摘の確認と報告 | 2.3.1 | `/plugin install deep-code-review@dmajima-claude-plugins` |
| `deep-test` | テスト分析・設計・環境準備・実行・証跡の確認と再テスト | 3.2.6 | `/plugin install deep-test@dmajima-claude-plugins` |
| `design-bridge` | 画面設計書とモックの作成・版管理・明示した連携先との同期 | 0.4.28 | `/plugin install design-bridge@dmajima-claude-plugins` |
| `extension-toolkit` | プラグイン・コマンド・スキル・エージェント・フックの作成、検査、公開支援 | 2.3.1 | `/plugin install extension-toolkit@dmajima-claude-plugins` |
| `maintenance` | プラグイン更新、設定同期、作業フォルダの整理 | 1.2.15 | `/plugin install maintenance@dmajima-claude-plugins` |
| `meeting-minutes` | 文字起こし・字幕または取得を許可された ailead 共有リンクから議事録を作成し、原文と突合して Markdown または Word に出力する | 2.0.27 | `/plugin install meeting-minutes@dmajima-claude-plugins` |
| `project-harness` | `.agent` を正本とする案件仕様の作成、鮮度の確認、コード変更の文書反映と進捗管理 | 3.1.22 | `/plugin install project-harness@dmajima-claude-plugins` |
| `session-usage` | セッション別の使用量分析と匿名 CSV 集計 | 3.1.10 | `/plugin install session-usage@dmajima-claude-plugins` |
| `skill-router` | ローカル推薦・索引更新・キャッシュと自動推薦の管理 | 2.2.3 | `/plugin install skill-router@dmajima-claude-plugins` |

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
git tag --list          # 使用するタグが存在することを確認
git checkout <tag-or-commit-sha>   # 実在するタグか対象コミットを指定
# または: git checkout main   # 最新版を追従（上流変更を取り込みます）
```

企業内・オフライン環境では、`main` 追従よりも検証済みリリースタグ + 自動更新無効化（後述）の組み合わせが安全です。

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

ローカル複製を使う場合は `"source": { "source": "directory", "path": "<複製先の絶対パス>" }` を指定し、複製先の更新を別途行います。[Claude Code の設定形式](https://code.claude.com/docs/en/plugins/marketplace-reference)も確認してください。

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

## 機能別の依存関係

両ホストとも各プラグインを単独で導入できます。外部マーケットプレイスの登録や他プラグインの自動導入は不要です。既存の設定や導入済みの拡張を削除する必要はありません。

| 作業 | 利用する機能 | 利用できない場合 |
|---|---|---|
| 拡張の作成・検査 | `extension-toolkit` の同梱テンプレートと共通の検査手順 | 利用者が指定した外部の参考実装がなければ未参照と記録し、可能な処理を続行 |
| ローカル差分のレビュー | `deep-code-review`。型情報は同じ版のホスト機能・言語サーバー・検査結果を利用。一次資料は対象版を照合 | 静的読解の範囲を明示し、型解決や一次資料との未照合を記録 |
| PR の取得・反映 | `connector` と対象の認証済み接続。GitHub では操作に必要な機能が不足し、本人が選択した場合のみ `gh` を使用 | ローカルで確認できる範囲を報告。権限不足や応答不明時は別経路で再送しない |
| 認証付きの結合テスト | `deep-test` と本人が用意したテスト専用の接続。`credentials-manager` は任意の登録状況確認用 | その操作を未実施と記録し、判定に必須ならテストを合格にしない |
| 議事録の作成 | `meeting-minutes`。ailead 取得時は `connector` または許可された同等の取得手段を確認 | 提供された文字起こしがあれば対象を確認しローカルで処理 |

連携を使う場合の `connector` の導入先は、Claude Code では `/plugin install connector@dmajima-claude-plugins`、Codex では `codex plugin add connector@dmajima-codex-plugins` です。ホスト間で引き継ぐのは同じ作業 ID の進捗と成果物です。接続と実行権限を再開先で確認し、必須の照合ができない場合は完了扱いにしません。

## プラグイン追加手順（メンテナ向け）

[検証手順と対象範囲](docs/verification.md) と [業務処理の比較試験](tests/business/README.md) に、両 CLI への隔離導入、成果物の比較、未計測項目の読み方をまとめています。

1. [共通の生成手順](plugins/extension-toolkit/references/native.md) で作成先とホストを指定します。新規の既定は両対応です。既存プラグインの対応ホストは維持します。
2. 各ホストで導入・起動・成果物を検証し、登録するホストを明示して `register` を使います。既掲載の版だけを更新するときは `sync-readme` を使います。
3. `check.mjs` に変更前のコミットを渡し、カタログ、版と本 README を照合します。関連する差分を同じコミットにまとめます。push と公開は個別に承認を得て行います。

## 構成

```text
dmajima-claude-plugins/
├── .agents/plugins/marketplace.json  # Codex 用カタログ
├── .claude-plugin/marketplace.json   # Claude Code 用カタログ
├── .github/workflows/      # 自動検査と手動の CLI 試験
├── docs/                   # コマンド対応表、引き継ぎと検証手順
├── tests/                  # 回帰試験
│   └── fixtures/harness/   # サンプル案件のハーネス
├── .gitignore              # このリポジトリではルートの .agent/ を除外
├── LICENSE
├── README.md               # このファイル（マーケットプレイス README）
└── plugins/                # プラグイン格納先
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
