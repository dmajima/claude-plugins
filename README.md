# dmajima-claude-plugins

[Claude Code 用カタログ](.claude-plugin/marketplace.json) と [Codex 用カタログ](.agents/plugins/marketplace.json) は同じプラグインディレクトリを参照します。それぞれ独立して導入できます。

全14プラグインが両ホストで96スキルの定義を共有します。委譲専用の `code-review-spec-inference` は `code-review` または `pr-review` から利用します。anaguma の 8 スキルは内部用で、Claude Code ではコマンド（`/anaguma:audit` など）から起動します。0.1.x の Codex では開始の時に止まります（0.2.0 で対応する予定）。操作名は [Claude Code の56コマンドと Codex の対応表](docs/commands.md)、作業の引き継ぎは [プラグインの役割と再開手順](docs/continuity.md) を参照してください。

[認証情報管理](plugins/credentials-manager/references/local-vault.md) は本人の端末での明示操作、[設計資料の受け渡し](plugins/project-harness/references/local-design.md) はローカルファイルの版管理に対応します。既存の認証ストアを自動探索しません。外部の設計サービスへの送信と取得の機能はありません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。カタログごとに掲載済みのプラグインと導入コマンドを示します。

## プラグイン一覧

最初に [マーケットプレイスを登録](#マーケットプレイスの追加方法) し、必要なプラグインだけを選びます。Codex のコマンドはターミナルで、Claude Code のコマンドはセッション内で実行してください。説明とバージョンは両ホストで共通です。備考から各プラグインの使い方を確認できます。

| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |
|---|---|---|---|---|---|
| `anaguma` | 自分・自社と書面承諾のある顧客のコード・依存・設定を防御的に診断し、報告書と修正後の再確認を出す（第三者・報奨金制度は対象外。差分レビューと動作試験はしない） | 0.1.1 | `codex plugin add anaguma@dmajima-codex-plugins` | `/plugin install anaguma@dmajima-claude-plugins` | [対象と承諾](plugins/anaguma/README.md)。Codex の 0.1.x は開始の時に止まる（0.2.0 で対応する予定） |
| `coding` | プロジェクト規約の検出と8言語の設計・実装 | 2.0.16 | `codex plugin add coding@dmajima-codex-plugins` | `/plugin install coding@dmajima-claude-plugins` | [規約の優先順](plugins/coding/README.md) |
| `connector` | 7サービスの情報取得・承認付き操作と表示確認 | 3.2.17 | `codex plugin add connector@dmajima-codex-plugins` | `/plugin install connector@dmajima-claude-plugins` | [連携先と権限](plugins/connector/README.md) |
| `convert-doc` | MarkdownとPowerPointの相互変換、HTML・PDF出力、デザイン追加 | 5.3.2 | `codex plugin add convert-doc@dmajima-codex-plugins` | `/plugin install convert-doc@dmajima-claude-plugins` | [必要なソフト](plugins/convert-doc/README.md) |
| `credentials-manager` | 認証情報の保管・更新・有無の確認と入力時の注意喚起 | 3.1.14 | `codex plugin add credentials-manager@dmajima-codex-plugins` | `/plugin install credentials-manager@dmajima-claude-plugins` | [本人による操作](plugins/credentials-manager/README.md) |
| `deep-code-review` | コードとPRの観点別レビュー、指摘の確認と報告 | 2.3.1 | `codex plugin add deep-code-review@dmajima-codex-plugins` | `/plugin install deep-code-review@dmajima-claude-plugins` | [レビューの選び方](plugins/deep-code-review/README.md) |
| `deep-test` | テスト設計、環境準備、実行、証跡の確認と再テスト | 3.2.6 | `codex plugin add deep-test@dmajima-codex-plugins` | `/plugin install deep-test@dmajima-claude-plugins` | [テストの進め方](plugins/deep-test/README.md) |
| `extension-toolkit` | プラグインやスキル、コマンド、エージェント、フックの作成・検査・公開支援 | 2.5.2 | `codex plugin add extension-toolkit@dmajima-codex-plugins` | `/plugin install extension-toolkit@dmajima-claude-plugins` | [配布物の管理](plugins/extension-toolkit/README.md) |
| `investigation` | 仕様・原因・影響範囲・技術の調査と再検証を行い、必要なら引用と確度で裏付ける調査専用プラグイン | 0.9.66 | `codex plugin add investigation@dmajima-codex-plugins` | `/plugin install investigation@dmajima-claude-plugins` | [深さと確度の読み方](plugins/investigation/README.md) |
| `maintenance` | プラグイン更新、設定同期、作業フォルダの整理 | 1.2.15 | `codex plugin add maintenance@dmajima-codex-plugins` | `/plugin install maintenance@dmajima-claude-plugins` | [対象と実行条件](plugins/maintenance/README.md) |
| `meeting-minutes` | 文字起こし・字幕・aileadからの議事録作成、原文との照合、Markdown・Word出力 | 2.0.27 | `codex plugin add meeting-minutes@dmajima-codex-plugins` | `/plugin install meeting-minutes@dmajima-claude-plugins` | [入力形式と出力](plugins/meeting-minutes/README.md) |
| `project-harness` | 利用先の案件仕様と画面設計（設計書・モック・画像）の作成、変更の反映、鮮度確認と進捗管理 | 4.5.3 | `codex plugin add project-harness@dmajima-codex-plugins` | `/plugin install project-harness@dmajima-claude-plugins` | [案件の初期設定](plugins/project-harness/README.md)・[design-bridge からの移行](plugins/project-harness/README.md#design-bridge-からの移行) |
| `session-usage` | セッション別の使用量分析と匿名CSVの集計 | 3.1.10 | `codex plugin add session-usage@dmajima-codex-plugins` | `/plugin install session-usage@dmajima-claude-plugins` | [集計の範囲](plugins/session-usage/README.md) |
| `skill-router` | 用途に応じたスキル推薦、索引・キャッシュ・自動推薦の管理 | 2.2.3 | `codex plugin add skill-router@dmajima-codex-plugins` | `/plugin install skill-router@dmajima-claude-plugins` | [手動と自動の推薦](plugins/skill-router/README.md) |

## design-bridge を使っていた場合

独立版の `design-bridge` は廃止し、3 つのスキルを同じ短い名前で `project-harness` に移しました。`project-harness` だけを導入すれば、ハーネスの管理と画面設計の両方を使えます。

| 旧名 | 新名 |
|---|---|
| `design-bridge:local-design` | `project-harness:local-design` |
| `design-bridge:bridge-mock` | `project-harness:bridge-mock` |
| `design-bridge:mock-capture` | `project-harness:mock-capture` |

新名が起動できることを確かめてから、旧版を無効にするか取り除いてください。保存した版と撮影環境は、そのまま使えます。手順と元に戻す方法は [project-harness の README](plugins/project-harness/README.md#design-bridge-からの移行) を参照してください。

## マーケットプレイスの追加方法

### Codex CLI

このリポジトリをローカルに複製し、リポジトリ直下で `codex plugin marketplace add .` を実行します。導入後の例は [Markdown → HTML](plugins/convert-doc/README.md#codex-cli) と [プラグイン生成・検査](plugins/extension-toolkit/README.md#codex-cli) を参照してください。

### Claude Code

次のいずれかでマーケットプレイスを登録します。

#### A. リモート URL 経由で追加（推奨）

公開リポジトリへのアクセスがある環境向け。

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
```

#### B. ローカル複製で追加（オフライン・企業内環境向け）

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

`v{x.y.z}` はリポジトリ全体のリリースタグです。プラグインによっては、プラグインごとのタグ（`<プラグイン名>--v<版>`。ハイフンは 2 つ。Claude Code の `claude plugin tag` が作る形。例: `anaguma--v0.1.1`）を付けます。そのプラグインの公開した版に固定するときは、プラグインごとのタグを checkout してください（タグの有無と使い方は各プラグインの README）。

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add <local-path>
```

両方式とも、登録後は `/plugin install {plugin-name}@dmajima-claude-plugins` で個別プラグインをインストールできます。

## 自動更新の有効化（Claude Code）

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

ローカル複製を使う場合は `"source": { "source": "directory", "path": "<複製先の絶対パス>" }` を指定し、複製先の更新を別途行います。[Claude Code の設定形式](https://code.claude.com/docs/en/plugins/marketplace-reference)も確認してください。Windows のパスは、JSON の中では `\` を 2 つ重ねるか `/` で書きます。

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

anaguma で顧客の環境を診断するときは、自動更新を有効にせず、審査した版に固定してください（[anaguma の README](plugins/anaguma/README.md) の導入手順の「自動更新の有効化」）。

## 機能別の依存関係

両ホストとも各プラグインを単独で導入できます。外部マーケットプレイスの登録や他プラグインの自動導入は不要です。既存の設定や導入済みの拡張を削除する必要はありません。

| 作業 | 利用する機能 | 利用できない場合 |
|---|---|---|
| 拡張の作成・検査 | `extension-toolkit` の同梱テンプレートと共通の検査手順 | 利用者が指定した外部の参考実装がなければ未参照と記録し、可能な処理を続行 |
| ローカル差分のレビュー | `deep-code-review`。型情報は同じ版のホスト機能・言語サーバー・検査結果を利用。一次資料は対象版を照合 | 静的読解の範囲を明示し、型解決や一次資料との未照合を記録 |
| PR の取得・反映 | `connector` と対象の認証済み接続。GitHub では操作に必要な機能が不足し、本人が選択した場合のみ `gh` を使用 | ローカルで確認できる範囲を報告。権限不足や応答不明時は別経路で再送しない |
| 認証付きの結合テスト | `deep-test` と本人が用意したテスト専用の接続。`credentials-manager` は任意の登録状況確認用 | その操作を未実施と記録し、判定に必須ならテストを合格にしない |
| 仕様・原因・影響範囲・技術の調査 | `investigation`。Node.js 22 以上の台帳スクリプト。手元にないリポジトリは、アドレスを渡せば複製して調べる。チケットの取得は `connector` か本文の貼り付け | 台帳を使えなければ、引用の照合と確度なしで会話で回答。独立した担当だけを使えなければ、確度は有力までとする |
| 議事録の作成 | `meeting-minutes`。ailead 取得時は `connector` または許可された同等の取得手段を確認 | 提供された文字起こしがあれば対象を確認しローカルで処理 |

連携を使う場合は [プラグイン一覧](#プラグイン一覧) の `connector` の行から対象ホストの導入コマンドを選びます。ホスト間で引き継ぐのは同じ作業 ID の進捗と成果物です。接続と実行権限を再開先で確認し、必須の照合ができない場合は完了扱いにしません。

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
    ├── anaguma/
    ├── coding/
    ├── connector/
    ├── convert-doc/
    ├── credentials-manager/
    ├── deep-code-review/
    ├── deep-test/
    ├── extension-toolkit/
    ├── investigation/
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
