# orchestrator-coding スキル evals

`orchestrator-coding` スキルの動作分岐ごとの期待挙動を定義するケース集。
各ケースは仕様書として機能する（対話型ワークフローのため自動実行フロントマターは付与しない）。

## ケース一覧

| ケース | 分岐トリガー |
|-------|-------------|
| [case-01_standard_full_workflow.md](case-01_standard_full_workflow.md) | 標準モード・全 6 フェーズ実施 |
| [case-02_quick_mode.md](case-02_quick_mode.md) | 小規模修正 → クイックモード判定 |
| [case-03_project_conventions_override.md](case-03_project_conventions_override.md) | プロジェクト独自規約がデファクトより優先 |
| [case-04_unsupported_language.md](case-04_unsupported_language.md) | 言語スキル未収録言語の検出 |
| [case-05_monorepo_multi_language.md](case-05_monorepo_multi_language.md) | 複数言語モノレポでの言語スキル併用 |
| [case-06_sql_dialect_unknown.md](case-06_sql_dialect_unknown.md) | SQL 方言判定不能時の確認 |
| [case-07_non_interactive.md](case-07_non_interactive.md) | 非対話モード（--non-interactive） |
| [case-08_quality_gate_fail_backtrack.md](case-08_quality_gate_fail_backtrack.md) | 品質ゲート FAIL → 遡行制御（Phase 5 → Phase 3 設計起因） |
| [case-09_architect_design_review.md](case-09_architect_design_review.md) | 大規模判定 → architect 設計レビュー → Phase 5 設計 × 実装指摘の競合裁定 |
| [case-10_backtrack_phase5_to_phase4.md](case-10_backtrack_phase5_to_phase4.md) | 実装バグ起因の High → Phase 4 遡行（遡行テーブル主経路） |
| [case-11_backtrack_early_phases.md](case-11_backtrack_early_phases.md) | 前段フェーズの遡行共通挙動（Phase 2 → Phase 1 主／Phase 3→2・4→3・6→該当） |
| [case-12_secret_masking.md](case-12_secret_masking.md) | 成果物への機密情報混入 → Phase 6 マスク経路 |
| [case-13_review_unavailable.md](case-13_review_unavailable.md) | 独立査読ができない非対話実行 |
| [case-14_progress_changed.md](case-14_progress_changed.md) | 進捗の同時変更 |
| [case-15_workspace_not_ignored.md](case-15_workspace_not_ignored.md) | 作業領域が除外の設定に入っていない（対話） |
| [case-16_workspace_not_ignored_non_interactive.md](case-16_workspace_not_ignored_non_interactive.md) | 作業領域が除外の設定に入っていない（非対話） |
| [case-17_workspace_tracked.md](case-17_workspace_tracked.md) | 作業領域に追跡済みのファイルがある |
| [case-18_outside_git.md](case-18_outside_git.md) | 作業 ID を採れない場所（Git の外、コミット無し、detached HEAD） |
| [case-19_unregistered_roles.md](case-19_unregistered_roles.md) | 役割が担当として登録されていないホスト |
| [case-20_resume_candidates.md](case-20_resume_candidates.md) | 続きの作業を 1 つに決められない（対話） |
| [case-21_resume_non_interactive.md](case-21_resume_non_interactive.md) | 続きの作業を 1 つに決められない（非対話） |
| [case-22_resume_design_only.md](case-22_resume_design_only.md) | 設計だけを済ませた作業の続き（ブランチ方針が「未確認」） |
| [case-23_node_missing.md](case-23_node_missing.md) | Node.js 24 以上を使えない環境 |
| [case-24_subproject.md](case-24_subproject.md) | リポジトリの下の階層にあるプロジェクト |
| [case-25_resume_recorded_default_branch.md](case-25_resume_recorded_default_branch.md) | ブランチ方針の記録があるが、デフォルトブランチの上にいる |
| [case-26_non_interactive_branch_mismatch.md](case-26_non_interactive_branch_mismatch.md) | 非対話の再開で、進捗のブランチが今と違う |
| [case-27_no_task_given.md](case-27_no_task_given.md) | 内容を示さずに起動された |
| [case-28_resume_without_id.md](case-28_resume_without_id.md) | 作業 ID を採れない状態での再開 |

## 実行確認方法

各ケースの「入力」セクションのフレーズで当該スキルが登録されているホストを起動し、「期待動作」「期待出力」と一致することを目視確認する。
