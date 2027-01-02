# deep-code-review

コードの変更（ブランチの差分・プルリクエスト・特定のファイル）を、実装・テスト・セキュリティ・アーキテクチャ・フロントエンドの観点別スキルでレビューし、優先度を付けた統合サマリと最終判定（`Ready to Merge` / `Needs Attention` / `Needs Work`）を返します。GitHub と、Azure DevOps（クラウドとオンプレ TFS）の PR に対応します。

> **注記**: Anthropic 公式の `claude-plugins-official` にある `code-review` とは無関係の、個人開発の拡張です。オンプレ TFS（NTLM）への対応、8 言語と主要フレームワークの観点プロファイル、仕様の推論、役割どうしで議論するチームレビューを独自に持ちます。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。機能の計画とリリース判定のルールは [ロードマップ](references/roadmap.md) にあります。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install deep-code-review@dmajima-claude-plugins
```

導入の後、`/deep-code-review:code-review-standard` と入力すると、今のブランチのレビューを始めます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。

動かすのに欠かせないほかのプラグインはありません。PR の取得と投稿を使うときだけ、同じカタログの `connector` を別に導入します。

```text
/plugin install connector@dmajima-claude-plugins
```

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install deep-code-review@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/deep-code-review:code-review-standard [対象]` | 標準モードのレビュー。差分に当てはまらない観点は省く |
| `/deep-code-review:code-review-quick [対象]` | 簡易モード（実装・テスト・セキュリティだけ）のレビュー |
| `/deep-code-review:clear-worktree <作業 ID>` | PR レビュー用の作業ツリーの一覧と、確かめたうえでの削除 |

対象には、PR の番号か URL、ファイル、`spec=<仕様書のパス>` を渡せます。省くと、今のブランチと、自動で選んだ比較先の差分です。スキルは `/deep-code-review:pr-review`・`/deep-code-review:local-review` のように、名前でも起動できます。

### 役割とチームレビュー

13 の役割が、サブエージェントとして登録されます。大きな変更や、認証・決済・データベースなどに関わる変更では、利用者に確かめたうえで、役割に指摘と反論をやり取りさせるチームレビューも選べます。役割どうしが直に連絡できないときは、主担当が間に入って指摘を渡します。通常のレビューの 6 倍ほどまで、トークンを使うことがあります。起こした役割に続きを頼めない環境と、断ったときは、同じ役割を個別に動かします。

### 実行の許可

作業 ID と進捗の記録、差分の集約、PR レビュー用の作業ツリーの操作では、同梱のスクリプトを `node` と `bash` で動かします。実行の確認が出たら、内容を見て答えます。非対話で使うときは、これらの実行を先に許可しておきます。許可が無いと、作業 ID と進捗を残さずにレビューを行い、作業ツリーの操作は行いません。

ビルド・テスト・検査は、次の 3 つの役割が、対応するコマンドの実行が許可されているときだけ動かします。使うプロジェクトの `.claude/settings.json` で許可します。許可が無ければ、動かさずに、未実施とその理由を報告します。

| 役割 | すること | 許可の例 |
|---|---|---|
| `linter-static-analysis` | ビルド、Linter、整形の検査 | `Bash(dotnet *)`・`Bash(npm *)`・`Bash(eslint *)`・`Bash(prettier *)`・`Bash(tsc *)`・`Bash(pwsh *)` |
| `test-runner` | ユニットテスト | `Bash(dotnet *)`・`Bash(npm *)`・`Bash(jest *)`・`Bash(vitest *)`・`Bash(pytest *)`・`Bash(pwsh *)` |
| `dependency-safety` | 依存の脆弱性の検査 | `Bash(dotnet *)`・`Bash(npm *)`・`Bash(pip-audit *)`・`Bash(osv-scanner *)`・`Bash(trivy *)` |

## 使い方

### 頼み方の例

| 頼むこと | 使うスキル |
|---|---|
| 「このブランチをレビューして」「src/Order/Order.cs をレビューして」 | `code-review` |
| 「仕様書 docs/specs/order.md と整合性を確認して」 | `code-review`（`spec=` で仕様書を渡す） |
| 「PR #123 をレビューして」「<PR の URL> をレビュー」「PR #123 の未解決コメントを確認して」 | `pr-review` |
| 「セキュリティ観点だけレビューして」「フロントエンドの変更を見て」 | 観点別のスキル |
| 「用意した差分をレビューし、次のテストをまとめて」 | `local-review` |
| 「PR レビューに必要なツールを確認して」 | `env-setup` |

初めてなら「このブランチをレビューして」から始めます。PR のレビューには、対象のリポジトリと、`connector` の認証済みの接続が要ります。

### 標準と簡易

| モード | 動員観点別スキル | 内訳エージェント（権限なければ SKIPPED） | 用途 |
|--------|----------------|-----------------------------------------|------|
| 標準（`mode=standard`） | 5種：impl / testing / security / architecture / frontend（差分内容により architecture / frontend は省略可） | 最大10種：impl + linter + perf + test + runner + sec + dep + arch + dba + web | 通常のコードレビュー（既定） |
| 簡易（`mode=quick`） | 3種：impl / testing / security の必須トリオ | 最大7種：impl + linter + perf + test + runner + sec + dep | 軽微な修正・時間 / コスト制約 |

モードは観点別スキルの単位で決まります。各スキルの中の役割は、どちらのモードでも全て動きます。モードを指定しなければ尋ね、答えを得られない場合（CI/CD など）は標準で進めます。

### PR レビューの流れ

1. `pr-review` が PR の番号か URL を受け取り、ホストを判定します。
2. `connector` が、対象と権限、使える操作を確かめます。選んだ経路で要る場合だけ、`env-setup` でツールを確かめます。
3. PR の情報・差分・スレッドを取得します。
4. 未解決コメントが解消したかを判定します。ステータスは、本人の承認があったものだけ更新します（GitHub は resolveReviewThread、Azure DevOps は status=fixed）。
5. `code-review` に委ね、観点別スキルを並列に動かします。
6. 結果を報告します。内容と対象の承認があったものだけ、行の範囲を指定して投稿します。
7. 投稿の件数、残ったスレッド、作業ツリーの状態を含めて、完了を報告します。

### 手元の差分だけのレビュー

`local-review` は、作業 ID と `inputs/changes.diff` を渡すと、変更行と観点別の根拠を照合し、同じ作業フォルダに `review-summary.md` と `next-tests.md` を作ります。外部の接続は使いません。形式は [ローカル差分の手順](references/local-review.md) にあります。作業 ID を採れない場所では、渡された差分を同じ観点で確かめ、結果を会話で返します。

## できること

- **8 言語 + 主要フレームワークの観点プロファイル**: 差分から言語とフレームワークを自動で検出し、当てはまる観点を適用します。
- **観点別マルチエージェントレビュー**: 5 つの観点スキルが、最大 10 種の専門の役割を並列に動かします。
- **信頼度スコアによる誤検知抑制**: 全ての指摘に信頼度 0〜100 を付け、60 未満の推測による指摘は統合サマリから外します。外した件数は集計に示します。
- **プロジェクト規約優先の 5 段階解決**: ユーザー指示 > 機械設定（.editorconfig 等） > 文書規約（`.agent/project.md`・`CONTRIBUTING.md` 等） > 既存慣習 > 言語デファクトの順で、評価の基準を決めます。
- **レビュー状態の永続化**: 結果をブランチごとに state.yaml へ保存し、再レビューのときに、前回の指摘が解消したかを引き継ぎます。
- **PR レビュー**: GitHub と Azure DevOps（クラウドとオンプレ TFS）の PR に、承認された範囲で、全体のサマリーと行ごとのコメントを投稿し、スレッドの解消まで追います。
- **仕様書ベースの整合性チェック**: inputs フォルダか `spec=` で渡した仕様書を「あるべき姿」としてレビューします。
- **コード信頼性原則**: 提出コードには誤りがある前提で評価します。コードのパターンから規約を類推するときは、承認を求めます。

### スキル

| スキル | 役割 | 主要動員エージェント |
|--------|------|---------------------|
| `code-review` | オーケストレーター（モード選択・スコープ確定・言語/FW 検出・チームレビューの採用判定・観点別スキル統合・信頼度足切り・Verdict 判定） | — |
| `code-review-implementation` | 実装品質観点 | implementation-engineer / linter-static-analysis / performance-reviewer |
| `code-review-testing` | テスト観点 | test-engineer / test-runner |
| `code-review-security` | セキュリティ観点 | security-engineer / dependency-safety |
| `code-review-architecture` | アーキテクチャ観点（DB含む） | architect / dba |
| `code-review-frontend` | フロントエンド観点 | web-designer |
| `code-review-spec-inference` | 期待挙動の推論支援（PR の説明・コメント・外部リンクから「あるべき姿」を推論） | `pr-review` または `code-review` からの委譲専用 |
| `pr-review` | PR レビュー（GitHub / Azure DevOps 両対応・I/O アダプタ層） | code-review に委譲 + spec-inference 連携 |
| `local-review` | 手元の差分と観点別の結果の集約 | — |
| `env-setup` | 外部依存ツールの確認と、承認されたものの導入（gh / az / csharp-ls / typescript-language-server 等） | — |

### チームレビューのパターン

差分の主な性質に応じて、5 つのパターンから役割の組み合わせを選びます。

| パターン | 採用条件 | チーム構成 | 前段の役割 |
|---------|---------|-----------|--------------------|
| `quality-assurance` | 標準的な大規模レビュー（10ファイル超 or 1,000行超） | arch(リード) + impl + test + sec | linter / perf / dep / runner |
| `security-compliance` | 認証/決済/PII/外部API/OSS依存追加 | sec(リード) + impl + legal + infra | dep / linter / perf / test / runner / dba（DB 変更時） |
| `system-design` | 大規模リファクタ・設計変更・技術選定 | arch(リード) + impl + sec + pl | linter / perf / dep / test / runner |
| `data-quality-extended` | DB スキーマ・マイグ・SP・大量クエリ | arch(リード) + impl + test + sec | **dba（重点）** + linter / perf / dep / runner |
| `frontend-quality-extended` | 大規模UI・Vue.js設計・Liquid再構築 | arch(リード) + impl + test + sec | **web-designer（重点）** + linter / perf / dep / runner |

簡易モード、軽微な変更、チームの機能が使えない環境、非対話、断られた場合は、選んだ役割を個別に動かします。

### 対応言語・フレームワーク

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

観点プロファイルの無い言語（Go / Rust / Ruby 等）は「未対応言語」として統合サマリに示し、プロジェクト規約と汎用観点だけで評価します。推測した規約では指摘しません。

### 役割（13 種）

| 用途 | エージェント |
|------|-------------|
| 観点別スキルが動かす（10 種） | implementation-engineer / test-engineer / security-engineer / linter-static-analysis / test-runner / performance-reviewer / dependency-safety / architect / dba / web-designer |
| 専門の評価だけに使う（3 種） | legal-advisor（`security-compliance`）/ infrastructure-engineer（`security-compliance`）/ project-leader（`system-design`） |

## 知っておくこと

### 書き込む場所

- レビューの状態と報告書は、対象のリポジトリの `.agent/.local/work/<作業 ID>/` に置きます。レビューするソースコードは書き換えません。
- PR のレビューでは、承認を得てから、同じ作業フォルダの中に作業ツリーを作り、メインの作業状態を変えずに確かめます。消すのも、承認があったものだけです。変更や未追跡のファイルがある作業ツリーは残します。取り出しか更新の途中で失敗したときだけは、途中の作業ツリーをその場で片付け、次に作り直せるようにします。消すのは、PR の版と同じ中身だと確かめられたファイルだけです。置いたファイル・変えたファイル・リンク・取り出したサブモジュールなどがあれば、消さずに残すか隣へ移して、場所を伝えます。ほかのアプリが使っていて消しきれないときも場所を伝えるので、閉じてからもう一度頼むと、続きから片付けます。
- `.agent/.local/` が Git の除外の設定に入っていないときは、`.gitignore` に足すかを尋ねます。断っても続けられます。その中に Git が追跡しているファイルがあるか、経路にリンクがあると止まります。
- Git の外、コミットの無いリポジトリ、ブランチの上にいない状態（CI の取り出しに多い）、`node` を使えないか実行が許可されない環境では、作業 ID を採れません。そのときも、記録をせずにレビューを最後まで行い、結果を会話で返します。作業 ID・進捗・state.yaml は残らないので、中断した所からの再開と、別の会話やホストへの引き継ぎはできません。次のレビューで前回の指摘と照合するには、前回の統合サマリを渡します。Git の管理下にないフォルダを指定すると、報告書をそこに置きます。
- 作業 ID を採れない場所での PR のレビューは、PR 用の作業ツリーを作らず、差分だけで確かめます。投稿は、対話で承認されたものだけを、今のコメントと重ならないことを確かめてから行います。途中で中断すると、投稿済みかどうかは、PR のスレッドと見比べて確かめることになります。
- CI では、比較先のブランチと履歴も取り出しておきます（GitHub Actions の `actions/checkout` なら `fetch-depth: 0`）。履歴が浅いと、差分を取れません。
- 同じ作業ツリーを別のホストで開くと、`.agent/.local/` の差分・指摘・仕様の資料は、そのホストのモデルにも読まれます。

### 外部への送信

- PR への投稿・返信・解消・ステータスの変更は、既定では行いません。対象と内容ごとに承認されたものだけを行います。PR の外（Issue・Work Item・別の PR・Wiki・通知）には書き込みません。
- コードを外部の AI や SaaS に送るサービス（coderabbit / sonarqube / autofix-bot 等）は使いません。
- PR の説明などにある外部の資料は、許可されたホストのものだけを、確かめてから取得します。

### 機能ごとに要るもの

どれも自動では導入しません。

| 操作 | 必要な機能 | 利用できない場合 |
|---|---|---|
| GitHub・Azure DevOps の PR 操作 | 別に導入した `connector` と、対象の認証済み接続。GitHub では必要な操作を接続で実行できれば `gh` は不要 | 取得・投稿・変更のうち利用できない操作は未実施。手元の差分を指定された場合はその範囲でレビュー |
| C#・TypeScript・JavaScript の型や参照の確認 | ホストの言語機能、接続済み LSP、同一版の型検査結果 | 静的読解を行い、型・参照の未確認範囲を報告 |
| .NET の非推奨 API・破壊的変更の照合 | Microsoft Learn 接続または許可された公式ページの取得。公開 API 名と公開バージョンのみ送信 | 静的読解に限定し、一次情報は未照合 |
| 作業 ID と進捗、前回の指摘の引き継ぎ、PR 用の作業ツリー | Node.js 24 以上と、コミットのあるブランチの上にいること | 行わない。レビューは最後まで行い、結果を会話で返す |
| 公開資料の取得、出力の検査、`local-review` の照合と集約 | Node.js 24 以上。`local-review` は作業 ID も要る | 公開資料は取得せず、未確認と書く。検査と集約は、担当が読んで確かめ、スクリプトの検査は未実施と書く |
| ビルド・Linter・ユニットテスト・脆弱性スキャン | 対応するコマンドの、ホストでの実行の許可 | SKIPPED と理由を記録。「未実施」を「問題なし」とは書かない |

必須の確認を実施できなかった場合は完了と判定しません。

### PR の接続と認証

| ホスト | 推奨認証 | 補助認証 | 備考 |
|-------|--------|---------|------|
| GitHub | 現在のホストの認証済み GitHub 接続 | 本人が選択した `gh` 経路での認証 | 操作ごとに `connector:github` が確認 |
| クラウド Azure DevOps（dev.azure.com） | `az login`（MS アカウント） | `AZURE_DEVOPS_EXT_PAT` 環境変数 | `az devops invoke` / `az rest` が動作 |
| **オンプレ TFS Server**（自社 TFS） | **NTLM（既存ドメインアカウント）** | PAT | **`az devops` 拡張は TFS 非対応**。`curl --ntlm --netrc-file` で REST API を直接呼ぶ |

- 接続と認証は `connector` に委ねます。現在の接続で対象と操作を確かめられれば、別の認証は求めません。
- オンプレ TFS では、PAT を発行せず、既存のドメインアカウントを使えます。ユーザー名とパスワードは、connector の導入手順のとおり、環境変数で渡します。接続するのは、依頼で示したホストか、自分で指定した保管先（`tfs-password`）に登録したホストだけです。未設定なら API を呼ばず、設定のしかたを案内します。
- ログインと認証情報の登録は、本人が非公開の端末で行います。認証情報の値は、チャット・引数・リポジトリ・進捗・ログ・PR のコメントに出さず、別のホストの設定からも取得しません。レビューするコードの中の機密らしい文字列は伏せます。`credentials-manager` を使うかは任意です。

### しないこと

- E2E / 結合 / ブラウザ / 性能テストの実行。計画に沿ったテストの実施・報告・再テストは、`deep-test` プラグインが受け持ちます。
- バグ修正の実装。指摘と、推奨する対応の提示にとどめます。
- リリース可否の最終決定。判定は技術の観点だけで、最後は人が決めます。
- 認証情報の保存

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。作業 ID と進捗、ローカル差分の集約、PR 用の作業ツリー、コメントと出力の検査、公開資料の取得に使う。無くても、記録をせずに差分をレビューできる。確かめ方: `node --version` |
| Git | 2.31 以上。作業 ID と進捗、差分の取得、比較先の選択、PR 用の作業ツリーに使う。無くても、渡された差分とファイルはレビューできる。確かめ方: `git --version` |
| Bash | 4 以上。比較先の選択、PR 用の作業ツリー、コメントの伏字化、公開資料の取得に使う。Windows では Git Bash。確かめ方: `bash --version` |
| curl | 7.57 以上。公開資料の取得（`code-review-spec-inference`）だけに使う。確かめ方: `curl --version` |
| 依存するプラグイン | なし |

## 直し方

配布物は、リポジトリの正本（`sources/deep-code-review/` と `client-adapters/<配布先>/deep-code-review/`）から作られます。直すときは正本を直し、作り直します。

| すること | 直す所 |
|---|---|
| 役割を足す | `agents/<役割>.md`、`references/agents.md` の選定ルール、`references/severity-ranking.md` の評価語の対応。Claude Code 版では、モデルと道具の付与情報と、呼び出すスキルの許可も足す |
| 観点別スキルを足す | `skills/code-review-<新観点>/`、`skills/code-review/SKILL.md` の委譲表、`references/agents.md` |
| 外部のプラグインを使う機能を足す・やめる | 必要な機能、導入の手順、アクセス先と送信する範囲、使えない場合の動作を、手順とこの README に書く。一部の機能だけが使うものは、全体の必須の依存にしない |
| 新しい PR ホスト（GitLab / Bitbucket 等）に対応する | `skills/pr-review/SKILL.md` の対応ホスト表、`skills/pr-review/references/<host>.md`、`env-setup` の管理対象の CLI |

### 内部の構成

| 場所 | 内容 |
|---|---|
| `skills/` | 10 のスキル。手順の詳細は、それぞれの `references/` |
| `agents/` | 13 の役割の定義。スキルとチームレビューが共有する |
| `references/` | 全スキルが共有する規範（[索引](references/README.md)）。`languages/` と `frameworks/` は、言語・フレームワーク別の観点 |
| `scripts/` | 同梱のスクリプト（ローカル差分の集約、PR 用の作業ツリー、コメントの伏字化、外部資料の取得、出力の検査）。`_shared/` は、ほかのプラグインと共有する、作業 ID と進捗のスクリプト |

## ライセンス

[MIT License](LICENSE)
