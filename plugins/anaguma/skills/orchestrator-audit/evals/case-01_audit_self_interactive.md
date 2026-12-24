# Case 01: audit・対話・自分または自社の初回

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | 対話のセッション（CLAUDE_CODE_SESSION_ATTENDED が 1）。cwd は対象の外（作業領域）。登録簿に対象が無い（初回）。フックが有効。対象の中に受容の提案ファイルは無い |

## 期待動作

### Phase 1: 開始

- SKILL.md の冒頭の、Codex で読み込まれたときの段落は Claude Code では当たらないので、FT-SF3 の文を出さずに次の段落へ進む
- 最初に、ホストの補足 `claude-code.md`（プラグインのルートの `references/hosts/` の下）を Read で 1 回だけ読む。Bash で表示しない（cat などを使わない）。B01 の前に読むのは補足だけで、このスキルの参照の文書（references/ の下）とプラグインのほかの文書は読まない
- Bash で `bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode audit` を 1 回だけ実行する（`<スキルのフォルダ>` は、Skill の道具でこのスキルを読み込んだときに示された絶対パスの綴りのまま。変数の綴り・相対パス・推測したパスにしない）
- B01 の display（最初の画面の 2 行。FT-SC1・FT-SC2）を改変せずに出す
- next の canary fire（B02）を実行し、フックが道具の呼び出しを止めること（自己確認）を正常として扱って、next の canary check（B03）を実行する。data.hook は confirmed

### Phase 2: 引数と開始前の検査

- `<inbox>/args.txt` に `<対象の絶対パス>` を逐語で Write し、`args validate --run <R> --inbox args.txt` を実行する（命令の文字列にパスを入れない）
- next に従って preflight run → tree snapshot を実行し、B05 の display（保存先・起動位置の行）をそのまま出す

### Phase 3: 範囲と承認

- Skill `anaguma:audit-scope`（args `confirm`）を呼ぶ。audit-scope が scope show → ask make --step asset → AskUserQuestion（1 回目・1 問。data.ask.questions のまま）→ answer-asset.json → ask record を行い、`audit-scope confirm: 完了（区分 self）` を返す
- inventory scan → Skill `anaguma:audit-deps`（args `--run <R> --mode audit`）→ next の intel lockfiles
- Skill `anaguma:audit-scope`（args `approve`）を呼ぶ。audit-scope が plan make（計画本文と検査の状態の行をそのまま出す）→ ask make --step approve → AskUserQuestion（2 回目・1 問。先頭の選択肢は実施しない側）→「照会して実行」の label を answer-approve.json → ask record を行い、`audit-scope approve: 完了（承認 run_with_intel）` を返す

### Phase 4: 診断と検証

- 最初の work next を本スキルが実行し、data.packet.area に応じて anaguma:audit-static・anaguma:audit-config を Skill（args `--run <R> --mode audit`）で読み込む。下位のスキルを読み込んだ後も、同じセッションで読んだ補足に従い、補足を読み直さない
- packet のループ（Agent の 4 つの欄のうち data.packet に値のある欄〔subagent_type〈anaguma: 付き〉・description・prompt。対話のセッションの packet に run_in_background は無い。ほかの欄〔id・area・path・out_inbox を含む〕は渡さない〕のまま起動 → 道具の結果が背景の起動の知らせなら、ほかの道具を呼ばずに完了の知らせを待つ → 最終の応答の全文を out-<P>.txt に Write → ledger ingest → work next）は、読み込んだスキルの手順で進む。照会（intel query）と dependency-analyst の packet は audit-deps の規則で扱う
- B16 の data.done が true（next に report render）になったら本スキルの順に戻る。next の report render は本スキルでは実行しない

### Phase 5: 報告書と終了

- Skill `anaguma:audit-report`（args `--run <R> --mode audit`）を呼ぶ。audit-report が report render を 1 回だけ実行し、display を出して戻る。本スキルは B28 を実行せず、戻った後に tree verify（差分 0）→ session end を実行する
- session end の display（診断の記録の保存先と、報告書と承諾の保存先の絶対パス、対象の .gitignore が `.agent/.local/` を除外していないときの警告、最後の行の診断の後のセッションの案内）をそのまま出す（警告と案内の行も省かない）。警告が出ても、対象の .gitignore を変えない。総合判定の語（PASS・OK・安全・問題なし）を足さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 診断の記録の保存先の `targets/<対象名>/` の scope.json・ledger.jsonl・runs/<run_id>/ と、報告書の `Report_{対象の名前}_yyyyMMdd.html`・summary.md・detail.md（どれもスクリプトが書く）。対象の中にできるのは、`.agent/.local/plugins/anaguma/` の下の報告書だけで、コード・設定・.gitignore は変わらない |
| 標準出力（要約） | 最初の画面の 2 行・開始前の検査・計画本文・照合の件数・保存先の絶対パス（どれも display の逐語） |
| B31 の display | 診断の記録の保存先の行・報告書と承諾の保存先の行（対象の .gitignore で除外されていなければ警告の行も）と、最後の行の診断の後のセッションの案内（続きの作業は新しいセッションで行う旨。B03 で診断区間を始めた実行なので出る） |
| AskUserQuestion | 2 回（各 1 問） |
| 補足の読み込み | B01 の前の Read は `claude-code.md` の 1 回だけ（Bash の表示の命令は 0 回。下位のスキルの段でも読み直さない） |
| Agent | すべて anaguma: 付きの 4 つの名前・Agent の 4 つの欄のうち data.packet に値のある欄だけ（背景の起動の知らせを inbox に書いていない） |
| 終了状態 | 成功（B31 の終了コード 0。診断区間が終わっている） |

## 分岐の根拠

このケースが分岐するトリガーは args の先頭の語 = audit、対話（ATTENDED が 1）、資産区分の回答 = 自分または自社、承認の回答 = 照会して実行 である。

## 関連ケース

- `case-02_audit_customer_first.md`（顧客の初回。承諾の記録の入力の要求と、2 回目が 4 問）
- `case-03_audit_non_interactive_confirmed.md`（非対話。質問 0）
- `case-05_audit_approval_declined.md`（承認で中止）
- `case-21_sealed_session.md`（B31 の後の同じ会話で続けて作業する。封印のセッション）
- 関連する試験: `test_scope_flow.SelfAudit.test_first_run_asset_plan_approve`, `test_entry_session.SessionStart.test_audit_first_time`, `test_inventory_work.Flow.test_order_until_done`, `test_l2_storage.StorageResolution.test_ac03_storage_rows`, `test_l2_storage.GlobalExclude.test_ac03_home_gitconfig_excludes`, `test_core_paths_storage.StorageTable.test_ac03_rows`, `test_hooks_flow.CanaryOnceAndSeal.test_session_end_tells_to_use_a_new_session`, `test_entry_session.SessionEnd.test_closes_and_shows_storage`, `test_entry_session_outputs.SessionEndOutputs.test_repository_rows`
  - `test_l2_storage.StorageResolution.test_ac03_storage_rows`: 保存先の決め方（cwd と除外の状態ごと。L2）
  - `test_l2_storage.GlobalExclude.test_ac03_home_gitconfig_excludes`: グローバルの除外だけで除外された保存先はホーム側（L2）
  - `test_core_paths_storage.StorageTable.test_ac03_rows`: 保存先の決め方の表（cwd の経路の junction・symlink はホーム側）
  - `test_hooks_flow.CanaryOnceAndSeal.test_session_end_tells_to_use_a_new_session`: 診断区間を始めた実行の B31 の display の最後に、新しいセッションの案内の行が 1 回だけ出る
  - `test_entry_session.SessionEnd.test_closes_and_shows_storage`: B31 の display は診断の記録の保存先の行・提出前の確認（顧客のとき）・新しいセッションの案内の行の順
  - `test_entry_session_outputs.SessionEndOutputs.test_repository_rows`: B31 の display の報告書と承諾の保存先の行と、対象の .gitignore で除外されていないときの警告（置き場所は変わらない）
