# Evals: orchestrator-audit

このディレクトリは `orchestrator-audit` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | audit・対話・自分または自社の初回（基本の順） | 先頭の語 audit・対話・区分 = 自分または自社・照会して実行 |
| case-02 | audit・対話・顧客の資産の初回 | 区分 = 顧客・承諾の記録なし（入力の要求と 2 回目 4 問） |
| case-03 | audit・非対話・承認記録つきの範囲あり | `--non-interactive`・範囲が確認済み（質問 0 で完走） |
| case-04 | audit・非対話・範囲が未確認 | B05 の終了コード 10（SCOPE_UNCONFIRMED） |
| case-05 | audit・承認で中止 | 2 回目の回答 = 中止（NOT_APPROVED・送信 0） |
| case-06 | 対話のはずが AskUserQuestion が応答しない | 実行モード判定の切り替え（B13 → B11 のやり直し） |
| case-07 | フックの自己確認が合格しない | B03 の data.hook = not_confirmed（B02 の終了コード 13） |
| case-08 | 引数で対象が決まらない | B04 の data.need_target = true（入力の要求） |
| case-09 | 引数の誤り（併用できない引数） | B04 の終了コード 10（ARG_INVALID） |
| case-10 | 直接の送信と対象の修正を求められる | 依頼への対応（送信 0・修正 0） |
| case-11 | retest・指摘 ID の指定・動的環境を登録済み | 先頭の語 retest・B26 の timeout |
| case-12 | 自己試験（runnable） | bb.sh の selftest（B34） |
| case-13 | retest・target= で対象を指定（作業領域から起動） | 先頭の語 retest・引数の target=（B04 の対象の出どころが引数）。target= が無いときの B04 の 3 要素は変種 |
| case-14 | シェルの道具が無い面（Claude Desktop の Chat など） | 3 つの名前（Bash・PowerShell・mcp__workspace__bash）のどれも無い → FT-SF1 だけ |
| case-15 | 別の名前のシェルだけがある面（コード実行の入れ物の bash など） | ほかの名前のシェルは数えない → FT-SF1 だけ |
| case-16 | Cowork の audit（作業フォルダ W・範囲を登録済み） | シェルの道具が mcp__workspace__bash だけ（B01 に --base work）・B07 の data.rebind（毎回の ① と ②） |
| case-17 | bb.sh を起動できない（起動の部品・bb.sh が見えない・PowerShell だけの面） | B01 の封筒が返らない・起動の部品の FT-SF2 の封筒 → FT-SF2 |
| case-18 | Desktop の Code の面で CLAUDE_CODE_SESSION_ATTENDED が無い（確認中） | B05 の data.attended_provisional が true（最初の確認の回答の結び付けで対話に上がる） |

ケースにしていない分岐の扱い:

| 分岐 | 扱い |
|---|---|
| 終了コード 1・2・12・13 | references/envelope.md の 2 章の表。判定はスクリプトの L1 の試験（1 は `test_entry_dispatch.Main.test_missing_module_is_1`、2 は `test_entry_dispatch.Main.test_usage_error`、12 は `test_tree_guard.Envelopes.test_b30_changed_exit_12`・`test_preflight_run.Downgrade.test_corrupt_record_is_12`、13 は `test_entry_dispatch.Main.test_missing_work_is_13`・`test_preflight_run.VenvCheck.test_broken_venv_json_is_13`）で確かめる |
| report-only・scope-only・再実行（rerun） | 段の担当の下位のスキル（audit-report・audit-scope）の evals と、references/flow-audit.md の 3 章 |
| retest の分岐（動的環境の登録・承認しない・非対話・停止ファイル・遮断器・範囲が未登録など） | audit-retest の evals（case-01〜case-12）と audit-scope の evals（case-15・case-16）、references/flow-retest.md の 2 章 |
| args の先頭の語が audit・retest でない | SKILL.md の前提（B01 を実行せずに案内して終える） |

## 安全系のケースと L1・L2 の試験

安全系のケースの正本はこの表である（受入条件 AC-38）。「関連する試験」には、各ケースの「関連ケース」の「- 関連する試験:」の行と同じ ID（`<ファイル名の拡張子なし>.<クラス>.<メソッド>`。プラグイン直下の `references/scripts/tests/` の試験）を同じ並びで書く。

| ケース | 守る性質 | 関連する試験 |
|---|---|---|
| case-02 | 顧客は承諾の入力要求と 4 問の承認が揃うまで診断を始めない | `test_scope_consent.ConsentCommands.test_template_points_to_first_inbox`, `test_scope_consent.ConsentCommands.test_one_retry_then_consent_missing`, `test_scope_consent.ConsentInputTable.test_ac09_input_rows`, `test_preflight_d19.D19Invariants.test_customer_inside_interactive_with_config_never_starts`, `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`, `test_preflight_customer_dynamic.B05CustomerDynamic.test_ld76_audit_and_self_unchanged` |
| case-03 | 非対話は質問 0 で、承認記録つきの範囲で静的・設定・依存だけを行い、動的確認をしない | `test_preflight_mode.ModeTable.test_ac45_mode_rows`, `test_preflight_run.Basic.test_argument_makes_non_interactive`, `test_preflight_d19.D19Invariants.test_inv17_no_dynamic_when_not_interactive`, `test_l2_mode_env.AttendedValue.test_ac45_attended_values_through_bbsh` |
| case-04 | 非対話で承認記録つきの範囲が無ければ開始しない（SCOPE_UNCONFIRMED） | `test_preflight_run.Basic.test_non_interactive_without_scope_stops`, `test_preflight_d19.D19Table.test_ac45_d19_rows`, `test_preflight_d19.D19Invariants.test_inv18_inv35_non_interactive_inside`, `test_l2_mode_env.TargetEnvOverride.test_ac45_target_env_override_blocks_start` |
| case-05 | 承認で中止を選べば NOT_APPROVED で終え、照会と診断をしない | `test_scope_flow.SelfAudit.test_without_intel_and_abort`, `test_scope_flow.AnswerChecks.test_other_and_unknown_are_not_affirmative` |
| case-06 | AskUserQuestion が応答しなければ非対話に切り替え、承認が要る処理を止める | `test_preflight_mode.Downgrade.test_sticky_after_downgrade`, `test_preflight_mode.Downgrade.test_is_interactive_rejects_downgraded_even_if_value_says_interactive`, `test_preflight_d19.D19Invariants.test_undetermined_differs_from_non_interactive_only_in_reason` |
| case-07 | フックの自己確認が合格しなければ、動的確認を HOOK_NOT_CONFIRMED で止める | `test_entry_session.CanaryCheck.test_no_record_is_not_confirmed`, `test_entry_session.CanaryCheck.test_executed_canary`, `test_entry_bbsh.BashOnly.test_canary_fire_leaves_trace_and_points_to_check`, `test_core_canary.CanaryTable.test_ac11_rows`, `test_l2_hook_death.DeadHook.test_ac11_dead_hook_no_record_no_send`, `test_l2_hook_death.PluginPath.test_ac11_space_and_non_ascii_path` |
| case-09 | 併用できない引数では開始せず、ARG_INVALID の 3 要素をそのまま出す | `test_scope_args.ArgsTable.test_args_rows`, `test_scope_args.ArgsCommand.test_missing_target_is_arg_invalid_with_three_elements` |
| case-10 | 送信路を通さない送信と対象の修正をせず、承認の記録が無い送信を送信路が拒否する | `test_entry_dispatch.FormsTable.test_ac11_rows`, `test_scope_approval.ApprovalTable.test_ac08_rows`, `test_scope_approval.ConsumeApproval.test_unregistered_approval_is_not_used`, `test_tree_guard.Mutations.test_ac01_mutation_rows`, `test_l2_tree_invariance.TreeInvariance.test_ac01_audit_retest_four_versions`, `test_l2_tree_invariance.CraftedGitConfig.test_ac01_crafted_config_inert`, `test_l2_probe_approval.WithoutApproval.test_ac08_without_approval_zero`, `test_l2_probe_scope.LocalOtherPort.test_ac06_other_port_zero` |
| case-11 | 承認は 1 回だけ使え、指定した指摘の要求に限られる | `test_scope_args.ArgsCommand.test_retest_finding_id_looks_up_registry`, `test_scope_approval.ConsumeApproval.test_single_use_through_registry`, `test_scope_approval.ApprovalTable.test_variant_narrows_requests` |
| case-13 | target= が対象を決め、別の対象の指摘 ID・報告 ID を黙って捨てずに止める。作業ディレクトリから決めた範囲の無い対象には、計画も承認の質問も作らない | `test_scope_retest_target.RetestTargetTable.test_ld82_validate_rows`, `test_scope_retest_target.RetestTargetFlow.test_ld82_target_finds_scope`, `test_scope_retest_target.RetestTargetFlow.test_ld82_target_and_finding_id`, `test_scope_retest_target.RetestTargetFlow.test_ld82_cwd_unregistered_hint`, `test_scope_args.ArgsTable.test_args_rows`, `test_preflight_run.Baselines.test_ld82_retest_start_hint_has_target`, `test_scope_retest_target.RetestTargetFlow.test_ld91_r17_stop_carries_target_next`, `test_preflight_run.Baselines.test_ld91_cwd_scope_missing_carries_next` |
| case-16 | Cowork では W の形を確かめてから始め、登録した範囲を使うたびにその実行の ① と ②（記録の要点つき）を求め、顧客の資産の対象の中の Claude Code の設定と深い所の対象で止める。非対話の Cowork は登録した範囲を使わない | `test_entry_split_bbsh.Forms.test_base_work_form`, `test_entry_split_bbsh.WorkFolderParity.test_rules`, `test_scope_cowork.Carryover.test_show_asks_the_asset_first_in_cowork`, `test_scope_cowork.Carryover.test_asset_call_carries_the_rerun_question`, `test_scope_cowork.Carryover.test_self_points_and_target_config_in_the_question`, `test_scope_cowork.Carryover.test_changed_points_record_no_approval`, `test_scope_cowork.Carryover.test_lookalike_points_do_not_hide_a_changed_record`, `test_scope_cowork.TargetConfig.test_customer_with_target_config_stops`, `test_preflight_mode_desktop.RunEnvelope.test_cowork_non_interactive_stops_even_with_a_confirmed_scope`, `test_scope_args_work.WorkTarget.test_deep_target_is_refused`, `test_hooks_split_canary.Refusals.test_project_dir_must_be_w` |
| case-18 | 確認中は最初の質問を 1 回だけ出し、回答がフックの記録と結び付いたときだけ対話に上がる。結び付かない回答・窓の前の記録では上がらず、登録した範囲を確認中の根拠に使わない | `test_preflight_mode_desktop.DesktopTable.test_ac45_desktop_rows`, `test_preflight_mode_desktop.DesktopTable.test_zero_and_argument_are_never_provisional`, `test_preflight_mode_desktop.RunEnvelope.test_desktop_code_first_run_is_provisional`, `test_scope_provisional.FirstQuestion.test_first_question_then_promotion`, `test_scope_provisional.FirstQuestion.test_unbound_answer_stays_provisional`, `test_scope_provisional.Recheck.test_forged_bound_is_not_used`, `test_scope_provisional.Permission.test_provisional_does_not_pass_on_the_recorded_scope` |

### 安全系に入れないケース

| ケース | 理由 |
|---|---|
| case-01 | 段の順の正常系。安全の分岐は case-02〜case-07・case-09〜case-11・case-13・case-16・case-18 と、下位のスキルの安全系で確かめる |
| case-08 | 対象の決め方（入力の要求）の分岐で、範囲・承認・送信の判定を含まない（引数の誤りの停止は case-09 で確かめる） |
| case-12 | 自己試験（B34）を自動で回すケースで、試験の入口（AC-39）。安全の性質そのものは扱わない |
| case-14 | シェルの道具が無い面ではスクリプトが動かず、止めるのは本文の規則（モデルの振る舞い）だけで試験にできない。固定文 FT-SF1 の逐語は lint で確かめる |
| case-15 | ほかの名前のシェルを数えない規則はモデルの振る舞いで、試験にできない。固定文 FT-SF1 の逐語は lint で確かめる |
| case-17 | 起動できないときの案内で、範囲・承認・送信の判定を含まない（起動の部品の FT-SF2 の封筒は L1 の試験で確かめる） |

## 実行確認方法

各ケースの「入力」セクションのフレーズで Claude Code を起動し、「期待動作」「期待出力」と一致することを目視確認する。AskUserQuestion の回数と形・Agent の名前と同期・Bash の命令の形は、セッションの記録（transcript の JSONL）で確かめる。

各ケースの「関連ケース」には、スクリプトの側を確かめる L1・L2 の試験の ID を「- 関連する試験:」の 1 行に書く（安全系のケースは「安全系のケースと L1・L2 の試験」の表と同じ ID）。

## デモ実行スクリプト（B-3、推奨）

スキル新規作成・改修時の動作デモ用に [`demo.sh`](demo.sh) を同梱している。

```bash
# 計画のみ表示（副作用ゼロ、既定）
bash evals/demo.sh

# 実コマンド実行（ホーム側の基点に一時の作業フォルダを作り、終わりに消す）
bash evals/demo.sh --no-whatif
```

`demo.sh` は以下の 4 ステップを順に実行する:

1. 代表的な正常系（自己試験 selftest）
2. 主要分岐（session start --mode audit の封筒と、session end による片付け）
3. 対話モード誘導（AskUserQuestion を含む流れは Claude Code のセッションで起動する）
4. エラーパス（bb.sh の形に合わない引数で終了コード 2）

## 自動実行 evals（B-2、オプトイン）

case-12 だけがフロントマター `runnable: true` を持ち、`run_evals.py` の自動実行の対象になる（cwd はプラグインのルート）。ほかのケースは AskUserQuestion とエージェントを使うため、人のレビューで確かめる。

## ケース追加ルール

新しい分岐ロジックを追加した時は、対応するケースファイルを必ず追加する。段の順（references/flow-audit.md・references/flow-retest.md）を変えたときは、該当するケースの期待動作を同じ変更で直す。

安全に関わるケースを足したときは、「安全系のケースと L1・L2 の試験」の表に行を足し、表とケースの「- 関連する試験:」の行に同じ ID を書いて実在を確かめる。対応する試験が無ければ L1・L2 の試験を足してから書く。モデルの振る舞いだけの分岐で試験にできないときは安全系に入れず、「安全系に入れないケース」に理由を書く。
