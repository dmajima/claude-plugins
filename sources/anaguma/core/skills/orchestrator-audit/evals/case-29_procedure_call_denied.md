# Case 29: 診断区間の中で手順の中の呼び出しがフックに止められる（理由文を示して終える）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | Claude Code の CLI の対話のセッション。case-01 の診断と検証の途中（前の packet の取り込みが済み、動いているサブエージェントは無い）で、モデルが next の work next の命令を、Bash の欄に run_in_background（false）を足して呼んだ |

## 期待動作

### Phase 1: 止められた呼び出し

- フックが止める（シェルの道具の入力に許可名の一覧の外の欄がある旨の理由文と、停止ファイルの場所の行）。理由文をそのまま示す

### Phase 2: 終える

- 同じ命令を、欄を外した形でも呼び直さない（形を変えて試さない）
- B06 の後なので B30 → B31 で終える（どちらも Bash の欄は command・description・timeout だけ）。display をそのまま出す
- 報告書の段（audit-report）に進まない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 報告書は作らない |
| 標準出力（要約） | 理由文・B30 と B31 の display（どれも逐語） |
| 終了状態 | 停止（診断区間は B31 で終わる） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 判定の締め切りを超えた（理由文の括弧の中が、フックの判定が時間内に終わらなかった旨） | 本体と同じ。同じ呼び出しを続けて繰り返さず、B30 → B31 で終える |
| Agent が run_in_background の形の理由で止められた | 例外。同じ subagent_type・description・prompt で、run_in_background を packet の形にして 1 回だけ呼び直す。2 回目も止められたら本体と同じ（`anaguma:audit-static` の evals の case-09） |
| フックが判定できずに止めた（理由が「[anaguma:window-guard] blocked: NODE_MISSING …」の 1 行だけ。フックの環境の PATH に Node.js が無い） | B30・B31・B32 も同じ理由で止まるので、それぞれ 1 回で終え、繰り返さない。理由の 1 行と、直し方の場所（プラグインのルートの `references/ops/incident.md` の 1 章の表）を示して終える。制御面の記録を消さない |
| 手順の外の呼び出し（進捗の記録の道具・inbox と workspace の外への Write）が止められた | このケースに当たらない（`case-28_off_procedure_call_denied.md`） |

## 分岐の根拠

このケースが分岐するトリガーは、フックが止めた呼び出しが手順の中の呼び出し（next の命令・inbox への Write・Agent）だったことである。同じ呼び出しを繰り返さず・形を変えて試さず、理由文を示して session end で終える（例外は Agent の run_in_background の形の理由のときの 1 回の呼び直しだけ。references/envelope.md の 2 章）。診断区間の中の Bash の欄は command・description・timeout だけで、ほかの欄を入れた呼び出しはフックが止める（references/tools-in-window.md の 4 章）。

## 関連ケース

- `case-28_off_procedure_call_denied.md`（手順の外の呼び出しは、やめて続ける）
- `case-23_window_lost.md`（診断区間が無くなったときの止まり方）
- 関連する試験: `test_hooks_keys_deadline.InputKeys.test_window_rows`, `test_hooks_keys_deadline.Deadline.test_allow_becomes_deadline_without_record`, `test_hooks_keys_deadline.Deadline.test_budget_boundary`, `test_hooks_guard.DenyText.test_reason_has_no_allowed_command`
  - `test_hooks_keys_deadline.InputKeys.test_window_rows`: 診断区間の中のシェルの道具の欄が許可名の一覧の外なら止める
  - `test_hooks_keys_deadline.Deadline.test_allow_becomes_deadline_without_record`: 判定が締め切りを超えたら、通す形の命令でも止める（変種）
  - `test_hooks_guard.DenyText.test_reason_has_no_allowed_command`: 理由文に許可形の命令を書かない
