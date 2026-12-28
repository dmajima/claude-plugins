# deep-test

テストの設計、レビュー、実施、結果のレビュー、報告、再テストまでを、テストレベル別のスキルと、独立した担当によるレビューで支えます。日本の SI の実務で使われる 8 つのテストレベル（ユニット、単体、内部結合、外部結合、システム、受入〔UAT〕、性能、セキュリティ）に対応し、Playwright で実際のアプリを操作する、利用者の目線のテストを重んじます。実績は YAML に残るので、全件・NG だけ・ID 指定の再テストと、Excel か Markdown の 1 ファイルの報告書を、何度でも作れます。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install deep-test@dmajima-claude-plugins
```

導入の後、`/deep-test:test` と入力すると、テスト対象の確認から始まります。この時点では、テストを実行しません。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install deep-test@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/deep-test:test [対象の説明] [指定]` | 全工程。設計、レビュー、実行、結果のレビュー、報告の順に進む。指定の例は `/deep-test:test design-only`。一覧は、下の「指定できること」 |
| `/deep-test:test-retest [full・ng-only・ids=…・resume]` | 再テストと、中断した試験の再開。例は `/deep-test:test-retest ng-only`。指定を省くと、どれにするかを尋ねる |

スキルは、`/deep-test:test-report` や `/deep-test:local-report` のように、それぞれ直接にも起動できます。

### 制限

- Playwright MCP を新しく登録した後は、Claude Code の起動し直しが要ります。起動し直して `resume` と伝えると、続きから進みます。

## 使い方

テストの対象を伝えて頼みます。例えば「受注管理画面の検索機能を、テスト計画から報告まで一式お願い」と頼むと、対象の確認から始まります。

| 頼み方の例 | 使うスキル |
|---|---|
| 「このアプリのテストをして」「テスト計画から報告まで一式お願い」 | `orchestrator-test` |
| 「テストケースを設計して」 | `orchestrator-test`（`design-only`）か `test-design` |
| 「テスト対象を解析して」「解析材料を作って」 | `orchestrator-test` か `test-analyze` |
| 「フィクスチャ基盤を作って」「認証 storageState を用意して」「API モックを追加して」 | `orchestrator-test` か `test-fixture` |
| 「テスト用の Docker 環境を作って」「テスト用コンテナ環境を片付けて」 | `orchestrator-test` か `test-environment` |
| 「手動テストも混ぜて」「目視確認のケースも入れて」 | `orchestrator-test`。人の確認が要るケースは、対話で結果を聞き取る。非対話なら、手順書を作って残す |
| 「探索的テストをやりたい」 | `orchestrator-test`。目的と時間を決めた探索のセッションとして進め、記録する |
| 「前回 NG だったテストだけ再実行して」 | `orchestrator-test`（`retest ng-only`） |
| 「テスト報告書を Excel で作って」 | `orchestrator-test`（`report-only`）か `test-report` |
| 「作業 20261213_01_報告 の demo の実績を検証し、再テスト候補を含む Markdown 報告書を保存して」 | `local-report` |
| 「テストツールチェーンを準備して」 | `test-setup` |

### 指定できること

`orchestrator-test` には、次の指定を続けられます。どのホストでも同じです。

| 指定 | 内容 |
|---|---|
| `spec=docs/spec.md` | 仕様書を入力にして、テスト設計から進める |
| `levels=unit,functional` | 対象のテストレベルを限る |
| `design-only` | テスト設計と設計レビューまで。実行しない |
| `run-only levels=unit` | 実行だけ。`levels=` の指定が要る |
| `report-only` | 実績から、報告書だけを作り直す |
| `retest full` | 再テスト。全てのケース。修正の影響を確かめるときに勧める |
| `retest ng-only` | 再テスト。NG（fail・blocked・skipped）と未実行のケースだけ。全体の確かめ直しの代わりにはならない |
| `retest ids=TC-FUNC-001,TC-SYS-002` | 再テスト。指定したケースだけ |
| `resume` | 中断した試験の続きから進める |
| `--non-interactive` | 質問をしない。実行の許可を確かめられなければ、実行の前に止まる |

### 全工程の流れ

```mermaid
flowchart LR
    A[準備の確認] --> B[解析]
    B --> C[フィクスチャ<br>必要なとき]
    C --> D[Docker の派生環境<br>必要なとき]
    D --> E[テスト設計]
    E --> F[設計レビュー<br>3 担当]
    F -->|直しが要る| E
    F --> G[人の承認と<br>Playwright MCP の確認]
    G --> H[実施<br>レベル順]
    H --> I[結果のレビュー<br>2 担当]
    I -->|追加の実行| G
    I --> J[報告書]
```

- 設計レビューで重大な指摘があれば、実行に進まず、設計を直します。
- Docker の設定があるプロジェクトでは、元の設定を変えずに、テスト用の派生環境を作ります。実施の直前に起動し、結果のレビューの後に片付けます。Docker が無くても、起動済みの URL で続けられます。
- NG（fail）には、再現手順・検証データ・証跡の 3 つが必須です。欠けたままでは、報告書を作りません。
- Playwright Test で動かしたテストの証跡は、画面の画像と、項目を選んだ結果です。トレース・動画・HTML レポートは、入力したパスワードやログイン状態が入り得るので、証跡に残しません。誤りの文に出たパスワードやトークンは伏せますが、見分けられない値もあるので、結果を渡す前に見てください。
- 手動のテストで、画面の録画を証跡として渡せます。写った値は機械では見分けられないので、パスワードや個人情報が写っていないことを、先に再生して確かめてください。
- 目安の時間は、10 ケースで 15 分ほどです。

## できること

| スキル | 内容 |
|---|---|
| `orchestrator-test` | 全工程の進行。モードの判定、各スキルへの委譲、ゲートの判定、実績の記録、再テストの対象の選択 |
| `test-setup` | 実行環境の準備と確認（Playwright MCP、テストランナー、Python の環境） |
| `test-analyze` | 対象のソースを読み取り専用で調べ、解析の材料（`analysis.yaml`・`target-analysis.md`）を作る |
| `test-fixture` | Playwright のフィクスチャ基盤（ログイン状態、API のモック、テストデータ、共通の部品）の作成と拡充 |
| `test-environment` | Docker の派生テスト環境の生成・起動・停止・状態の確認 |
| `test-design` | テスト計画とテストケース（`test-cases.yaml`）の設計、版の管理 |
| `test-review` | 設計と結果の、多観点のレビュー |
| `test-run-unit` | ユニットテストの実行（pytest・jest・dotnet test など） |
| `test-run-functional` | 単体（画面・機能）テストの実行 |
| `test-run-integration` | 内部結合・外部結合テストの実行。外部につなげないときの代わりの決まりを含む |
| `test-run-scenario` | システムテストと、受入の観点のシナリオの実行 |
| `test-run-performance` | 応答時間の計測。負荷の道具があれば、多重の負荷も試す |
| `test-run-security` | OWASP の観点の動的な確認 |
| `test-report` | 実績からの報告書（Excel・Markdown）と、証跡がそろっているかの最終の確認 |
| `local-report` | 指定した作業の、確定した実績とテキストの証跡を確かめ、再テストの候補を含む Markdown の報告書を作る |

レビューは、作った担当とは別の担当が受け持ちます。

| 担当 | 見ること |
|---|---|
| `source-analyst` | 解析の材料の抜けと根拠 |
| `fixture-architect` | フィクスチャの設計、書き込む範囲、認証情報の直書き、ログイン状態の置き場 |
| `env-architect` | 派生環境の分離、元の設定を変えていないこと、秘匿値、本番への誤接続、片付け |
| `test-architect` | テスト戦略、レベルの選び方、計画 |
| `coverage-reviewer` | 要件・境界値・同値分割・異常系の網羅 |
| `feasibility-reviewer` | 実行できるか、自動化に合うか、環境に頼る危険 |
| `user-perspective-reviewer` | 利用者の目線、受入の観点、業務の流れ |
| `defect-analyst` | NG の原因、再現手順、重要度 |
| `evidence-auditor` | 証跡の実在、機微情報の伏せ字、報告書に載せてよいか |

手で確かめたケースと探索のセッションも、自動の実行と同じ実績に残り、報告書では自動と手動を分けて数えます。
コードレビューの途中で、差分だけのユニットテストを動かすことは、このプラグインの対象外です。`deep-code-review` が受け持ちます。

## 知っておくこと

### 書き込む場所

作業のデータは、対象のリポジトリの `.agent/.local/work/<作業 ID>/` に置きます。`{対象}` は、対象ごとの短い名前です。

| 置くもの | 場所（作業フォルダの中） |
|---|---|
| 解析の材料 | `workspace/deep-test/{対象}/analysis.yaml`・`target-analysis.md` |
| フィクスチャの一覧 | `workspace/deep-test/{対象}/fixtures.yaml` |
| 派生環境の定義 | `workspace/deep-test/{対象}/environment.yaml`・`environment/` |
| テスト計画とケース | `workspace/deep-test/{対象}/test-plan.md`・`test-cases.yaml` |
| 実績（追記だけ） | `workspace/deep-test/{対象}/test-results.yaml` |
| 証跡（画面の画像、ログ、セッションの記録） | `workspace/deep-test/{対象}/evidence/{実行}/{ケース}/` |
| 手動の手順書 | `workspace/deep-test/{対象}/manual/` |
| 報告書 | 作業フォルダの直下。実績から何度でも作り直せます |

作業フォルダの外には、次のものを書きます。

- **対象のテストコード**: `test-fixture` が、対象のプロジェクトのテストのフォルダと `playwright.config.ts` に書きます。アプリ本体のコードは変えません。
- **ログイン状態と、実行の生の出力**: 作ったテストを実行すると、対象のリポジトリの `.agent/.local/plugins/deep-test/` に、セッションのトークンを含むファイル（`auth/{対象}/<作業 ID>/`）と、入力したパスワードが入り得る記録（`raw/{対象}/<作業 ID>/`）ができます。テストの終わりに消します。途中で止めたときは残るので、消してください。コミットや共有はしないでください。
- **Playwright MCP の登録**: 許可を得たときだけ、使っているホストの設定に足します。自己署名証明書のテスト環境でも開けるように、証明書の誤りを無視する指定（`--ignore-https-errors`）を付けます。登録が残っている間は、ほかの用途で使っても、証明書の誤りを知らせません。
- **テストの道具の出力**: テストランナーや Docker が、対象のプロジェクトの設定に従って作るもの（報告、キャッシュ、コンテナなど）です。派生環境のコンテナは、終わりに片付けます。

`.agent/.local/` が Git の除外の設定に入っていなければ、`.gitignore` に 1 行を足すかを尋ねます。断っても、警告して続けます。Git が追跡しているファイルがその中にあれば、止まります。
同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。途中で止めて残ったログイン状態は、ホストを替える前に消してください。

### 止まる場合と、許可

- コミットのある Git のリポジトリで、Node.js 24 以上を使って動かします。Git の外、コミットの無いリポジトリ、ブランチの上にいないとき（detached HEAD）、Node.js を使えないときは、作業 ID を採番できず、実績と証跡の置き場が決まらないので、理由を伝えて止まります。CI では、ブランチを取り出してから動かします。
- テストを実行する前に、対象・件数・見込みの時間・破壊的な操作の件数を示して、許可を確かめます。非対話でも、許可を確かめられなければ実行しません。
- 本番の環境では、明示の指示が無ければ実行しません。指示があっても、破壊的な操作を含むケースは除きます。
- Playwright MCP を新しく登録した後は、新しいセッションが要ります。状態を残して止まるので、`resume` で続けます。
- 使う道具が無くて試せなかったケースは、理由を付けて「skipped」と記録し、報告書の未確認事項に載せます。

### 認証

認証が要る操作には、利用者本人が、許可されたテスト専用の接続と、秘密の値を出力しない実行環境を用意してください。`credentials-manager` を導入していても、認証情報を自動では使いません。用意が無ければ、その操作だけを未実施とし、ほかのテストを続けます。

### 外部との通信

対象のアプリと、許可したテスト用の接続先のほかには、作業用の Python 環境を作るときの PyPI、`npx` で Playwright MCP などを取得するときの npm、派生環境のイメージを取得するときの Docker の取得先につながります。実績や証跡を外部へ送りません。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。作業 ID と進捗、作業用の Python 環境の準備、Playwright Test の実走、証跡のアーカイブに使う。確かめ方: `node --version` |
| Git | 2.26 以上。作業フォルダの確認と、解析での変更頻度・差分の取得に使う。確かめ方: `git --version` |
| Python | 3.11 以上。実績の記録と集計、手動の手順書、報告書の生成に使う。確かめ方: `python --version` |
| Bash | 4 以上。作業用の Python 環境の準備と、証跡のアーカイブの入口に使う。確かめ方: `bash --version` |
| 依存するプラグイン | なし |

次のものは、使うときだけ要ります。無ければ、その部分だけを「skipped」にして続けます。Playwright MCP だけは、要るケースがあるのに使えなければ、実行の前に止まって、登録と再開の仕方を案内します。

| 道具 | 使うとき |
|---|---|
| Playwright MCP | 画面を操作するテスト（ユニットを除く 7 つのレベル）。登録済みなら、出力先が今の作業に合うときだけ使い、重ねて登録しません |
| テストランナー（pytest・jest・vitest・dotnet test など） | ユニットテスト。対象のプロジェクトのものを使います |
| Playwright Test（`@playwright/test`） | フィクスチャ基盤に載せた、繰り返せる画面のテスト。対象のプロジェクトのものを使います |
| Docker と Docker Compose v2 | テスト用の派生環境 |
| 負荷の道具（k6 など） | 性能テストのうち、多重の負荷 |
| HTTP クライアント（`curl` など） | 外部結合の [API の補助確認](skills/test-run-integration/references/integration-execution.md) |

作業用の Python 環境は、作業フォルダの中にスキルが作ります。手で作るときは [setup_venv.sh](scripts/_shared/venv/setup_venv.sh)、片付けるときは [teardown_venv.sh](scripts/_shared/venv/teardown_venv.sh) に `-WorkDir <作業フォルダの workspace>` を渡します。既にある環境は残し、`--install-existing` を付けたときだけ、依存を入れ直します。片付けは、`--apply` を付けるまで、対象を示すだけです。
証跡を 1 つのファイルにまとめる [archive_evidence.sh](scripts/run/archive_evidence.sh) は、原本を残したまま、展開した内容と突き合わせます。トレースなど、パスワードやログイン状態が入り得る物は入れずに、名前を出します。作業用の Python を渡さなければ、`.tar.gz` に `tar`、`.zip` に Windows の標準の `tar.exe` か `zip`・`unzip` を使います。Windows で日本語の名前を含む場合は、[作業用の Python を渡す方法](references/data-locations.md) を使います。

## 直すとき

| 変えたいもの | ファイル |
|---|---|
| テストレベルの定義と観点 | `references/test-levels.md` |
| 欠陥の重要度の判定基準 | `references/severity-policy.md` |
| 報告書のシート構成と見た目 | `references/report-format.md` と `skills/test-report/scripts/report/` |
| 証跡の必須の要件 | `references/evidence-policy.md` |
| 時間切れと、非対話のときの既定値 | `references/execution-policy.md` |
| ログイン状態の置き場と扱い | `references/playwright-test.md` と `skills/test-fixture/references/fixture-patterns.md` |
| レビューの観点 | `agents/*.md` |

共通の規則は `references/`、同梱のスクリプトは `scripts/` と各スキルの `scripts/`、担当の定義は `agents/` にあります。それぞれの一覧は [references の索引](references/README.md) と [scripts の案内](scripts/CLAUDE.md) を見てください。

## ライセンス

[MIT License](LICENSE)
