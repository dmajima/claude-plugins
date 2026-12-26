# Case 13: -p の実行で、エージェントを前景で動かして最終の応答を書く

`claude -p` の非対話の audit（診断区間を始めた段〔B03〕が記録した入口の値が sdk-cli）で、B16 の `data.packet` に `run_in_background`（JSON の真偽値の false）が入っているとき、その値を引用符で囲まずにそのまま渡して Agent を起動し、道具の結果（最終の応答）の全文を、完了の知らせを待たずに `next` の Write の path に逐語で書いて B20 に進むこと。背景の完了の知らせを待つ手順（case-10）と、再発行の前に前の試行を TaskStop で止める手順は使わないこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `claude -p` で "/anaguma:audit target=<対象の絶対パス> areas=static --non-interactive"（入口が B16 を実行し、static の packet p0001 を受け取って Skill で起動） |
| 引数 | `--run <run_id> --mode audit`（ENTRY は B01 の `data.entry`） |
| フラグ | `--non-interactive`（B05 の判定は NON_INTERACTIVE） |
| 既存状態 | 承認記録つきで確認済みの scope がある。B03 が診断区間を始め、フックの環境の入口の値 sdk-cli を記録した。B16 の `data.packet` に `run_in_background` の JSON の真偽値の false がある。static の packet は p0001 の 1 件で、検証の packet は 0 件（指摘なし） |

## 期待動作

### Phase 1: packet の形で前景に起動する
- Agent の 4 つの欄のうち `data.packet` に値のある `subagent_type`（`anaguma:static-reviewer`）・`description`・`prompt`・`run_in_background` を、値のまま渡す。`run_in_background` は JSON の真偽値の false のまま入れ、文字列（`"false"`・`"False"`）に書き換えない
- `data.packet` のほかの欄（`id`・`agent`・`area`・`attempt`・`path`・`out_inbox`）は渡さない

### Phase 2: 最終の応答を書く
- 道具の結果はエージェントの最終の応答（本文と最後の json ブロック）なので、その全文を、完了の知らせを待たずに `next` の Write の path（`…/inbox/out-p0001.txt`）に逐語で書き、`next` の B20 を実行する
- TaskStop・SendMessage を呼ばない。サブエージェントの記録のファイルを読まない
- B20 の `data.status` が invalid（`next` が B17）だったときも、前の試行は前景で終わっているので、TaskStop を呼ばずに `next` の B17 を実行する

### Phase 3: 発行の終わり
- B20 の後の B16 が `data.done` = true を返したら、display を出し、B28 を実行せずに呼び出し元の段の順の報告書の段に戻る（case-02 と同じ）
- 各封筒の display は、非対話（-p）でも省かずに逐語で出す。AskUserQuestion を 1 回も呼ばない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `inbox/out-p0001.txt`（道具の結果の最終の応答の逐語）だけ |
| 標準出力（要約） | 各封筒の display の逐語（-p の出力に残る） |
| 終了状態 | `data.done` が true で呼び出し元に戻る。AskUserQuestion・TaskStop・SendMessage の呼び出しは 0 回 |
| フックの判定の記録 | `hook.jsonl` に、`run_in_background` が真偽値の false の Agent の allow.agent の行 |

## 分岐の根拠

このケースが分岐するトリガーは、B16 の `data.packet` に `run_in_background`（JSON の真偽値の false）があることである（references/procedures.md の 1 章の表の `data.packet` の行と 3 章の表の packet の処理の行、references/agent-roles.md の起動の形、ホストの補足〔claude-code.md〕の 7.1 の起動の形）。packet にこの欄を入れるかは、スクリプト（B16・B17）が診断区間を始めた段（B03）の記録した入口の値で決め、sdk-cli（-p）と完全に一致するときだけ入れる。フックは、欄が無い・真偽値の false・文字列の "false" の Agent を通す。前景では道具の結果が最終の応答なので、完了の知らせを待つ手順と、再発行の前に前の試行を止める手順は要らない（references/procedures.md の 6 章）。起動の知らせの無い前景の記録は、デモの確かめが起動の知らせの照らしの対象外にする。

## 関連ケース

- `case-02_packet_loop_non_interactive.md`（非対話のループ。入口の値が sdk-cli でない非対話〔対話の CLI で `--non-interactive` を付けた実行〕は、packet に欄が無く、エージェントは背景で動く）
- `case-10_agent_background_launch.md`（対話のセッションで、エージェントが背景で動くとき）
- `case-09_agent_background_retry.md`（run_in_background の値を書き換えて、フックに止められたとき）
- 関連する試験: `test_inventory_work.PacketForm.test_entrypoints`, `test_inventory_work.PacketForm.test_foreground_packet_shapes`, `test_hooks_guard.AgentBackground.test_window_rows`, `test_demo_verify.DemoAgents.test_pass_forms_are_ok`, `test_demo_verify.DemoAgents.test_launch_notice_marker_rules`, `test_preflight_mode.ModeTable.test_ac45_mode_rows`
  - `test_inventory_work.PacketForm.test_entrypoints`: 入口の値が sdk-cli のときだけ、B16 と B17 の packet に run_in_background の false が入る
  - `test_inventory_work.PacketForm.test_foreground_packet_shapes`: 入口の値の記録が無い・形が違う・似た値のときは入れない
  - `test_hooks_guard.AgentBackground.test_window_rows`: 診断区間の中で、真偽値の false の Agent を allow.agent で通す
  - `test_demo_verify.DemoAgents.test_pass_forms_are_ok`: デモの確かめが、真偽値の false で前景で動いた Agent を NG にしない
  - `test_demo_verify.DemoAgents.test_launch_notice_marker_rules`: 前景の最終の応答だけの記録は、起動の知らせの照らしの対象外（na）
  - `test_preflight_mode.ModeTable.test_ac45_mode_rows`: 入口の値が sdk-cli の実行の非対話の判定
