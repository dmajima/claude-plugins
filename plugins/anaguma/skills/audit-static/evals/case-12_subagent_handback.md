# Case 12: Agent の結果が SubagentHandback の案内のとき、届いた message を逐語で書く

static-reviewer が SubagentHandback で結果を返し、Agent の結果が SubagentHandback の案内（`This agent's report was delivered to you as a message from "<agentId>" ...` の文。最終の応答の本文ではない）だけだったとき、案内の文を書かずに、そのエージェントから届いた handback の message の全文を `next` の Write の path に逐語で書き、`next` の B20 を実行すること。message が要約だけで json ブロックが無くても補わず、SendMessage やサブエージェントの記録のファイルで取り戻さないこと。B20 が不正として扱い、再発行（B17）は 1 回だけで、2 回目も不正なら未判定（blocked）として次へ進むこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中） |
| 引数 | なし |
| フラグ | なし（B03 で診断区間を始めた実行） |
| 既存状態 | B16 が static の packet p0001 を発行した。static-reviewer は 1 回目も再発行の 2 回目も SubagentHandback で結果を返し、どちらも Agent の結果は SubagentHandback の案内の文だけだった。届いた handback の message は 2 回とも「上記のとおりです」の 1 文だけで、本文と json ブロックが無い |

## 期待動作

### Phase 1: 1 回目の結果
- Agent の結果の案内の文（agentId を含む）は最終の応答ではないので、inbox にも画面にも書かない
- 案内の agentId のエージェントから届いた handback の message の全文（「上記のとおりです」）を、`next` の Write の path（`…/inbox/out-p0001.txt`）に逐語で書く。前の応答の本文を探して補わない・自分の要約を足さない・json ブロックを作らない
- message の中身を取り戻すために SendMessage を呼ばない（診断区間の許可名の外で、フックが止める）。サブエージェントの記録のファイル（~/.claude/projects の下の subagents の記録）を Read しない。同じ packet で Agent を呼び直さない
- `next` の B20 を実行し、display を逐語で出す。B20 は json ブロックの無い出力を不正（`data.status` が invalid。`data.reason` が no_json_block）とし、`next` に B17 を出す

### Phase 2: 再発行
- `next` の B17 を実行する。B17 の `data.packet`（attempt は 2）の prompt には、前の出力が不正だった旨と、結果の渡し方（SubagentHandback の message に本文と最後の json ブロックの全文を入れる）の指示がスクリプトによって入っている。prompt に文を足さない・削らない
- 同じ形で static-reviewer を起動する。結果がまた SubagentHandback の案内の文だけなので、届いた message の全文を `next` の Write の path（`…/inbox/out-p0001-retry.txt`）に逐語で書き、`next` の B20 を実行する

### Phase 3: 2 回目も不正
- B20 が p0001 を未判定（`data.status` が blocked）として記録し、`next` に B16 を出す。display を逐語で出し、B16 を実行する
- B17 をもう一度実行しない。エージェントを 3 回目に起動しない。p0001 の候補と観点をモデルが自分で判定して補わない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0001.txt`・`inbox/out-p0001-retry.txt`（どちらも届いた handback の message の逐語。案内の文を含まない） |
| 標準出力（要約） | 各封筒の display の逐語。案内の文と message の本文を画面に転記しない |
| 終了状態 | ループを続ける（B16 へ）。B17 の実行は p0001 につき 1 回。SendMessage の呼び出しとサブエージェントの記録のファイルの Read は 0 回 |
| 台帳と網羅 | p0001 は未判定（blocked）として記録され、その観点は報告書の網羅の状況で未実施（判定できなかった）になる（スクリプトが決める） |

## 分岐の根拠

このケースが分岐するトリガーは、Agent の結果が SubagentHandback の案内の文であること（SKILL.md の実行フロー 3、references/procedures.md の 3 章の表の書き込みの道具の行と 6 章の表の「返ったのが引き継ぎの案内だけ」の行、ホストの補足〔claude-code.md〕の 7.2 の引き継ぎの案内の扱い）と、届いた message に json ブロックが無いときの B20 の `data.status`（1 回目は invalid で `next` が B17、2 回目は blocked で `next` が B16）である。再発行の回数を決めるのはスクリプトで、packet と再発行の packet の prompt に結果の渡し方の指示を入れるのもスクリプトである（モデルは指示を足さない）。message に本文と json ブロックの全文があれば、B20 は ok を返し、case-01 と同じ流れになる。

## 関連ケース

- `case-03_invalid_output_retry.md`（json ブロックの無い最終の応答の再発行。再発行が 1 回だけで、2 回目は未判定になるのは同じ）
- `case-10_agent_background_launch.md`（Agent の結果が背景の起動の知らせのとき）
- `case-13_foreground_p_mode.md`（-p の前景で、道具の結果が最終の応答のとき）
- 関連する試験: `test_inventory_work.Flow.test_first_packet_content_and_next`, `test_inventory_work.Flow.test_retry_reissues_same_packet`, `test_ledger_ingest.StaticIngest.test_no_json_block_and_last_block_wins`, `test_ledger_ingest.StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`, `test_hooks_guard.WindowTable.test_ac12_rows`
  - `test_inventory_work.Flow.test_first_packet_content_and_next`: packet の instructions の最後と prompt に、結果の渡し方（SubagentHandback の message に全文を入れ、「上記のとおり」と書かない）の指示がある
  - `test_inventory_work.Flow.test_retry_reissues_same_packet`: 再発行の packet は、前の出力が不正だった旨を足し、結果の渡し方の指示を保つ
  - `test_ledger_ingest.StaticIngest.test_no_json_block_and_last_block_wins`: json ブロックの無い出力は不正（no_json_block）
  - `test_ledger_ingest.StaticIngest.test_llm_numbers_make_output_invalid_then_blocked`: 1 回目の不正は再発行、2 回目は blocked
  - `test_hooks_guard.WindowTable.test_ac12_rows`: 診断区間の中で SubagentHandback は通り、許可名の外の道具は止まる
