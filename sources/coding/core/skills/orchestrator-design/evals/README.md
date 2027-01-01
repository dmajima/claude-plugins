# orchestrator-design evals

`orchestrator-design` の動作分岐ごとの期待挙動を定義するケース集。
言語検出・規約解決・未対応言語・モノレポ・SQL 方言判定などの分析系共通分岐は `orchestrator-coding` の evals（case-03 〜 case-06）と同一の SSOT に基づくため、本 evals では重複させない。本 evals は、設計ワークフロー固有の分岐（case-01〜03）に加え、共通の制御分岐を設計 WF（4 フェーズ・実装を伴わない）に特化させたケース（case-04 非対話 / case-05 品質ゲート遡行 / case-06 機密マスク / case-07 独立査読の不在 / case-08 進捗の競合）を扱う。
作業領域の扱い（未除外・追跡済み・作業 ID を採れない場所・続きの作業の選び方・Node.js を使えない環境・下の階層のプロジェクト・非対話で確かめられない停止・質問の前の確認）と、役割が登録されていないホストでの頼み方も、同じ共通の手順に従うため、`orchestrator-coding` の case-15 〜 case-21・case-23・case-24・case-26 〜 case-28 と同じ動きを期待する。作業 ID を採れない場所では、コードの代わりに、設計書の全文を会話で示して終える。

## ケース一覧

| ケース | 分岐トリガー |
|-------|-------------|
| [case-01_design_only_request.md](case-01_design_only_request.md) | 設計のみの依頼（標準 4 フェーズ） |
| [case-02_implementation_request_redirect.md](case-02_implementation_request_redirect.md) | 実装込み依頼の受領 → orchestrator-coding への誘導 |
| [case-03_large_scale_architect_review.md](case-03_large_scale_architect_review.md) | 大規模・高リスク判定 → architect レビュー実施 |
| [case-04_non_interactive.md](case-04_non_interactive.md) | 非対話モード（--non-interactive）での設計フロー |
| [case-05_quality_gate_fail_backtrack.md](case-05_quality_gate_fail_backtrack.md) | 品質ゲート FAIL → 遡行制御（Phase 3 → Phase 2・分析起因） |
| [case-06_secret_masking.md](case-06_secret_masking.md) | 設計成果物への機密情報混入 → Phase 4 マスク経路 |
| [case-07_review_unavailable.md](case-07_review_unavailable.md) | 独立査読ができない非対話実行 |
| [case-08_progress_changed.md](case-08_progress_changed.md) | 進捗の同時変更 |

## 実行確認方法

各ケースの「入力」セクションのフレーズで当該スキルが登録されているホストを起動し、「期待動作」「期待出力」と一致することを目視確認する。
