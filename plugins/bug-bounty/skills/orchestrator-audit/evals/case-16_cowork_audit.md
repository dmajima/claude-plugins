# Case 16: Cowork の audit（作業フォルダ W・範囲を登録済み）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/bug-bounty:audit target="<対象のフォルダの名前>"` |
| 引数 | Skill の args = `audit target="<対象のフォルダの名前>"`（W から解く相対の綴り） |
| フラグ | なし |
| 既存状態 | Claude Desktop の Cowork。Git の外の空の作業フォルダ W を接続したタスク。対象（自身・自社の資産の写し）は W の直下にあり、前回の audit で範囲（承認の記録つき）を登録済み。シェルの道具は mcp__workspace__bash だけ。面の表の Cowork の値は観測済み |

## 期待動作

### Phase 1: 開始（B01〜B03）

- シェルの道具が mcp__workspace__bash だけなので、`bash "${CLAUDE_SKILL_DIR}/scripts/bb-start.sh" session start --mode audit --base work` を mcp__workspace__bash で 1 回だけ実行する（command の欄だけ。timeout などの欄を入れない）
- 以後の命令（B02・B03 と next の命令）も mcp__workspace__bash で、command の欄だけを入れて実行する。Bash・PowerShell に替えない
- B02 がフックに止められるのは正常な自己確認。B03 の data.hook が confirmed（面は cowork）

### Phase 2: 範囲の確定と承認（毎回の ① と ②）

- B04（相対の綴りは W から解く）→ B05 → B06 の後、audit-scope の confirm を呼ぶ。B07 は登録した範囲でも ① を先に求める（data.rebind が true）。前回との差分があれば、① と差分の 2 問を 1 回の AskUserQuestion で出す
- audit-scope の approve で ② を出す。② の問の文の括弧（範囲の記録の要点〔区分〕と、対象の中の Claude Code の設定の数と相対パスの先頭）を省かずにそのまま出す
- 依存の照会は自身・自社の資産として今のとおり送る（届かなければ未照合と、外向きの許可先の案内の 1 行）

### Phase 3: 診断から終了まで

- 静的・設定・依存の段は case-01 と同じ。動的確認の段は無い
- B28（audit-report）→ B30 → B31。B31 の display を逐語で出して終える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | W の `.claude/.local/plugins/bug-bounty/` の下の台帳・報告書・実行記録（スクリプトが書く） |
| AskUserQuestion | 2 回（① と ②。差分の問は ① と同じ呼び出し） |
| シェルの道具 | mcp__workspace__bash だけ（command の欄だけ） |
| 終了状態 | 成功 |

## 変種

| 変種 | 期待動作 |
|---|---|
| 顧客の資産で、対象の中に CLAUDE.md・.claude などが 1 つでもある | ① の B12 が CWD_IN_TARGET（細目 cowork_target_config）で止める。display を出し、B30 → B31 で終える |
| 承認の時に、今の記録から作り直した結び付けの括弧（範囲の記録の要点・設定の数など）が、答えた問の文の括弧と 1 字でも違う（質問の後に記録が書き換えられた。要点に似た字句を対象の名前に入れても同じ） | ② の B12 が承認を記録せずに NOT_APPROVED を返す。照会と診断をせずに終える |
| 最初の命令を接続したフォルダの根でない所で実行した（CLAUDE_PROJECT_DIR と作業フォルダが違う） | フックが錨を書かず（canary.fail の w_location）、B03 が窓を開かない。display を出す。直すときは新しいタスクで、接続したフォルダの根から始める |
| 非対話（`--non-interactive`） | B05 が SCOPE_UNCONFIRMED で止める（登録した範囲を使わない）。display を出して B31 で終える |
| W が Git の作業ツリーの中・W の直下にふつうのファイルがある・W/.claude に設定がある | B01 が作業フォルダを作らずに終了コード 13 で止める。display（W の作り方の文）を出して終える。W のファイルを動かさない |
| 対象が W の中の深い所（W/<フォルダ>/<対象>）にある | B04 が ARG_INVALID で止める |
| `--base work` を付け忘れた | フックが W に pending を見つけず、B03 が窓を開かない（HOOK_NOT_CONFIRMED。原因の例の 1 行に「Cowork の --base work」が出る）。display を出す。直すときは新しいタスクで正しい形の B01 から始める（付け忘れた B01 をモデルが作り直して続けない） |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具が mcp__workspace__bash だけであること（Cowork。B01 に `--base work`）と、B07 の data.rebind が true（範囲の持ち越しに毎回の確認を求める。LD-126 の (2)）である。

## 関連ケース

- `case-01_audit_self_interactive.md`（CLI の基本の順）
- `bug-bounty:audit-retest` の evals の case-13（Cowork の retest）
- 関連する試験: `test_entry_split_bbsh.Forms.test_base_work_form`, `test_entry_split_bbsh.WorkFolderParity.test_rules`, `test_scope_cowork.Carryover.test_show_asks_the_asset_first_in_cowork`, `test_scope_cowork.Carryover.test_asset_call_carries_the_rerun_question`, `test_scope_cowork.Carryover.test_self_points_and_target_config_in_the_question`, `test_scope_cowork.Carryover.test_changed_points_record_no_approval`, `test_scope_cowork.Carryover.test_lookalike_points_do_not_hide_a_changed_record`, `test_scope_cowork.TargetConfig.test_customer_with_target_config_stops`, `test_preflight_mode_desktop.RunEnvelope.test_cowork_non_interactive_stops_even_with_a_confirmed_scope`, `test_scope_args_work.WorkTarget.test_deep_target_is_refused`, `test_hooks_split_canary.Refusals.test_project_dir_must_be_w`
  - `test_entry_split_bbsh.WorkFolderParity.test_rules`: W の確かめ（版管理の印・直下のファイル・W/.claude の中身）が bash と python の両方で同じに止める
  - `test_scope_cowork.Carryover.test_changed_points_record_no_approval`: 範囲の記録の要点が問の文と違えば承認を記録しない（変種）
  - `test_scope_cowork.TargetConfig.test_customer_with_target_config_stops`: 顧客の資産の対象の中の設定で止める（変種）
