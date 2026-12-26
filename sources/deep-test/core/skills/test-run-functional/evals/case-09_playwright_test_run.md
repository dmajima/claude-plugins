# case-09 automation: playwright-test 実走 pass（実走の入口で .spec.ts を実行し全 pass を記録）

`automation: playwright-test` の functional ケースについて、fixtures.yaml + SUT テストコードを前提に、実走の入口（`run-playwright.mjs`）で .spec.ts を実走し、対象テストが**全 pass** することを、選んだ項目だけの結果でエビデンス化して `executed_by: playwright-test` で記録することを検証する。既存の MCP（`automation: playwright`）経路と併存し、置き換えないことを確認する。実行手段不在時の skipped は case-10 が扱う。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=sample-web` / `run_id=R20260719-101500` / 対象ケース `TC-FUNC-020`（`automation: playwright-test`・`fixtures: [authenticatedPage]`・priority: high）/ 対象 URL |
| 起動形態 | 委譲（オーケストレータ test の run フェーズ・非対話） |
| 前提 | `fixtures.yaml`（`{base}/{target-slug}/fixtures.yaml`）と SUT テストコード（`test_root` 配下の `.spec.ts` / `playwright.config.ts` / フィクスチャ）が test-fixture により生成済み。作業 ID は `task=` で受領済み。SUT に `@playwright/test` が入っていて、対象 spec は全 pass する（欠陥なし） |

## 分岐の根拠

SKILL.md「実行モード判定」（`automation: playwright-test` のケース: fixtures.yaml と SUT テストコードを前提に実走の入口で実走し `executed_by: playwright-test` で記録）、SKILL.md「実行フロー」の playwright-test 実走経路、`${SKILL_DIR}/references/functional-execution.md` 7 章（前提・実行 Bash・結果マッピング〔7.3: 全 pass → pass〕とエビデンス化）、`${PACKAGE_DIR}/references/playwright-test.md` 2.2（実走の入口と終了コード）、`${PACKAGE_DIR}/references/evidence-policy.md` 5.4（証跡に置かない物）、`${PACKAGE_DIR}/references/execution-policy.md` 4 章（executed_by: playwright-test）・7 章（Playwright Test 実行時のエビデンス）。

## 期待動作

- ケースの `automation: playwright-test` を検出し、MCP のその場操作ではなく、実走の入口で対象 `.spec.ts` を実走する（`--` の後に spec のパスと `--project=`）。`npx playwright test` を直接起こさない
- `--task` に作業 ID を渡して実走し、終わった後に、結果に `left` が無いこと（ログイン状態と生の出力が消えていること）を確かめる（`playwright-test.md` 2.2。残った場合は test-run-functional の case-15）
- ログイン状態のファイルを読まない・エビデンスに含めない
- SUT テストコード・`playwright.config.ts` を**生成・改変しない**（実走のみ。生成は test-fixture の責務）
- 対象テストが全 pass するため status を **pass** とする（fail 含む → fail / 設定エラーでテスト未実行 → blocked の status マッピングは functional-execution.md 7.3 を正とするが、本ケースは全 pass の主系）
- エビデンスは、入口が `evidence/R20260719-101500/TC-FUNC-020/` に置いた、選んだ項目だけの結果（`80_playwright-result.json`）と、テストが画像を添付していればその画像。標準出力・トレース・HTML レポート・JUnit は保存しない（`evidence-policy.md` 5.4）
- `executed_by: playwright-test` を記録する（`playwright-mcp` と混同しない）。`duration_sec` は runner の実行時間
- 既存の MCP・manual-assist 経路には影響しない（併存）
- test-results.yaml を編集・書き込みしない（返却のみ）

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | `evidence/R20260719-101500/TC-FUNC-020/` 配下に `80_playwright-result.json`（と、あれば画面の画像）。トレース・レポート・ログイン状態は無い。SUT テストコード / config は変更しない。test-results.yaml へは書き込まない |
| 標準出力（要約） | 中間結果 JSON（skill: "test-run-functional" / 受領 run_id / results 1 件・executed_by: playwright-test・全 pass を actual に記録）を 1 コードブロックで返却。「引き渡し（中間結果 JSON 返却）」に準拠 |
| 終了状態 | scope 全 1 件（TC-FUNC-020）を 1 エントリで pass 返却 |

## 関連ケース

- case-01: Playwright MCP 経路（`automation: playwright`）の pass（executed_by: playwright-mcp）との対比
- case-02: 表示不一致 fail（MCP 経路の fail 側の分岐。playwright-test 経路でも fail は functional-execution.md 7.3 の status マッピングに従う）
- case-10: Playwright/ランナー・fixtures/SUT テストコード不在による skipped（playwright-test 実走前提の欠如）との対比
- case-07: manual-assist × 対話（executed_by: human-assisted）との経路差分
- case-15: 途中で止まり、ログイン状態が残った場合の後始末
- case-16 / case-17: ログインの失敗と、調査にトレースが要る場合
