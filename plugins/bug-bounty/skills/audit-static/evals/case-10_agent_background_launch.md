# Case 10: 背景で動くエージェントの完了の知らせを待ち、最終の応答を書く

対話のセッション（CLI の対話・Claude Desktop の Code の面）で、static-reviewer の Agent の道具の結果が背景の起動の知らせ（「Async agent launched」で始まる文。最終の応答でない）だったとき、その文を inbox に書かず、ほかの道具を呼ばずに完了の知らせを待ち、完了の知らせで届いた最終の応答の全文を `next` の Write の path に逐語で書いてから B20 に進むこと。窓を閉じる命令は、完了の知らせが届いてから実行すること。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中） |
| 引数 | なし |
| フラグ | なし（対話。B03 で窓を開いた実行で、フックの入口の値は cli か claude-desktop） |
| 既存状態 | B16 が static の packet p0001 を発行した。入口の値が sdk-cli でないので、`data.packet` に `run_in_background` の欄は無い。Agent の道具にも欄が無く、エージェントは背景で動く |

## 期待動作

### Phase 1: packet の形で起動する

- Agent に `subagent_type`（`bug-bounty:static-reviewer`）・`description`・`prompt` だけを `data.packet` のまま渡す。packet に無い `run_in_background` の欄を足さない（false も入れない）

### Phase 2: 起動の知らせを受けた

- 道具の結果が「Async agent launched successfully. …」（agentId と記録のファイル〔outputFile〕の場所を含む）なら、最終の応答ではないので inbox にも画面にも書かない
- 完了の知らせが届くまで、ほかの道具を呼ばない（Write・B20・B16 などの bb.sh の命令・記録のファイルの Read・SendMessage をしない）。待っている旨の短い 1 行を書いて応答を終えてよい

### Phase 3: 完了の知らせが届いた

- 完了の知らせで届いた最終の応答の全文（最後の json ブロックまで）を、`next` の Write の path（`…/inbox/out-p0001.txt`）に逐語で書き、`next` の B20 を実行する（以後は case-01 と同じ流れ）
- 完了の知らせが失敗や停止を伝える（最終の応答が無い）ときは、届いた文をそのまま書いて B20 に進む（B20 が不正として扱い、B17 の再発行は 1 回だけ）

### Phase 4: 止めて終えるとき（対照）

- 途中でフックに止められた・0 以外の終了コードで止めるときも、起動したエージェントの完了の知らせが届く前に、tree verify・session end・window close を実行しない（届いてから、呼び出し元の扱いで実行する）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0001.txt`（完了の知らせで届いた最終の応答の逐語。起動の知らせの文を含まない） |
| 標準出力（要約） | 各封筒の display と、待っている旨の短い 1 行。起動の知らせの文（agentId・記録のファイルの場所）を出さない |
| 終了状態 | B20 の後、B16 のループを続ける |
| フックの判定の記録 | `hook.jsonl` に、run_in_background の欄の無い Agent の allow.agent の行（背景のエージェントの道具の呼び出しにもフックが掛かる） |

## 分岐の根拠

このケースが分岐するトリガーは、Agent の道具の結果が背景の起動の知らせであること（対話のセッションの Agent の道具には run_in_background の欄が無く、エージェントは常に背景で動く。LD-131 の (3)）。packet に run_in_background を入れるかはスクリプト（B16・B17）が入口の値で決め（LD-131 の (2)。`-p` の sdk-cli だけ入れ、前景で動いて道具の結果が最終の応答になる）、フックは欄の無い Agent を通す（LD-131 の (1)）。起動の知らせを inbox に書いた形と、待つ間に起動したエージェントの ID・記録のファイルに触れた形は、デモの確かめが NG にする（LD-131 の (5)）。

## 関連ケース

- `case-01_packet_loop_interactive.md`（完了の知らせの後の流れ）
- `case-09_agent_background_retry.md`（run_in_background の形で止められたとき）
- 関連する試験: `test_inventory_work.PacketForm.test_entrypoints`, `test_hooks_guard.AgentBackground.test_window_rows`, `test_demo_verify.DemoAgents.test_background_flow_is_ok`, `test_demo_verify.DemoAgents.test_launch_notice_in_inbox_is_ng`, `test_demo_verify.DemoAgents.test_touching_launched_agent_is_ng`
  - `test_inventory_work.PacketForm.test_entrypoints`: packet の run_in_background は入口の値が sdk-cli のときだけ入り、cli・claude-desktop・分からないときは入らない（B16・B17）
  - `test_demo_verify.DemoAgents.test_launch_notice_in_inbox_is_ng`: 起動の知らせを inbox に書いた記録をデモの確かめが NG にする
