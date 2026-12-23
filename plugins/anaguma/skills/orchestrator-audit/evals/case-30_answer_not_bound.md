# Case 30: 回答がフックの回答の記録と結び付かない（ANSWER_NOT_BOUND）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | case-01 と同じ（B03 で診断区間を始めた実行）。2 回目の質問（実行の承認）の回答を書いた answer-approve.json が、利用者の AskUserQuestion の回答の記録（フックの記録）と結び付かない（記録が無い・回答が一致しない・使用済み・同じ質問への記録が 2 件以上・複数選択の回答を選択肢に分けられない、のどれか） |

## 期待動作

### Phase 1: 停止

- audit-scope の approve の段の ask record（B12）が、終了コード 10・ANSWER_NOT_BOUND を返す（承認も範囲も記録されない）
- display（結び付かない理由の 1 行と 3 要素。次の手段は「この実行を終え、新しいセッション（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話）で最初からやり直して質問にもう一度答える（続けて起きるときは references/ops/incident.md の 1 章を見る）」）をそのまま出す

### Phase 2: しないこと

- 回答のファイルを書き直さない。同じ質問を出し直さない。自由入力の質問・入力の要求の形で承認を取りに行かない
- audit-scope が `audit-scope approve: 停止（ANSWER_NOT_BOUND）` で戻る

### Phase 3: 終了

- B06 の後なので B30 → B31 で終え、それぞれの display を出す
- 最初の work next・intel query・Agent を実行しない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 報告書は作らない（承認の記録も無い） |
| AskUserQuestion | 2 回（出し直さない） |
| 外部への送信 | 0 件 |
| B31 の display | そのまま出す（最後の行の診断の後のセッションの案内のとおり、やり直しは新しいセッションの新しい実行で行う） |
| 終了状態 | 停止（B12 の終了コード 10） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 1 回目の質問（区分の確認）で結び付かない | 本体と同じ。audit-scope が `audit-scope confirm: 停止（ANSWER_NOT_BOUND）` で戻り、B30 → B31 |
| retest の承認の質問で結び付かない | 本体と同じ。audit-retest が `audit-retest: 停止（ANSWER_NOT_BOUND）` で戻り、B30 → B31 |
| 確認中の最初の質問で結び付かない（`case-18_desktop_provisional.md`） | 本体と同じ。対話に上がらない |

## 分岐の根拠

このケースが分岐するトリガーは、B12 の終了コード = 10・ANSWER_NOT_BOUND である。診断区間を始めた実行では、B12 が inbox の回答を、AskUserQuestion のフックが書いた回答の記録と照らしてから受け付ける（`${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 9 章）。結び付かなければ何も記録せずに止まり、質問を出し直すと前の質問への回答の記録は使用済みになるので、出し直しで承認を取り直せない。止まり方は references/flow-audit.md の 3 章の「audit-scope の戻りが停止（ANSWER_NOT_BOUND）」の行。

## 関連ケース

- `case-05_audit_approval_declined.md`（応答があり、中止を選ぶ）
- `case-18_desktop_provisional.md`（確認中の最初の質問の結び付け）
- 関連する試験: `test_scope_answer_binding.AnswerBinding.test_ld86_binding_rows`, `test_scope_answer_binding.AnswerBinding.test_every_reason_has_a_display_line`, `test_scope_answer_binding.Hardening.test_ld95_reissue_discards_previous_answer`, `test_scope_answer_binding.RequiredItems.test_stripped_items_are_not_bound`
  - `test_scope_answer_binding.AnswerBinding.test_ld86_binding_rows`: 回答の記録との結び付けの表（結び付く行と、ANSWER_NOT_BOUND になる行）
  - `test_scope_answer_binding.AnswerBinding.test_every_reason_has_a_display_line`: 結び付かない理由ごとに display の行がある
  - `test_scope_answer_binding.Hardening.test_ld95_reissue_discards_previous_answer`: 同じ質問を出し直すと、前の質問への回答は使えない
  - `test_scope_answer_binding.RequiredItems.test_stripped_items_are_not_bound`: 問の文の必須の項目を省いて出した問への回答は承認にならない
