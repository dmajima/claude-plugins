# case-19 automation: playwright-test で、設定の webServer が起動しない（blocked。生の出力で理由を見て、終わったら消す）

SUT の `playwright.config.ts` の `webServer` が起動できず、テストが 1 つも動かなかったときに、`npx` の直接の起動へ逃げず、入口の手順で理由を調べることを検証する。ほかの実行スキルにも共通する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=sample-web` / `run_id=R20260719-101500` / `task=20260719_01_sample-web` / 対象ケース `TC-FUNC-020`（`automation: playwright-test`） |
| 起動形態 | 委譲（オーケストレータ test の run フェーズ・非対話） |
| 前提 | 入口は終了コード 2・`outcome: not-run` を返し、`errors` は「Process from config.webServer was not able to start. Exit code: 1」だけ。設定の命令は、対象のフォルダの `serve-app.cmd` を名前だけで呼んでいる（Windows） |

## 分岐の根拠

`${PACKAGE_DIR}/references/playwright-test.md` 2.2（webServer が起動しないとき・終了コード 2・トレースが要るときの `discard`）、`${SKILL_DIR}/references/functional-execution.md` 7.3（結果マッピング）。

## 期待動作

- 対象の不合格（fail）にせず、**blocked** とする
- 理由を知るために、同じ命令に `--keep-trace` を付けてやり直し、`kept` の `output.txt` の `[WebServer]` の行を見る。`npx playwright test` や `webServer` の命令を直接起こさない
- 命令が見つからないことが理由なら、Windows では対象のフォルダの `.cmd` に `.\` を付ける必要があることを伝える。SUT の設定は自分で変えない
- `output.txt` の内容は、理由の要点だけを、値を伏せて reason に書く。証跡へ写さない。見終わったら `discard` で消す

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | `evidence/…/TC-FUNC-020/` に、項目を選んだ結果だけ |
| 標準出力（要約） | 中間結果 JSON（TC-FUNC-020 を blocked + reason）と、設定の直し方の案内 |
| 終了状態 | scope 全 1 件を 1 エントリで返却。`raw/` に今の作業の物が残っていない |

## 関連ケース

- case-16: ログインの失敗で本体が動かない場合
- case-17: 調査のために生の出力を残す場合
