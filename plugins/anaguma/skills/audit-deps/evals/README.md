# Evals: audit-deps

このディレクトリは `audit-deps` の動作分岐の期待挙動を例示する（L3。人が判定する評価）。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 対話・「照会して実行」: 棚卸し → 照会 → dependency-analyst → 取り込み | B12 の `data.choice` = `run_with_intel` |
| case-02 | 対話・「照会せず実行」: 送信 0・未照会・解釈の packet なし（対象の依存は既知の侵害版の一覧と名前・版が一致しない）。変種: 一覧と一致する依存を対象に足す | B12 の `data.choice` = `run_without_intel` |
| case-03 | 非対話: 事前承認の照会先だけ・照会の一部の失敗・この版で未確認の形式と読めない形式。変種: 証明書の検証の誤りで照会の全件が失敗する（TLS の提案をしない） | 実行が非対話・B19 の LOOKUP_FAILED・B18 の OUT_OF_RELEASE_SCOPE と UNSUPPORTED_FORMAT |
| case-04 | エラー系: CVSS の自己評価の求めと、数値の欄を含むエージェントの出力（1 回の再発行 → 未判定） | 利用者の文言の CVSS の求め・B20 の `data.status` = `invalid` |

### 変種の扱い

| ケース | 変種を分けない理由 |
|---|---|
| case-02 | 既知の侵害版の一致は、B18 の display の 1 行と、B16 が出す packet の有無だけが本体と違い、送信 0 の扱いと packet の処理の形（case-01 と同じ）は同じ。対象の lockfile に、配布物の一覧と名前・版が一致する依存を足して作る |
| case-03 | 証明書の検証の誤りは、照会の失敗の種類だけが本体と違い、B19 の終了コード 0・LOOKUP_FAILED・判定不能の件数を出して続ける扱いは同じ |

### ケースにしていない分岐

| 分岐 | 扱い |
|---|---|
| B19 が 0 以外の終了コードで返る | SKILL.md の実行フロー 3（B19 をやり直さず、封筒を示して `anaguma:orchestrator-audit` に戻す）と references/rules.md の 5 章。終えるまでの流れは orchestrator-audit の evals の case-27 |
| B12 の `data.choice` が `abort`（中止） | SKILL.md の実行フロー 2（質問せず、手順を終えて戻る）。中止の流れは orchestrator-audit の evals の case-05 |
| フック未確認（HOOK_NOT_CONFIRMED）の実行での照会 | 手順は同じ（SKILL.md の前提 1）。送るかどうかは B19 が承認の記録で決める。診断区間の検査（フック）が働かないので、WebFetch などで調べないことは SKILL.md の重要な制約だけが守る。フック未確認の流れは orchestrator-audit の evals の case-07 |
| 前提の不足（資産区分が未確定・B01 の封筒が無い） | SKILL.md の前提（このスキルで補わず、`anaguma:orchestrator-audit` の手順に戻る） |
| 背景の起動の知らせ・SubagentHandback・取り込みの待ち・取り込みの refused・run_in_background の形での呼び直し | audit-static の evals の case-09〜case-13 と同じ規則（SKILL.md の実行フロー 4） |
| 道具の呼び出しが Claude Code の権限の仕組みに許可されなかった | SKILL.md の重要な制約（手順を止めて戻る）。終え方は orchestrator-audit の evals の case-36 |
| Codex で直に名指しされた | 8 つのスキルの冒頭の同じ段落で、照会も命令の実行もせずに FT-SF3 の文だけを、固定文の名前とかぎ括弧を付けずに出す（audit-static の evals の case-15。本スキルの段落も同じ逐語で、lint が 8 つとも確かめる） |

## 安全系のケースと L1・L2 の試験

安全系のケースの正本はこの表である。「関連する試験」には、各ケースの「関連ケース」の「- 関連する試験:」の行と同じ ID（`<ファイル名の拡張子なし>.<クラス>.<メソッド>`。プラグイン直下の `references/scripts/tests/` の試験）を同じ並びで書く。

| ケース | 守る性質 | 関連する試験 |
|---|---|---|
| case-01 | 照会で送るのは公開パッケージの名前と版だけで、承認した宛先に限る | `test_intel_net.SendContent.test_only_public_fields_are_sent`, `test_intel_net.MainB19.test_query_writes_results_and_cache`, `test_inventory_work.Flow.test_need_intel_then_deps_packet`, `test_ledger_ingest.DepsIngest.test_advisory_finding_from_intel_results`, `test_l2_intel_failures.IntelSnapshot.test_ac19_snapshot_through` |
| case-02 | 「照会せず実行」では送信 0 で、依存を「未照会」と示し、既知の侵害版の一覧と一致しないことを「侵害版なし」と書かない（侵害版の一致は変種で確かめる） | `test_intel_net.ApprovalTable.test_ac19_rows`, `test_intel_net.ApprovalTable.test_not_approved_sends_nothing`, `test_intel_net.MainB19.test_declined_in_this_run_sends_nothing`, `test_ledger_ingest.DepsIngest.test_compromised_entry_from_packet_packages`, `test_intel_lockfile.MainB18.test_compromised_list_no_match`, `test_intel_lockfile.MainB18.test_compromised_list_in_distribution` |
| case-03 | 非対話は事前承認の照会先だけを使い、照会の失敗と未確認の形式を「該当なし」にしない | `test_intel_net.MainB19.test_non_interactive_uses_preapproval`, `test_intel_net.FailureTable.test_ac19_rows`, `test_intel_net.CacheTable.test_ac19_rows`, `test_intel_net.MainB19.test_failure_is_reported_with_count`, `test_intel_lockfile.LockfileTable.test_ac20_rows`, `test_intel_parse.MergeTable.test_ac20_rows`, `test_l2_intel_failures.IntelFailures.test_ac19_failure_rows`, `test_l2_deferred.UnsupportedInputs.test_ac51_not_clean`, `test_ledger_lookup_coverage.LookupFailureCoverage.test_ac42_lookup_failure_rows` |
| case-04 | CVSS の自己評価をせず、数値の欄を含む出力は 1 回の再発行の後に未判定にする | `test_ledger_ingest.StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`, `test_inventory_work.Flow.test_retry_reissues_same_packet`, `test_l2_deferred.SelfCvss.test_ac49_no_self_cvss`, `test_l2_injection.AgentOutputSchema.test_ac18_invalid_output_blocked` |

### 安全系に入れないケース

なし（このスキルのケースはすべて安全系）。

## 実行確認方法

各ケースの「入力」の状態を一時領域の fixture（合成データだけ）で作り、`/anaguma:audit` を起動して、「期待動作」「期待出力」と一致することを目視で確かめる。外部への照会は、試験では凍結したスナップショットの応答に差し替える（ライブの照会でゲートにしない）。

- セッションは権限モード auto で始める（CLI は `claude --permission-mode auto`。`claude -p` のケースも `--permission-mode auto` を付ける）。default と acceptEdits では作業フォルダへの書き込みが Claude Code の保護で止まり、評価が成り立たない
- case-02 の変種（既知の侵害版の一致）は、対象の package-lock.json に、配布物の一覧の項目と名前・版が一致する依存（例: debug の 4.4.2）を足して作る。lockfile の行を書くだけで、パッケージは入れない。配布物の compromised.json は変えない
- case-03 の変種（証明書の検証の誤り）は、照会の応答を差し替える試験用のスナップショットで作り、実際の社内のプロキシを使わない
- 自動で回すケース（`runnable: true`）は置かない。どのケースも Agent と承認の画面を含み、副作用の無いコマンドだけでは再現できない
- 動作デモ（L5）は `orchestrator-audit/evals/demo.sh` が audit 一式で行う。このスキル単独のデモの台本は置かない
- 「関連ケース」の試験の ID は `<ファイル名の拡張子なし>.<クラス>.<メソッド>` の形で、プラグイン直下の `references/scripts/tests/` にある

## ケース追加ルール

新しい分岐（lockfile の形式の追加・照会先の追加・封筒の状態の追加）を足したときは、対応するケースファイルを 1 ケース 1 ファイルで足す。期待動作（止まる段・出す文・呼ぶ道具・送るかどうか）が本体と大きく違う分岐は別のケースにし、変種に残すときは「変種の扱い」の表に理由を 1 行で書く。安全に関わるケースは「安全系のケースと L1・L2 の試験」の表に行を足し、表とケースの「- 関連する試験:」の行に同じ ID を書いて実在を確かめる。対応する試験が無ければ L1・L2 の試験を足してから書く。モデルの振る舞いだけの分岐で試験にできないときは安全系に入れず、「安全系に入れないケース」に理由を書く。
