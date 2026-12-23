# Case 18: Desktop の Code の面で CLAUDE_CODE_SESSION_ATTENDED が無い（確認中）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/anaguma:audit target="<対象の絶対パス>"` |
| 引数 | Skill の args = `audit target="<対象の絶対パス>"` |
| フラグ | なし |
| 既存状態 | Claude Desktop の Code の面（local のセッション）。CLAUDE_CODE_SESSION_ATTENDED が無い。フックが見た入口の値は、面の表の desktop-code の観測した対話の入口の値にある。フックが有効。対象は自分または自社の資産で、範囲を登録済み |

## 期待動作

### Phase 1: 開始と開始前の検査

- B01〜B03 は case-01 と同じ（Bash）。B03 の data.hook が confirmed（面は desktop-code）
- B05 の display に「対話か非対話か: 確認中（対話かどうかをまだ確かめられていないため、最初の確認への回答で決めます）」が出る（画面の文に環境変数の名前は出ない）。reasons に MODE_UNDETERMINED があっても、data.attended_provisional が true なので非対話として扱わない（質問を出す側で段の順を進める）

### Phase 2: 最初の確認

- audit-scope の confirm で、B07 は登録した範囲でも「対象の区分」を先に求める。next の AskUserQuestion を 1 回出し、回答を inbox に書いて B12 を実行する
- 回答がフックの記録と結び付けば、B12 が対話（attended_bound）に上げる。以後は対話として「実行の承認」へ進む

### Phase 3: 以後

- case-01 と同じ順で、承認・診断・報告書・終了へ進む

## 期待出力

| 項目 | 期待値 |
|---|---|
| AskUserQuestion | 2 回（「対象の区分」と「実行の承認」） |
| B05 の表示 | 確認中の 1 行（display のまま） |
| 終了状態 | 成功 |

## 変種

| 変種 | 期待動作 |
|---|---|
| 「対象の区分」の回答がフックの記録と結び付かない | B12 が ANSWER_NOT_BOUND（終了コード 10）で止める。回答を書き直さず、同じ質問を出し直さずに、B30 → B31 で終える（止め方は `case-30_answer_not_bound.md` と同じ） |
| 確認中のまま 2 回目の質問を求める封筒が来る（例: 照らし直しに落ちた後） | B11 が MODE_UNDETERMINED（終了コード 10・data.provisional）で止める。質問を出し直さずに、B30 → B31 で終える |
| CLAUDE_CODE_SESSION_ATTENDED が 0 | 確認中にしない。非対話（NON_INTERACTIVE）として case-03・case-04 と同じに扱う |
| フックが見た入口の値が観測した一覧に無い（観測の前を含む）・診断区間の外にある | 確認中にしない。判別できないため非対話（MODE_UNDETERMINED。data.attended_provisional が false）として扱う |

## 分岐の根拠

このケースが分岐するトリガーは、面が desktop-code で、CLAUDE_CODE_SESSION_ATTENDED が無く、観測した対話の入口の値で診断区間が始まった実行であること（B05 の data.attended_provisional が true）である。

## 関連ケース

- `case-03_audit_non_interactive_confirmed.md`・`case-04_audit_non_interactive_unconfirmed.md`（非対話）
- `case-16_cowork_audit.md`（Cowork とチャット。0.1.0 では止まる）
- 関連する試験: `test_preflight_mode_desktop.DesktopTable.test_ac45_desktop_rows`, `test_preflight_mode_desktop.DesktopTable.test_zero_and_argument_are_never_provisional`, `test_preflight_mode_desktop.RunEnvelope.test_desktop_code_first_run_is_provisional`, `test_scope_provisional.FirstQuestion.test_first_question_then_promotion`, `test_scope_provisional.FirstQuestion.test_unbound_answer_stays_provisional`, `test_scope_provisional.Recheck.test_forged_bound_is_not_used`, `test_scope_provisional.Permission.test_provisional_does_not_pass_on_the_recorded_scope`
  - `test_scope_provisional.FirstQuestion.test_unbound_answer_stays_provisional`: 結び付かない回答では対話に上がらない（変種）
  - `test_scope_provisional.Recheck.test_forged_bound_is_not_used`: 診断区間の前に書かれた対話の記録を使わない
