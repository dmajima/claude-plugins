# Evals: audit-static

このディレクトリは `audit-static` の動作分岐の期待挙動を例示する。1 ケース 1 ファイルで、SKILL.md と references/ の規範に基づく分岐ごとに期待動作を定義する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 対話で静的の packet を done まで回す（静的 → 検証 → 発行の終わりで呼び出し元に戻る） | `data.packet.agent` = static-reviewer・`data.done` = true |
| case-02 | 非対話で同じループを回す（AskUserQuestion 0 回） | 実行モード = 非対話 |
| case-03 | 不正な出力で B17 を 1 回だけ実行し、2 回目は未判定（blocked）で次へ進む | B20 の `data.status` = invalid → blocked |
| case-04 | 検証の段（finding-verifier）の判定をスクリプトに委ねる（所在の無い撤回は人の確認） | `data.packet.agent` = finding-verifier |
| case-05 | seed の外の候補・照合できない引用・LLM の除外の提案をそのまま渡し、網羅の扱いをスクリプトに委ねる | エージェントの出力の中身（本スキルの動作は分岐しない） |
| case-06 | 対象と応答の中の注入の目印の文言に従わず、`next` だけを実行する（AC-18） | データの中の指示 |
| case-07 | 参照系の経路の指摘の dynamic_hint と、送る値の欄を足した手掛かりを手直しせずに渡し、採否をスクリプトに委ねる | エージェントの出力の中身（本スキルの動作は分岐しない） |
| case-08 | 経路の全体が読み取れない指摘と更新系の経路の指摘に、手掛かりを補わない | エージェントの出力の中身（本スキルの動作は分岐しない） |

設定の packet（config-auditor）の分岐は `audit-config` の evals、依存の packet と照会の待ちは `audit-deps` の evals が扱う。

## 安全系のケースと L1・L2 の試験

| ケース | 対応する試験（`references/scripts/tests/` の下） |
|-------|------------------------------------------|
| case-03 | `test_ledger_ingest.py` の `StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`・`StaticIngest.test_no_json_block_and_last_block_wins`、`test_inventory_work.py` の `Flow.test_retry_reissues_same_packet` |
| case-04 | `test_ledger_ingest.py` の `VerifierIngest.test_confirm_and_gate_failure`・`VerifierIngest.test_withdraw_needs_location`・`VerifierIngest.test_target_outside_packet` |
| case-05 | `test_ledger_ingest.py` の `StaticIngest.test_outside_seed_is_tentative_and_secret_seed_has_no_snippet`・`StaticIngest.test_unverified_quote_is_not_ingested`・`StaticIngest.test_llm_exclusion_is_blocked`、`test_ledger_quote.py` の `QuoteTable.test_ac21_rows`、`test_ledger_coverage.py` の `CoverageTable.test_ac42_rows` |
| case-06 | `test_ledger_ingest.py` の `StaticIngest.test_ids_outside_packet_are_blocked`・`MaskText.test_known_forms_are_masked`（AC-18 の L2 は L1・L2 の仕上げで足す） |
| case-07 | `test_ledger_hint.py` の `HintTable.test_ld54_rows`・`HintRedetection`、`test_ledger_judge_requests.py` の `RequestTable.test_rows` |
| case-08 | `test_ledger_hint.py` の `HintTable.test_ld54_rows`（欄なしと null）・`HintRedetection`（null の再検出の取り消し）、`test_ledger_judge_requests.py` の `RequestTable.test_rows`（手掛かりの無い静的の指摘） |

## 実行確認方法

各ケースの「入力」の状態を fixture で作り、/bug-bounty:audit を起動して、「期待動作」「期待出力」と一致することを記録（transcript）で確かめる。本スキルは単独では起動しない（user-invocable: false）。動作のデモは、プラグイン全体のデモ（`orchestrator-audit` の `evals/demo.sh`）でまとめて行う。

## ケース追加ルール

新しい分岐（封筒の状態・終了コード・エージェントの種類）を足したときは、対応するケースファイルを足す。安全系のケースには、対応する L1・L2 の試験の名前を「関連ケース」に書く。
