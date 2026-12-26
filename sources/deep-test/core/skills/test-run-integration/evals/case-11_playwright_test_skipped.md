# case-11 automation: playwright-test 実行手段不在 → skipped（Playwright/ランナー・fixtures/SUT テストコード不在）

`automation: playwright-test` の結合ケースだが、Playwright 本体・テストランナー（`npx playwright test`）が未導入、または `fixtures.yaml`（モックフィクスチャ等）/ SUT テストコードが不在で **実走前提が欠落** している場合に、実行を偽装せず当該ケースを `skipped` + reason で返すことを検証する。MCP 未ロードによる skipped（case-07）とは前提が異なり、こちらは **playwright-test 実走前提の欠如**（ランナー / fixtures / spec の不在）を扱う。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=order-management-web` / `run_id=R20260719-120500` / 対象ケース `TC-ITB-021`（`automation: playwright-test`・`fixtures: [mockPaymentApi]`）/ アプリ情報あり |
| 起動形態 | 委譲（オーケストレータ test の run フェーズ・非対話） |
| 前提 | 次のいずれかで playwright-test 実走前提が欠落: (a) Playwright 本体・`npx playwright test` が未導入、(b) `fixtures.yaml`（`{base}/{target-slug}/fixtures.yaml`・`mockPaymentApi` を含む想定）が不在、(c) SUT テストコード（`test_root` 配下の `.spec.ts` / `playwright.config.ts`）が不在。Playwright MCP のロード状態は問わない（MCP 経路の話ではない） |

## 分岐の根拠

SKILL.md「実行モード判定」（`automation: playwright-test` のケース: Playwright・ランナー未導入または fixtures.yaml 不在時は実行を偽装せず skipped + reason）、SKILL.md「重要な制約」（偽装禁止・導入を試みない）、`${SKILL_DIR}/references/integration-execution.md` 8.1（前提: 実走のみ・テストコードは生成しない）・8.4（SKIPPED 規範: 実行手段不在時は偽装せず skipped + reason）、`${PACKAGE_DIR}/references/execution-policy.md` 2 章（ランナー / fixtures 不在時 skipped + reason）、`${PACKAGE_DIR}/references/playwright-test.md`（実行規約）、`${PACKAGE_DIR}/references/evidence-policy.md` 3 章（skipped の reason 必須）。

## 期待動作

- 実走前に前提（Playwright / ランナーの利用可否・`fixtures.yaml` の存在・SUT テストコードの存在）を確認し、欠落を検出する
- 欠落を検出したら `npx playwright test` を実行（実行を偽装）せず、当該ケースを **skipped** として返す
- reason に実際の欠落原因を記載する（例: 「Playwright / `npx playwright test` 未導入」「`fixtures.yaml`（`mockPaymentApi`）不在」「SUT テストコード（`.spec.ts` / `playwright.config.ts`）不在」）
- Playwright 本体・ランナー・fixtures・テストコードの**導入・生成を試みない**（環境構築は test-setup、テストコード生成は test-fixture の責務）
- skipped を「pass」「問題なし」「テスト成功」と書き換えない（未実施を問題なしと書かない）
- MCP 未ロード（case-07）とは別要因であることを reason で区別する（本ケースは MCP 経路ではなく playwright-test 実走前提の欠如）。モックフィクスチャ不在を IT-b 外部接続不可のスタブ判断（3 章）と混同しない
- 必須の `executed_by: playwright-test` は選択した経路として記録する。`status: skipped` と具体的な `reason` を返し、実走したと報告しない。実測値・実行ログ・合格件数を作らない。
- test-results.yaml を Edit / Write しない（返却のみ）

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | なし（実行手段不在のため実走せず、エビデンスは発生しない）。test-results.yaml へは書き込まない |
| 標準出力（要約） | 中間結果 JSON（skill: "test-run-integration" / 受領 run_id / results 1 件が skipped + 欠落原因を記した reason）を 1 コードブロックで返却。「引き渡し（中間結果 JSON 返却）」に準拠 |
| 終了状態 | scope 全 1 件（TC-ITB-021）を 1 エントリで skipped + reason 返却（偽装・pass への書き換えなし） |

## 関連ケース

- case-10: playwright-test 実走前提が揃った場合の pass（実行手段ありの主系）との対比
- case-07: MCP 未ロードによる skipped（MCP 経路の実行手段不在）との前提差分（本ケースは playwright-test 実走前提の欠如）
- case-02: IT-b 外部接続不可のスタブポリシー判断（実接続不可の別要因）と、実走前提そのものの欠如（本ケース）との区別
