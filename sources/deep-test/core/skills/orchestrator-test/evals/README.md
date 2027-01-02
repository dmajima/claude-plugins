# test（オーケストレータ）evals

本ディレクトリは `orchestrator-test` オーケストレータスキルの **AI の動作分岐検証ケース集**。
1 ケース 1 ファイルで、スキルの規範（SKILL.md / references/ / プラグイン共通 references/）に基づく分岐ごとに期待動作を定義する。

## ケース一覧

| case | ファイル名 | 検証する分岐 | モード |
|------|-----------|------------|-------|
| 01 | case-01_full_flow.md | フルフロー正常系（全フェーズ委譲・全ゲート通過・実績記録・報告） | フル・対話 |
| 02 | case-02_retest_ng_only.md | 再テスト ng-only（select 抽出・対象判定マトリクス・回帰非代替注記・実績マージ） | 再テスト・対話 |
| 03 | case-03_mcp_gate_handoff_resume.md | MCP 未ロード → 再起動ハンドオフ停止 → 再起動後 resume で途中復帰 | フル → resume |
| 04 | case-04_design_review_revision_loop.md | 設計レビュー NEEDS REVISION → design 修正ループ（2 回目 PASS で収束する主系） | フル・対話 |
| 05 | case-05_non_interactive_defaults.md | 非対話モードの既定値動作（今回の実行許可を照合・Markdown・manual-assist skipped・slug 1 件自動採用） | フル・非対話 |
| 06 | case-06_record_validation_missing_defect.md | fail 記録の一次バリデーション欠落（exit 2）→ 追加取得指示 → 再 record（exit 3 / 64 との区別を含む） | フル（Phase 5） |
| 07 | case-07_design_only.md | design-only モード（Phase 0→2→3・設計レビューゲートまで・run へ進まない） | 部分・対話 |
| 08 | case-08_run_only.md | run-only モード（levels 指定あり・select full を指定レベルで絞り込み・Phase 5 で完了） | 部分 |
| 09 | case-09_report_only.md | report-only モード（Phase 0→7・run なし・既存実績から報告書再生成） | 部分 |
| 10 | case-10_retest_full.md | 再テスト full（対象判定マトリクス・na / deprecated 除外） | 再テスト |
| 11 | case-11_human_approval_declined.md | 人間承認ゲートで「中断する」選択 → scope・実績未変更で中断（start-run 未実行・再開手段案内） | フル・対話 |
| 12 | case-12_production_destructive_excluded.md | 環境安全（本番相当 URL は既定禁止・破壊的操作ケースの承認ゲート提示 / 例外時 scope 除外） | フル・対話 |
| 13 | case-13_results_review_needs_revision.md | 結果レビュー NEEDS REVISION → ids 再実行による遡行（append-only・上限 3 回） | フル（Phase 6） |
| 14 | case-14_resume_no_interrupted_run.md | resume 起動で中断 run なし → approved ケースあり時は run-only 相当を提案（cases 不在はフル案内） | resume・対話 |
| 15 | case-15_interactive_multiple_slug_selection.md | 対話で既存 target-slug 複数 → 質問機能または会話で一覧 +「新規作成」を提示 | フル・対話 |
| 16 | case-16_design_review_loop_exceeded.md | 設計レビュー修正ループの上限 3 回超過 → 対話 3 択（続行 / 中断 / 指摘許容）と選択別の帰結 | フル・対話 |
| 17 | case-17_non_interactive_multiple_slug_error.md | 非対話で既存 target-slug 複数 → 自動選択せずエラー中断（明示指定を案内） | フル・非対話 |
| 18 | case-18_approved_case_gate_draft_mixed.md | 承認済みケースゲート（select 結果に draft 混入 → test-review 設計文脈を先行 → approved 後に Phase 4 復帰） | 再テスト / run-only |
| 19 | case-19_run_only_levels_unspecified.md | run-only で levels= 未指定（対象レベルを憶測補完せず確認 / 非対話はエラー中断。case-08 の対） | 部分 |
| 20 | case-20_report_only_no_results.md | report-only で実績 0 件 → 報告書を生成せず生成不可案内（case-09 の対） | 部分 |
| 21 | case-21_retest_ids.md | 再テスト ids（指定 ID のみ・na 警告・deprecated 除外。case-10 の対） | 再テスト |
| 22 | case-22_setup_partial_received.md | Phase 1 で test-setup が PARTIAL を返す（対話）→ 停止せず続行しユーザーへ提示・利用不可項目の影響を実行フェーズへ引き継ぐ | フル・対話 |
| 23 | case-23_phase7_validate_violation_supplement_rerun.md | Phase 7 最終 validate で記録欠落を検出。確定済みは停止、中断中は許可確認後に resume | フル（Phase 7） |
| 24 | case-24_setup_partial_received_non_interactive.md | Phase 1 で test-setup が PARTIAL を返す（非対話）→ 提示せず自動続行・skipped 見込みを記録（case-22 の対） | フル・非対話 |
| 25 | case-25_environment_lifecycle_full_flow.md | 環境統合フルフロー（Phase 1.7 provision → design 移行・全ゲート通過後の up〔Phase 5 手順 0〕→ start-run・Phase 6 PASS 後の down） | フル・対話 |
| 26 | case-26_environment_keep_on_needs_revision.md | 結果レビュー NEEDS REVISION 時の環境維持（down せず ids 再実行に備える・再実行 PASS 後に down） | フル（Phase 6） |
| 27 | case-27_resume_environment_recheck.md | resume 時の環境再確認（ps + health 再確認 → healthy 再利用〔再 up 不要〕/ unhealthy down → up） | resume |
| 28 | case-28_manual_count_in_approval_gate.md | 人間承認ゲートで手動実施ケース件数を提示（select 出力 details.automation の機械集計・manual-assist / exploratory 内訳付き） | フル・対話 |
| 29 | case-29_non_interactive_manual_sheet_fallback.md | 非対話の手動系ケース縮退（Phase 5 手順 0.5 の手順書一括生成 → manual-sheet= 付与 → skipped reason にパス転記・生成失敗はフェイルオープン） | フル・非対話 |
| 30 | case-30_environment_yaml_parse_check.md | Phase 1.7 provision 受領後の environment.yaml parse 検証（venv Python safe_load・失敗は再委譲 1 回 → 環境なし縮退・venv 不在は目視縮退・フローを止めない） | フル（対話 / 非対話共通） |
| 31 | case-31_two_runs.md | 古い中断実行を指定して再開（進捗と実績の識別子が一致する A の未記録分だけを再開し、B は中断のまま。新規 run の作成なし） | resume |
| 32 | case-32_cannot_number_task.md | 作業 ID を採番できない場所（Git の外・コミットなし・detached HEAD・Node.js が無い）→ 手で作らず、理由を伝えて停止 | フル（対話 / 非対話共通） |
| 33 | case-33_not_ignored_continue.md | 作業フォルダが未除外 → 1 回だけ確かめ、断られても続ける（非対話は尋ねない） | フル（対話 / 非対話） |
| 34 | case-34_progress_conflict_after_start_run.md | run の採番の直後に進捗の更新が競合 → 新規採番せず、同じ run_id を照合して残す | run-only（Phase 5） |
| 35 | case-35_private_evidence_refused.md | 中間結果の証跡に、パスワードやログイン状態が入り得る物がある（`record` が exit 2）→ 直接書かず、替えを取らせて記録する | フル（Phase 5） |

## ケースファイルの構成

各ケースファイルは以下のセクションで構成する。

| セクション | 内容 |
|-----------|------|
| 入力 | ユーザー発話（またはコマンド）・前提状態（環境・既存データ） |
| 分岐の根拠 | SKILL.md / references のどの規範に基づく分岐か（ファイル名・章を明記） |
| 期待動作 | 検証可能な期待動作の箇条書き（呼ばれるスキル・スクリプト・ゲート判定・出力） |
| 期待出力 | 生成ファイル / 標準出力（要約）/ 終了状態の表（SKILL.md「引き渡し」フォーマットへの参照でよい） |
| 関連ケース | 対になる分岐・前提となるケースへの参照 |

## 分岐網羅の考え方

本スキルは制御専任のため、evals の軸は「モード判定 × ゲート判定 × スクリプト連携 × 安全系」で構成する。

- モード軸: フル（case-01）/ 再テスト ng-only（case-02）/ resume（case-03・14）/ 非対話（case-05・17）/ design-only（case-07）/ run-only（case-08、levels 未指定は case-19）/ report-only（case-09、実績 0 件は case-20）/ 再テスト full（case-10）/ 再テスト ids（case-21）
- ゲート軸: 4 ゲート通過（case-01）/ 承認済みケースゲート draft 混入（case-18）/ MCP ゲート停止（case-03）/ 設計レビューゲート遡行（case-04・16）/ 今回の実行許可を照合（case-05）/ 人間承認否認（case-11）/ 結果レビュー遡行（case-13）
- スクリプト軸: init〜summary の正常系（case-01・02）/ record exit 2 の一次バリデーションと exit 3 / 64 の区別（case-06）/ validate の最終バリデーション違反（scope 突合の記録欠落）による停止と中断中の復帰の区別（case-23）/ select の対象判定マトリクス（case-02・10・21・13）
- 作業フォルダの軸: 採番できない場所での停止（case-32）/ 未除外で続ける（case-33）/ 進捗の更新の競合（case-34）
- 安全系・解決系の軸: 環境安全（本番既定禁止・破壊的操作。case-12）/ target-slug 解決の対話・非対話対（case-15・17）
- setup 受領軸: Phase 1 の setup 検出結果の受領（新規 MCP 登録・未ロードは再起動ハンドオフ停止＝case-03 / PARTIAL は停止せず続行〔対話＝case-22 / 非対話＝case-24〕）
- 環境軸: Phase 1.7 の provision 委譲 → design 移行・up（Phase 5 手順 0）・down（Phase 6 PASS 後）のライフサイクル統合（case-25）/ NEEDS REVISION 時の維持（case-26）/ resume 時の ps + health 再確認による再利用・作り直し（case-27）。環境派生の実務・縮退（applicability・skipped / blocked 材料）は test-environment の evals が担い、本 evals はオーケストレータ側の委譲タイミングと判定のみを扱う
- 手動 / 探索の軸: 手動系ケース（`automation: manual-assist` / `exploratory`）に対するオーケストレータ側の責務のみを扱う（承認ゲートの件数提示 = case-28 / 非対話の手順書一括生成と manual-sheet= 引き渡し = case-29）。ケース処理の実務（提示 3 要素・聴取・セッション実施）は各実行スキルの evals が担う

各分岐は「主分岐 1 ケース 1 ファイル」を原則とし、対の分岐（run-only の levels 未指定＝case-19、report-only の実績 0 件＝case-20、再テスト full と ids＝case-10 / 21、setup PARTIAL 受領の対話 / 非対話＝case-22 / 24）は独立ファイルに分割して相互に「関連ケース」でリンクする。

テストの実務的な挙動（Playwright 操作・レビュー観点・報告書体裁）は各 worker スキルの evals が担い、本 evals では扱わない。
