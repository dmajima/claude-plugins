---
name: test-run-functional
description: "画面機能テスト（TC-FUNC）の指定ケースを許可された環境で実行し、中間結果 JSON と実施できなかった理由を返す。「画面機能テストを実行」「単体テストの画面操作を実施」「画面機能のケースを実行して」で使う。Use when running functional test cases. SKIP when designing cases (test-design) or running unit tests (test-run-unit)."
compatibility: Node.js 24 以上と Git 2.26 以上が要る（作業フォルダの確認と、Playwright Test の実走）。画面の操作には Playwright MCP が要る。
allowed-tools:
  - Read
  - Grep
  - Glob
  - mcp__playwright__browser_navigate
  - mcp__playwright__browser_navigate_back
  - mcp__playwright__browser_click
  - mcp__playwright__browser_type
  - mcp__playwright__browser_press_key
  - mcp__playwright__browser_hover
  - mcp__playwright__browser_select_option
  - mcp__playwright__browser_snapshot
  - mcp__playwright__browser_take_screenshot
  - mcp__playwright__browser_console_messages
  - mcp__playwright__browser_network_requests
  - mcp__playwright__browser_evaluate
  - mcp__playwright__browser_wait_for
  - mcp__playwright__browser_fill_form
  - mcp__playwright__browser_handle_dialog
  - mcp__playwright__browser_tabs
  - mcp__playwright__browser_resize
  - mcp__playwright__browser_close
---

[実行環境と再開条件](../../references/execution-context.md)、[ホスト別の補足](../../references/host.md)、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)を先に確認する。どのホストでも、同じ手順と作業 ID を使う。

# test-run-functional スキル

単体テスト（`level: functional` / `TC-FUNC`）を、Playwright MCP によるブラウザ実操作で実施する実行スキル。
実アプリケーションの画面・機能単位の動作をユーザー操作レベルで確認し、ステップごとのエビデンスを収集してケース単位の中間結果 JSON を返却する（実績 YAML への書き込みは行わない）。

## 責務

| 責務 | 内容 |
|------|------|
| steps の操作対応付け | ケースの steps を Playwright 操作（browser_navigate / browser_click / browser_type / browser_snapshot 等）に対応付けて実行する |
| エビデンス収集・移送 | ステップごとに browser_take_screenshot（filename: `{case_id}_{NN}_{label}.png`）を取得し、**直後に** evidence ディレクトリへ移送する |
| expected の照合 | browser_snapshot のアクセシビリティツリー・表示テキスト・URL 遷移で期待結果と実際を照合する |
| defect 収集 | fail 時に失敗時点のスクリーンショット・browser_console_messages・実施した操作列から組み立てた再現手順（環境情報含む）をその場で収集する |
| 結果返却 | ケースごとの中間結果 JSON を組み立ててオーケストレータへ返却する |

## 責務外（他スキルが担当）

| 責務外 | 担当 |
|--------|------|
| functional 以外のテストレベルの実行 | `test-run-unit` / `test-run-integration` / `test-run-scenario` / `test-run-performance` / `test-run-security` |
| 実績 YAML（test-results.yaml）への書き込み | `orchestrator-test`（results_manager.py 経由で一元実行） |
| 報告書生成 | `test-report` |
| Playwright MCP の登録・再起動ハンドオフ・環境構築 | `test-setup` |
| MCP ゲート判定（run 前の実利用可否判定） | `orchestrator-test`（本スキルは二重防御としての確認のみ行う） |
| テストケースの設計・修正（test-cases.yaml の生成・更新） | `test-design` |
| 実行結果のレビュー・severity 妥当性の検証 | `test-review`（結果文脈） |
| run_id 採番・再テスト対象選択 | `orchestrator-test` |

## トリガー条件

- `orchestrator-test` の run フェーズから、scope に functional レベル（TC-FUNC）のケースを含む実行として Skill 経由で委譲された場合
- ユーザーが「単体テストレベル（画面・機能単位）のケースを実行して」等と直接依頼した場合（後述の実行モード判定に従う）

## 前提

- run_id がオーケストレータ側で採番済みであること（本スキルは採番しない）
- scope のケースが `review_status: approved` であること（承認済みケースゲートはオーケストレータで通過済み）
- MCP ゲート（Playwright MCP の実利用可否判定）をオーケストレータで通過済みであること（本スキルでも二重防御として確認する）
- 対象機能がテスト環境にデプロイ済みで、対象 URL・起動手段が入力として渡されていること
- 対象 URL は、test-environment（Phase 1.7）が生成する environment.yaml の `endpoints[]` 由来の base URL（テスト用派生環境）として受領する場合がある（受領形・実行手順は不変。出所の注記のみ。スキーマは `${PACKAGE_DIR}/references/yaml-schema-environment.md`）
- テストデータ・アカウントが準備済みであること（各ケースの preconditions で宣言）
- 本番環境ではないことが確認済みであること（本番実行は既定で禁止。execution-policy.md）

## 実行モード判定

| 入力 | 起動形態 | 動作 |
|------|---------|------|
| オーケストレータから Skill 委譲（target-slug / run_id / 対象ケースリスト / 対象アプリ情報〔URL 等〕を受領） | 委譲（標準） | 非対話で scope 全ケースを実行し、中間結果 JSON を返却する |
| ユーザー直接起動で必須入力（target-slug / run_id / 対象ケース / 対象 URL）が欠落 | 単独 | 実行せず、`orchestrator-test`（`run-only` など）経由の起動を案内する。run_id 採番・実績記録はオーケストレータの責務のため、単独実行では実績が記録されない旨を伝える |

- ケース定義本体が引数で渡されない場合は、`.agent/.local/work/<ID>/workspace/deep-test/{target-slug}/test-cases.yaml` から該当ケースを読み取り機能で参照する（読み取りのみ）
- `automation: manual-assist` / `exploratory` のケース: 対話時はユーザーに手動確認を依頼し `executed_by: human-assisted` で記録する（提示 3 要素・聴取・エビデンス受領・記録規約は `${PACKAGE_DIR}/references/manual-execution.md` に従う）。非対話時は skipped + reason（非対話既定値表は execution-policy.md。オーケストレータから `manual-sheet=` で手順書パスを受領した場合は reason に含める）
- `automation: playwright-test` のケース: fixtures.yaml と SUT テストコード（`test_root` 配下の `.spec.ts` / `playwright.config.ts`）を前提に、実走の入口（`run-playwright.mjs`）で実走し、pass / fail と、選んだ項目だけの結果・画面の画像をエビデンス化して `executed_by: playwright-test` で記録する。Playwright・ランナー未導入または fixtures.yaml 不在時は実行を偽装せず skipped + reason（手順は `${SKILL_DIR}/references/functional-execution.md` 7 章・SKIPPED 規範は execution-policy.md / playwright-test.md）。既存の MCP（`automation: playwright`）・manual-assist 経路は不変

## 実行フロー

```mermaid
flowchart TD
    A["入力受領（target-slug / run_id / scope / 対象 URL）"] --> B{"MCP ツール利用可否（二重防御）"}
    B -->|"未ロード"| SKIP["MCP が必要なケースを skipped + reason で返却"]
    B -->|"利用可"| C{"対象 URL 到達確認"}
    C -->|"接続不能が即時判明"| SKIP
    C -->|"到達"| D["ケース逐次実行"]
    D --> D1["preconditions 確認（依存先 fail は blocked）"]
    D1 --> D2["steps を Playwright 操作で実行（各ステップ後スクリーンショット → 直後に移送）"]
    D2 --> D3["expected 照合（snapshot・表示テキスト・URL）"]
    D3 --> D4["fail 時: 失敗時点スクリーンショット + コンソールログ + 3 点セット収集"]
    D4 --> D5["postconditions 実行 → 結果エントリ組み立て"]
    D5 --> E{"未実行ケースあり?"}
    E -->|"Yes"| D1
    E -->|"No"| F["playwright/ 残骸確認・browser_close"]
    F --> G["検証チェックリスト"]
    G --> H["中間結果 JSON 返却"]
```

### 1. 入力確認
target-slug / run_id / 対象ケースリスト（functional）/ 対象アプリ情報（URL 等）を受領する。

### 2. MCP 二重防御
初回ブラウザ操作前に Playwright MCP のツール（`browser_*`）の実利用可否を確認する。ゲート通過後の run 中に MCP が使えなくなった場合、MCP が必要な未実行ケースは skipped + reason で返す。手動ケースは `manual-execution.md` 5・7 章に従う。

### 3. 対象到達確認
browser_navigate で対象 URL へ遷移する。接続不能が即時判明した場合は skipped、応答なしのままタイムアウトした場合は blocked（分岐表は `${SKILL_DIR}/references/functional-execution.md` 5 章）。

### 4. ケース逐次実行（共通手順）
preconditions 確認（`depends_on` の依存先が同一 run 内で fail / blocked なら当該ケースを blocked） → steps を Playwright 操作に対応付けて実行（対応表は functional-execution.md 1 章）。各ステップ後に browser_take_screenshot（filename: `{case_id}_{NN}_{label}.png`）を取得し、**直後に** `.agent/.local/work/<ID>/workspace/deep-test/{target-slug}/evidence/{run_id}/{case_id}/` へ移送する → expected と実際の照合（functional-execution.md 2 章） → postconditions 実行（復元失敗は隠蔽せず記録） → 結果エントリ組み立て。

### 5. fail 時
失敗時点のスクリーンショット・browser_snapshot・browser_console_messages を保存し、実施した操作列から再現手順（環境情報を先頭に付す）を組み立て、severity を判定する（functional-execution.md 4 章）。

### 6. タイムアウト
ケースタイムアウト（既定 120 秒・`timeout_sec` で上書き可）超過は blocked + reason（経過時間・最後に完了したステップ）として記録し、次ケースへ進む。

### 7. 後片付け
`playwright/`（raw 出力先）の残骸を確認し、browser_close でページを閉じる。

### 8. 返却
検証チェックリストを通過後、中間結果 JSON を返却する。

### playwright-test 実走経路（automation: playwright-test）
上記 1〜8 は Playwright MCP 経路（`automation: playwright`）の手順。`automation: playwright-test` のケースは fixtures.yaml + SUT テストコードを前提に、実走の入口（`run-playwright.mjs`）で実走する（実行手順・エビデンス化・SKIPPED 判定は `${SKILL_DIR}/references/functional-execution.md` 7 章）。既存の MCP・manual-assist 経路と併存し置き換えない。

## 検証（チェックリスト）

中間結果 JSON の返却前に以下を確認し、未達項目は解消してから返却する。

```
[ ] 探索開始時に本人が「中止」を選んだケースを除き、scope 内の各ケースに 1 エントリを返している
[ ] fail 全件に defect 3 点セット（reproduction_steps / test_data / evidence）と severity がある
[ ] fail の evidence に失敗時点のスクリーンショットとコンソールログが含まれる
[ ] blocked / skipped / na 全件に reason がある
[ ] エビデンスをステップ直後に移送済みで、playwright/（raw 出力先）に残骸がない
[ ] evidence のパスが実在するファイルを指している（{target-slug}/ 直下基準の相対パス）
[ ] priority: high の pass ケースにもエビデンス（主要ステップのスクリーンショット）がある
[ ] executed_by（playwright-mcp）・case_revision を全エントリに記録している
[ ] 実行していない操作を実行済みとして報告していない（偽装禁止）
[ ] playwright-test 経路は実走の入口から行い、結果に left が無い（消せなければ、場所と消し方を引き渡しに書いた）。標準出力・トレース・HTML レポートをエビデンスにしていない
[ ] test-results.yaml を編集・書き込みしていない
```

## 引き渡し（中間結果 JSON 返却）

最終応答に、execution-policy.md 4 章の中間結果返却フォーマットに従う JSON を 1 つのコードブロックで含めて返す。オーケストレータがこれを results_manager.py record の入力として 1 件ずつ記録する。

```json
{
  "skill": "test-run-functional",
  "run_id": "<受領した run_id をそのまま設定>",
  "results": []
}
```

- `results[]` は記録対象の 1 ケースにつき 1 エントリ。フィールド定義・必須制約は execution-policy.md 4 章および yaml-schema-results.md を正とする（本書では複製しない）
- `executed_by` は `playwright-mcp`（`automation: playwright-test` のケースを Playwright Test で実走した場合は `playwright-test`・manual-assist ケースを人手確認した場合のみ `human-assisted`）

## 重要な制約

- **test-results.yaml への書き込み禁止**（編集・書き込みとも）。結果は返却のみとし、記録はオーケストレータが一元実行する
- run_id を採番しない（受領値をそのまま返す）
- MCP ツール不可時に実行を偽装しない（skipped + reason。「未実施」を「問題なし」と書かない）
- 実行不能なら skipped / blocked と理由を返す。探索開始時に本人が「中止」を選んだ場合だけ結果を作らず、対象 ID と選択をオーケストレータへ伝える（`manual-execution.md` 3 章）
- エビデンス移送は**ステップ実行直後**に行う（後回しにして raw 出力先に滞留させない）
- browser_take_screenshot は必ず filename を指定する（未指定の自動命名は禁止。playwright-mcp.md）
- 固定時間スリープではなく browser_wait_for による条件待機を優先する
- 本番環境への実行は既定で禁止（破壊的操作を含むケースは設計時に明示され、承認ゲートで確認済みであることを前提とする）
- 対象アプリケーションのソースコード・データベースを直接修正しない（確認はブラウザ操作経由で行う）

## 参照

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/common-references.md` | worker スキル共通参照の集約インデックス |
| `${SKILL_DIR}/references/functional-execution.md` | steps と Playwright 操作の対応表・照合方法・エビデンス取得/移送手順・status 分岐・playwright-test 実走経路（本スキル固有） |
| `${PACKAGE_DIR}/references/playwright-test.md` | Playwright Test + fixtures.yaml の実行規約（`automation: playwright-test` 経路。既定の MCP 経路と併存） |

> ツールの名前は、プレフィクスを除いて書いている。実際の名前と、`playwright` 以外の登録名での読み替えは `${PACKAGE_DIR}/references/playwright-mcp.md` 2 章、使うツールの正本の一覧は同 5 章に従う。
