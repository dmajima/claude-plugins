# connector

Backlog / Azure DevOps / GitHub / HUE ProjectBoard / ailead / Slack / Google Drive を、会話から操作します。投稿や更新の前には、必ず本人の承認を挟みます。Backlog と Azure DevOps に投稿する本文は、承認の前に、表示の崩れと機密情報も検査します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install connector@dmajima-claude-plugins
```

導入の後、`/connector:local-preflight` と入力すると、外部に接続せずに、投稿や更新の前に要る確認を調べられます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install connector@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

操作を決めて起動する入口です。中身はスキルと同じで、コマンドで起動しても、承認と、Backlog・Azure DevOps に投稿する本文の検査は省かれません。

| コマンド | 操作 |
|---|---|
| `/connector:backlog-read <課題キー・URL・検索語>` | 課題・コメント・共有ファイルの一覧の読み取り |
| `/connector:backlog-post <課題> <内容>` | 課題へのコメント投稿 |
| `/connector:backlog-update <課題> <変更内容>` | ステータス・担当者・期限などの更新 |
| `/connector:azure-read-pr <PR>` | PR とスレッドの読み取り |
| `/connector:azure-create-pr <元のブランチ> <先のブランチ> [指示]` | PR の作成 |
| `/connector:azure-approve-pr <PR> [投票の種別]` | PR の承認（投票） |
| `/connector:azure-post <PR か作業項目> <内容>` | PR・作業項目へのコメント投稿 |
| `/connector:github-read <PR>` | PR・差分・スレッドの読み取り |
| `/connector:github-post <PR> <操作>` | コメント・下書きのレビュー・スレッドの解決 |
| `/connector:projectboard-read <シートかタスク>` | タスクの読み取りと CSV 化 |
| `/connector:projectboard-sheet <シート>` | シート全体の構造解析とクリティカルパス |
| `/connector:projectboard-post <シート> <タスクの内容>` | タスクの追加 |
| `/connector:projectboard-update <タスク> <変更内容>` | タスクの更新 |
| `/connector:ailead-read <共有 URL>` | 共有リンクの会議データの取得 |
| `/connector:slack-read <チャンネル・検索語・利用者>` | チャンネル・メッセージ・利用者の検索と読み取り |
| `/connector:slack-post <送信先> <内容>` | メッセージ・リアクション・Canvas |
| `/connector:google-read <ファイル名か検索語>` | Google Drive の検索と読み取り |
| `/connector:google-post <題名> <種別>` | Google Drive へのファイルの作成・コピー |

スキルは `/connector:backlog` や `/connector:render-check` のように、それぞれ直接にも起動できます。

## 使い方

| 頼むこと | 使うスキル |
|---|---|
| 「投稿前に必要な確認を調べて」 | `local-preflight`（外部に接続しない） |
| 「Backlog で PROJ-123 を取得」「この課題にコメント投稿」「PROJ-123 を処理中に」 | `backlog` |
| 「feature/x から develop への PR を作成して」「PR !123 を承認して」「作業項目 #456 に調査結果をコメント」 | `azure` |
| 「GitHub の PR #42 にコメント」「スレッドを resolve」 | `github` |
| 「ProjectBoard の外部WBS を CSV にして」「クリティカルパスを出して」「SAMPLE-67 の進捗を 50% に」 | `projectboard` |
| 「ailead の共有リンクからデータを取得」 | `ailead` |
| 「Slack で検索」「Slack にメッセージ送信」 | `slack` |
| 「Drive でファイル検索」「ドキュメントを読んで」 | `google-workspace` |
| 「このコメントが Backlog で正しく表示されるかチェック」 | `render-check`（投稿しない） |

対象か操作がはっきりしないときは、先に尋ねます。

### 認証の準備

使っているホストの、認証済みの連携かサービスの CLI を優先します。どちらも使わないサービスには、値を環境変数で渡します。API キーやパスワードを、会話に書かないでください。

| サービス | 準備 |
|---|---|
| Backlog | 環境変数 `APIKEY` に対象スペースの API キーを、`APIKEY_HOST` にそのスペースのホスト（例: `example.backlog.jp`）を設定する。キーは Backlog の「個人設定 > API」で発行する |
| クラウドの Azure DevOps | `az login` を実行する（または、環境変数 `AZURE_DEVOPS_EXT_PAT`） |
| オンプレミスの TFS | 環境変数 `TFS_USER` と `TFS_PASS` にユーザー名とパスワードを、`TFS_PASS_HOST` にサーバーのホスト（例: `tfs.example.local`）を設定する |
| GitHub | ホストの GitHub 接続を使う。接続か、要る機能が無いときだけ、本人の選択で `gh` を使える |
| HUE ProjectBoard | 環境変数 `PB_EMAIL` と `PB_PASSWORD` にログインメールとパスワードを、`PB_PASSWORD_HOST` にテナントのホスト（`<テナント>.pm.apps.worksap.com`）を設定する |
| ailead | 要らない（認証の要らない、外部共有リンクだけが対象） |
| Slack・Google Drive | ホストの認証済みの連携を使う。連携が無いときだけ、環境変数 `SLACK_TOKEN`・`GOOGLE_DRIVE_TOKEN` に設定したトークンで、一部の操作を行える |

`_HOST` の付く変数は、その値を送ってよいホストです。1 つだけ書きます。依頼の対象がこのホストと違うか、設定が無ければ、何も送らずに止まります。別のスペースやサーバーで使うときは、値と組で設定し直してください。

環境変数は、ホストを起動する端末で、起動の前に設定します。起動した後に別の端末で設定しても、届きません。次の書き方なら、値が画面にもコマンドの履歴にも残りません（名前とホストは、上の表のものに替えます）。

```sh
# Bash。貼り付けて Enter を押す
read -rs APIKEY && export APIKEY
export APIKEY_HOST=example.backlog.jp
```

```powershell
# PowerShell 7.1 以上
$env:APIKEY = Read-Host -MaskInput
$env:APIKEY_HOST = 'example.backlog.jp'
```

既定の設定では、ホストが動かすコマンドまで届きます（Claude Code と Codex で確かめています）。利用者や組織の設定で、渡す変数を絞っていると届きません。届いていなければ、その変数の名前を示して、接続する前に止まります。

- 端末から起動しないアプリ（デスクトップ版など）では、この形で渡せません。端末から起動する CLI で行うか、ホストの認証済みの連携を使ってください。値を設定ファイルに書く方法は勧めません。
- 設定した値は、ホストが動かす全てのコマンド（リポジトリのビルドや試験も）に引き継がれます。信頼できないリポジトリを開くときは、設定しないでください。
- 終わったら、端末を閉じるか、`unset APIKEY`（PowerShell では `Remove-Item Env:APIKEY`）で消してください。

認証情報のファイル（`credentials.json`）があるときは、対象のホストが登録されているかの確かめに使えます。使うのは、本人が今回それを指定したときだけです。値はファイルから取り出さないので、環境変数の設定は、このときも要ります。エントリの書き方と、ファイルの条件は [認証の事前確認](references/credentials-precheck.md) にあります。`credentials-manager` プラグインは任意で、無くても使えます。

## できること

| スキル | 役割 |
|---|---|
| `local-preflight` | 7 サービス・18 の操作について、読み取りか書き込みか、要る確認を、接続せずに答える |
| `backlog` | 課題の検索・取得、コメントの投稿、ステータスなどの更新、共有ファイルの一覧 |
| `azure` | PR の作成・コメント（行の指定も）・承認・スレッドの状態の変更、作業項目へのコメント、コミットとビルドの結果の取得 |
| `github` | PR の情報・差分・スレッドの取得、コメント（範囲の指定も）、下書きのレビュー、スレッドの解決 |
| `projectboard` | WBS のタスクの読み取り・追加・更新、シート全体の構造解析（クリティカルパスを含む） |
| `ailead` | 外部共有リンクからの、文字起こし・AI の要約・参加者の取得（読み取りだけ） |
| `slack` | チャンネル・メッセージ・利用者の検索と読み取り、メッセージの送信、Canvas |
| `google-workspace` | Google Drive のファイルの検索・読み取り・作成・コピー |
| `render-check` | 投稿する本文が、投稿先で正しく表示されるかの検査 |

### 投稿の前の検査と承認

Backlog と Azure DevOps に投稿する本文は、`render-check` で検査してから、対象・操作・確定した内容を示し、承認を得て送ります。承認の後に内容が変われば、もう一度尋ねます。

```mermaid
flowchart LR
    A[投稿本文の下書き] --> B[render-check<br>5 カテゴリ検証]
    B -->|FAIL| C[修正案の提示<br>採用後に再チェック]
    C --> B
    B -->|PASS / WARN| D[プレビュー提示<br>ユーザー承認]
    D -->|承認| E[API 実行<br>backlog / azure]
    D -->|中止| F[投稿しない]
```

検査するのは、記法の食い違い（NOTATION）、意図しないリンクとメンション（AUTOLINK）、構造の崩れ（STRUCTURE）、機密情報（SECRET）、大きさ（SIZE）です。例えば、次のような事故を防ぎます。

- Backlog 記法のプロジェクトに Markdown を投稿し、見出しやコードの囲みがそのまま表示される
- TFS の作業項目のコメント（Markdown を解釈しない）に、Markdown を投稿する
- `@名前` や `#123`、課題キーで、意図しない通知やリンクができる
- トークンや API キーを投稿してしまう

GitHub・ProjectBoard・Slack・Google Drive の書き込みは、この検査の対象外ですが、対象と内容（更新なら変更の前と後）を示して承認を得ます。ProjectBoard では、書いた後にシートを取り直し、反映を確かめます。

## 知っておくこと

- 外部に送るのは、頼まれたサービスへの要求だけです。ailead と ProjectBoard では、作業ごとの Python の環境を作るときに、ライブラリを PyPI から取得します。
- 取得した結果と作業の記録は、対象リポジトリの `.agent/.local/work/<作業 ID>/` に置きます。同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。ailead の結果には、会議の内容と、共有キーを含む URL が入ります。
- Git の外、コミットの無いリポジトリ、ブランチの上にいない状態（CI の取り出しに多い）、Node.js 24 以上を使えない環境では、作業 ID を採れません。そのときも、記録をせずに続けます。中断した所からの再開と、別の会話やホストへの引き継ぎはできません。
- 作業 ID を採れないとき、ailead の取得と ProjectBoard の操作には、Git の管理下にない既存のフォルダを指定してください。結果はそこに置きます。指定が無く、尋ねられないとき（非対話など）は、読み取りだけを、OS の一時フォルダの下に作ったその回だけのフォルダで行い、場所を伝えます。消えることがあるので、要るものは移してください。ailead の結果には、会議の内容と、共有キーを含む URL が入っています。Node.js 24 以上が無いと、この 2 つは行えません。ほかの操作は、フォルダも Node.js も無しで行えます。
- 作業 ID を採れないときは、送った控えも残りません。投稿や更新の前と、結果が分からないときに、相手の側を読んで、同じものが既に無いかを確かめます。送ったものの ID は会話で伝えるので、続きを頼むときに渡してください。
- ProjectBoard を操作する間だけ、ログイン済みのセッション（Cookie）を、作業フォルダ（作業 ID を採れないときは、指定したフォルダ）の中の専用のフォルダに平文で置き、終わりに消します。指定するときは、共有や同期の対象でない、自分だけが読み書きできる場所を選んでください。作業フォルダが Git の除外の設定に入っていなければ、止まらずに警告します。作業フォルダに、Git が追跡しているファイルがあれば止まります。
- 認証情報のファイルは、本人が指定したものだけを読みます。リポジトリの中にあるなら、Git の除外の設定に入っていて、追跡されていないときだけ使います。
- 401・403 では、同じ認証や別の経路で試し直しません（ProjectBoard の読み取りでセッションが切れたときだけ、1 回ログインし直します）。書き込みは、通信が失敗しても自動では送り直しません。結果が分からないときは、状態を確かめてから、もう一度承認を得ます。
- PR の内容のレビューは、同じマーケットプレイスの `deep-code-review` が受け持ちます。このプラグインは、PR の作成・承認・コメントなどの操作そのものを受け持ち、単独で使えます。

### ほかのプラグインからの利用

PR の操作や、取得した結果を使って処理を続けるときの受け渡しを決めてあります。

| したいこと | 決まり |
|---|---|
| 投稿・更新を頼む | [委譲インターフェース](references/delegation-interface.md)。書き込みには、頼まれた場合でも本人の承認が要る |
| 取得した結果を、ファイルで受け取る | [サブエージェント呼び出しの手順](references/subagent-protocol.md)。結果のファイルと、その一覧を返す |

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。操作の事前確認（local-preflight）、作業 ID・進捗、Python の環境の準備、指定した認証情報ストアの照合と保存、ailead の保存した版の計算、ProjectBoard の作業フォルダの検査と後始末に使う。無くても、Backlog・Azure DevOps・GitHub・Slack・Google Drive の操作は、記録をせずに行える。確かめ方: `node --version` |
| Git | 2.26 以上。作業 ID・進捗と、作業フォルダや認証情報ストアが Git に入らないことの確認に使う。Git の外では要らない。確かめ方: `git --version` |
| Bash | 4 以上。Backlog・オンプレミスの TFS・ProjectBoard との通信、認証情報ストアの照合と保存、Python の環境の準備に使う。Windows では Git Bash。確かめ方: `bash --version` |
| curl | 7.55 以上。Backlog・オンプレミスの TFS・ProjectBoard との通信と、Slack・Google Drive の連携が無いときの代替だけに使う。確かめ方: `curl --version` |
| jq | 1.6 以上。Backlog・Azure DevOps・ProjectBoard に送る内容の組み立てと、応答の読み取りだけに使う。確かめ方: `jq --version` |
| Python | 3.11 以上。ailead の共有リンクの取得と、ProjectBoard の ID の変換・CSV 化・構造解析・書き込みだけに使う。確かめ方: `python --version` |
| 依存するプラグイン | なし |

クラウドの Azure DevOps を操作するときは、Azure CLI（`az`）と `azure-devops` 拡張も要ります。

## 依存システム

| システム | 用途 | 仕様 |
|---|---|---|
| Backlog REST API v2（`https://<space>.backlog.jp/api/v2/`） | 課題・コメント・ステータス・共有ファイル | [読み取り](skills/backlog/references/api-read.md)・[書き込み](skills/backlog/references/api-write.md) |
| Azure DevOps REST API（クラウドは 7.1、TFS は 6.0） | PR・作業項目・コミット・ビルド | [ホストの判定](skills/azure/references/host-detection.md)・[PR](skills/azure/references/pr-operations.md)・[作業項目](skills/azure/references/workitem-operations.md) |
| GitHub の認証済みの接続か、GitHub CLI | PR の取得・コメント・レビュー・スレッド | [操作別に要る機能](skills/github/references/pr-operations.md) |
| HUE ProjectBoard の内部 API（`https://<tenant>.pm.apps.worksap.com/wbs/`） | WBS のタスク | [読み取り](skills/projectboard/references/api-spec.md)・[書き込み](skills/projectboard/references/api-write.md) |
| ailead の公開共有ページと GraphQL API（`https://dashboard.ailead.app/`） | 会議データ | [API 仕様](skills/ailead/references/api-spec.md) |
| Slack Web API（`https://slack.com/api/`） | ホストの連携が無いときの代替（チャンネルの一覧、履歴、送信） | [代替の手順](skills/slack/references/mcp-fallback.md) |
| Google Drive API v3（`https://www.googleapis.com/drive/v3/`） | ホストの連携が無いときの代替（検索、メタデータ、読み取りだけ） | [代替の手順](skills/google-workspace/references/mcp-fallback.md) |

ProjectBoard は内部の API を、ailead は共有ページが使う API を呼ぶので、サービスの側の変更で使えなくなることがあります。そのときは、上の仕様と、各スキルのスクリプトを直します。

## ライセンス

[MIT License](LICENSE)
