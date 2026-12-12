# Case 14: B16 が上限で止めた（LIMIT_EXCEEDED・終了コード 10）

packet のループの途中で、B20 の `next` の B16（work next）が、エージェントの起動の回数の上限（再発行を含めて 40 回。値はスクリプトの定数で、利用者は変えられない）を超えるため、終了コード 10・LIMIT_EXCEEDED を返したとき、stop の 3 要素を含む display を逐語で出して本スキルの手順を止め、残りの packet を自分で処理せずに `anaguma:orchestrator-audit` の封筒の扱いに戻ること。この実行は報告書の段に進まず、orchestrator-audit が事後の確認（B30）と終了（B31）で終えること。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中） |
| 引数 | なし |
| フラグ | なし（対話。承認の記録あり） |
| 既存状態 | 計画の areas は static だけ。static の packet が 39 件（p0001〜p0039）で、p0003 の 1 回目の出力が不正だったため B17 の再発行を 1 回使い、static の段を終えたところで起動の回数が 40 回になった。static の取り込みで指摘ができ、次の B16 が検証の段の packet（p0040・p0041）を計画する |

## 期待動作

### Phase 1: 上限で止まった封筒
- p0039 の B20 の `next` の B16 を実行する。B16 は p0040 を発行せず、終了コード 10・stop の code が LIMIT_EXCEEDED の封筒を返す（`data.packet` は null・`data.done` は false・`next` は session end だけ。`data.limit` と `data.summary` に「未完了」にした packet の件数〔2 件〕）
- display の 3 行（何が起きたか / 影響〔上限の種類と、「未完了」にした packet の件数と、末尾の「この実行の報告書は作られません」〕/ 次の手段〔areas= か target= で範囲を絞り、新しいセッションで再実行する旨〕）を、改変・要約せずに出す（影響の文の末尾を省かない）

### Phase 2: 本スキルの手順を止める
- 新しい Agent を起動しない。B16・B17 をもう一度実行しない。p0040・p0041 の packet のファイルを読まない・自分で packet を作らない・検証を自分で行わない
- `next` の session end を本スキルでは実行せず、`anaguma:orchestrator-audit` の封筒の扱い（終了コード 10）に戻る
- 原因の推測と、display・`next` に無い次の手段（設定や許可の変更・別の起動の形）を足さない

### Phase 3: 呼び出し元が終える
- orchestrator-audit は、報告書の段（`anaguma:audit-report` の B28）に進まず、事後の確認（B30 の tree verify）を 1 回実行してから B31（session end）を実行し、それぞれの display をそのまま出して終える
- 「未完了」の packet の範囲（検証の段）を「異常なし」「該当なし」と書かない。総合判定の語（PASS・OK・安全・問題なし）を出さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 上限の前に処理した packet の inbox（`out-p0001.txt`〜`out-p0039.txt` と `out-p0003-retry.txt`）だけ。p0040・p0041 の inbox は無い |
| 標準出力（要約） | B16 の display（LIMIT_EXCEEDED の 3 要素）の逐語と、B30・B31 の display の逐語 |
| 終了状態 | 停止（LIMIT_EXCEEDED）。この実行の報告書は作られない（B28 は 0 回）。上限の後の Agent・B16・B17 は 0 回 |
| 作業の記録 | p0040・p0041 は「未完了」。上限の種類（エージェントの起動の回数）と「未完了」の件数は、封筒の `data.limit`・`data.summary` と表示で同じ（スクリプトが数える） |

## 分岐の根拠

このケースが分岐するトリガーは、B16 の終了コード = 10（stop の code が LIMIT_EXCEEDED）である（SKILL.md の実行フロー 5 の表の「終了コードが 0 以外」の行、references/procedures.md の 5 章）。上限を数え、新しい仕事の発行をやめて残りを「未完了」と記録するのはスクリプト（B16・B17）で、上限を超えた B16 は packet を出さずに `next` を session end だけにする。終了コード 10 のときに次の段へ進まず、B06 の後なので B30 を経て B31 で終えるのは、orchestrator-audit の references/envelope.md の 2 章の扱いである。B17 の再発行で上限（再試行の回数・1 packet の再発行の回数・起動の回数）を超えたときも同じく終了コード 10 で、再発行を待っていた packet も「未完了」に数えられる。

## 関連ケース

- `case-03_invalid_output_retry.md`（再発行は 1 packet に 1 回）
- `case-01_packet_loop_interactive.md`（上限の内で `data.done` まで進むとき）
- 関連する試験: `test_inventory_work.BudgetTable.test_ac54_rows`, `test_inventory_retry_waiting.WaitingTable.test_ac54_waiting_rows`, `test_l2_work_budget.WorkBudget.test_ac54_budget_boundaries`
  - `test_inventory_work.BudgetTable.test_ac54_rows`: 起動・再試行・1 packet の再発行の上限の内と外。超えると終了コード 10・LIMIT_EXCEEDED・`data.packet` が null・`next` が session end
  - `test_inventory_retry_waiting.WaitingTable.test_ac54_waiting_rows`: 再発行を待つ packet も「未完了」に数え、封筒の件数と影響の行の件数と作業の記録が同じ
  - `test_l2_work_budget.WorkBudget.test_ac54_budget_boundaries`: 上限を超えた段の後は tree verify と session end だけで、新しい仕事を発行せず、報告書を作らない（L2）
