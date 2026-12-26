<!-- TEST-FIXTURE-README-SENTINEL-v1 -->
# test-fixture スキル

deep-test プラグインの Phase 1.6（フィクスチャ基盤の構築 → マニフェスト生成）を担うスキル。
`test-analyze` が生成した `analysis.yaml` を材料に、再現可能テスト（Playwright Test = `.spec.ts` + フィクスチャ）の**下地**を SUT のテストディレクトリへ作成・拡充し、機械可読の `fixtures.yaml` を出力する。
後段の `test-design` がこの `fixtures.yaml` を消費してケースの `fixtures:` 参照と `automation: playwright-test` を決定する。本スキルは**下地作りに徹し、ケースの定義・実行・記録はしない**。

## このドキュメントについて

この README は人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

本スキル `test-fixture` は `deep-test` プラグインに同梱されており、**追加インストールは不要**です。プラグインの導入手順と、ホストごとの起動の書き方は [`deep-test` プラグインの README](../../README.md) を参照してください。

- **起動トリガー**: `orchestrator-test` の Phase 1.6（fixture フェーズ）からの委譲、または「このアプリのフィクスチャ基盤を作って」等の自然言語依頼・スキルの指定での単独起動

## 何をするか

| ステップ | 内容 |
|---------|------|
| 材料消費 | `analysis.yaml` の `entry_points`（auth）→ 認証、`external_dependencies` → モック、`attack_surface_summary` → 認証切替、`meta.target_type` → 要否判定の材料に用いる |
| 要否判定（no-op） | 非 web / unit のみ / 認証も外部依存もなしなら SUT に何も書かず空 `fixtures.yaml` + 理由で正常終了する（非破壊 no-op） |
| 既存基盤検出 | `playwright.config.ts` / `{tests}/fixtures/` / `auth.setup.ts` / storageState の保存先の設定をファイルの列挙と検索で検出し、新規作成か拡充かを分岐する |
| ログイン状態の置き場の確認 | 認証フィクスチャを作る・足すときに、SUT の `.agent/.local/plugins/deep-test/` を確かめる。追跡済みのファイルがあれば止まり、Git の除外の設定に入っていなければ追記を提案する（断られても、警告して続ける） |
| 生成 or 拡充 | 認証(storageState)/モック(route.fulfill)/シード/base(test.extend) を生成、既存があれば不足分を非破壊マージする |
| マニフェスト出力 | 作成・拡充結果を `fixtures.yaml`（`playwright-test.md` スキーマ）に出力する |
| 自己チェック | `fixture-architect` エージェントで設計の妥当性・再利用性・分離・書き込み境界・認証情報ハードコードを単独レビューし、重大指摘を反映する |

## 使い方

### トリガーフレーズ例

```
このアプリのフィクスチャ基盤を作って
認証済みでテストするための storageState を用意して
決済 API のモックフィクスチャを追加して
テストの下地（fixture）を拡充して
```

### 起動経路

| 経路 | 説明 |
|------|------|
| orchestrator-test 経由 | フルフローの Phase 1.6（fixture 有効判定時）として スキル呼び出し機能経由で委譲される |
| 単独起動 | 上記トリガーフレーズか、スキルの指定で、本スキルのみを直接起動する |

### 引数

| 引数 | 内容 |
|------|------|
| `target-slug=`（別名 `target=`） | 解決済み slug（委譲時にオーケストレータが渡す） |
| `base=<パス>` | 基準ディレクトリ（委譲時に受領） |
| `project=<パス>` | SUT のプロジェクトルート（テストコード生成先の基準・既存 config 検出の起点） |
| `対象説明=` または位置引数 | テスト対象（アプリ URL・リポジトリパス・対象名） |
| `--non-interactive` | 非対話モード |

## 動作例

入力: 「この web アプリのフィクスチャ基盤を作って」（既存の Playwright 基盤なし・認証あり・決済 API 依存あり）

1. `{base}/{target-slug}/analysis.yaml` を読み、認証 EP・外部依存（決済 API）・target_type=web-app を材料化
2. `project=` 起点で既存 `playwright.config.ts` / fixtures を探す → 無し → 新規作成に分岐
3. ログイン状態を書く場所を確かめる。Git の除外の設定に入っていなければ、`.gitignore` に `/.agent/.local/` を足すかを尋ねる（断られても、警告して続ける）
4. `auth-state.ts`（置き場）・`auth.setup.ts`（ログイン → storageState 保存）・`auth.teardown.ts`（使い終わったログイン状態の削除）と `playwright.config.ts`（projects で storageState 再利用）を生成
5. 決済 API を `route.fulfill` で差し替える `payment.fixture.ts` を生成
6. `authenticatedPage` などの base フィクスチャ（`test.extend`）を合成
7. `{base}/{target-slug}/fixtures.yaml` を生成 → `fixture-architect` 自己チェック → 指摘反映 → 結果サマリを返却

## 出力

- `{base}/{target-slug}/fixtures.yaml` — フィクスチャ基盤マニフェスト（機械可読・`test-design` が単方向に消費する。スキーマは plugin references の `playwright-test.md`）
- SUT テストコード — `playwright.config.ts` / `{tests}/fixtures/*.ts` / `auth-state.ts` / `auth.setup.ts` / `auth.teardown.ts` / seed（SUT 側のテストディレクトリに配置。deep-test の管理データ領域とは別）
- フィクスチャ構築結果サマリ（対象種別・判定〔生成/拡充/no-op〕・type 別件数・fixture-architect 所見・ログイン状態の置き場と除外の設定の状態）

配置規約は plugin references の `data-locations.md`。SUT テストコード本体は deep-test の管理対象外（書き込み境界は `playwright-test.md`）。`test-results.yaml` / `test-cases.yaml` / `analysis.yaml` には一切書き込まない。

## ログイン状態の扱い

生成したテストを実行すると、ログイン状態（セッションのトークンを含む storageState）が、SUT のリポジトリの次の場所にできます。

```text
.agent/.local/plugins/deep-test/auth/<対象の slug>/<作業 ID>/<ロール>.json
```

- 対象・作業・ロールごとに分かれるので、並行して試しても混ざりません。作業 ID は、実行スキルが環境変数 `DEEP_TEST_TASK` で渡します。手元で `npx playwright test` を動かしたときは `manual` になります。
- 実行の生の出力（失敗時の記録など）は、隣の `raw/<対象の slug>/<作業 ID>/` に入ります。入力したパスワードが入り得るので、ログイン状態と同じに扱います。
- テストの終わりに、その作業の分を消します。途中で止めたときは残るので、`auth/` と `raw/` の `<作業 ID>` のフォルダを消してください。
- 生成する設定は、トレース・動画・HTML レポートを作りません。合格したときも、入力したパスワードとログイン状態が入るためです。調査に要るときの手順は、plugin references の `playwright-test.md` 2.2 にあります。
- この場所が Git の除外の設定に入っていなくても、止まりません。`.gitignore` に `/.agent/.local/` を足すことを勧め、足さない場合は警告します。追跡済みのファイルか、置き場までの途中のリンクが見つかったときは、テストコードを作らずに止まります。
- ログイン状態は、コミットや共有をしないでください。同じ作業ツリーを別のホストで開くと、そのホストのモデルにも読まれます。
- 既に別の場所（`tests/.auth/` など）に保存している基盤は、そのまま残します。その場所が除外の設定に入っていなければ、足すことを勧めます。新しい置き場へ移すかは、作業のときに尋ねます。

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|--------------|---------|
| fixtures.yaml のフィールド・enum を追加 / 変更する | plugin references の `playwright-test.md`（唯一の SSOT）を改訂する。本スキルは参照のみ |
| フィクスチャのパターン（認証/モック/シード/base の実装方針）を調整する | `references/fixture-patterns.md` |
| 消費 → 検出 → 生成/拡充 → 出力の手順を調整する | `references/fixture-procedures.md` |
| 自己チェックの起動フェーズ・エージェント構成を変更する | `references/agents.md` と plugin references の `agents.md` |
| 実ログインフロー探索に Playwright MCP を使う | Claude Code 版の許可する道具（正本のリポジトリの `client-adapters/claude-code/deep-test/skills/test-fixture.json`）に、Playwright MCP のツールを追加する（既定は追加しない。実ログインフロー探索が必要な対象のみオプトインで追加する方針） |

## ファイル構成

```
skills/test-fixture/
├── SKILL.md                    # 担当エージェントが実行時に読むスキル定義（200 行以下）
├── README.md                   # 本ファイル（人間向け）
└── references/
    ├── fixture-procedures.md   # 入力解決 → 消費 → 既存検出 → 生成/拡充 → 出力 → 自己チェックの詳細手順
    ├── fixture-patterns.md     # 認証/モック/シード/base のパターン集と最小コード例
    └── agents.md               # フェーズ定義（fixture-architect の起動フェーズ）
```

> Python は同梱しない（環境構築 setup 不要）。フィクスチャコードは LLM が直接書いて生成し、SUT のテストディレクトリのみへ書き込む。Playwright のインストール確認や雛形生成に read-only の `npx playwright` を用いる場合がある。

## スコープ外

- テストケース設計・テストレベル / 技法 / 優先度の決定・テスト計画（`test-design` が担当。本スキルはフィクスチャ下地まで）
- テストの実行・カバレッジの実測（`test-run-*`。本スキルは実走しない）
- 実行環境の構築（Playwright MCP 登録・ランナー検出・venv は `test-setup`。Docker は `test-environment`〔Phase 1.7〕）
- 対象アプリの一次解析（`test-analyze`。本スキルは analysis.yaml を消費するのみ）
- 認証情報のフル値の保存・取得（利用者本人が準備したテスト専用の環境変数を実行時に参照するコードのみ生成する）

## 関連スキル

- `orchestrator-test` — オーケストレータ（Phase 1.6 の委譲元）
- `test-analyze` — Phase 1.5。`analysis.yaml` の生成元（本スキルの材料供給元）
- `test-design` — Phase 2。`fixtures.yaml` を材料に `fixtures:` と `automation: playwright-test` を決定する消費先
- `test-setup` — Phase 1。既存フィクスチャ基盤の有無検出情報の供給元
