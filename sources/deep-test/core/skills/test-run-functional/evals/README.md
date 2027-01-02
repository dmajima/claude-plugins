# test-run-functional evals

本ディレクトリは `test-run-functional` 実行スキルの **AI の動作分岐検証ケース集**。
1 ケース 1 ファイルで、スキルの規範（SKILL.md / references/ / プラグイン共通 references）に基づく分岐ごとに期待動作を定義する。

## ケース一覧

| case | ファイル名 | 検証する分岐 | 起動形態 |
|------|-----------|------------|---------|
| 01 | case-01_screen_operation_pass.md | 画面操作 pass（steps 対応付け・ステップごとスクリーンショット・即時移送・照合） | 委譲 |
| 02 | case-02_display_mismatch_fail.md | 表示不一致 fail（失敗時点スクリーンショット + コンソールログ + defect 3 点セット収集） | 委譲 |
| 03 | case-03_target_url_unreachable_blocked.md | 対象 URL 不達（応答なしのままタイムアウト超過）→ blocked + reason | 委譲 |
| 04 | case-04_mcp_unavailable_skipped.md | MCP ツール不可 → scope 全ケース skipped（二重防御） | 委譲 |
| 05 | case-05_dependency_fail_blocked.md | depends_on の依存先 fail → 後続ケース blocked | 委譲 |
| 06 | case-06_standalone_missing_inputs.md | 単独起動で必須入力欠落 → 実行せずオーケストレータ経由を案内 | 単独 |
| 07 | case-07_manual_assist.md | automation: manual-assist × 対話（人手確認・executed_by: human-assisted で記録） | 委譲 |
| 08 | case-08_manual_assist_non_interactive.md | automation: manual-assist × 非対話（skipped + reason で返却。case-07 の対） | 委譲 |
| 09 | case-09_playwright_test_run.md | automation: playwright-test × 実走の入口（`run-playwright.mjs`）で実走 pass（.spec.ts を実行し全 pass を記録・executed_by: playwright-test・MCP 経路と併存） | 委譲 |
| 10 | case-10_playwright_test_skipped.md | automation: playwright-test だが Playwright/ランナー・fixtures.yaml/SUT テストコード不在 → skipped + reason（実走前提の欠如・MCP 未ロード skipped〔case-04〕とは別前提） | 委譲 |
| 11 | case-11_endpoints_base_url.md | environment.yaml の endpoints[] 由来 base URL を対象アプリ情報として受領して実行（受領形・実行手順は不変・出所の注記のみ。case-01 の対） | 委譲 |
| 12 | case-12_exploratory_findings.md | automation: exploratory × 対話で発見事象 2 件（代表 1 件を defect 3 点セット + 全件を extras.session_findings + 再現ケース draft 起票の推奨案内） | 委譲 |
| 13 | case-13_manual_assist_blocked_or_defer.md | automation: manual-assist × 対話で blocked 選択（前提不成立の理由を聴取して blocked + reason 記録。「後で実施」縮退は test-run-scenario evals case-13 が専用で扱う） | 委譲 |
| 14 | case-14_manual_assist_pass_without_evidence.md | automation: manual-assist × 対話で pass 申告 + エビデンス未提供（actual に「人間の申告に基づく（エビデンスなし）」を明記・priority: high は取得を促す） | 委譲 |
| 15 | case-15_login_state_leftover.md | automation: playwright-test × 外から止められ、ログイン状態と生の出力が残った → 今の作業の分だけを消す | 委譲 |
| 16 | case-16_playwright_login_failure.md | automation: playwright-test × ログインの失敗で本体が動かない → blocked。パスワードを含む記録を残さない | 委譲 |
| 17 | case-17_playwright_keep_trace.md | automation: playwright-test × 調査にトレースが要る → 証跡に入れず一時の置き場に残し、終わったら消す | 委譲・対話 |
| 18 | case-18_user_recording.md | automation: manual-assist × 利用者が録画を渡した → 本人が確かめたものだけを証跡にし、確かめられなければ画像に替える | 委譲・対話 |
| 19 | case-19_webserver_not_started.md | automation: playwright-test × 設定の webServer が起動しない → blocked。生の出力で理由を見て、終わったら消す | 委譲 |
| 20 | case-20_passed_with_teardown_error.md | automation: playwright-test × 合格したが後始末が失敗 → pass とし、残った物を伝える | 委譲 |

## ケースファイルの構成

各ケースファイルは以下のセクションで構成する。

| セクション | 内容 |
|-----------|------|
| 入力 | 委譲 args または起動フレーズ / 起動形態（委譲・単独）・前提 |
| 分岐の根拠 | SKILL.md / references のどの規範に基づく分岐か（ファイル名・章を明記） |
| 期待動作 | 検証可能な期待動作の箇条書き |
| 期待出力 | 生成ファイル / 標準出力（要約）/ 終了状態の表（スキルの「引き渡し」フォーマットへの参照でよい） |
| 関連ケース | 対になる分岐・前提となるケースへの参照 |

## 分岐の軸について

実行スキルは`orchestrator-test` からの委譲起動が標準のため、本 evals の主軸は **実行手段（Playwright MCP・対象アプリ）の可否と結果 status の分岐**（pass / fail / blocked / skipped）である。
特に blocked と skipped の使い分け（skipped = 実行手段不在 / blocked = 前提不成立・タイムアウト等のテスト論理上のブロック。yaml-schema-results.md 6 章）を case-03〜05 で検証する。
`automation: playwright-test`（実走の入口）経路は case-09（全 pass）/ case-10（実走前提不在の skipped）/ case-15（途中で止まって残った物の後始末）/ case-16（ログインの失敗）/ case-17（トレースの一時の置き場）/ case-19（画面のサーバーの失敗）/ case-20（後始末の失敗）で扱い（15〜17・19・20 は 4 つの実行スキルに共通で、本 evals が代表する）、MCP 経路（`automation: playwright`）と併存する分岐を検証する。
手動 / 探索の軸は `automation: manual-assist`（case-07 / 08 / 13 / 14）と `exploratory`（チャーターベース人間セッションの発見事象記録。case-12）で扱う（規範は `${PACKAGE_DIR}/references/manual-execution.md`。非対話縮退は manual-assist / exploratory 共通機構のため case-08 が代表する）。
manual-assist の聴取分岐は blocked 選択 = case-13 / エビデンスなし pass 申告 = case-14 / 録画の受け取り = case-18 が扱い、「後で実施」選択の縮退は test-run-scenario evals case-13 が専用で扱う。exploratory の結果終端はスキル横断で対応する（pass = test-run-scenario evals case-11 / fail = 本 evals case-12 / blocked = test-run-scenario evals case-14）。
起動形態の軸（委譲 / 単独）は case-06 のみで扱う。
