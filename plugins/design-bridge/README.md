# design-bridge

Claude Code と Codex で、画面設計書と HTML モックをローカルで作成・照合し、同じ版・同じ作業 ID で引き継ぎます。外部の設計サービスへの送信と取得の機能はありません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

### 動作要件

| 操作 | 必要な環境 |
|---|---|
| モックの作成、状態の確認、版の保存、受け取った版の検証 | Node.js 22 以上、Git、利用するホスト。同じリポジトリと作業 ID を使います。 |

### Codex での導入

配布元のリポジトリ直下で `codex plugin marketplace add .` を実行し、続けて `codex plugin add design-bridge@dmajima-codex-plugins` で導入します。

### Claude Code での導入

次の A から D は Claude Code 版の手順です。

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install design-bridge@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
cd <local-path>
git checkout main
```

```text
/plugin marketplace add <local-path>
/plugin install design-bridge@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時に自動更新されます。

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

### D. 依存関係と動作確認

追加のプラグイン依存関係はありません。新しいセッションで「指定した作業 ID の S001_login の状態だけを確認」と依頼します。画面設計書とモックの有無や変更点が表示され、版は保存されません。

## 利用方法

対象リポジトリの `.agent/.local/` が Git から除外され、追跡ファイルがないことを確認します。`.agent/.local/work/<ID>/progress.md` にある対象と目的に従い、同じ作業を再開します。

Claude Code では `/design-bridge:<スキル名>`、Codex では `$design-bridge:<スキル名>` で呼び出します。

| 依頼 | スキル | 結果 |
|---|---|---|
| 「S001_login の配置を準備」 | `bridge-init` | `specs/screens/` と `mocks/` の不足分を確認します。 |
| 「ログイン画面のモックを作って」 | `bridge-mock` | `specs/screens/S001_login.md` に基づき `mocks/S001_login.html` を生成します。 |
| 「設計書とモックの変更を確認」 | `bridge-status` | 状態だけを確認します。 |
| 「この組み合わせを第 2 版として保存」 | `bridge-push` | 新しい版をプレビューし、依頼の範囲で保存・検証します。 |
| 「受け取った第 2 版を確認」 | `bridge-pull` | 元の資料を上書きせず、指定した版を検証します。 |

`local-design` は状態の確認、版の保存、受け取った版の検証をまとめて扱います。`specs/screens/S001_login.md` と `mocks/S001_login.html` のような組み合わせの変更確認、版ごとの新規保存、受け取った原文の再検証ができます。[操作方法](references/local-design.md) を参照してください。

### 保証の範囲

- 上の表の操作では、プラグインのコードは外部に接続しません。外部の設計サービスへの送信と取得の機能もありません。
- 別の環境への受け渡しは、進捗と保存した3件の内容を確認してから手動で行います。
- ホストやほかのプラグインが持つ外部ツールは、このプラグインの範囲外です。セッション全体で外部への送信を止めるには、ホストの権限設定を使います。

## コマンド名とファイルの扱い

このプラグインは、`design-*` という名前のコマンドとフックを提供していません。次の入口を使います。

| したいこと | 入口 |
|---|---|
| 状態の確認、版の保存、受け取った版の検証 | `local-design`（`bridge-status`・`bridge-push`・`bridge-pull` でも同じ処理ができます） |
| モックの作成 | `bridge-mock` |
| 配置の準備 | `bridge-init` |
| 外部の設計サービスへの送信と取得 | 代わりはありません |

### 案件に残る旧形式のファイル

扱いは対象ごとに異なります。このプラグインはどの対象も削除せず、頼まれても削除しません。整理は利用者が行います。

正本は `specs/screens/` と `mocks/` に固定です。設定ファイルの項目（`specsDir`・`mocksDir`・`assetsDir`・`viewport`・`watch`）は使いません。

撮影環境（状態フォルダの `capture/`）と、その台帳（ホーム配下の `.agent/.local/plugins/design-bridge/capture-environments.json`）は旧形式のファイルではありません。撮影環境は setup の構築と撤去が扱います。下の表と手順の対象には含みません。

| 対象 | 場所 | このプラグインの扱い | 整理の方法 |
|---|---|---|---|
| 共通設定 | 案件の `.agent/design-bridge.json`（コミット対象。`projectId` を含む） | 読まず、書きません | すべての端末が新しい版になったと確かめられるまでは、差分を確かめて削除しコミットすることを勧めます |
| 旧配置の設定 | `.agent` を `.claude` に読み替えた場所の `design-bridge.json` | 読まず、書きません | 同上 |
| 状態フォルダ | 案件の `.agent/.local/plugins/design-bridge/` の `pending.tsv`・`bundle/`・`last-push.json` など（読み替えた場所も同様） | 読まず、書きません | Git の追跡外なら、下の手順で手で消せます。`bundle/` はモックの写し、`last-push.json` は `projectId` とハッシュを含みます |
| 撮影用の環境 | 状態フォルダと同じ場所の `.venv/` | 使いません（撮影の機能はありません） | 不要なら下の手順で手で消します |
| Chromium | 撮影に使う部品の共有の保存先（Windows の既定は `%LOCALAPPDATA%\ms-playwright`） | 使いません | ほかのツールと共用していることがあるので、消す前に他での利用を確かめます |
| 個人設定 | ホーム配下の `.agent/.local/plugins/design-bridge/user-config.json`（`.agent` を `.claude` に読み替えた場所も同様） | 読まず、書きません | 下の手順で手で消せます |
| モック内の記述と画像 | モックの `@dsCard` コメントと「Design カード」の文言、`specs/assets/` の画像 | 状態の確認と版の保存はモックを読み、`bridge-mock` は確認のうえ書き換えます。依頼と関係のない記述は残し、画像は変更しません | そのままにします。消すかどうかは利用者が決めます |
| 保存した版 | 作業フォルダの `design-<画面ID>-<版>/` | 版の保存・確認・検証で読み書きします。保存済みの版は書き換えません | 形式も場所も変わりません。作業フォルダと一緒に整理します |

コミットされた設定は、旧版を入れたままの端末で、フックと外部への送信経路を有効にする条件になります。

手で消すときは、次の順に行います。

1. 案件内の対象は、`git ls-files -- <対象>` の出力が空であることを確かめます。何か表示される場合は Git が追跡しているため、手で消さず、通常の変更として扱います。
2. 対象と、そこに至る各フォルダ、対象の下に、リンクやジャンクションがないことを確かめます。ある場合は消さず、リンク先を確かめます。
3. 消すのは `…/plugins/design-bridge/` の中だけです。親の `.local/plugins/` には、ほかのプラグインのデータがあります。
4. リンクをたどらない方法で消します。

| OS | リンクとジャンクションの確認 | 消し方 |
|---|---|---|
| Windows（コマンドプロンプト） | `dir /al /s /b "<対象>"` に何も出ず、途中の各フォルダの親で実行した `dir /al` の一覧にそのフォルダが出ない | フォルダは `rmdir /s /q "<対象>"`、ファイルは `del "<対象>"` |
| Linux・macOS | `find "<対象>" -type l` が何も出力せず、`ls -ld` で対象と途中の各フォルダがリンクでない | `rm -rf -- "<対象>"`（末尾に `/` を付けない） |

案件の指示ファイル（`CLAUDE.md`・`AGENTS.md`）に `design-*` コマンドの記述があれば、見直してください。

### 版の確認

各端末で利用するホストのプラグイン一覧を開き、design-bridge が 0.5.0 以上であることを確かめます。それより前の版を入れたままの端末では、外部への送信経路とフックが動くことがあります。

## ファイル構成

```text
plugins/design-bridge/
├── .claude-plugin/plugin.json
├── .codex-plugin/plugin.json
├── README.md
├── LICENSE
├── references/
│   ├── CLAUDE.md
│   ├── README.md
│   ├── local-design.md              # 共通手順
│   └── scripts/
│       ├── CLAUDE.md
│       ├── local-design.mjs
│       └── setup/                   # 撮影環境の構築と撤去
└── skills/                          # bridge-* の5スキルと local-design
```

## 注意事項

### 名前が似ている別機能との区別

| 対象 | 何をするもの | 本プラグインとの関係 |
|-----|------------|------------------|
| 別マーケットプレイスの `design-sync` という名のスキル | 本番サーバーからフロントのリソースを取り込む | 無関係です |
| `coding` プラグインの `/design` コマンド | 実装・アーキテクチャの設計ワークフロー | 無関係です。画面モックは扱いません |

## ライセンス

[MIT License](LICENSE) の下で配布されています。
