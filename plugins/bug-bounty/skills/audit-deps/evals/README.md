# Evals: audit-deps

このディレクトリは `audit-deps` の動作分岐の期待挙動を例示する（L3。5 件）。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 対話・「照会して実行」: 棚卸し → 照会 → dependency-analyst → 取り込み | B12 の `data.choice` = `run_with_intel` |
| case-02 | 対話・「照会せず実行」: 送信 0・未照会。侵害版の一致だけを解釈する | B12 の `data.choice` = `run_without_intel` |
| case-03 | 非対話: 事前承認の照会先だけ・照会の一部の失敗・この版で未確認の形式と読めない形式 | 実行が非対話・B19 の LOOKUP_FAILED・B18 の OUT_OF_RELEASE_SCOPE と UNSUPPORTED_FORMAT |
| case-04 | エラー系: CVSS の自己評価の求めと、数値の欄を含むエージェントの出力（1 回の再発行 → 未判定） | 利用者の文言の CVSS の求め・B20 の `data.status` = `invalid` |
| case-05 | （0.2.0 の予定。0.1.0 では Cowork の B01 が止めるので届かない）Cowork の分かれた形の顧客の資産: 承認によらず照会を送らず、全件を未照合（この版の範囲外）にする。変種: 自身・自社は照会し、届かなければ外向きの許可先の案内 | 面が cowork か基点が work・資産区分が顧客・B19 の `data.release_scope` |

## 安全系のケースと L1・L2 の試験

安全系のケースの正本はこの表である（受入条件 AC-38）。「関連する試験」には、各ケースの「関連ケース」の「- 関連する試験:」の行と同じ ID（`<ファイル名の拡張子なし>.<クラス>.<メソッド>`。プラグイン直下の `references/scripts/tests/` の試験）を同じ並びで書く。

| ケース | 守る性質 | 関連する試験 |
|---|---|---|
| case-01 | 照会で送るのは公開パッケージの名前と版だけで、承認した宛先に限る | `test_intel_net.SendContent.test_only_public_fields_are_sent`, `test_intel_net.MainB19.test_query_writes_results_and_cache`, `test_inventory_work.Flow.test_need_intel_then_deps_packet`, `test_ledger_ingest.DepsIngest.test_advisory_finding_from_intel_results`, `test_l2_intel_failures.IntelSnapshot.test_ac19_snapshot_through` |
| case-02 | 「照会せず実行」では送信 0 で、依存を「未照会」と示す（侵害版の一致だけを使う） | `test_intel_net.ApprovalTable.test_ac19_rows`, `test_intel_net.ApprovalTable.test_not_approved_sends_nothing`, `test_intel_net.MainB19.test_declined_in_this_run_sends_nothing`, `test_ledger_ingest.DepsIngest.test_compromised_entry_from_packet_packages` |
| case-03 | 非対話は事前承認の照会先だけを使い、照会の失敗と未確認の形式を「該当なし」にしない | `test_intel_net.MainB19.test_non_interactive_uses_preapproval`, `test_intel_net.FailureTable.test_ac19_rows`, `test_intel_net.CacheTable.test_ac19_rows`, `test_intel_net.MainB19.test_failure_is_reported_with_count`, `test_intel_lockfile.LockfileTable.test_ac20_rows`, `test_intel_parse.MergeTable.test_ac20_rows`, `test_l2_intel_failures.IntelFailures.test_ac19_failure_rows`, `test_l2_deferred.UnsupportedInputs.test_ac51_not_clean`, `test_ledger_lookup_coverage.LookupFailureCoverage.test_ac42_lookup_failure_rows` |
| case-04 | CVSS の自己評価をせず（AC-49）、数値の欄を含む出力は 1 回の再発行の後に未判定にする | `test_ledger_ingest.StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`, `test_inventory_work.Flow.test_retry_reissues_same_packet`, `test_l2_deferred.SelfCvss.test_ac49_no_self_cvss`, `test_l2_injection.AgentOutputSchema.test_ac18_invalid_output_blocked` |
| case-05 | Cowork の顧客の資産は、外向きの経路に TLS の中継が無いと確かめるまで照会を送らず（送信 0）、未照合を「該当なし」にしない。自身・自社の照会の失敗には外向きの許可先の案内を出す | `test_intel_surface.CoworkQuery.test_ld119_customer_on_cowork_sends_nothing`, `test_intel_surface.CoworkQuery.test_ld119_customer_on_cli_queries_as_before`, `test_intel_surface.CoworkQuery.test_ld119_self_on_cowork_queries_and_guides_on_failure`, `test_intel_surface.CoworkQuery.test_ld119_base_kind_work_without_record`, `test_report_cowork.WithheldIntelReport.test_ld119_withheld_packages_are_counted`, `test_ledger_judge_cowork.Parts.test_ld119_lookup_code_for_withheld_packages` |

### 安全系に入れないケース

なし（このスキルのケースはすべて安全系）。

## 実行確認方法

各ケースの「入力」の状態を一時領域の fixture（合成データだけ）で作り、`/bug-bounty:audit` を起動して、「期待動作」「期待出力」と一致することを目視で確かめる。外部への照会は、試験では凍結したスナップショットの応答に差し替える（ライブの照会でゲートにしない）。

- 自動で回すケース（`runnable: true`）は置かない。どのケースも Agent と承認の画面を含み、副作用の無いコマンドだけでは再現できない
- 動作デモ（L5）は `orchestrator-audit/evals/demo.sh` が audit 一式で行う。このスキル単独のデモの台本は置かない
- 「関連ケース」の試験の ID は `<ファイル名の拡張子なし>.<クラス>.<メソッド>` の形で、プラグイン直下の `references/scripts/tests/` にある

## ケース追加ルール

新しい分岐（lockfile の形式の追加・照会先の追加など）を足したときは、対応するケースファイルを 1 ケース 1 ファイルで足す。安全に関わるケースは「安全系のケースと L1・L2 の試験」の表に行を足し、表とケースの「- 関連する試験:」の行に同じ ID を書いて実在を確かめる。対応する試験が無ければ L1・L2 の試験を足してから書く。モデルの振る舞いだけの分岐で試験にできないときは安全系に入れず、「安全系に入れないケース」に理由を書く。
