# project-harness

対象プロジェクトに、AI エージェントの足場となる `.agent` ハーネス（`project.md` と、`references/` の仕様・設計・検証環境の文書）を作り、開発で生じたコードの変更を文書へ反映します。コードがまだない段階での、要件定義と仕様の先行作成にも対応します。画面のあるプロジェクトでは、画面設計書・HTML モック・画面イメージ（PNG）を手元で作り、機能仕様との対応と更新漏れを画面ごとに確かめられます。

## このドキュメントについて

この README は人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install project-harness@dmajima-claude-plugins
```

導入の後、対象のプロジェクトで新しいセッションを開きます。コードのあるプロジェクトでは `/project-harness:init`、これから作るプロジェクトでは `/project-harness:define` と入力すると始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install project-harness@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/project-harness:init [対象パス] [--non-interactive]` | コードを解析してハーネスを作る（`harness-init`） |
| `/project-harness:define [対象パス] [資料パス...] [--non-interactive]` | 要件定義と仕様から先に作る（`harness-define`） |
| `/project-harness:update [--full] [--non-interactive]` | コードの変更を文書へ反映する（`harness-update`）。`--full` は全量監査 |

スキルは `/project-harness:<スキル名>` でも起動できます。組み込みの `/init` は、ルートの `CLAUDE.md` を作る別の機能です。`/project-harness:init` は `.agent/` に文書を作り、ルートの `CLAUDE.md` には `@.agent/project.md` の行を足すだけで、既存の記述を消しません。

### 自動の通知

セッションの開始と再開のときに、最後の同期からの製品の変更が閾値に達していると、`harness-update` を勧める文を Claude に渡します。利用者の画面には出ません。文に入るのは閾値の数だけです。止めたいときは、`.sync-state.json` の `threshold_commits` を十分大きい値にします。
ハーネスのないプロジェクトでは、Git も起動せずに終わります。ハーネスのあるプロジェクトでは、開いただけで利用者の Git が動き、そのプロジェクトの Git の設定（`.git/config`）を読みます。設定は、ほかの場所を読ませることができるので、他人から `.git` ごと受け取ったプロジェクトは、開く前に `.git/config` を確かめてください。
履歴が極端に大きい案件では、12 秒で打ち切り、何も出しません。出なかった理由は、`claude --debug` で起動すると `[project-harness:sync-notice] not checked: <理由コード>` の行で分かります。

### 撮影環境を権限の設定で守る

撮影は、同梱の `run_via_job.sh` だけが起動します。撮影環境の Python やブラウザをエージェントが直接実行しないように、設定で拒否することもできます。次は一例です。`cd` してから相対パスで実行する場合などは防げません。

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

### `design-bridge` を取り除く

独立したプラグイン `design-bridge` を入れていた場合は、次の順に取り除きます。3 つのスキルは `/project-harness:local-design`・`/project-harness:bridge-mock`・`/project-harness:mock-capture` で使えます。

1. `claude plugin list` で、今の版を控えます。案件の `.agent/references/` はコミットしておきます。
2. `project-harness` を導入するか更新し、新しいセッションで上の 3 つが起動できることを確かめます。
3. `/plugin uninstall design-bridge@dmajima-claude-plugins` で取り除きます。案件の範囲に入れていた場合は、`claude plugin uninstall design-bridge@dmajima-claude-plugins --scope project` を使います（共有の `.claude/settings.json` が変わります）。取り除くまでは、読み込まれず、プラグインの一覧に「マーケットプレイスにない」というエラーが出ます。
4. `CLAUDE.md`・`AGENTS.md`・手順書・権限の設定に `design-bridge:` で始まるスキルの名前があれば、`project-harness:` に直します。撮影環境を拒否する設定の `design-bridge` は、置き場所の名前なので、そのままにします。
5. ハーネスのある案件で画面も管理したい場合だけ、「画面を登録して」と頼みます。登録すると、更新していない人とホストでは検査が止まるので、全員が 1〜4 を済ませてから行います。

### 前の版に戻す

1. 自動更新を使っている場合は `autoUpdate` を `false` にし、画面の登録のあとに加えた変更を確かめます。
2. 画面を登録した案件で 3.x までの版に戻すなら、登録のコミットを取り消すか、`.sync-state.json` の `harness_spec_version`、`.agent/references/design/`、`references/README.md` と機能仕様の管理欄を、登録前の内容に一緒に戻します。3.x までの版は、構成仕様 `2.1` のハーネスを受け付けません。4.x までの版は、ルートの `.gitignore` に `/.agent/.local/` の行が無い案件では、検査・進捗・版の保存・撮影が止まるので、行を足してから戻します。
3. リポジトリを複製し、使いたい版のコミットを取り出します。直前の版 4.5.3 は、コミット `56618a56` です（画面の登録は、そのまま使えます）。`design-bridge` が独立していた最後の版は、コミット `f3de06bb`（`project-harness` 3.1.22 と `design-bridge` 0.8.0）です。複製した `.claude-plugin/marketplace.json` の先頭の `name` の末尾に `-old` を付けます。同じ名前のまま今の登録を外すと、このマーケットプレイスから入れたほかのプラグインもすべて取り除かれます。
4. `/plugin uninstall project-harness@dmajima-claude-plugins` で今の版を取り除き、`/plugin marketplace add <複製先>` で登録し、`/plugin install project-harness@dmajima-claude-plugins-old`（要れば `design-bridge@dmajima-claude-plugins-old` も）で入れます。
5. 新しいセッションで、スキルが起動できることを確かめ、ハーネスの検査と保存した版の照合をやり直します。もう一度新しい版に上げるときは、先に `-old` のプラグインを取り除きます。

### 制限

- Windows では Git Bash が要ります。Git Bash の無い Windows は対象外です。
- Node.js 24 以上が見つからないと、通知は出ません。セッションの開始のときに、そのことと直し方が画面に出ます。スキルの手順の中の検査も動きません。
- 開いたフォルダの中に置かれた Node.js は使いません。利用者のホームに入れた Node.js（`~/.nvm` など）は、ホームを開いたときも使います。

## 使い方

次のように、普段の言葉で頼みます。スキルの名前を指定して始めることもできます（書き方は、上の導入手順）。

| 頼み方の例 | 使うスキル |
|---|---|
| 「プロジェクトの共通ハーネスを整備して」「仕様・設計ドキュメント体系を作って」 | `harness-init` |
| 「要件定義から始めたい」「実装前に仕様を作って」「新機能の仕様を先行作成して」 | `harness-define` |
| 「ハーネスを更新して」「変更をドキュメントに反映して」「実装を仕様に紐付けて」 | `harness-update` |
| 「仕様の鮮度を確認」「どの画面の設計やモックが古いか確認」「同じタスクを再開」 | `harness-project` |
| 「この画面を登録」「モックの差分を見せて」「画面設計の版を保存」 | `local-design` |
| 「設計書からモック生成」「トンマナの雛形を作成」 | `bridge-mock` |
| 「モックを画像で確認したい」「撮影環境を削除して」 | `mock-capture` |

### コードのあるプロジェクトに作る（`harness-init`）

対象は、独立した Git リポジトリのルートです。コミットがなくても、Git の外のフォルダでも、文書は作れます。既存のリポジトリのサブフォルダは対象にできません。大きいプロジェクトでは、調査と文書の生成に数分かかる場合があります。

1. 既存の資料（選択した入口・README・`docs/`）の取り込み方針を確認します
2. プロジェクトを調べます（技術スタック、機能と画面、アーキテクチャ、規約と用語）
3. 生成する範囲（全機能、主要機能のみ、個別選択）を選びます。画面を管理する場合は、登録する画面も選びます
4. `environments/` に書く検証コマンドを実行してよいかを確認します（対象リポジトリのコードを実行するため）
5. ハーネス一式を作り、検証し、`.sync-state.json` に同期の基準を記録します（コミットがなければ、最初のコミットのあとに記録します）

### 仕様から先に作る（`harness-define`）

1. Git が未初期化なら、`git init` をしてよいかを確認します（断っても、コミットが 0 件でも使えます）
2. 要件メモや議事録があれば、取り込み方針を確認します（原本は変えません）
3. 目的、機能の一覧、画面と流れ、ルールと用語、非機能と制約の順に、対話で要件を聞き取ります
4. 要件定義書と仕様設計書（`status: draft`）、ハーネスの骨格を作ります
5. 合意した文書を `status: agreed` にします
6. コミットが 0 件なら、承認を得て初回コミットを行い、同期の基準を決めます

実装が始まってから `harness-update` を使うと、未実装の仕様と実装のファイルの対応を照合し、`sources` の紐付けと `status: implemented` への変更を提案します（実装追随）。ハーネスのあるプロジェクトで、未実装の機能の仕様を先に作るときにも使えます。

### 変更を反映する（`harness-update`）

最後の同期より後の変更を、反映計画（更新、ソースの移動、新規、整理の候補）として示し、承認された対象だけを文書へ反映します。用語集や規約など、対応するソースを持たない文書も含めて見直すときは、`--full`（全量監査）を付けて頼みます。

### 画面の設計とモック

機能仕様を書いたあと、画面ごとに設計書・モック・画像を対応づけて管理できます。

| 順 | 依頼の例 | 結果 |
|---|---|---|
| 1 | 「ログイン画面を仕様から設計し、モックも管理したい」 | 画面 ID（例 `S001_login`）を決め、機能仕様（`draft`）と画面設計書 `specs/screens/S001_login.md` を作り、画面一覧に登録します |
| 2 | 「S001_login のモックを作って」 | `mocks/S001_login.html` を作り、画面一覧と設計書から辿れるようにします |
| 3 | 「S001_login のモックを画像で確認したい」 | 依頼したときだけ `specs/assets/S001_login.png` を撮影します |
| 4 | 「どの画面の設計やモックが古いか確認して」 | 登録した画面ごとに、設計書・雛形・モック・画像の更新漏れと理由を示します |
| 5 | 「この組み合わせを第 2 版として保存」「受け取った第 2 版を確認」 | 別のホストや担当に渡す版を、同じ作業 ID で保存・照合します |

たとえば入力エラーの文言を設計書で変えると、その画面に「設計書変更・モック要確認」と表示されます。モックを直して記録すると、古い画像がある画面は「再撮影候補」になります。画面の資料だけの変更は、製品コードの鮮度に数えません。モックができても、実装の裏付けがなければ仕様は `agreed` のままです。

既存の画面設計書やモックも、置き場所を変えずに登録できます。登録は選んだ画面だけに行い、変更する内容を先に示します。登録より前にコミットした設計書やモックは、鮮度の件数に残ります。登録のあとに一度 `harness-update` を使うと、反映する製品の変更がないことを確かめて、同期の基準が進みます。

詳しくは [画面管理の仕様](references/screen-spec.md) と、[local-design](skills/local-design/README.md)・[bridge-mock](skills/bridge-mock/README.md)・[mock-capture](skills/mock-capture/README.md) の説明を参照してください。

## できること

| スキル | すること |
|---|---|
| `harness-project` | ハーネスの骨格の作成、鮮度の検査、作業の進捗の記録と再開、画面一覧の読み取り専用の確認。旧配置の[移行候補の診断](references/legacy-preview.md)（頼まれたときだけ） |
| `harness-init` | プロジェクトを解析して `.agent` ハーネスを作る。画面と既存の資料の対応候補を示し、選んだ画面を登録する |
| `harness-define` | コードがない状態で、対話と資料から要件定義書・仕様設計書・画面設計書とハーネスの骨格を作る |
| `harness-update` | 最後の同期からの差分で、影響する文書を見つけて直す。実装追随と、画面の更新漏れの確認も行う |
| `local-design` | 画面設計書とモックの置き場の準備、画面の登録、状態の確認、版の保存、受け取った版の照合 |
| `bridge-mock` | 画面設計書から HTML モックを作成・修正する。共通の雛形だけも作れる |
| `mock-capture` | モックを端末の中だけで PNG にする。撮影環境の構築と撤去も行う |

同梱の検証スクリプトは、索引とファイルの一致、frontmatter、行数、埋め残し、秘密値らしい記述、入口からの到達性、`status` の値、画面の対応を機械で確かめます。外部の設計サービスへの送信と取得、モックからの製品コードの生成は行いません。

### 作られるハーネスの構成

詳しい仕様は [構成の仕様](references/structure-spec.md) にあります。

```text
<対象のリポジトリ>/
├── AGENTS.md・CLAUDE.md            # 選んだ入口。既存の本文は残し、共通索引への参照だけを足す
├── specs/                         # 画面を扱う場合だけ（利用者の資料）
│   ├── screens/<画面ID>.md         # 画面設計書（項目・操作・状態の正本）
│   └── assets/<画面ID>.png         # 画面イメージ（撮影したときだけ）
├── mocks/                         # 画面を扱う場合だけ（利用者の資料）
│   ├── _tokens.html・_layout.html # 共通の配色・余白・レイアウト
│   └── <画面ID>.html               # HTML モック
└── .agent/
    ├── project.md                 # プロジェクトの概要と技術スタック（100 行以内）
    └── references/
        ├── README.md              # 文書の索引と整理のルール
        ├── .sync-state.json       # 同期の状態（構成仕様の版、最後に同期したコミット、閾値）
        ├── requirements/          # 要件定義書（仕様から先に作るときだけ）
        ├── specs/                 # 仕様設計書（機能の目的・業務ルール・動作）
        ├── design/                # 画面一覧と台帳（画面を登録したときだけ）
        ├── system-designs/        # 詳細設計書
        ├── flows/                 # 画面の場所と行き方
        ├── environments/          # ビルド・テスト・起動・検証のコマンド
        ├── conventions/           # コーディング規約・命名・配置・コミットの規約
        ├── architecture/          # システム構成・依存・データモデル
        ├── decisions/             # 設計判断の記録（ADR）
        └── glossary.md            # 用語集
```

各文書は frontmatter の `sources`（対応するソースのパス）を持ち、`harness-update` が Git の差分と照合して、影響する文書だけを更新します。大規模なリポジトリやモノレポでは、パッケージごとに 1 段だけ分けられます（`specs/<パッケージ>/<機能>.md`）。

## 知っておくこと

### 書き込む場所と、止まる場合

- 書くのは `.agent/` の下が基本です。ルートの `CLAUDE.md`・`AGENTS.md`・`.gitignore`、`specs/`、`mocks/` は、頼まれた範囲を示して、承認を得てから変えます。製品のソースコードは変えません。
- 進捗、保存した版、撮影の記録は、対象のプロジェクトの `.agent/.local/work/<作業 ID>/` に置きます。Git で共有しないものなので、`.gitignore` に `/.agent/.local/` を足すかを、書く前に確かめます。断っても使えます。鮮度や状態を見るだけの依頼では、尋ねずにお知らせだけします。
- `.agent/.local/` に Git で追跡済みのファイルがあるとき、経路にリンクがあるとき、リポジトリの情報が正しくないときは、止まって理由を伝えます。版の保存と撮影が見る条件は [git を実行する前の検査](references/git-check.md) にあります。
- 同じ作業ツリーを別のホストで開くと、`.agent/.local/` の進捗と成果物は、そのホストのモデルにも読まれます。機密のある案件では、使うホストを分けてください。

### Git や Node.js を使えない場所で使うとき

次の場所でも、文書とモックは作れます。作業 ID と進捗は残らないので、別の会話・ホスト・担当へ引き継ぐことと、中断したところからの再開はできません。

| 場所 | 行えないこと |
|---|---|
| ブランチの上にいない状態（detached HEAD。CI の取り出しに多い） | 進捗の記録と再開、版の保存と照合、撮影 |
| コミットのないリポジトリ | 上に加えて、鮮度の検査、変更の反映（`--full` の全量監査は使えます）、画面の登録。最初のコミットのあとに同期の基準を作ると、使えるようになります |
| Git の外のフォルダ | 上と同じです。`git init` をしてよいかを、始める前に確認します |
| Node.js 24 以上を使えない環境 | 進捗の記録と再開、版の保存と照合、撮影、画面の検査と登録。変更は反映できますが、同期の基準は進みません |

### 複数の人やホストで使うとき

画面を登録すると、ハーネスの構成仕様が `2.1` になります。新しく作るハーネスは、画面がなくても `2.1` です。`2.1` のハーネスは、このプラグインの 3.x までの版では検査が止まります。同じ案件を使う全員と、使っている全てのホストを更新してから、画面を登録してください。登録しない間は、構成仕様 `2.0` のハーネスを、書き換えずにそのまま使えます。

### 外部との通信と、Git の扱い

- プラグインのスクリプトは、撮影環境を作るときを除き、外部に接続しません。撮影環境を作るときだけ、承認を得たうえで、PyPI と Playwright の配布元から部品を取得します。プロジェクトのデータは送りません。
- 版の確認と撮影で起動する git には、案件の Git の設定とオブジェクトを読ませません。ハーネスの検査・差分の一覧・画面の登録と記録・進捗には、利用者の通常の Git を使います。他人から `.git` ごと受け取った案件では、Git が設定の指す場所を読んだり、`git diff` などが設定に書かれたプログラムを起動したりすることがあります。先に `.git/config` を確かめてください。
- 履歴の一部だけを持つ複製（`git clone --filter`）でも、足りない履歴を取りに行きません。その場合の数え方と、取り寄せ方は [同期の仕様](references/sync-spec.md#23-履歴の一部が手元にない複製) にあります。

### 撮影で守ること

- 撮影は、`mocks/` の HTML を端末の中だけで PNG にします。Chromium の外部への接続は、要求の横取り、オフライン、名前解決の無効化、届かないプロキシ（127.0.0.1 の 9 番ポートに待ち受けがないことが前提）、JavaScript の無効化で止めます。サンドボックスは、描画の処理が乗っ取られた場合に、そこから直接通信するのを妨げる層です。
- 次のことは防げません。OS・ホスト・ほかのソフトの通信（同期ソフト、ウイルス対策のクラウド照会など）、接続済みのネットワークドライブ、Chromium の未知の脆弱性、画像の中身の誤り、ほかの利用者が案件のフォルダに書ける端末でのファイルの差し替え。より強い保証が要る場合は、OS のファイアウォールとホストの権限設定を使ってください。
- 撮影環境の置き場所（案件の `.agent/.local/plugins/design-bridge/capture/`）と、ホームの台帳（`.agent/.local/plugins/design-bridge/capture-environments.json`）の名前は、作成済みの環境と利用者の権限の設定がそのまま使えるように、`design-bridge` にしています。
- 画面の状態は、ファイルの SHA-256 が記録と同じかどうかだけを示します。表示や操作の正しさと承認は、別に確認してください。

### ほかの機能との関係

| 対象 | 関係 |
|---|---|
| `coding` プラグイン | `.agent/references/conventions/README.md` に規約の文書への参照を登録しておくと、実装のときに読まれます。`coding` の設計は実装とアーキテクチャの設計で、画面のモックは扱いません |
| `maintenance` プラグイン | 無関係です。あちらはプラグイン自体の更新、`harness-update` は対象のプロジェクトの文書の同期です |
| 別のマーケットプレイスの `design-sync` という名前のスキル | 無関係です。本番のサーバーからフロントのリソースを取り込むものです |

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。ハーネスの検査、画面の台帳、版の保存と照合、作業 ID と進捗、開始時の通知、撮影に使う。無くても、文書とモックは作れる（通知は出ない）。確かめ方: `node --version` |
| Git | 2.30 以上。対象のリポジトリの確認と、最後の同期からの変更を数えるのに使う。無くても、文書とモックは作れる。確かめ方: `git --version` |
| Bash | 4 以上。ハーネスの検証スクリプトと、モックの撮影・撮影環境の構築と撤去に使う。Windows では Git Bash のものを使う。確かめ方: `bash --version` |
| Python | 3.12 以上。モックを撮影する環境を作るときだけ使う。3.12〜3.14 の 64 bit 版に限る。確かめ方: `python --version` |
| 依存するプラグイン | なし |

| 操作 | 要るもの |
|---|---|
| ハーネスの文書、要件と仕様の文書、モックの作成 | なし（Git と Node.js がない場所で行えないことは、上の「知っておくこと」） |
| 変更の反映 | Git（コミットが 1 つ以上）。同期の基準を進めるには Node.js も |
| 鮮度の検査、画面の登録 | Node.js、Git（コミットが 1 つ以上） |
| 進捗、版の保存と照合 | 上の行と同じものに加えて、ブランチの上にいること |
| ハーネスの検証スクリプト | Bash（同期の基準と画面の検査には Node.js も） |
| モックの撮影（任意） | 進捗と同じものに加えて、Bash と、案件ごとの撮影環境（約 500 MB）。作るときだけ、Python 3.12〜3.14（64 bit）と、PyPI と Playwright の配布元に届くネットワークが要ります。Windows x64 と Linux x64 に対応します |

画面を扱わないプロジェクトに、画面用のフォルダや撮影環境は作りません。撮影環境の詳しい条件は [撮影環境の構築と撤去](references/capture-environment.md) にあります。

## `design-bridge` を使っていた場合

独立したプラグイン `design-bridge` の 3 つのスキル（`local-design`・`bridge-mock`・`mock-capture`）は、同じ名前でこのプラグインに入っています。旧いプラグインの取り除き方は、Claude Code 版と Codex 版の導入手順にあります。

次のものは変わらず、そのまま使えます。

- 正本の置き場所（`specs/screens/`・`mocks/`・`specs/assets/`）と、作業の進捗（`.agent/.local/work/<作業 ID>/`）
- 保存した版 `design-<画面ID>-<版>/` の 3 ファイル
- 撮影環境と、ホームの台帳

### 旧い名前で頼んだとき

| 旧い入口 | 使うスキル | 依頼の例 |
|---|---|---|
| `design-init`、`bridge-init` | `local-design`（配置の準備）。外部との紐付けと設定ファイルは作りません。撮影環境は `mock-capture` で作ります | 「S001_login の配置を準備して」 |
| `design-mock`、`bridge-mock` | `bridge-mock` | 「S001_login のモックを作って」 |
| `design-status`、`bridge-status` | `local-design`（状態の確認）。画面ごとに保存版と比べます | 「S001_login の状態を確認して」 |
| `design-push`、`bridge-push` | `local-design`（版の保存）。外部への送信の代わりはありません | 「S001_login の第 2 版を保存して」 |
| `design-pull`、`bridge-pull` | `local-design`（受け取った版の照合）。外部からの取得の代わりはありません | 「受け取った S001_login の第 2 版を確認して」 |
| 停止時の通知と編集の記録 | ありません。画面の状態の確認で調べます | — |

設定（`specsDir`・`mocksDir`・`assetsDir`）で別の場所を使っていた案件は、`specs/screens/`・`mocks/`・`specs/assets/` へ移してから使います。

### 残っているファイル

次のファイルは、このプラグインは読まず、書かず、頼まれても削除しません。整理は利用者が行います。撮影環境（`capture/`）と台帳（`capture-environments.json`）は今も使うので、対象に含みません。

| 対象 | 場所 | 整理の方法 |
|---|---|---|
| 共通設定 | 案件の `.agent/design-bridge.json`（`.agent` を `.claude` に読み替えた場所も同じ） | 使っている全ての端末から `design-bridge` を取り除いたことと、差分を確かめてから、削除してコミットします |
| 状態フォルダ | 案件の `.agent/.local/plugins/design-bridge/` の `pending.tsv`・`bundle/`・`last-push.json` と、直下の `.venv/` | Git の追跡外なら、下の手順で手で消せます |
| 旧い Chromium | 撮影に使う部品の共有の保存先（Windows の既定は `%LOCALAPPDATA%\ms-playwright`） | ほかのツールと共用していることがあるので、消す前に利用を確かめます |
| 個人設定 | ホームの `.agent/.local/plugins/design-bridge/user-config.json` | 下の手順で手で消せます |

手で消すときは、`git ls-files -- <対象>` の出力が空で、対象とそこに至るフォルダ、対象の下にリンクやジャンクションがないことを確かめます。消すのは `…/plugins/design-bridge/` の中の旧いファイルだけにし、`capture/` を残します。

## 変えたいとき

利用するプロジェクトの側で変えられること。

| 変えたいこと | 場所 |
|---|---|
| モックの配色・余白・全画面の骨格 | 対象のプロジェクトの `mocks/_tokens.html`・`mocks/_layout.html` |
| 撮影の大きさ・待ち時間 | 撮影の `--width`・`--height`・`--no-full-page`・`--settle-ms` |
| 更新を勧める閾値（コミット数。既定は 10、仕様から先に作ったときは 30） | 対象のプロジェクトの `.agent/references/.sync-state.json` の `threshold_commits` |

プラグインを直すときの正本。

| 変えたいこと | 場所 |
|---|---|
| フォルダの構成、frontmatter と `sources` の書き方、`status` の意味、骨格を作る順序、モノレポ | [structure-spec.md](references/structure-spec.md) |
| 記載の原則、秘密値の扱い、検証の項目 | [authoring-spec.md](references/authoring-spec.md) |
| 同期の仕組み（状態の書式、差分の検出、実装追随、開始時の通知） | [sync-spec.md](references/sync-spec.md) |
| 画面の台帳・管理欄・状態の判定 | [screen-spec.md](references/screen-spec.md) |
| 作られる文書の雛形 | [references/templates/](references/templates/) |

撮影の処理や依存の定義を変えたときの回帰試験は、[mock-capture の説明](skills/mock-capture/README.md) を参照してください。

## ライセンス

[MIT License](LICENSE)
