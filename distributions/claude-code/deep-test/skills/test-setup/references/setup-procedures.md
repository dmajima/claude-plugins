# test-setup 詳細手順（検出・登録・判定・ハンドオフ）

`test-setup` スキルの実行手順詳細。SKILL.md 実行フローから参照。
Playwright MCP に関する規範（登録コマンド・検出条件・実判定手順・ハンドオフ文面）の SSOT は
`${PACKAGE_DIR}/references/playwright-mcp.md`。本書は適用手順のみ定義する（規範本文は複製しない）。

---

## 1. 全体フロー

```mermaid
flowchart TD
    A[引数解釈・チェック対象確定] --> B{playwright チェック対象?}
    B -->|No| RN[テストランナー検出へ]
    B -->|Yes| C["現在のホストで既存登録検出"]
    C -->|登録なし| DJ{"登録要否の判断分岐<br>（3.2 章）"}
    DJ -->|登録実施| D["規約コマンドで新規登録<br>（playwright-mcp.md 1 章）"]
    D --> D2[newly-registered を記録]
    DJ -->|不要判定・見送り| D3[not-registered を記録]
    C -->|登録あり| E["ツール検索機能で実利用可否判定<br>（playwright-mcp.md 4 章）"]
    E -->|ロード済み| F[loaded を記録]
    E -->|未ロード| G[not-loaded を記録]
    D2 --> RN
    D3 --> RN
    F --> RN
    G --> RN
    RN --> H[テストランナー検出]
    H --> I[venv 確認・構築]
    I --> J[環境検証レポート組み立て・総合判定]
    J -->|RESTART_REQUIRED| K[再起動ハンドオフを添えて返却・停止]
    J -->|READY / PARTIAL| L[レポート返却]
```

- 再起動が必要と判明しても、残りのチェック（ランナー・venv）は**継続して完了させてから**停止する。ランナー検出と venv はセッション再起動の影響を受けないため、再起動後に test-setup を再実行する必要をなくす

## 2. Step 1: チェック対象の確定

| 入力 | 導出されるチェック対象 |
|------|----------------------|
| `checks=` 指定あり | 指定された項目のみ（`playwright` / `runner` / `venv`） |
| `levels=` 指定あり | `playwright`: レベル別 MCP 要否表（`execution-policy.md` 1.4 章）で必要と判定される場合のみ / `runner`: `unit` を含む場合のみ / `venv`: 常に対象 |
| いずれも未指定 | 全チェック（playwright + runner + venv） |

- 例: `levels=unit` のみ → playwright チェックは対象外（unit は MCP 不要）。runner と venv をチェック
- チェック対象外の項目は、レポートで状態 `not-checked` として明示する（省略しない）

## 3. Step 2: Playwright MCP チェック

### 3.1 既存登録の検出

1. 現在のホストの MCP 一覧確認（`playwright-mcp.md` 2 章）を実行
2. 出力から playwright 系サーバーを特定する。検出条件（登録名が `playwright`、または起動コマンドに Playwright MCP を含む）は `playwright-mcp.md` 2 章に従う
3. 検出結果ごとの対応:

| 検出結果 | 対応 |
|---------|------|
| 0 件 | 3.2 の登録要否の判断分岐へ |
| 1 件 | `playwright-mcp.md` 2 章に従い、出力先が指定タスク内なら 3.3 の実利用可否を判定する。範囲外・不明は未実施。 |
| 複数件 | 対象タスク内に出力する候補に絞る。1 件ならその登録名で 3.3 へ進む。複数残れば対話時は選択を求め、非対話時は登録名や順序で決めず起動しない。 |

一覧取得エラーは登録・ロードとも `not-checked`。登録はあるが出力先の不一致や候補の重複で選べない場合は、登録 `registered`、ロード `not-checked` として候補と理由を残す。どちらも新規登録・上書きはせず、残るチェックを続ける。

### 3.2 登録要否の判断分岐と新規登録（未登録時のみ）

未登録でも無条件では新規登録に進まない。MCP 登録はセッションを跨いで残る**永続的副作用**のため、先に登録要否を判断する。

| # | 条件 | 対応 |
|---|------|------|
| a | `levels=` に Playwright 必要レベル（`execution-policy.md` 1.4 章）が含まれない | 登録しない。登録状態を `not-registered` とし、詳細欄に理由（levels に MCP 必要レベルなし）を記録する |
| b | Playwright 必要レベルを含む（または `levels=` 未指定で必要性を否定できない）+ 対話 | 対話で、`playwright-mcp.md` 1 章の起動内容と注意を示して登録実施を確認し、承認された場合のみ登録する。否認時は `not-registered` + 理由を詳細欄に記録する |
| c | 同上 + 非対話 | 登録しない。`not-registered` とし、「Playwright 必要レベルは実行時に skipped になる」旨を引き継ぎ事項に報告する（永続的副作用を非対話で勝手に作らない） |

登録を実施する場合:

1. `playwright-mcp.md` 1 章に従い、現在のホスト・OS 用の登録の仕方（`${PACKAGE_DIR}/references/host.md`）を選ぶ。ほかのホストの命令や別タスクの出力先を使わない
2. 現在のホストの MCP 一覧確認（`playwright-mcp.md` 2 章）を再実行し、登録されたことを確認
3. 結果の記録:

| 結果 | 登録状態 | 備考 |
|------|---------|------|
| 登録成功 | `newly-registered` | ロード状態は判定不要で `not-loaded`（登録直後のセッションではロードされない。`playwright-mcp.md` 3 章） |
| 登録失敗（コマンドエラー） | `failed` | エラー内容を詳細欄に記録する。リトライは 1 回まで |

### 3.3 実利用可否判定（登録済み時のみ）

`playwright-mcp.md` 4 章の実判定手順に従う。

1. ツール検索機能で Playwright MCP のツール（`browser_snapshot` など）を検索。検索の仕方は `${PACKAGE_DIR}/references/host.md`、登録名が `playwright` 以外の場合の読み替えは同 2 章
2. スキーマが取得できた → `loaded`（利用可）
3. 1 件もマッチしない → `not-loaded`（未ロード。再起動が必要）

### 3.4 再起動ハンドオフ

以下のいずれかに該当する場合、総合判定を `RESTART_REQUIRED` とし、レポートに続けて再起動ハンドオフを出力して停止する。

| 該当条件 | ハンドオフの趣旨 |
|---------|----------------|
| 新規登録を実施した（`newly-registered`） | 登録直後は同一セッションで MCP ツールを利用できないため再起動が必要 |
| 登録済みだが未ロード（`not-loaded`） | 現セッションでロードされていないため再起動が必要（再登録はしない） |

- ハンドオフに含める 3 要素（状態保存の確認・再起動依頼・再開手順）とメッセージ例は `playwright-mcp.md` 3 章に従う
- 委譲時: レポート + ハンドオフ文面を返却し、停止の提示はオーケストレータが行う。単独起動時: 本スキルが自らユーザーへ提示して終了する
- setup フェーズ時点では run 未開始のため、再開手順は「再起動後に元のコマンドを再実行」が基本となる（`playwright-mcp.md` 3 章の再開手順の記載に従う）

## 4. Step 3: テストランナー検出（検出規則の SSOT）

本章はテストランナー検出規則のプラグイン内 SSOT である。実行フェーズ側の再確認（`test-run-unit` の `unit-execution.md` 1 章）も本章を参照し、検出表を複製しない。
対象プロジェクトルート（`project=`、既定はカレント）に対して検出する。**テストは実行しない**（ランナー実体の起動確認は `--version` 等の無害なコマンドに限る）。

### 4.1 検出根拠の 3 段評価

上の段から順に評価し、検出できた時点で `detected` とする。(2)(3) による検出は、どの根拠で検出したかを詳細欄に必ず記録する。

| 段 | 検出根拠 | 扱い |
|----|---------|------|
| (1) 構成ファイル | 4.2 の表（`pyproject.toml` / `pytest.ini` / `package.json` / `*.csproj` 等） | 主根拠。ファイル列挙機能で探索し、読み取り・検索 で判定根拠（該当セクション・依存名）を確認する |
| (2) フォールバック: テストファイル規約 + ランナー実体 | テストファイル規約（`test_*.py` / `*_test.py` / `tests/` ディレクトリ、`*.test.js` / `*_test.go` 等）の存在、**かつ**ランナー実体の起動確認（プロジェクト venv / システムの `pytest --version` 等）の成功 | 構成ファイルなしの素朴なプロジェクト（test_*.py + 仕様書宣言のみ等）を detected にできる。両方成立が条件（テストファイルのみでは不足） |
| (3) 仕様書・README の宣言 | 仕様書・README・テスト計画にランナー名・実行コマンドが宣言されている | 補助証跡。単独では detected にせず、(2) の判断材料（どのランナーの実体を確認するか等）として用いる。採用時は出典を詳細欄に記録する |

### 4.2 構成ファイルの判定材料

| ランナー | 検出根拠（いずれか） | 実行コマンド例 |
|---------|---------------------|---------------|
| pytest | `pyproject.toml` の `[tool.pytest.ini_options]` または依存に pytest / `pytest.ini` / `setup.cfg` の `[tool:pytest]` / `conftest.py` / `tox.ini` | `python -m pytest` |
| jest | `package.json` の devDependencies・scripts に jest / `jest.config.*` | `npx jest` |
| vitest | `package.json` の devDependencies に vitest / `vitest.config.*` | `npx vitest run` |
| npm test | `package.json` の scripts.test（jest / vitest 以外の定義） | `npm test`（プロジェクトの script 定義を尊重） |
| dotnet test | `*.csproj` / `*.sln` にテストフレームワーク参照（xunit / NUnit / MSTest.TestFramework） | `dotnet test` |
| go test | `go.mod` + `*_test.go` の存在 | `go test ./...` |
| JUnit（Maven / Gradle） | `pom.xml` / `build.gradle`（`.kts` 含む）にテスト依存 | `mvn test` / `gradle test` |
| RSpec | `Gemfile` の rspec / `.rspec` | `bundle exec rspec` |
| cargo test | `Cargo.toml`（Rust プロジェクト） | `cargo test` |
| PHPUnit | `phpunit.xml`（`.dist` 含む） / `composer.json` の phpunit | `vendor/bin/phpunit` |

### 4.3 手順と状態値

1. 4.2 の構成ファイル群をファイル列挙機能で探索（モノレポを考慮しサブディレクトリも対象。`node_modules` / `.venv` / `bin` / `obj` 等の生成物ディレクトリは除外する）
2. (1) で検出できない場合は (2) を評価する: テストファイル規約をファイル列挙機能で探索し、該当があれば（(3) の宣言も参考に）ランナー実体を起動確認する
3. 検出結果を整理。複数ランナー検出（モノレポ・多言語構成）はすべて列挙する

| 状態 | 意味 |
|------|------|
| `detected` | 1 件以上検出。詳細欄にランナー・検出の段（(1)〜(3)）・根拠（根拠ファイルの相対パス・起動確認の結果）・実行コマンド例・対象ディレクトリを列挙する |
| `none` | (1)(2) とも不成立。unit レベルのケースは実行時に skipped となる見込みである旨を引き継ぎ事項に記録する（`execution-policy.md` 2 章） |

### 4.4 構成ファイルなし + ランナー実体なしの場合

テストファイル規約には該当するがランナー実体を起動確認できない場合（(2) 不成立）の扱い:

| モード | 扱い |
|-------|------|
| 対話 | ユーザーに確認のうえ、セッション venv（5 章）へテストランナーを導入して `detected` 扱いにできる。導入した事実・導入先・バージョンを検出結果の詳細欄に必ず記録し、実行コマンド例はセッション venv の python 経由（例: `<セッション venv の python> -m pytest`）とする |
| 非対話 | 導入せず `none` とする（unit 等の該当レベルのケースは実行時に skipped。`execution-policy.md` 2 章） |

## 5. Step 4: venv の確認・構築

venv は`orchestrator-test` の実績管理スクリプト（PyYAML）と `test-report` の報告書生成スクリプト（openpyxl）が使用する。

1. セッション作業領域を確定する: `session=` 指定があればその値、無ければ指定タスク ID と `progress.md` から特定する。曖昧なら停止する
2. 同じ作業 ID で確認した環境の親ディレクトリを `WORKSPACE` とする。既定は作業領域直下の `workspace`。別所有・所有印なしならその環境を実行・変更せず、同一作業の `workspace/deep-test/workspace` を選ぶ。選択済みの絶対パスを引き継ぎ、親の作業 ID 直下の `progress.md` で照合する。
3. 既存でも必ず共通スクリプトで所有印と対象を照合する。新規構築や追加導入は対象・依存・取得先について許可を確認してから行う。

```bash
bash "${PACKAGE_DIR}/scripts/_shared/venv/setup_venv.sh" -WorkDir "${WORKSPACE:?}" -MinPythonVersion 3.11
```

`ignored: false` と出たら、作業フォルダが Git の除外の設定に入っていない。止めずに、[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md) 3 章のとおり、利用者に確かめて続ける（非対話では、未除外であることを引き継ぎ事項に書いて続ける）。追跡済みのファイルか、経路のリンクで止まったときは、環境を作らず、理由を伝える。

4. 終了値 0 だけでは利用可能と判定しない。`WORKSPACE/.venv` の実行ファイル、Python の版（3.11 以上）、`scripts/setup/requirements.txt` にある PyYAML・openpyxl の版、両ライブラリの読み込みを確認する。不足があれば理由を報告し、明示承認後のみ同じコマンドに `--install-existing` を加えて再試行し再検査する。構築・依存導入の失敗、確認不能、所有者不一致はその環境では `failed` とする。実績管理・報告にも同じ検証済み環境の絶対パスを渡す。

| 結果 | 状態 |
|------|------|
| 既存環境の所有・実行・依存を確認済み | `ready` |
| 新規構築後に同じ検査が成功 | `created` |
| 構築失敗・setup スクリプト不在 | `failed`（詳細欄に失敗理由を記録する。構築を偽装しない） |

- venv を本スキル独自の手順で直接構築しない（依存パッケージ定義はプラグイン共通の `${PACKAGE_DIR}/scripts/setup/requirements.txt` が所有するため、必ず setup スクリプト経由とする。このファイルは、setup スクリプトが配布物の中から見つける）

## 6. Step 5: 状態値と総合判定

### 6.1 チェック項目の状態値

| チェック項目 | 状態値 | 意味 |
|-------------|--------|------|
| Playwright MCP 登録 | `registered` | 既存登録あり。採用できない場合は理由を記録 |
| | `newly-registered` | 本スキルで新規登録（再起動必要） |
| | `not-registered` | 登録不要判定または登録見送り（3.2 章 a / b 否認 / c）。詳細欄に理由必須 |
| | `failed` | 登録試行が失敗 |
| | `not-checked` | チェック対象外または一覧取得エラー |
| Playwright MCP ロード | `loaded` | ツール検索機能でスキーマ取得成功（利用可） |
| | `not-loaded` | 未ロード（再起動必要） |
| | `not-checked` | チェック対象外、登録なし、候補未確定などで判定不能 |
| テストランナー | `detected` / `none` / `not-checked` | 4 章参照 |
| venv | `ready` / `created` / `failed` / `not-checked` | 5 章参照 |

### 6.2 総合判定

優先順位の高い順に判定する（上から最初に該当したもの）。

| 総合判定 | 条件 | 後続の扱い |
|---------|------|-----------|
| `RESTART_REQUIRED` | 登録状態が `newly-registered`、またはロード状態が `not-loaded` | 再起動ハンドオフを添えて停止。再起動後に続行 |
| `PARTIAL` | 要求されたチェックが判定不能の `not-checked`、ランナー・登録・venv に `failed` / `none` がある、または Playwright 必要レベルを含むのに `not-registered`（3.2 章 b 否認 / c。例: ランナー未検出・venv 構築失敗・MCP 登録失敗・登録見送り） | 続行可否はオーケストレータが判断。利用不可項目に対応するケースは実行時に skipped となる見込み |
| `READY` | 要求された全チェックが利用可（`loaded` / `detected` / `ready` / `created`、`not-checked`〔対象外〕、または必要レベルなしの `not-registered`〔3.2 章 a。levels が unit のみ等〕のみ） | そのまま後続フェーズへ |

## 7. 環境検証レポートの組み立て

SKILL.md「引き渡し」のフォーマットに従い、以下を必ず含める。

1. 総合判定（6.2 章の 3 値）
2. チェック項目表（4 項目すべて。チェック対象外も `not-checked` として行を残す）
3. 引き継ぎ事項:
   - MCP ゲートの判定材料（登録・ロード状態。ハンドオフを実施した場合はその旨）
   - 検出ランナーの詳細（`test-run-unit` がそのまま利用できる粒度: ランナー・対象ディレクトリ・実行コマンド例）
   - 利用不可項目と後続影響（どのレベルのケースが skipped 見込みか）
   - 採用しなかった playwright 系登録（複数検出時のみ）

## 8. トラブルシュート

| 症状 | 確認・対応 |
|------|-----------|
| 現在のホストの MCP 一覧確認（`playwright-mcp.md` 2 章）がエラーになる | 利用中のホストの CLI の導入状態を確認する。解消しない場合は登録状態を `not-checked` とし、理由を詳細欄に記録して続行する |
| 登録コマンドが失敗する | エラー出力を詳細欄に記録し `failed` とする。1 回だけ再試行してよい。規約コマンドの改変による回避はしない |
| ツール検索機能で別名プレフィクスが見つかる | 実プレフィクスを引き継ぎ事項に記録する（実行スキルは実プレフィクスで読み替える。`playwright-mcp.md` 2 章の注記） |
| setup スクリプトが見つからない | venv 状態を `failed` とし、プラグインの導入状態の確認を促す文言を詳細欄に記録する |
| `Node.js 24` や Python が無いと言われる | venv 状態を `failed` とし、足りないものと最低版（プラグインの動作要件）を詳細欄に記録する |
