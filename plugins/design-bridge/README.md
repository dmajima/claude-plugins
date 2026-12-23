# design-bridge

Claude Code と Codex で、画面設計書と HTML モックをローカルで作成・照合し、同じ版・同じ作業 ID で引き継ぎます。モックは端末の中だけで PNG にして、画面設計書の画面イメージにできます。外部の設計サービスへの送信と取得の機能はありません。

旧版の `design-*` コマンドや `bridge-init`・`bridge-status`・`bridge-push`・`bridge-pull` を使っていた案件は、先に[旧版からの移行](#旧版からの移行)を読んでください。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex は実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

### 動作要件

| 操作 | 必要な環境 |
|---|---|
| 配置の準備、モックの作成、状態の確認、版の保存、受け取った版の照合 | Node.js 22 以上、Git、利用するホスト。同じリポジトリと作業 ID を使います。 |
| モックの撮影 | 上に加えて Bash と案件ごとの撮影環境。撮影環境を作るには Python 3.12〜3.14（64 bit）と、PyPI と Playwright の配布元に届くネットワークが要ります。Windows x64 か Linux x64 に対応します。 |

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

Claude Code では `/design-bridge:<スキル名>`、Codex では `$design-bridge:<スキル名>` で呼び出します。

先に、対象リポジトリの `.agent/.local/` を Git から除外し（`.gitignore` か `.git/info/exclude`）、追跡ファイルがないことを確かめます。`.agent/.local/work/<ID>/progress.md` にある対象と目的に従い、同じ作業を再開します。`git worktree` で作った作業フォルダ、サブモジュール、`git init --separate-git-dir` で作った案件（`.git` が Git ディレクトリの場所を書いたファイル）も使えます。止まる条件は[git の確認と止まる条件](#git-の確認と止まる条件)を参照してください。

| 依頼 | スキル | 結果 |
|---|---|---|
| 「S001_login の配置を準備」「design-bridge を初期化」 | `local-design` | `specs/screens/` と `mocks/` の不足分を示し、依頼の範囲で作ります。 |
| 「ログイン画面のモックを作って」 | `bridge-mock` | `specs/screens/S001_login.md` に基づき `mocks/S001_login.html` を生成します。 |
| 「S001_login のモックを画像で確認したい」 | `mock-capture` | `specs/assets/S001_login.png` を書きます。内容の違う画像がある場合は確認します。 |
| 「設計書とモックの変更を確認」 | `local-design` | 状態だけを確認します。 |
| 「この組み合わせを第 2 版として保存」 | `local-design` | 新しい版をプレビューし、依頼の範囲で保存・検証します。 |
| 「受け取った第 2 版を確認」 | `local-design` | 元の資料を上書きせず、指定した版を照合します。 |

`local-design` は、`specs/screens/S001_login.md` と `mocks/S001_login.html` のような組み合わせについて、置き場の準備、変更の確認、版ごとの新規保存、受け取った原文の再検証をまとめて扱います。[操作方法](references/local-design.md) を参照してください。

### モックの撮影

`mock-capture` は、指定した画面のモックを端末の中だけで描画し、`specs/assets/<画面ID>.png` を書きます。撮影の前に、モックに認証情報や個人情報など設計書に載せられない内容がないかを確かめます。内容の違う画像がすでにある場合は、確認するまで置き換えません。大きさは `--width` と `--height` で指定し、何も指定しなければ 1280×800 のビューポートでページ全体を撮ります。

モックは `mocks/` からの相対パスで参照します。`file:///` で始まる絶対参照と、ほかのホストの参照は読み込まれず、表示されません（旧版の撮影では表示されることがありました）。内容の違う画像がすでにある場合は、撮った画像を作業フォルダに置いて、承認された場合だけ置き換えます。

撮影には、案件ごとの撮影環境（約 500 MB。Playwright と Chromium headless shell）が要ります。作るときは、版、取得先、容量、置き場所を示して承認を求めます。非対話では作りません。撮影環境の Python とブラウザは撮影だけに使い、任意の URL や別のサイトは開きません。

| 項目 | 内容 |
|---|---|
| 対応環境 | Windows x64 と Linux x64（Ubuntu 22.04・24.04・26.04、Debian 12・13）。ほかの環境では取得の前に止まります。 |
| Linux | Chromium が使う OS のライブラリ（`libnss3`、`libasound2` など）と `python3-venv` が要ります。 |
| Windows | 長いパスを有効にしていない場合は、案件のパスを約 75 文字以内にします。 |
| 社内ネットワーク | pip の設定ファイルと社内の証明書の指定は使いません。通信を検査するプロキシや、pip の設定ファイルで取得元を指定する環境では、撮影環境を作れません。 |

[撮影の手順](skills/mock-capture/references/procedures.md)と[撮影環境の構築と撤去](references/capture-environment.md)を参照してください。

### git の確認と止まる条件

状態の確認、版の保存と検証、撮影は、`.agent/.local/` が Git の除外対象で追跡ファイルがないことを git に確かめます。このとき git には、案件の Git の設定とオブジェクトを読ませません。プラグインが用意した最小の Git ディレクトリを使い、案件から渡すのは `index`（split index の共有部分を含む）、`info/exclude` の写し、作業ツリー（除外の判定で読む `.gitignore`）だけです。利用者自身の Git の設定（端末全体の設定を含む）は読みますが、全体の除外ファイルは使いません。詳しくは[git を実行する前の検査](references/git-check.md)を参照してください。

- `.agent/.local/` は `.gitignore` か `.git/info/exclude` に、大文字と小文字も合わせて書いてください（`core.ignorecase` の設定がどちらでも除外される必要があります）。`core.excludesFile`（案件と利用者のどちらの設定でも）と利用者の既定の除外ファイル、`include` で読ませる設定は使いません。
- 案件の Git の設定に、ほかの設定ファイルや別の端末の場所があっても、プラグインの git は読まないので止まりません。

次の場合は止まります。

- `.git`・Git ディレクトリ・`index`・`sharedindex`・`info`・`info/exclude`・`config` がリンクかジャンクションである。`.git`・`commondir` の指す先が、案件の中のリンクを経由している
- `.git` が Git ディレクトリでない（`HEAD`・`objects`・`refs` がそろっていない）
- `.git` のファイルや `commondir` の値が別の端末の場所（共有フォルダやデバイスのパス、`/net/`・`/Network/` の下）を指している。Windows では、ドライブのない値と、末尾の `.` や空白、`:`、予約名を含む値
- `.git` のファイルと `commondir` が 4096 バイト、`config` と `info/exclude` が 1 MiB、`index` と `sharedindex` が 256 MiB を超える
- `.agent` か `.agent/.local`（ファイル、リンク、サブモジュール）、またはその下が追跡されている
- SHA-256 のリポジトリ、sparse index を使う案件
- git が `error:` や `fatal:` を出した、または 30 秒以内に答えない

これはプラグイン自身が git を実行するときの境界です。ホストがすでに案件で git を実行している場合があります。第三者が用意した `.git` では、この確認の結果が利用者の git と食い違うことがあります（`index` の 8.3 形式の短い名前や、案件の設定の `core.worktree` の書き換えなど）。この確認が守るのは、プラグイン自身の git が案件の設定を読まないことと、プラグインが書き込む場所です。

### 保証の範囲

- 撮影環境を作るときを除き、利用方法の表の操作でプラグインのコードは外部に接続しません。確認のために起動する git には案件の Git の設定とオブジェクトを読ませず、`.git` が共有フォルダやデバイスのパス、`/net/`・`/Network/` の下を指す案件は、そこに触れる前に拒否します。ただし、すでに接続されたネットワークドライブやマウント先は区別できないため、案件がそこを指せば git はそこを読みます。利用者自身の Git の設定で別の端末の場所を指定している場合も同じです。外部の設計サービスへの送信と取得の機能はありません。
- 撮影は、`mocks/` の HTML を端末の中だけで PNG にします。Chromium の外部への接続は、要求の横取り、オフライン、名前解決の無効化、届かないプロキシ（127.0.0.1 の 9 番ポートに待ち受けがないことが前提）、JavaScript 無効で止めます。サンドボックスは、描画の処理が乗っ取られた場合に、そこから直接通信するのを妨げる層です。
- 外部への接続が 0 件であることは、合成のモックを使い、Chromium headless shell 161.0.8219.4（[照合値](references/scripts/setup/browsers.json)の版）を Windows 11 と WSL の Ubuntu 26.04 で短い時間観測した範囲で確かめています。
- Ubuntu 24.04 以降の AppArmor の制限などでサンドボックスを起動できない場合、撮影は止まります。サンドボックスなしでは起動しません。
- 例外は撮影環境を作るときだけです。このときは承認を得たうえで、PyPI と Playwright の配布元から部品を取得します。プロジェクトのデータは送りません。
- 次のものは範囲外です。OS、ホスト、ほかのソフトの通信（ネットワーク上のフォルダ、同期ソフト、ウイルス対策のクラウド照会、ホストが案件で実行する git、ホストの外部ツール）、Chromium の未知の脆弱性、画像の中身が正しいこと、ほかの利用者が案件のフォルダに書ける端末でのファイルの差し替え。
- より強い保証が必要な場合は、OS のファイアウォールで Chromium の外向きの通信を止めてください（管理者の権限が要ります）。
- 別の環境への受け渡しは、進捗と保存した3件の内容を確認してから手動で行います。
- セッション全体で外部への送信を止めるには、ホストの権限設定を使います。

### 撮影環境の直接実行を拒否する

撮影は `run_via_job.sh` だけが起動します。撮影環境の Python やブラウザを、エージェントが直接実行しないように、ホストの権限設定で拒否することもできます。次は Claude Code の設定の一例で、Bash と PowerShell の両方のコマンドを対象にします。区切りが `/` でも `\` でも一致するように、間を `*` にしています。書式はホストと版で異なります。`cd` してから相対パスで実行する場合などは防げません。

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

## 旧版からの移行

`design-*` コマンド、停止時の通知（フック）、廃止した 4 つの `bridge-*` スキルを使っていた案件の利用者向けの手順です。0.4 系までの版と比べて、次の点が変わりました。

- 外部の設計サービスへの送信と取得、`design-*` コマンド、フックを廃止しました。
- 撮影は `mock-capture` として作り直しました。撮影環境も作り直します。
- `bridge-init`・`bridge-status`・`bridge-push`・`bridge-pull` は `local-design` にまとめました。`bridge-mock` は名前も使い方の中心も同じです。

### 旧版の入口と新しい入口

Claude Code では `/design-bridge:<名前>`、Codex では `$design-bridge:<名前>` で呼び出します。`design-*` は Claude Code のコマンドでした。

| 旧版の入口 | 旧版ですること | 新しい入口 | 依頼の例 |
|---|---|---|---|
| `design-init`、`bridge-init` | 置き場の作成、外部との紐付け、設定ファイルと撮影環境の作成 | `local-design`（配置の準備）。紐付けと設定ファイルは作りません。撮影環境は `mock-capture` で作ります | 「S001_login の配置を準備して」 |
| `design-mock`、`bridge-mock` | モックの生成 | `bridge-mock`（名前は同じです）。`@dsCard` の記述は付けません | 「S001_login のモックを作って」 |
| `design-status`、`bridge-status` | 未反映の一覧、保存版や外部との違いの表示 | `local-design`（状態の確認）。画面ごとに保存版と比べます。`--local`・`--deep` と未反映の一覧はありません | 「S001_login の状態を確認して」 |
| `design-push`、`bridge-push` | 版の保存、または外部への反映（撮影と画面イメージの更新を含む） | `local-design`（版の保存）。外部への送信の代わりはありません。`--all` はなく、画面ごとに指定します。撮影は `mock-capture` です | 「S001_login の第 2 版を保存して」 |
| `design-pull`、`bridge-pull` | 受け取った版の検証、または外部で加えた変更の取り込み | `local-design`（受け取った版の照合）。外部からの取得の代わりはありません | 「受け取った S001_login の第 2 版を確認して」 |
| 撮影（旧版では `design-push` の一部） | 画面イメージの作成と更新 | `mock-capture` | 「S001_login のモックを撮影して」 |
| 停止時の通知と編集の記録（フック） | 未反映の画面の警告 | ありません。変更は `local-design` の状態の確認で調べます | — |

`design-push` や `design-pull` の名前で依頼すると、送信と取得は未実施と伝え、ローカルの操作をするかを確かめます。保存を送信の代わりにはしません。

### 移行の手順

1. **版をそろえる。** 案件を使うすべての端末で design-bridge を 0.8.0 以上にします（確かめ方は[版の確認](#版の確認)）。
2. **案件の指示と設定を直す。** `CLAUDE.md`・`AGENTS.md`・手順書にある `design-*` と `bridge-init`・`bridge-status`・`bridge-push`・`bridge-pull` の記述を、上の表の新しい入口に書き換えます。「push」「pull」「同期」と書いた手順は、版の保存や照合のことか、外部との送受信のことかを確かめます。後者の手順は使えません。ホストの権限設定に旧版の名前があれば消します。
3. **正本の置き場を確かめる。** 画面設計書は `specs/screens/`、モックは `mocks/`、画面イメージは `specs/assets/` に固定です。旧版の設定（`specsDir`・`mocksDir`・`assetsDir`）で別の場所を使っていた案件は、この場所へ移してから使います。`viewport` は撮影の `--width` と `--height` で指定し、`watch` はありません。
4. **作業の進捗と Git の除外を用意する。** 配置の準備、画面モックの生成、状態の確認、版の保存と照合、撮影には、`.gitignore` か `.git/info/exclude` の `.agent/.local/` の除外と、作業の進捗 `.agent/.local/work/<ID>/progress.md` が要ります。`.claude` の配下の進捗は読みません。
5. **画面ごとに状態を確かめる。** 旧版の未反映の記録（`pending.tsv`）は引き継ぎません。残したい組み合わせは版として保存します。旧版で保存した版（作業フォルダの `design-<画面ID>-<版>/`）は形式も場所も変わらず、そのまま照合できます。
6. **撮影を使う場合は撮影環境を作る。** 旧配置の `.venv/` は使いません。承認を得て作り直します。[撮影環境の構築と撤去](references/capture-environment.md)を参照してください。
7. **旧形式のファイルを整理する。** 次の表の方法で、利用者が手で行います。

### 案件に残る旧形式のファイル

扱いは対象ごとに異なります。このプラグインはどの対象も削除せず、頼まれても削除しません。整理は利用者が行います。

撮影環境（状態フォルダの `capture/`）と、その台帳（ホーム配下の `.agent/.local/plugins/design-bridge/capture-environments.json`）は旧形式のファイルではありません。撮影環境は setup の構築と撤去が扱います。下の表と手順の対象には含みません。

| 対象 | 場所 | このプラグインの扱い | 整理の方法 |
|---|---|---|---|
| 共通設定 | 案件の `.agent/design-bridge.json`（コミット対象。`projectId` を含む） | 読まず、書きません | すべての端末が新しい版になったと確かめられるまでは、差分を確かめて削除しコミットすることを勧めます |
| 旧配置の設定 | `.agent` を `.claude` に読み替えた場所の `design-bridge.json` | 読まず、書きません | 同上 |
| 状態フォルダ | 案件の `.agent/.local/plugins/design-bridge/` の `pending.tsv`・`bundle/`・`last-push.json` など（読み替えた場所も同様） | 読まず、書きません | Git の追跡外なら、下の手順で手で消せます。`bundle/` はモックの写し、`last-push.json` は `projectId` とハッシュを含みます |
| 旧配置の撮影用の環境 | 状態フォルダと同じ場所の `.venv/` | 使いません（撮影は `capture/` の環境を使います） | 不要なら下の手順で手で消します |
| 旧版の Chromium | 撮影に使う部品の共有の保存先（Windows の既定は `%LOCALAPPDATA%\ms-playwright`） | 使いません（撮影の Chromium は `capture/` の中に置きます） | ほかのツールと共用していることがあるので、消す前に他での利用を確かめます |
| 個人設定 | ホーム配下の `.agent/.local/plugins/design-bridge/user-config.json`（`.agent` を `.claude` に読み替えた場所も同様） | 読まず、書きません | 下の手順で手で消せます |
| モック内の記述と画像 | モックの `@dsCard` コメントと「Design カード」の文言、`specs/assets/` の画像 | 状態の確認と版の保存はモックを読み、`bridge-mock` は確認のうえ書き換えます。依頼と関係のない記述は残します。`specs/assets/<画面ID>.png` は `mock-capture` が撮影で書き、内容の違う画像は確認してから置き換えます | そのままにします。消すかどうかは利用者が決めます |
| 保存した版 | 作業フォルダの `design-<画面ID>-<版>/` | 版の保存・確認・照合で読み書きします。保存済みの版は書き換えません | 形式も場所も変わりません。作業フォルダと一緒に整理します |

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

### 版の確認

各端末で利用するホストのプラグイン一覧を開き、design-bridge が 0.8.0 以上であることを確かめます。自動更新を使わない端末では更新します。0.5.0 より前の版を入れたままの端末では、外部への送信経路とフックが動くことがあります。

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
│   ├── capture-environment.md       # 撮影環境の構築と撤去
│   ├── git-check.md                 # git を実行する前の検査
│   └── scripts/
│       ├── CLAUDE.md
│       ├── git-boundary.mjs         # git への確認（案件の Git の設定を読ませない）
│       ├── local-design.mjs
│       └── setup/                   # 撮影環境の構築と撤去
└── skills/
    ├── local-design/                # 配置の準備、状態の確認、版の保存、受け取った版の照合
    ├── bridge-mock/                 # 画面設計書から画面モックを作る
    └── mock-capture/                # モックを PNG にする
```

## 注意事項

### 名前が似ている別機能との区別

| 対象 | 何をするもの | 本プラグインとの関係 |
|-----|------------|------------------|
| 別マーケットプレイスの `design-sync` という名のスキル | 本番サーバーからフロントのリソースを取り込む | 無関係です |
| `coding` プラグインの `/design` コマンド | 実装・アーキテクチャの設計ワークフロー | 無関係です。画面モックは扱いません |

## ライセンス

[MIT License](LICENSE) の下で配布されています。
