# project-harness

対象プロジェクトに AI エージェントの足場となる `.agent` ハーネス（`project.md` + `references/` 配下の仕様・設計・検証環境ドキュメント体系）を初期構築し、開発・修正で生じたコード変更を随時ドキュメントへ同期する環境整備プラグイン。プログラム実態がない状態からの要件定義・仕様先行作成（spec-first）にも対応する。画面のあるプロジェクトでは、画面設計書・HTML モック・画面イメージ（PNG）をローカルで作り、機能仕様との対応と更新漏れを画面ごとに確認できる。

独立版の `design-bridge` を使っていた場合は、先に[design-bridge からの移行](#design-bridge-からの移行)を読んでください。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

<!-- generated:host -->

### 動作要件

| 操作 | 必要な環境 |
|---|---|
| ハーネスの作成・検証・更新、進捗管理 | Node.js 22 以上、git 2.30 以上 |
| 画面の登録、モックの作成、状態の確認、版の保存と照合 | 同上 |
| 開始時の鮮度通知、検証スクリプト | 上に加えて bash（Windows は Git Bash 同梱のもので可） |
| モックの撮影（任意） | 上に加えて、案件ごとの撮影環境。作るときだけ Python 3.12〜3.14（64 bit）と、PyPI と Playwright の配布元に届くネットワークが要ります。Windows x64 か Linux x64 に対応します |

依存プラグインはありません。画面を扱わないプロジェクトに、画面用のフォルダや撮影環境は作りません。

### Codex CLI

このリポジトリのルートで実行します。

```sh
codex plugin marketplace add .
codex plugin add project-harness@dmajima-codex-plugins
```

作成先で新しいセッションを開き、`$project-harness:harness-project` に「共通索引の作成をプレビュー」「同期の鮮度を確認」「同じ Git 作業ツリーで作業 ID `20261219_01_docs` を再開」と依頼します。Codex はフックの信頼状態を確認してください。

### Claude Code

次の A から D は Claude Code 版の手順です。

#### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install project-harness@dmajima-claude-plugins
```

#### B. ローカル複製してインストール（オフライン・企業内環境向け）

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

#### C. 自動更新の有効化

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

#### D. 依存関係のインストール

依存プラグインはありません。外部ツールは[動作要件](#動作要件)を参照してください。

### 動作確認

新しいセッションで `/project-harness:`（Codex は `$project-harness:`）まで入力し、`harness-project`・`harness-init`・`harness-define`・`harness-update`・`local-design`・`bridge-mock`・`mock-capture` の 7 つが候補に出ることを確認します。Claude Code では `init`・`define`・`update` のコマンドも出ます。

## 提供機能

両ホストで同じスキルを使います。Claude Code は `/project-harness:<名前>`、Codex は `$project-harness:<名前>` で呼び出します。

| 機能 | 種別 | 説明 |
|-----|------|------|
| `harness-project` | スキル | ハーネスの骨格作成、鮮度検査、作業進捗の記録・再開、画面一覧の読み取り専用の確認 |
| `harness-init` | スキル | プロジェクトを解析して `.agent` ハーネスを初期構築し、`.sync-state.json` を初期化。画面と既存資料の対応候補を示し、選んだ画面を登録 |
| `harness-define` | スキル | プログラム実態がない状態で、対話・提供資料から要件定義書・仕様設計書・画面設計書とハーネス骨格を作成（spec-first） |
| `harness-update` | スキル | 最終同期コミットと HEAD の差分から影響ドキュメントを特定し、記載・索引・同期状態を最新化。実装追随と、画面の更新漏れの確認も担う（`--full` で全量監査） |
| `local-design` | スキル | 画面設計書とモックの置き場の準備、画面の登録、状態の確認、版の保存、受け取った版の照合 |
| `bridge-mock` | スキル | 画面設計書から HTML モックを作成・修正。共通の雛形だけの作成にも対応 |
| `mock-capture` | スキル | モックを端末の中だけで PNG にする。撮影環境の構築と撤去も担う |
| `/project-harness:init`・`define`・`update` | コマンド（Claude Code） | `harness-init`・`harness-define`・`harness-update` への薄いラッパー |
| 鮮度通知 | フック（SessionStart。両ホスト） | 最終同期からの製品変更のコミット数が閾値（既定 10。spec-first 構築時は 30）に達したとき `harness-update` の実行を推奨 |
| ハーネス検証スクリプト | スクリプト | 索引一致・frontmatter・行数・プレースホルダ・秘匿値・到達性・`status` 妥当値・画面の対応を機械検証 |

外部の設計サービスへの送信と取得、モックからの製品コードの生成は行いません。

どちらのホストでも旧配置の診断を明示的に依頼された場合のみ、[移行候補の確認手順](references/legacy-preview.md)で指定した旧ハーネスやタスクを読み取ります。移行や削除は実施せず、基準 SHA と閾値を維持してください。自動探索は行いません。

## 生成されるハーネス構成

対象プロジェクトに以下が生成されます（詳細仕様は `references/structure-spec.md`）:

```text
<target-repo>/
├── AGENTS.md                      # Codex の入口（選択時）
├── CLAUDE.md                      # ハーネス入口（@.agent/project.md の import。既存があれば追記）
├── specs/                         # 画面を扱う場合だけ（利用者の資料）
│   ├── screens/<画面ID>.md         # 画面設計書（項目・操作・状態の正本）
│   └── assets/<画面ID>.png         # 画面イメージ（撮影したときだけ）
├── mocks/                         # 画面を扱う場合だけ（利用者の資料）
│   ├── _tokens.html・_layout.html # 共通の配色・余白・レイアウト
│   └── <画面ID>.html               # HTML モック
└── .agent/
    ├── project.md                  # プロジェクト概要・技術スタック（常時読込・100 行以内）
    └── references/
        ├── README.md              # ドキュメント索引・整理ルール
        ├── .sync-state.json       # 同期状態（仕様バージョン・最終同期コミット・閾値）
        ├── requirements/          # 要件定義書（任意。spec-first 運用時に harness-define が生成）
        ├── specs/                 # 仕様設計書（機能の目的・業務ルール・アプリ動作）
        ├── design/                # 画面一覧と台帳（任意。画面を登録したときだけ）
        ├── system-designs/        # 詳細設計書（specs 対応・実装で詳細化すべき設計情報）
        ├── flows/                 # 画面位置・アクセス手順
        ├── environments/          # ビルド・テスト・起動・検証コマンド（検証ハーネス）
        ├── conventions/           # コーディング規約・命名・配置・コミット/PR 規約
        ├── architecture/          # システム構成・モジュール依存・データモデル
        ├── decisions/             # ADR（設計判断記録）
        └── glossary.md            # ドメイン用語集
```

各ドキュメントは frontmatter の `sources`（対応ソースパスのグロブ）を持ち、`harness-update` が git 差分と照合して影響ドキュメントだけを更新します。spec-first で作成した未実装の仕様は `status: draft` / `agreed` と `sources: []` を持ち、実装が始まると `harness-update` が実装パスの紐付け（実装追随）を提案します。大規模・モノレポではパッケージ単位のサブ名前空間（`specs/<package>/<feature>.md`）を適用できます。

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

大規模プロジェクトでは調査とドキュメント生成に数分かかる場合があります。

1. 既存資産（選択した入口・README・docs/）の取り込み方針を確認
2. プロジェクトを調査（技術スタック / 機能・画面 / アーキテクチャ / 規約・用語）
3. 生成範囲（全機能 / 主要機能のみ / 個別選択）を選択。画面を管理する場合は、登録する画面も選びます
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

### 画面の設計とモック

機能仕様を書いたあと、画面ごとに設計書・モック・画像を対応づけて管理できます。

| 順 | 依頼の例 | 結果 |
|---|---|---|
| 1 | 「ログイン画面を仕様から設計し、モックも管理したい」 | 画面 ID（例 `S001_login`）を決め、機能仕様（`draft`）と画面設計書 `specs/screens/S001_login.md` を作り、画面一覧に登録します |
| 2 | 「S001_login のモックを作って」 | `mocks/S001_login.html` を作り、画面一覧と設計書から辿れるようにします |
| 3 | 「S001_login のモックを画像で確認したい」 | 依頼したときだけ `specs/assets/S001_login.png` を撮影します |
| 4 | 「どの画面の設計やモックが古いか確認して」 | 登録した画面ごとに、設計書・雛形・モック・画像の更新漏れと理由を示します |
| 5 | 「この組み合わせを第 2 版として保存」「受け取った第 2 版を確認」 | 別のホストや担当に渡す版を、同じ作業 ID で保存・照合します |

たとえば入力エラーの文言を設計書で変えると、その画面に「設計書変更・モック要確認」と表示されます。モックを直して記録すると、古い画像がある画面は「再撮影候補」になります。画面の資料だけの変更は、製品コードの鮮度（通知のコミット数）に数えません。モックができても、実装の裏付けがなければ仕様は `agreed` のままです。

既存の画面設計書やモックも、置き場所を変えずに登録できます。登録は選んだ画面だけに行い、変更する内容を先に示します。登録より前にコミットした設計書やモックは、通知のコミット数に残ります。登録のあとに `/project-harness:update` を一度実行すると、反映する製品の変更がないことを確かめて、同期の基準が進みます。

[画面管理の仕様](references/screen-spec.md)と、各スキルの説明（[local-design](skills/local-design/README.md)・[bridge-mock](skills/bridge-mock/README.md)・[mock-capture](skills/mock-capture/README.md)）を参照してください。`.agent/.local/` を使う操作（版の保存と照合、撮影）は、案件の `.agent/.local/` が Git から除外され、追跡されていないことを確かめてから動きます。止まる条件は[git を実行する前の検査](references/git-check.md)にあります。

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
| 「プロジェクトの共通ハーネスを整備して」「仕様・設計ドキュメント体系を作って」 | `harness-init` |
| 「要件定義から始めたい」「実装前に仕様を作って」「新機能の仕様を先行作成して」 | `harness-define` |
| 「ハーネスを更新して」「変更をドキュメントに反映して」「実装を仕様に紐付けて」 | `harness-update` |
| 「仕様の鮮度を確認」「どの画面の設計やモックが古いか確認」「同じタスクを再開」 | `harness-project` |
| 「この画面を登録」「モックの差分を見せて」「画面設計の版を保存」 | `local-design` |
| 「設計書からモック生成」「トンマナの雛形を作成」 | `bridge-mock` |
| 「モックを画像で確認したい」「撮影環境を削除して」 | `mock-capture` |

### 他機能との関係

| 対象 | 関係 |
|------|------|
| Claude Code 組み込みの `/init` | 別機能です。組み込み `/init` はリポジトリルートの `CLAUDE.md` を生成します。`/project-harness:init` は `.agent/` 配下のドキュメント体系を構築し、ルート `CLAUDE.md` には `@.agent/project.md` の import 行を追記して入口をつなぎます（既存記述は削除しません） |
| `/maintenance:update`（maintenance プラグイン） | 無関係です。あちらはプラグイン自体の更新、`/project-harness:update` は対象プロジェクトのドキュメント同期です |
| `coding` プラグイン | `.agent/references/conventions/README.md` に規約文書への参照を登録して、両ホストから読めるようにします。`/coding:design` は実装・アーキテクチャの設計で、画面モックは扱いません |
| 別マーケットプレイスの `design-sync` という名のスキル | 無関係です。本番サーバーからフロントのリソースを取り込むものです |

## 画面の操作で保証する範囲

- プラグインのスクリプトは、撮影環境を作るときを除き、外部に接続しません。版の確認と撮影で起動する git には、案件の Git の設定とオブジェクトを読ませません（[git を実行する前の検査](references/git-check.md)）
- ハーネスの検査・差分の一覧・画面の登録と記録・進捗管理・開始時の通知は、利用者の通常の Git を使います。履歴の一部だけを持つ複製（`git clone --filter`）でも、足りない履歴を取りに行きません。その場合の数え方と取り寄せ方は[同期仕様](references/sync-spec.md#23-履歴の一部が手元にない複製)にあります。他人から `.git` ごと受け取った案件では、Git が設定の指す場所を読んだり、`git diff` などが設定に書かれたプログラムを起動したりすることがあります。先に `.git/config` を確かめてください
- 開始時の通知は、履歴が極端に大きい案件でも 10 秒ほどで打ち切り、何も出しません
- 撮影は、`mocks/` の HTML を端末の中だけで PNG にします。Chromium の外部への接続は、要求の横取り、オフライン、名前解決の無効化、届かないプロキシ（127.0.0.1 の 9 番ポートに待ち受けがないことが前提）、JavaScript 無効で止めます。サンドボックスは、描画の処理が乗っ取られた場合に、そこから直接通信するのを妨げる層です
- 外部への接続が 0 件であることは、合成のモックを使い、Chromium headless shell 161.0.8219.4（[照合値](scripts/setup/browsers.json)の版）を Windows 11 と WSL の Ubuntu 26.04 で短い時間観測した範囲で確かめています
- 例外は撮影環境を作るときだけです。承認を得たうえで、PyPI と Playwright の配布元から部品を取得します。プロジェクトのデータは送りません
- 範囲外: OS・ホスト・ほかのソフトの通信（同期ソフト、ウイルス対策のクラウド照会、ホストの外部ツールなど）、すでに接続されたネットワークドライブ、Chromium の未知の脆弱性、画像の中身が正しいこと、ほかの利用者が案件のフォルダに書ける端末でのファイルの差し替え。より強い保証が要る場合は、OS のファイアウォールとホストの権限設定を使ってください
- 画面の状態は、ファイルの SHA-256 が記録と同じかどうかだけを示します。表示や操作の正しさと承認は、別に確認してください

撮影は `run_via_job.sh` だけが起動します。撮影環境の Python やブラウザをエージェントが直接実行しないように、ホストの権限設定で拒否することもできます。次は Claude Code の設定の一例です（置き場所の名前は、互換性のため `design-bridge` のままです）。書式はホストと版で異なり、`cd` してから相対パスで実行する場合などは防げません。

```json
{
  "permissions": {
    "deny": [
      "Bash(*design-bridge*capture*.venv*)",
      "Bash(*design-bridge*capture*ms-playwright*)",
      "PowerShell(*design-bridge*capture*.venv*)",
      "PowerShell(*design-bridge*capture*ms-playwright*)"
    ]
  }
}
```

## 3.x からの更新（ハーネスだけを使っている場合）

- カタログと `project-harness` を更新するだけです。案件の `.agent/` は書き換わらず、構成仕様 `2.0` のハーネスをそのまま使えます
- 画面を登録したときにだけ、台帳と画面一覧が加わり、構成仕様が `2.1` になります。`2.1` のハーネスは 3.x では検査が止まるので、同じ案件を使う全員と、使っているホスト（Claude Code と Codex）の両方を更新してから登録してください。新しい版で作ったハーネスは、画面がなくても `2.1` です
- 履歴の一部だけを持つ複製（`git clone --filter`）では、検査が足りない履歴を自動で取りに行かなくなりました（[その場合の動作](references/sync-spec.md#23-履歴の一部が手元にない複製)）

## design-bridge からの移行

独立版の `design-bridge` は廃止し、3 つのスキルを同じ短い名前でこのプラグインに移しました。呼び出しの所属だけが変わります。

| 旧名 | 新名 | 使い方の違い |
|---|---|---|
| `design-bridge:local-design` | `project-harness:local-design` | 画面の登録と、登録した画面の更新漏れの確認が加わります |
| `design-bridge:bridge-mock` | `project-harness:bridge-mock` | ハーネスで画面を管理している場合は、作ったモックの記録と画面一覧を更新します |
| `design-bridge:mock-capture` | `project-harness:mock-capture` | 同上。撮影環境は作り直さずに使えます |

### 変わらないもの

- 正本の置き場所（`specs/screens/`・`mocks/`・`specs/assets/`）と、作業の進捗（`.agent/.local/work/<ID>/`）
- 保存した版 `design-<画面ID>-<版>/` の 3 ファイル。旧名で保存した版を、新名でそのまま照合できます
- 撮影環境（案件の `.agent/.local/plugins/design-bridge/capture/`）と、ホームの台帳 `capture-environments.json`。場所の名前も `design-bridge` のままです

### 手順

1. カタログを更新する前に、今の版を控えます（Claude Code は `claude plugin list`、Codex は `codex plugin list`）。案件の `.agent/references/` はコミットしておきます
2. カタログを更新し、`project-harness` を導入または更新します。新しいセッションで上の 3 つの新名が起動できることを確かめます
3. 旧版を取り除きます（Claude Code は `/plugin uninstall design-bridge@dmajima-claude-plugins`、Codex は `codex plugin remove design-bridge@dmajima-codex-plugins`）。Claude Code で案件の範囲に入れていた場合は、`claude plugin uninstall design-bridge@dmajima-claude-plugins --scope project` を使います（共有の `.claude/settings.json` が変わります）。もう一度、新しいセッションで新名だけで動くことを確かめます
4. `CLAUDE.md`・`AGENTS.md`・手順書・ホストの権限設定に旧名があれば、新名に直します。撮影環境を拒否する設定の `design-bridge` は、置き場所の名前なのでそのままにします
5. ハーネスを使っている案件で、画面も管理したい場合だけ、「画面を登録して」と依頼します。登録すると構成仕様が `2.1` になり、更新していない人とホストでは検査が止まるので、全員が 1〜3 を済ませてから行います。候補と変更内容を確かめてから登録します。登録しなくても、3 つのスキルは今までどおり使えます

旧版を取り除く前の見え方は、ホストで違います。

| ホスト | カタログを更新したあとの旧版 |
|---|---|
| Claude Code | 読み込まれず、プラグインの一覧に「マーケットプレイスにない」というエラーが出ます |
| Codex | `codex plugin list` には出ませんが、取り除くまで使われ続け、同じ役割のスキルが両方の候補に出ます |

プラグインが利用者の導入設定や権限を変えることはありません。旧名の互換スキルもありません。

### 元に戻す

1. 追加の更新を止め（自動更新を使っている場合は `autoUpdate` を `false` にします）、画面の登録のあとに加えた変更を確かめます
2. 画面を登録した案件では、登録のコミットを取り消すか、`.sync-state.json` の `harness_spec_version`、`.agent/references/design/`、`references/README.md` と機能仕様の管理欄を、登録前の内容に一緒に戻します。旧版のハーネスは構成仕様 `2.1` を受け付けません
3. 前の版を、別の名前のカタログとして用意します。2 つのプラグインの前の版（`project-harness` 3.1.22 と `design-bridge` 0.8.0）は、コミット `f3de06bb` にそろっています

   ```sh
   git clone https://github.com/dmajima/claude-plugins.git <置き場所>
   git -C <置き場所> checkout f3de06bb
   ```

   複製した `.claude-plugin/marketplace.json`（Claude Code）と `.agents/plugins/marketplace.json`（Codex）の先頭にある `name` の末尾に `-old` を付けます。同じ名前のまま入れ替えようとして今の登録を外すと、Claude Code では、このマーケットプレイスから入れたほかのプラグインもすべて取り除かれます

4. 新しい版を取り除いてから、前の版を入れます

   | 操作 | Claude Code | Codex |
   |---|---|---|
   | 新しい版を取り除く | `/plugin uninstall project-harness@dmajima-claude-plugins` | `codex plugin remove project-harness@dmajima-codex-plugins` |
   | 前の版のカタログを足す | `/plugin marketplace add <置き場所>` | `codex plugin marketplace add <置き場所>` |
   | 入れる | `/plugin install project-harness@dmajima-claude-plugins-old` と `/plugin install design-bridge@dmajima-claude-plugins-old` | `codex plugin add project-harness@dmajima-codex-plugins-old` と `codex plugin add design-bridge@dmajima-codex-plugins-old` |

5. 新しいセッションで旧名が起動できることを確かめ、ハーネスの検査と保存版の照合をやり直します
6. もう一度新しい版に上げるときは、先に `-old` の 2 つを取り除きます。残したままにすると、両方の版の `project-harness` が有効になります

新しい版で作った構成仕様 `2.1` のハーネスは、旧版では使えません。

### さらに古い版（0.4 系まで）の入口

`design-*` コマンド、停止時の通知（フック）、`bridge-init`・`bridge-status`・`bridge-push`・`bridge-pull` はありません。

| 旧版の入口 | 新しい入口 | 依頼の例 |
|---|---|---|
| `design-init`、`bridge-init` | `local-design`（配置の準備）。外部との紐付けと設定ファイルは作りません。撮影環境は `mock-capture` で作ります | 「S001_login の配置を準備して」 |
| `design-mock`、`bridge-mock` | `bridge-mock` | 「S001_login のモックを作って」 |
| `design-status`、`bridge-status` | `local-design`（状態の確認）。画面ごとに保存版と比べます | 「S001_login の状態を確認して」 |
| `design-push`、`bridge-push` | `local-design`（版の保存）。外部への送信の代わりはありません | 「S001_login の第 2 版を保存して」 |
| `design-pull`、`bridge-pull` | `local-design`（受け取った版の照合）。外部からの取得の代わりはありません | 「受け取った S001_login の第 2 版を確認して」 |
| 停止時の通知と編集の記録（フック） | ありません。画面の状態の確認で調べます | — |

旧版の設定（`specsDir`・`mocksDir`・`assetsDir`）で別の場所を使っていた案件は、`specs/screens/`・`mocks/`・`specs/assets/` へ移してから使います。

案件や端末に残る次のファイルは、このプラグインは読まず、書かず、頼まれても削除しません。整理は利用者が行います。撮影環境（`capture/`）と台帳（`capture-environments.json`）は今も使うので、対象に含みません。

| 対象 | 場所 | 整理の方法 |
|---|---|---|
| 共通設定 | 案件の `.agent/design-bridge.json`（`.agent` を `.claude` に読み替えた場所も同じ） | すべての端末が新しい版になったと確かめてから、差分を確かめて削除しコミットします |
| 状態フォルダ | 案件の `.agent/.local/plugins/design-bridge/` の `pending.tsv`・`bundle/`・`last-push.json` と、直下の `.venv/` | Git の追跡外なら、下の手順で手で消せます |
| 旧版の Chromium | 撮影に使う部品の共有の保存先（Windows の既定は `%LOCALAPPDATA%\ms-playwright`） | ほかのツールと共用していることがあるので、消す前に利用を確かめます |
| 個人設定 | ホーム配下の `.agent/.local/plugins/design-bridge/user-config.json` | 下の手順で手で消せます |

手で消すときは、`git ls-files -- <対象>` の出力が空で、対象とそこに至るフォルダ、対象の下にリンクやジャンクションがないことを確かめます。消すのは `…/plugins/design-bridge/` の中の旧ファイルだけにし、`capture/` を残します。

## ファイル構成

```text
plugins/project-harness/
├── .codex-plugin/plugin.json
├── .claude-plugin/plugin.json
├── README.md
├── LICENSE
├── commands/                       # init・define・update（Claude Code）
├── adapters/                       # 両ホストの SessionStart
├── references/
│   ├── README.md                   # references/ の人間向けインデックス
│   ├── CLAUDE.md                   # エージェント向け原則・ナビゲーション
│   ├── structure-spec.md           # ハーネス構成仕様（SSOT）
│   ├── authoring-spec.md           # 作成・検証の共通規則（SSOT）
│   ├── sync-spec.md                # 同期仕様（SSOT）
│   ├── screen-spec.md              # 画面管理の仕様（SSOT）
│   ├── project.md                  # ハーネスと進捗の操作手順
│   ├── local-design.md             # 設計書とモックの版の操作手順
│   ├── capture-environment.md      # 撮影環境の構築と撤去
│   ├── git-check.md                # 版の確認と撮影の前の git の検査
│   ├── scripts/
│   │   ├── harness.mjs・work.mjs・screens.mjs・local-design.mjs
│   │   ├── screens/                # 画面の台帳・管理欄・検査・製品変更の分類
│   │   ├── hooks/                  # 鮮度通知
│   │   ├── validate/               # ハーネス健全性の検証
│   │   └── setup/                  # 撮影環境の構築と撤去
│   └── templates/                  # 対象プロジェクトへ配るドキュメント雛形
└── skills/
    ├── harness-project/・harness-init/・harness-define/・harness-update/
    └── local-design/・bridge-mock/・mock-capture/
```

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|--------------|---------|
| ハーネスのフォルダ構成・frontmatter と sources 記法・`status` ライフサイクル・骨格生成順序・モノレポ適用 | `references/structure-spec.md`（SSOT。追加時の更新対象は節 9.1） |
| 記載の原則（根拠種別）・秘匿情報の扱い・検証項目 | `references/authoring-spec.md`（SSOT） |
| 同期の仕組み（state スキーマ・検出フロー・実装追随・フック挙動） | `references/sync-spec.md`（SSOT） |
| 画面の台帳・管理欄・状態の判定 | `references/screen-spec.md`（SSOT） |
| 生成ドキュメントの雛形 | `references/templates/` 配下 |
| モックの配色・余白・全画面の骨格 | 対象プロジェクトの `mocks/_tokens.html`・`mocks/_layout.html` |
| 撮影の大きさ・待ち時間 | 撮影の `--width`・`--height`・`--no-full-page`・`--settle-ms` |
| 鮮度通知の閾値（プロジェクトごと） | 対象プロジェクトの `.agent/references/.sync-state.json` の `threshold_commits` |
| フックの動作診断 | 環境変数 `PROJECT_HARNESS_DEBUG` を設定して起動すると、判定経路が stderr に出力されます |

撮影の処理や依存定義を変えたときの回帰試験は、[mock-capture の README](skills/mock-capture/README.md)を参照してください。

## 動作要件

<!-- generated:requirements -->

## ライセンス

[MIT License](LICENSE) の下で配布されています。
