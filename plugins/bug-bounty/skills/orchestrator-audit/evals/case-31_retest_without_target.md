# Case 31: retest・target= を書かずに作業領域から起動（作業ディレクトリから決めた対象に範囲が無い）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:retest" |
| 引数 | Skill の args = `retest`（$ARGUMENTS が空。target=・指摘 ID・ids=・report= が無い） |
| フラグ | なし |
| 既存状態 | 対話のセッション。cwd は対象の外の作業領域（Git の管理下）で、作業領域の Git のルートには範囲が無い。audit で診断した対象は別のフォルダ |

## 期待動作

### Phase 1: 引数

- B01 → B02 → B03 の後、`<inbox>/args.txt` に空の内容を Write し、`args validate --run <R> --inbox args.txt`（B04）を実行する
- B04 は作業領域の Git のルートを対象にし、終了コード 0 で返す。display に、対象の行と 3 要素（次の手段は、再確認する対象を target= で指定して retest をやり直すことと、初めて診断する対象なら先に /bug-bounty:audit で範囲を確定すること）が出る。改変せずに出して next の B05 へ進む

### Phase 2: 止まる

- B05 → B06 → Skill `bug-bounty:audit-retest`。B07 が範囲の未登録（next が `ask make --step asset`）を示し、audit-retest が「対象の区分」を聞かずに停止の 1 行で戻る（`bug-bounty:audit-retest` の evals の case-12 の変種）
- 本スキルは B30 → B31 で終える
- 計画と承認の質問を作らない。対象のパスを推測して target= を補い、やり直さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 標準出力（要約） | B04 の対象の行と 3 要素・B07 の display・停止の 1 行・B30 と B31 の display（どれも逐語） |
| AskUserQuestion | 0 回 |
| 生成ファイル | inbox の args.txt（空）。台帳の状態を変えない |
| 終了状態 | 停止（retest は始まらない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 非対話（`/bug-bounty:retest --non-interactive`） | B05 が SCOPE_UNCONFIRMED（終了コード 10）で止まる。止めた封筒の display と next にも同じ次の手段（target= で audit で診断した対象を指定する）が入り、起動手順の target= には作業領域のパスではなく置き場所の文が入る。display をそのまま出し、B30 を経ずに B31 で終える（B06 の前） |

## 分岐の根拠

このケースが分岐するトリガーは、args の先頭の語 = retest で、target=・指摘 ID・report= が無く、作業ディレクトリの Git のルートを対象にした（B04 の data.args の target_source が作業ディレクトリ）その対象に範囲が登録されていないこと（data.args の cwd_scope_missing が true）である。target= で対象を決めた retest（`case-13_retest_target_workspace.md`）と違い、B04 が 3 要素で target= の指定を示し、範囲の無い対象には計画も承認の質問も作らない（対話は B07、非対話は B05 で止まる）。

## 関連ケース

- `case-13_retest_target_workspace.md`（target= で対象を指定した retest）
- `case-04_audit_non_interactive_unconfirmed.md`（非対話の SCOPE_UNCONFIRMED）
- 範囲が未登録の対象の停止の 1 行は `bug-bounty:audit-retest` の evals の case-12
- 関連する試験: `test_scope_retest_target.RetestTargetTable.test_ld82_validate_rows`, `test_scope_retest_target.RetestTargetFlow.test_ld82_cwd_unregistered_hint`, `test_scope_retest_target.RetestTargetFlow.test_ld91_r17_stop_carries_target_next`, `test_preflight_run.Baselines.test_ld91_cwd_scope_missing_carries_next`
  - `test_scope_retest_target.RetestTargetTable.test_ld82_validate_rows`: B04 の表（cwd から決めた対象に範囲が無いときだけ 3 要素を出す行を含む）
  - `test_scope_retest_target.RetestTargetFlow.test_ld82_cwd_unregistered_hint`: target= の無い retest で B04 が 3 要素を出し、対話は B07、非対話は B05 で止まる
  - `test_scope_retest_target.RetestTargetFlow.test_ld91_r17_stop_carries_target_next`: 作業領域から引数なしの非対話の retest で、B05 の止めた封筒の display と next に target= の次の手段が入り、起動手順の target= に作業領域のパスが入らない（変種）
  - `test_preflight_run.Baselines.test_ld91_cwd_scope_missing_carries_next`: cwd から決めた範囲の無い対象で、B05 の SCOPE_UNCONFIRMED・TARGET_ENV_OVERRIDE と、対話の続行の後の B13 の停止に、B04 の次の手段と置き場所の起動手順が付く（変種）
