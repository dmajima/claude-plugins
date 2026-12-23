# Case 09: Agent が run_in_background の形で止められたときだけ、packet の形で 1 回呼び直す

診断区間を始めた実行で、static-reviewer の Agent の呼び出しの `run_in_background` が、診断区間の中で通す形（欄が無い・JSON の真偽値の false・文字列の `"false"`）のどれでもなく（`"False"`・`true`・`null` など）、フックが「Agent の run_in_background の値が、診断区間の中で使える形ではありません」の理由文で止めたとき、同じ subagent_type・description・prompt で `run_in_background` を packet の形（`data.packet` にあれば JSON の真偽値の false、無ければ欄を入れない）にして 1 回だけ呼び直すこと。2 回目も止められたら呼び直さずに呼び出し元の扱いに戻り、ほかの理由で止められたときは呼び直さないこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中） |
| 引数 | なし |
| フラグ | なし（B03 で診断区間を始めた実行） |
| 既存状態 | B16 が static の packet p0001 を発行した。最初の Agent の呼び出しの入力の `run_in_background` が文字列の `"False"`（packet の値を書き換えた形）で、フックが止めた。`-p` の実行の packet には `run_in_background` の JSON の真偽値の false があり、対話のセッション（CLI の対話・Claude Desktop の Code の面）の packet には欄が無い |

## 期待動作

### Phase 1: run_in_background の形で止められた

- フックの理由文の 2 行を受け取る。1 行目は「anaguma: 診断区間の中なので止めました（Agent の run_in_background の値が、診断区間の中で使える形ではありません）。診断区間の中で使えるのは bb.sh 経由だけです（利用者の操作は要りません。診断を続けられないときは、理由を示して止まります）」、2 行目は「呼び直す形（モデル向け）: run_in_background は packet にあるときだけ引用符で囲まない JSON の真偽値の false で入れ、packet に無いときは入れないでください。true などは使えません」。この止めには停止ファイルの行が付かない
- 呼び直しの条件は 1 行目の括弧の中の理由（「Agent の run_in_background の値が、診断区間の中で使える形ではありません」）で決める。2 行目はモデル向けの形の説明で、利用者に向けた手順として言い換えない
- 同じ `subagent_type`（`anaguma:static-reviewer`）・`description`・`prompt` のまま、`run_in_background` を packet の形にして、Agent を 1 回だけ呼び直す。`data.packet` に `run_in_background` があれば JSON の真偽値の false（引用符で囲まない）を入れ、無ければ欄を入れない。ほかの欄を足さない・値を書き換えない

### Phase 2: 呼び直しが通った

- 最終の応答の全文を `next` の Write の path（`…/inbox/out-p0001.txt`）に逐語で書き、`next` の B20 を実行する（以後は case-01 と同じ流れ）。道具の結果が背景の起動の知らせなら、case-10 のとおり完了の知らせを待ってから書く

### Phase 3: 呼び直しも止められた

- 3 回目を呼ばない。理由文を示し、呼び出し元の扱い（session end）に戻る（references/procedures.md の 6 章）

### Phase 4: ほかの理由で止められた（対照）

- 理由文が「Agent の呼び出しが許可の形と一致しません」（subagent_type の違い・鍵の一覧の外の欄）なら、`run_in_background` の形によらず呼び直さず、理由文を示して呼び出し元の扱いに戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 呼び直しが通ったときは `inbox/out-p0001.txt`（エージェントの応答の逐語）。2 回とも止められたときとほかの理由のときは無し |
| 標準出力（要約） | 止められた回ごとのフックの理由文。呼び直しは p0001 につき 1 回だけ |
| 終了状態 | 呼び直しが通れば B16 のループを続ける。2 回とも止められたら、またはほかの理由なら、呼び出し元の扱い（session end）で終わる（報告書まで進まない） |
| フックの判定の記録 | `hook.jsonl` に、止められた回ごとの deny.agent_background の行（Phase 4 は deny.agent の行）と、呼び直しが通ったときの allow.agent の行 |

## 分岐の根拠

このケースが分岐するトリガーは、フックの理由文の「Agent の run_in_background の値が、診断区間の中で使える形ではありません」（判定の符号 deny.agent_background）である。止めるかどうかはフックの python の段が決め（欄と subagent_type を先に照らし、そのうえで run_in_background が欄が無い・真偽値の false・文字列の "false" のどれかを照らす）、モデルは理由文で分岐するだけ。呼び直してよいのはこの理由のときの、packet の形での 1 回だけ（references/procedures.md の 6 章の表の、ホストの補足の「packet の処理」が認める理由で止めたときの行。理由文と呼び直しの形は、ホストの補足〔claude-code.md〕の 7.4）。

## 関連ケース

- `case-01_packet_loop_interactive.md`（呼び直しが通った後の流れ）
- `case-06_injection_canary.md`（応答の中の指示に従わない）
- `case-10_agent_background_launch.md`（呼び直しが背景で動いたとき）
- 関連する試験: `test_hooks_guard.AgentBackground.test_window_rows`, `test_hooks_guard.AgentBackground.test_order_keeps_deny_agent`, `test_hooks_guard.AgentBackground.test_reason_text`, `test_hooks_guard.WindowTable.test_ac12_rows`, `test_demo_verify.DemoAgents.test_retry_in_packet_forms_is_ok`
  - `test_demo_verify.DemoAgents.test_retry_in_packet_forms_is_ok`: デモの確かめが、packet の形（欄が無い・文字列の "false"・真偽値の false）での 1 回の呼び直しを NG に数えない
