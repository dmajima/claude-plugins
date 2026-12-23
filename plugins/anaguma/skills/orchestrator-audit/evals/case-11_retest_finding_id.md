# Case 11: retest・指摘 ID の指定・動的環境を登録済み

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:retest <finding-id>" |
| 引数 | Skill の args = `retest <finding-id>`（例の形 `BB-1a2b3c4d-0001`） |
| フラグ | なし |
| 既存状態 | 対話のセッション。cwd は対象の外。自分または自社の資産で、検証環境（staging）を登録済み。フックが有効。指摘は未対応 |

## 期待動作

### Phase 1: 開始と開始前の検査

- 補足（claude-code.md）を Read で 1 回読んでから、`bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode retest`（`<スキルのフォルダ>` は、Skill の道具が示したこのスキルのフォルダの絶対パスの綴りのまま）→ B02 → B03
- args.txt に `<finding-id>` を逐語で Write → B04（指摘 ID から登録簿の対象を引く）→ B05 → B06

### Phase 2: 範囲の状態・対象の選択・静的の再検査・計画と承認

- anaguma:audit-retest を Skill（args `--run <R> --mode retest`）で呼んでから scope show（next が空なので動的環境の登録をしない）→ retest select → retest static → plan make
- plan make の display（retest の計画本文。2 行目の内容に要求ごとの経路・パラメータ・件数、中断の文と検査の状態の行を含む）をそのまま出し、next の ask make --step retest → AskUserQuestion（1 回・「計画の承認」の 1 問。data.ask.questions のまま）→ answer-retest.json → ask record

### Phase 3: 動的な再現確認

- probe prepare の display（STOP ファイルの作り方を含む）をそのまま出す
- next の probe run（B26）を、Bash の timeout に next の timeout_ms をそのまま入れ、run_in_background を指定せずに実行する
- 照合（計画・送信・応答・計画外 0・停止理由）の display をそのまま出す

### Phase 4: 判定から終了まで

- retest version → retest judge（audit-retest が B27 の封筒を返す）→ Skill `anaguma:audit-report`（args `--run <R> --mode retest`）を呼ぶ（B27 の next の report render は本スキルでは実行せず、audit-report が 1 回だけ実行する）→ 戻った後に tree verify → session end
- 回帰結果（解消・未解消・一部解消・判定不能）と状態は display のまま出す。「直った」と自分の言葉で言い換えない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳の状態の更新・実行記録・報告書（スクリプトが書く） |
| 標準出力（要約） | 計画本文・照合の件数・回帰結果・保存先の絶対パス（どれも display の逐語） |
| AskUserQuestion | 1 回（上限 2 回の内） |
| B26 の Bash | timeout = next の timeout_ms（1〜600000）・背景に回さない |
| 終了状態 | 成功（判定不能も正当な終了） |

## 分岐の根拠

このケースが分岐するトリガーは args の先頭の語 = retest、引数に指摘 ID あり、動的環境を登録済み（scope show の next が空で、step=env の質問が出ない）である。

## 関連ケース

- `case-07_canary_not_confirmed.md`（フック未確認では検証環境への動的確認が HOOK_NOT_CONFIRMED で止まる）
- `case-10_direct_send_refused.md`（送信路を通さない送信の依頼）
- 初回の retest（動的環境の登録）・承認で「実施しない」・非対話・停止ファイル・遮断器・範囲が未登録の分岐は `anaguma:audit-retest` の evals
- 関連する試験: `test_scope_args.ArgsCommand.test_retest_finding_id_looks_up_registry`, `test_scope_approval.ConsumeApproval.test_single_use_through_registry`, `test_scope_approval.ApprovalTable.test_variant_narrows_requests`
