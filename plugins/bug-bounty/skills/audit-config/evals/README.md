# Evals: audit-config

このディレクトリは `audit-config` の動作分岐の期待挙動を例示する。1 ケース 1 ファイルで、SKILL.md と references/ の規範に基づく分岐ごとに期待動作を定義する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 対話で設定の packet（P1 の秘密と CI/CD）を処理し、秘密の値を出さずにループに戻る | `data.packet.agent` = config-auditor |
| case-02 | 非対話で同じ処理をする（AskUserQuestion 0 回） | 実行モード = 非対話 |
| case-03 | P2 の 2 観点だけを判定し、P2 の認証設定と P3 を足さない（AC-50） | 観点の `p_level` と版の範囲 |
| case-04 | 対象の中の Claude Code・IDE の設定（P1 ⑤）の指摘と、その文言に従わないこと | files の category = claude_ide・データの中の指示 |
| case-05 | 特定の経路にだけ効く設定とサイトの全体に効く設定の指摘の、経路を明示した受動の手掛かりを手直しせずに渡す | エージェントの出力の中身（本スキルの動作は分岐しない） |
| case-06 | 経路やクエリの名前を設定から読み取れない指摘と更新系の経路の指摘に、手掛かりを補わない（動的の要求は作られない） | エージェントの出力の中身（本スキルの動作は分岐しない） |

段の順の全体は `orchestrator-audit` の evals、静的・検証の段と不正な出力の再発行は `audit-static` の evals が扱う。

## 安全系のケースと L1・L2 の試験

| ケース | 対応する試験（`references/scripts/tests/` の下） |
|-------|------------------------------------------|
| case-01 | `test_ledger_ingest.py` の `StaticIngest.test_outside_seed_is_tentative_and_secret_seed_has_no_snippet`・`MaskText.test_known_forms_are_masked` |
| case-03 | `test_ledger_coverage.py` の `CoverageTable.test_ac42_rows`・`CoverageTable.test_real_viewpoints_have_no_silent_gap`（AC-50 の L2 は報告書と L1・L2 の仕上げで足す） |
| case-04 | `test_preflight_checks.py`・`test_preflight_d19.py`、`test_ledger_ingest.py` の `StaticIngest.test_ids_outside_packet_are_blocked` |
| case-05 | `test_ledger_hint.py` の `HintTable.test_ld54_rows`、`test_ledger_judge_requests.py` の `RequestTable.test_rows`（受動の手掛かりの経路の観察） |
| case-06 | `test_ledger_hint.py` の `HintTable.test_ld54_rows`（欄なしと null）・`HintRedetection`（null の再検出の取り消し）、`test_ledger_judge_requests.py` の `RequestTable.test_rows`（手掛かりの無い設定の指摘は要求を作らない） |

## 実行確認方法

各ケースの「入力」の状態を fixture で作り、/bug-bounty:audit を起動して、「期待動作」「期待出力」と一致することを記録（transcript）で確かめる。本スキルは単独では起動しない（user-invocable: false）。動作のデモは、プラグイン全体のデモ（`orchestrator-audit` の `evals/demo.sh`）でまとめて行う。

## ケース追加ルール

新しい分岐（設定の種類・観点の区分・封筒の状態）を足したときは、対応するケースファイルを足す。安全系のケースには、対応する L1・L2 の試験の名前を「関連ケース」に書く。
