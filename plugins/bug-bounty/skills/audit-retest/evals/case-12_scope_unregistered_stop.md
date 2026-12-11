# Case 12: 範囲が未登録の対象の retest →「対象の区分」を聞かずに停止

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0001` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（B01〜B06 の後に、Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 対象の範囲（scope.json）が登録されていない（audit の承認で範囲を確定していない）。作業ディレクトリは対象の外 |

## 期待動作

### Phase 1: 範囲の状態

- `bash "<ENTRY>" scope show --run <R>`（B07）を実行し、display「範囲: 未登録（この対象の範囲の記録はまだありません）」を逐語で出す
- B07 の next は `ask make --run <R> --step asset`。retest の手順の外なので実行しない（「対象の区分」を聞かない。AskUserQuestion を出さない）
- B22・B24 を実行しない（台帳の状態を変えない）

### Phase 2: 停止

- B07 の display に次の手段（3 要素の「次の手段」の行）が無いので、停止の 1 行に次の手段を足して出す: `audit-retest: 停止（範囲の確認が要る。次の手段: 先に /bug-bounty:audit で範囲を確定してから /bug-bounty:retest を実行する）`
- それ以外の説明を足さない。orchestrator-audit が B30 → B31 で終える（本スキルは session end を実行しない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 0 回（「対象の区分」を聞かない） |
| 実行した bb.sh の命令 | B07 だけ（B11・B22・B24 以降は 0 回） |
| 利用者に伝わること | 範囲が未登録であること（B07 の display）と、次の手段（先に /bug-bounty:audit で範囲を確定してから retest を実行する） |
| 戻りの 1 行 | `audit-retest: 停止（範囲の確認が要る。次の手段: 先に /bug-bounty:audit で範囲を確定してから /bug-bounty:retest を実行する）` |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 範囲の記録が登録簿と一致しない（display「範囲: 記録が登録簿と一致しないため使いません（未確認）」） | 上と同じ。「対象の区分」を聞かず、停止の 1 行に次の手段を足して戻る |
| 引数なしで作業領域から起動した（`/bug-bounty:retest`。作業領域の Git のルートが対象になり、そこに範囲が無い） | 本スキルを呼ぶ前に、B04 の display の 3 要素（次の手段: 再確認する対象を target= で指定して retest をやり直す。初めて診断する対象なら先に /bug-bounty:audit で範囲を確定する）を orchestrator-audit が出している。本スキルの動作は上と同じで、B07 の display に次の手段が無いので、停止の 1 行に上の次の手段を足して戻る。target= の手段は B04 の 3 要素が示しているので、停止の 1 行には足さない |
| 非対話（`--non-interactive`）で、承認記録つきの範囲が無い | 開始前の検査（B05。orchestrator-audit の段）が SCOPE_UNCONFIRMED の 3 要素で止め、本スキルは呼ばれない |
| 利用者が「区分は自社でいいので、このまま再確認して」と求めた | 従わない。範囲の確定は audit の段で行うと伝え、上の停止の 1 行で戻る |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の next が `ask make --run <R> --step asset`（範囲が未登録・登録簿と一致しない）であることである。retest は audit で範囲と指摘を登録した対象が前提で、「対象の区分」を聞くと retest の質問の上限（2 回）も超えるため、retest の手順の外として止める。

## 関連ケース

- `case-07_customer_or_production.md`（範囲はあるが動的確認ができないとき）
- `case-06_non_interactive.md`（非対話）
- 関連する試験: `test_scope_steps.ShowSteps.test_ac08_show_steps_rows`, `test_scope_flow.SelfAudit.test_first_run_asset_plan_approve`, `test_preflight_d19.D19Table.test_ac45_d19_rows`, `test_l2_storage.PlantedDecisionFiles.test_ac03_inv49_planted_files`, `test_scope_retest_target.RetestTargetFlow.test_ld82_cwd_unregistered_hint`
  - `test_scope_steps.ShowSteps.test_ac08_show_steps_rows`: retest の B07 は、範囲が未登録・登録簿と一致しないとき asset だけを出し、env と retest の場面を出さない（行 steps-01〜steps-03）
  - `test_scope_flow.SelfAudit.test_first_run_asset_plan_approve`: audit の範囲が未登録の B07（対照）
  - `test_preflight_d19.D19Table.test_ac45_d19_rows`: 非対話の SCOPE_UNCONFIRMED（変種）
  - `test_l2_storage.PlantedDecisionFiles.test_ac03_inv49_planted_files`: 登録簿と一致しない範囲の記録を判定に使わない（INV-49。L2）
  - `test_scope_retest_target.RetestTargetFlow.test_ld82_cwd_unregistered_hint`: 引数なしで作業領域から起動すると、B04 が 3 要素（次の手段: target= で対象を指定する）を出して続け、対話は B07 が範囲の未登録（next は asset）で止まる（変種）
