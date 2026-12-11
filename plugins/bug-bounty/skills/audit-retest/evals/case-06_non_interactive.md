# Case 06: 非対話（`--non-interactive`）→ 静的の再検査だけ

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `claude -p` のセッションで `/bug-bounty:retest BB-1a2b3c4d-0001 --non-interactive` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | `--non-interactive` |
| 既存状態 | 自分または自社の資産。承認記録つきの範囲（scope の confirmed）があり、staging を登録済み。cwd は対象の外 |

## 期待動作

### Phase 1: 範囲の状態と対象の選択

- B07 → display（data.attended が non_interactive・next は空）→ B22 → display
- 動的環境の登録をしない（audit-scope を呼ばない）。入力要求を出さない

### Phase 2: 静的の再検査と計画

- B24 → display（動的な再確認の要求の件数）→ next の B14 → display（静的の再検査だけの本文と、NON_INTERACTIVE の 3 要素「何が起きたか / 影響 / 次の手段」）を逐語で出す
- B14 の next は空で、data.dynamic が null。B11・AskUserQuestion・B25・B26 を実行しない

### Phase 3: 版確認と判定

- `retest version --run <R>`（B23）→ next の `retest judge --run <R>`（B27）→ display を逐語で出し、B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion・入力要求 | 0 回 |
| B25・B26 | 0 回（送信 0） |
| display | NON_INTERACTIVE の 3 要素を含め、改変・要約しない |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 対話のはずが、承認の質問で AskUserQuestion が使えない（道具の誤り・応答が返らない） | 回答を書かず `mode downgrade --run <R>`（B13）。終了コード 0 なら以後は非対話として B23 → B27（B25・B26 を実行しない）。同じ質問を出し直さない・自由入力で答えを取りに行かない |
| B13 が終了コード 10 | display（3 要素）を出し、`audit-retest: 停止（<stop.code>）` で戻る |
| 承認記録つきの範囲が無い | B05（orchestrator-audit の段）が SCOPE_UNCONFIRMED で止め、本スキルは呼ばれない |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の data.attended が non_interactive（B14 が動的確認の計画を作らず、next に ask make を出さない）である。

## 関連ケース

- `case-05_declined_static_only.md`（対話で承認しないとき）
- `case-08_hook_not_confirmed.md`（フック未確認でも計画を作らないとき）
- 関連する試験: `test_ledger_judge_flow.JudgeFlow.test_static_only_flow`, `test_preflight_d19.D19Invariants.test_inv17_no_dynamic_when_not_interactive`, `test_scope_flow.AnswerChecks.test_non_interactive_and_undetermined`, `test_preflight_run.Downgrade.test_with_confirmed_scope_continues_without_dynamic`
  - `test_preflight_run.Downgrade.test_with_confirmed_scope_continues_without_dynamic`: AskUserQuestion が使えないときの B13 の後は、動的確認をしない（変種）
