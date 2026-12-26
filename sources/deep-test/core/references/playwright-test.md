<!-- PLAYWRIGHT-TEST-SENTINEL-v1 -->
# Playwright Test 実行規約・fixtures.yaml スキーマ（playwright-test）

`deep-test` プラグインの **再現可能テスト経路**（Playwright Test = `.spec.ts` + フィクスチャ）に関する規範 SSOT。
test-fixture（Phase 1.6）が生成する `fixtures.yaml` の完全スキーマ、Playwright Test の実行規約（実走の入口 / projects / storageState / `test.extend`）、
および 認証(storageState) / モック(route.fulfill) / シード / base(test.extend) のパターン規範を定義する唯一の場所。
フィールド・enum 値の追加・変更・改廃は本ファイルを起点に行い、他 references・スキルへは参照のみで内容を複製しない。

---

## 0. 2 モードの棲み分け（探索的 MCP と再現可能 Playwright Test）

deep-test の Playwright 利用には 2 モードがあり、正本ファイルを分けて管理する。両者は排他ではなく補完関係。

| モード | 正本 | 実体 | automation / executed_by | 主用途 |
|-------|------|------|--------------------------|--------|
| 探索的（その場操作） | `playwright-mcp.md` | Playwright MCP ツール（`browser_*`） | `playwright` / `playwright-mcp` | 手順を対話的に実行しながら確認する探索的テスト |
| 再現可能（コード化） | 本ファイル（`playwright-test.md`） | `.spec.ts` + フィクスチャ + `playwright.config.ts` | `playwright-test` / `playwright-test` | fixture 基盤に載せた反復実行可能な自動テスト |

- 既存の探索的 MCP フロー（`automation: playwright`）は **不変**。`playwright-test` は fixture 基盤があるケースの **オプトイン経路** であり、既定の探索的フローを崩さない
- 探索的モードの MCP 登録・既存登録検出・正本ツールリスト・再起動制約は `playwright-mcp.md` を参照する（本ファイルは重複定義しない）
- automation / executed_by の enum 定義は `yaml-schema-cases.md`（automation）・`yaml-schema-results.md`（executed_by）が SSOT。本ファイルは棲み分けの相互参照のみ行う

---

## 1. fixtures.yaml スキーマ（SSOT）

`fixtures.yaml` は test-fixture（Phase 1.6）が生成し、`test-design`（Phase 2）が **単方向に消費** する機械可読のフィクスチャマニフェスト。
配置は `{base}/{target-slug}/fixtures.yaml`（`data-locations.md` の配置規約に準拠）。生成主体は test-fixture の LLM（書き込み機能で直接生成）。

### 1.1 meta

| フィールド | 型 / 許容値 | 必須 | 説明 |
|-----------|------------|------|------|
| `target` | string | 必須 | 対象名（`analysis.yaml` の `meta` および `test-cases.yaml` の `meta.target` と整合させる） |
| `target_slug` | string | 必須 | 解決済み target-slug（解決フローは `data-locations.md`） |
| `created_at` | string（ISO8601） | 必須 | ファイル作成日時 |
| `updated_at` | string（ISO8601） | 必須 | ファイル最終更新日時（拡充のたびに更新する） |
| `schema_version` | integer | 必須 | スキーマ版数。現行 `1`。非互換変更時は本ファイルの改訂とセットでインクリメントする |
| `analysis_consumed` | boolean | 必須 | `analysis.yaml` を材料にしたか。`false` は analysis.yaml 非存在時の軽量補完（推定を確定情報として書かない・各 fixture の `confidence` を下げる） |
| `test_root` | string | 必須 | SUT 内のテストコード基準ディレクトリ（`project=` からの相対。例: `"tests"`） |
| `config_artifact` | string または `null` | 必須（null 許容） | 生成 / 拡充した `playwright.config.ts` の相対パス。生成しなかった場合は `null` |

### 1.2 fixtures[]

| フィールド | 型 / 許容値 | 必須 | 説明 |
|-----------|------------|------|------|
| `name` | string | 必須 | フィクスチャ名。`test-cases.yaml` の `cases[].fixtures` から参照される識別子（マニフェスト内で一意） |
| `type` | enum `auth` / `mock` / `seed` / `base` | 必須 | フィクスチャ種別（1.3 の許容値表） |
| `provides` | string | 必須 | 提供内容（何を用意するフィクスチャか。自然文） |
| `artifact` | string | 必須 | 生成 / 拡充したコードファイルの SUT 内相対パス（例: `"tests/fixtures/auth.fixture.ts"`） |
| `usage` | string | 任意 | 使用例（テスト内での参照方法。コロン・バッククォートを含むため 1.4 のクォート規約に従う） |
| `depends_on` | list[string] | 任意 | 依存する他フィクスチャの `name`（例: 認証済み page が storageState フィクスチャに依存する） |
| `source_refs` | list[string] | 任意 | 消費した `analysis.yaml` の `entry_points` / `external_dependencies` の ID（トレーサビリティ。捏造しない） |
| `status` | enum `created` / `extended` / `existing` | 必須 | 拡充責務のトレース（1.3 の許容値表） |
| `confidence` | enum `high` / `medium` / `low` | 必須 | 本フィクスチャ設計の確信度（縮退・補完時は下げる） |

### 1.3 enum 許容値

| フィールド | 値 | 意味 |
|-----------|-----|------|
| `type` | `auth` | 認証フィクスチャ（`auth.setup.ts` + storageState の再利用） |
| `type` | `mock` | モックフィクスチャ（外部依存を `route.fulfill` / network interception で差し替え） |
| `type` | `seed` | シードデータ（前提データの投入・クリーンアップ。`globalSetup` / seed スクリプト） |
| `type` | `base` | ベースフィクスチャ（`test.extend()` によるカスタムフィクスチャ: 認証済み page・モック済み context 等） |
| `status` | `created` | 今回新規作成した |
| `status` | `extended` | 既存基盤に不足分を追加した（非破壊マージ） |
| `status` | `existing` | 既存を検出したのみ（本 run では変更していない） |
| `confidence` | `high` / `medium` / `low` | 設計の確からしさ。`analysis_consumed: false` や縮退時は下げる |

### 1.4 YAML 記法の遵守（実体化時の必須事項）

`fixtures.yaml` は `test-design` が機械可読で消費する SSOT であり、実体化した結果は **必ず妥当な（parse 可能な）YAML** でなければならない（`yaml-schema-analysis.md` 2.1 と同一規約）。

- 自由記述の文字列値（`provides` / `usage` 等）で `:`（コロン）・`` ` ``（バッククォート）・`<` `>` `#` `[` `]` `{` `}` を含む、または先頭が `-` / `?` / `@` 等で始まるものは **ダブルクォートで囲む**（`usage` はコード断片を含むため原則クォートする）
- 未クォートのバッククォートや `key: ` と誤認される `:` は ScannerError を招くため許容しない

### 1.5 記入例

```yaml
meta:
  target: sample-web-app
  target_slug: sample-web-app
  created_at: "2026-07-17T10:00:00+09:00"
  updated_at: "2026-07-17T10:00:00+09:00"
  schema_version: 1
  analysis_consumed: true            # analysis.yaml を材料にした（false は軽量補完）
  test_root: "tests"                 # project= からの相対
  config_artifact: "playwright.config.ts"
fixtures:
  - name: authenticatedPage
    type: auth
    provides: "ログイン済みの page（storageState 経由）"
    artifact: "tests/fixtures/auth.fixture.ts"
    usage: "test('...', async ({ authenticatedPage }) => { ... })"
    source_refs: [EP-001]            # 消費した analysis.yaml の EP / EXT ID（任意）
    status: created
    confidence: high
  - name: mockPaymentApi
    type: mock
    provides: "決済 API を成功 / 失敗で差し替える"
    artifact: "tests/fixtures/payment.fixture.ts"
    source_refs: [EXT-payment-api]
    status: created
    confidence: medium
  - name: seedOrders
    type: seed
    provides: "注文テストデータ 10 件を投入・クリーンアップする"
    artifact: "tests/seed/orders.seed.ts"
    status: created
    confidence: medium
```

- `test-design` は各ケースの `cases[].fixtures` フィールドで `fixtures[].name` を参照し、当該ケースの `automation` に `playwright-test` を選ぶ（`yaml-schema-cases.md`）

---

## 2. Playwright Test 実行規約（.spec.ts + フィクスチャ）

`automation: playwright-test` のケースは、Playwright MCP のその場操作ではなく、`.spec.ts` テストファイルと `playwright.config.ts` を **Playwright Test ランナーで実行** する経路を前提とする。

| 項目 | 規範 |
|------|------|
| 実走の入口 | `${PACKAGE_DIR}/scripts/run/run-playwright.mjs`（2.2）。テストの絞り込み（`--project`、ファイルのパス、`-g`）は `--` の後に渡す。人が手元で動かすときは `npx playwright test` |
| 設定ファイル | `playwright.config.ts` に `testDir` / `outputDir` / `reporter` / `use.baseURL` / `use.ignoreHTTPSErrors` / `use.trace` / `projects` を定義する。トレース・動画・HTML レポートを作る設定にしない（2.1） |
| 認証の再利用 | `projects` に setup プロジェクト（`auth.setup.ts`）と本体プロジェクトを分け、本体側 `use.storageState` で保存済みログイン状態を再利用する。保存先は 3.1、実行のときの渡し方と後始末は 2.2 |
| カスタムフィクスチャ | `test.extend()` で認証済み page・モック済み context・シード済みデータ等をフィクスチャ化し、テスト側は分割代入で受け取る |
| 証明書 | ローカル自己署名証明書は `use.ignoreHTTPSErrors: true` で無視する（`playwright-mcp.md` の `--ignore-https-errors` と同趣旨） |
| ヘッドレス | CI / 自動実行はヘッドレスを既定とする |

> 実行機構の位置付け: `playwright-test` ケースの実走経路（2.2 の入口）は functional / integration / scenario / security の 4 実行スキルに **実装済み**（各 SKILL.md + `references/*-execution.md` の該当章）。`fixtures.yaml` / SUT テストコードが未整備、またはテストランナー未導入時は実行を偽装せず `skipped` + reason で返す（SKIPPED 規範は `execution-policy.md`）。unit / performance は playwright-test 実走の **対象外**。test-fixture は fixtures.yaml と SUT テストコードの **生成** に徹し、実走は上記 4 実行スキルが担う。

### 2.1 playwright.config.ts の骨子（例）

以下はプロジェクト向けの設定例。テスト対象の URL と認証方式に合わせて調整する。`authFile` はログイン状態のファイル、`rawDir` は実行の生の出力の置き場で、どちらも絶対パス（3.1。`tests/auth-state.ts`）。

```ts
import { defineConfig } from '@playwright/test';
import { authFile, rawDir } from './tests/auth-state';

export default defineConfig({
  testDir: './tests',
  // 失敗時の記録には、入力したパスワードが入り得る。ログイン状態と同じ扱いの場所に書かせる
  outputDir: rawDir,
  // HTML レポートとトレースには、合格したときもパスワードとログイン状態が入る。既定では作らない
  reporter: 'line',
  use: {
    baseURL: process.env.BASE_URL ?? 'https://localhost:5001',
    ignoreHTTPSErrors: true,
    trace: 'off',
    video: 'off',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'setup', testMatch: /auth\.setup\.ts/, teardown: 'cleanup' },
    { name: 'cleanup', testMatch: /auth\.teardown\.ts/ },
    {
      name: 'authenticated',
      dependencies: ['setup'],
      use: { storageState: authFile('user') },
    },
    // 認可の確認（security）のケースがあるときだけ足す。ログイン状態を渡さず、その spec だけを動かす
    { name: 'unauthenticated', testMatch: /\.access\.spec\.ts/ },
  ],
});
```

- `storageState` に文字列を渡すと、Playwright はテストを起動した作業ディレクトリからの相対として読む（設定ファイルの場所からではない）。相対パスを直書きすると、起動した場所によって保存先が変わり、除外していない場所にトークンが残るので、絶対パスを渡す
- `teardown` に指定したプロジェクトは、`setup` と、それに依存する全てのプロジェクトが終わった後に動く
- 認可の確認の spec は `<対象>.access.spec.ts` とし、認証済みと未認証の両方のプロジェクトで動かす。期待（到達できるか、遮断されるか）は `testInfo.project.name` で分ける

### 2.2 実走の入口と後始末

ログインを伴う試験では、Playwright が作る記録に、**入力したパスワードとログイン状態が入る**。HTML レポートとトレースには合格したときも、標準出力・JUnit・JSON・失敗時の記録（`error-context.md`）にはログインに失敗したときに入る。
そのため、実走は [入口のスクリプト](../scripts/run/run-playwright.mjs) からだけ行い、`npx playwright test` を直接起こさない。1 回の起動は 1 ケースとする。

```bash
node "${PACKAGE_DIR}/scripts/run/run-playwright.mjs" run \
  --sut "<SUT の project= ルートの絶対パス>" --target "<target-slug>" --task "<作業 ID>" \
  --evidence "<{base}/{target-slug}/evidence/{run_id}/{case_id} の絶対パス>" \
  -- tests/<対象>.spec.ts --project=authenticated
```

- 入口は、作業 ID を `DEEP_TEST_TASK` でテストコードへ渡す（ログイン状態が作業ごとに分かれる）。生の出力は、SUT の Git のルートの `.agent/.local/plugins/deep-test/raw/<target-slug>/<作業 ID>/` にだけ書かせ、終わったら、残ったログイン状態と一緒に消す
- 証跡に残すのは、項目を選んだ結果（`80_playwright-result.json`）と、画面の画像（`81_screenshot.png`。失敗時の画面と、テストが添付したもの）だけ。標準出力の `evidence` に、実績に書く相対パスが出る
- `--` の後ろは Playwright に渡す引数。`--project=` は Playwright のプロジェクト名で、結果は、頼んだプロジェクトのテストだけで決まる。`--reporter`・`--output`・`--trace` は渡せない
- `--timeout-sec` に、ケースの `timeout_sec` を渡す（既定 120 秒）。同じ作業で、2 つ同時に起こさない
- 誤りの文と件名は、入口が値を伏せてから出す（環境変数・設定ファイルが読む `.env`・ログイン状態の値と、Cookie・トークンの形）。見分けられない値（英字だけの短いパスワードなど）もあるので、**`actual`・再現手順・報告へ写す前に、パスワード・トークン・個人情報が残っていないかを見る**。残っていれば、伏せてから写し（証跡の `80_playwright-result.json` にも同じ文があるので、そこも伏せる）、テストの書き方の直し（[パターン集](../skills/test-fixture/references/fixture-patterns.md) 1.4）を引き渡しに書く
- 伏せ字で不合格の理由が読めないときは、`--keep-trace` を付けてやり直し、`kept` の `output.txt` を見る。値は写さず、見終わったら `discard` で消す
- `webServer` が起動しないときは、`errors` に終了コードだけが出る。理由は、`--keep-trace` を付けてやり直し、`kept` の `output.txt` の `[WebServer]` の行を見る（Windows では、システムの文字コードで出て、文字化けすることがある）。道具は、`npx` と同じに、対象の `node_modules/.bin` から名前だけで呼べる。Windows で対象のフォルダの `.cmd` を呼ぶときは、`.\` を付ける（取り違えを防ぐため、今のフォルダからは名前だけで探さない）
- `ignored` が `false` なら、置き場が Git の除外の設定に入っていない。止めずに、トークンが残り得ることの警告を引き渡しに書く。`left` があれば、消せなかった場所と消し方を書く

| 終了コード（`outcome`） | 意味 | ケースの status |
|---|---|---|
| 0（`passed`） | 頼んだテストが全て合格 | `pass`。`counts.flaky` があれば、やり直しで合格したことを actual に書く。`errors` か `support` があれば、後始末などの失敗なので、引き渡しに書く（テストデータが残っていることがある） |
| 1（`failed`） | 不合格がある | `fail`。`tests[].errors` と画像から、defect の 3 点セットを組み立てる。誤りの文が、対象に届かない（`net::ERR_…`）など環境の問題を示すときは `fail` にせず、`execution-policy.md` 2 章で決める。`counts.notRun` があれば、動かなかった分（準備の失敗は `support`）も actual に書く |
| 2（`not-run`） | 設定の誤り・対象なし・準備（ログイン）の失敗で、本体が動いていない | `blocked` + reason。`test.skip` で飛ばした分だけなら `skipped` + reason |
| 3（`timed-out`） | 時間を過ぎたので止めた。`running` は途中だったテスト。空なら、テストの前（画面のサーバーや準備）か、テストが終わった後の後始末で止まっている | `blocked` + reason |
| 4（`refused` か `reason`） | 置き場を使えない（追跡済みのファイル・リンク・別のリポジトリ）か、前の残りを消せない | 動かさずに止まり、利用者に伝える。`blocked` + reason |
| 64 | 引数の誤り | 引数を直してやり直す |
| 69（`not-installed`） | SUT に `@playwright/test` が無いか、そのブラウザが端末に無い | `skipped` + reason。取得して入れるかは、利用者が決める |

**トレースが調査に要るとき**だけ、同じ命令に `--keep-trace` を付けてやり直す。生の出力が、結果の `kept` の場所に残る。証跡には入らない。利用者は `npx playwright show-trace <trace.zip>` で見られる。調査が終わったら、次で消す。担当が中身を読むときも、値を写さない。

```bash
node "${PACKAGE_DIR}/scripts/run/run-playwright.mjs" discard --sut "<SUT の project= ルートの絶対パス>" --target "<target-slug>" --task "<作業 ID>"
```

- 実行そのものを外から止めたときも、残った分を同じ命令で消す。消すのは、今の作業の分だけ
- 人が手元で `npx playwright test` を動かしたとき（作業 ID なし）は、`manual` という名前の置き場を使う。使い終わったら `--task manual` で消す
- 既存の基盤が別の場所にログイン状態を保存している場合は、実行の前後で勝手に消さず、場所を引き渡しに書く

---

## 3. フィクスチャパターン規範

各 `type` のフィクスチャは以下の規範に従って生成 / 拡充する。既存基盤がある場合は破壊的上書きを避け、不足分を非破壊で追加する。

### 3.1 認証（auth / storageState）

- `auth.setup.ts` で 1 度だけログインし、`context.storageState({ path })` で storageState を保存する。本体プロジェクトは `use.storageState` でこれを再利用し、各テストで再ログインしない
- ロール別（admin / general 等）に storageState を分割する場合は、`analysis.yaml` の `entry_points[].auth` / `attack_surface_summary` を材料にロールを決める
- storageState の保存先は `<Git のルート>/.agent/.local/plugins/deep-test/auth/<target-slug>/<作業 ID>/<ロール>.json` とする。Git のルートは、`project=` を含む SUT のリポジトリのルート。対象（slug）・作業 ID・ロールごとに分け、並行する作業やロールで混ぜない。SUT のテストディレクトリ（`tests/.auth/` など）には保存しない
- 保存先は `tests/auth-state.ts` の 1 か所で決め、setup・teardown・`playwright.config.ts` の全てがそこから読む。書く前と消す前に、置き場までの経路にリンクが無いことを確かめる。コードは `test-fixture` のパターン集（1 章）を参照
- 実行の生の出力（トレース、失敗時の記録、実行の記録）は `<Git のルート>/.agent/.local/plugins/deep-test/raw/<target-slug>/<作業 ID>/` に置く。入力したパスワードとログイン状態が入り得るので、storageState と同じに扱う
- テストの書き方でも、値を出さない。Cookie・トークン・パスワードの値を、`expect` の引数・件名・説明・投げる誤りに渡さず、名前・属性・真偽だけを取り出して比べる（[パターン集](../skills/test-fixture/references/fixture-patterns.md) 1.4）
- storageState と生の出力は**パスワードやセッションのトークンを含む**。次を守る
  - **コミットしない**: 書くフォルダと、その中に書くファイルの両方が Git の除外の設定に入っていなければ（一部だけを除外した案件と、一部だけ除外を取り消した案件がある）、`.gitignore` に `/.agent/.local/` を足すことを提案する。断られても止めず、トークンが除外されていない場所に残り得ることを警告して続ける
  - **追跡済みかリンクがあれば止まる**: `.agent/.local/` か、既存の保存先に、Git が追跡しているファイルがあるとき、置き場までの途中にリンクがあるときは、中身を読まずに止まり、利用者に伝える
  - **使い終わったら消す**: ログイン状態は `cleanup` プロジェクトが、生の出力と残った分は実走の入口が消す（2.2）
  - **共有しない**: ほかの担当・ホスト・端末に渡さない。証跡・報告書・`inputs/`・アーカイブに入れない。中身を読み上げない。同じ作業ツリーを開いたほかのホストも `.agent/.local/` を読めるので、残したままにしない
- 認証情報の実値を `config` / `fixture` / `setup` に **ハードコードしない**（取得方法〔テスト専用の環境変数〕・機微情報の扱いは 4 章）

### 3.2 モック（mock / route.fulfill）

- 外部 API・決済・メール・キュー等を `page.route()` / `context.route()` + `route.fulfill()` で差し替える `test.extend` を生成する
- モック対象は `analysis.yaml` の `dependency_summary.external_dependencies[]`（`kind: http | thirdparty` 等）から選定し、`source_refs` に対応 ID を記録する
- 成功 / 失敗 / タイムアウト等の応答バリエーションを差し替え可能な形にする（外部異常時の自システム挙動を検証可能にする）

### 3.3 シード（seed / globalSetup）

- テスト前提データの投入・クリーンアップを `globalSetup` / seed スクリプト / seed フィクスチャで用意する
- 投入したデータは必ずクリーンアップ手順（テスト後の削除・状態復元）とセットで設計し、共有環境の状態汚染を防ぐ（テストデータ分離の趣旨は `execution-policy.md`）
- 破壊的操作（既存データの削除・更新）を含む seed は、その旨をフィクスチャの `provides` に明示する

### 3.4 ベース（base / test.extend）

- `test.extend()` により、認証済み page・モック済み context・page object 等を合成したカスタムフィクスチャを提供する
- 上位フィクスチャ（auth / mock / seed）に依存する場合は `depends_on` に依存先 `name` を記録し、責務（認証 / モック / シード）を分離したまま合成する
- テスト側は `test('...', async ({ authenticatedPage }) => { ... })` の形でフィクスチャを分割代入で受け取る

---

## 4. 書き込み境界・認証情報

test-fixture は deep-test で **初めて SUT にファイルを書き込むスキル** である。生成 / 拡充の対象は以下に限る。

| 対象 | 操作 | 境界 |
|------|------|------|
| SUT の **テストディレクトリ**（`{project}/{test_root}/` 配下・`playwright.config.ts`） | 書き込み・編集 可 | フィクスチャ・setup・シード・config の生成 / 拡充に限る |
| SUT の **プロダクションコード**（アプリ本体のソース・DB スキーマ・業務ロジック） | 不可 | 一切変更しない（プロダクションコード不変原則） |
| SUT の `.gitignore` | `/.agent/.local/` の追記の提案。足すのは、利用者が認めたときだけ | 実トークンのコミット防止（対話確認 or 提案に留める） |
| SUT の `.agent/.local/plugins/deep-test/` の `auth/`・`raw/` | test-fixture は書かない。テストの実行が書き、終わりに消す | ログイン状態と、実行の生の出力の置き場（3.1） |
| deep-test データ領域 `{base}/{target-slug}/fixtures.yaml` | 書き込み 可 | マニフェストの生成 / 更新 |
| `test-results.yaml` / `test-cases.yaml` / `analysis.yaml` | 不可 | 各所有スキルの専有 |

- 認証情報の実値を config / fixture / setup に **ハードコードしない**（テスト専用の環境変数を参照するコードとして記述する）。機微情報の取り扱い・マスキングは `evidence-policy.md` に従う
- 利用者本人が許可されたテスト専用接続を安全な実行環境に用意した場合のみ、テストランナーがその環境で認証する。保管先や既存セッションを探索しない。未準備なら認証依存の操作のみ未実施とし、実行できないケースは `skipped` と理由を返す。独立したケースは続行する
- 既存テストコードの拡充時は破壊的上書きを避け、既存の書式・命名を尊重して不足分のみ非破壊マージする

---

## 5. 関連 references

| 参照先 | 内容 |
|-------|------|
| `playwright-mcp.md` | 探索的モード（MCP）の正本。登録・既存登録検出・正本ツールリスト・再起動制約 |
| `yaml-schema-analysis.md` | test-fixture が材料に消費する `analysis.yaml` の完全スキーマ（entry_points / external_dependencies / attack_surface_summary） |
| `yaml-schema-cases.md` | `automation: playwright-test` / `cases[].fixtures`（fixtures.yaml の name 参照）の定義 |
| `yaml-schema-results.md` | `executed_by: playwright-test` の定義 |
| `execution-policy.md` | playwright-test の実行 / SKIPPED 規範（ランナー未導入時は skipped + reason） |
| `data-locations.md` | `fixtures.yaml` とログイン状態の配置パス・target-slug 解決・SUT テストコードは deep-test 管理外である旨 |
| `evidence-policy.md` | 認証情報・機微情報のマスキング方針 |
