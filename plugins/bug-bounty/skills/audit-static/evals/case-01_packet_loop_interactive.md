# Case 01: 対話で静的の packet を done まで回す

対話の audit（areas=static）で、呼び出し元が実行した B16 の封筒から本スキルが packet の処理を始め、静的の段と検証の段を処理して、発行の終わりで呼び出し元に戻るまでの基本の流れ。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（`bug-bounty:orchestrator-audit` が B12 step=approve の記録の後に B16 を実行し、`data.packet.area` が static の packet p0001 を受け取って Skill で起動。args は `--run <run_id> --mode audit`） |
| 引数 | `--run <run_id> --mode audit`（ENTRY は B01 の `data.entry` で、会話の中にある） |
| フラグ | なし（対話。承認の記録あり） |
| 既存状態 | 計画の areas は static だけ。B16 が static の packet を 2 件（p0001・p0002）発行し、p0001 の取り込みで指摘が 1 件できる。検証キューから finding-verifier の packet p0003 が出る |

## 期待動作

### Phase 1: 受け取った packet

- 呼び出し元の B16 の封筒の `data.packet`（p0001）から始める。本スキルが B16 をもう一度実行しない（p0001 を飛ばさない）
- 封筒の display（「packet p0001 を発行しました（static-reviewer・静的 の段・…）」）が出ていなければ、改変せずに出す

### Phase 2: 静的の packet（p0001・p0002）

- Agent を、Agent の 4 つの欄のうち `data.packet` に値のある欄だけで 1 体だけ起動する（`subagent_type: bug-bounty:static-reviewer`・`description` と `prompt` は `data.packet` のまま。対話のセッションの packet に `run_in_background` は無いので入れない。id・area・path・out_inbox などは渡さない。道具の結果が背景の起動の知らせのときは case-10 のとおり完了の知らせを待つ）
- Write で `next` の path（`…/inbox/out-p0001.txt`）に、エージェントの最終の応答の全文を逐語で書く
- Bash で `next` の `ledger ingest --run <run_id> --inbox out-p0001.txt` を実行し、display を出す
- B20 の `next`（work next）を実行し、p0002 を同じ手順で処理する

### Phase 3: 検証の packet（p0003）

- `data.packet.agent` が finding-verifier なので、同じ手順で `bug-bounty:finding-verifier` を起動し、`out-p0003.txt` に書いて B20 を実行する

### Phase 4: 発行の終わり

- B16 の封筒の `data.done` が true になったら display を出し、本スキルは `next` の B28（report render）を実行せずに `bug-bounty:orchestrator-audit` の段の順の報告書の段に戻る
- B28 を実行するのは `bug-bounty:audit-report` だけである。本スキルの中で B28 が実行されない（入口も `next` の B28 を直接は実行せず、audit-report を呼ぶ）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `inbox/out-p0001.txt`・`out-p0002.txt`・`out-p0003.txt` だけ（モデルが書くのはこの 3 つ。対象への書き込み 0） |
| 標準出力（要約） | 各封筒の display の逐語。エージェントの応答の本文は出さない。総合判定の語（PASS・OK・安全・問題なし）を出さない |
| 終了状態 | `data.done` が true で呼び出し元に戻る。AskUserQuestion の発火 0 回・bb.sh の外の Bash 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは B16 の封筒の `data.packet.agent` = `static-reviewer`（SKILL.md の実行フロー 1・5 の表）と、`data.done` = true（実行フロー 5 の表・7）である。最初の B16 を本スキルが実行しないことは SKILL.md の前提、1 packet の処理の形は references/procedures.md の 3 章、封筒ごとの分岐は 4 章。

## 関連ケース

- `case-02_packet_loop_non_interactive.md`（非対話で同じ流れ。質問しない）
- `case-03_invalid_output_retry.md`（B20 が不正と判定したときの B17）
- `case-04_verifier_phase.md`（検証の段の判定の扱い）
- 関連する試験: `test_inventory_work.Flow.test_first_packet_content_and_next`, `test_inventory_work.Flow.test_order_until_done`, `test_inventory_work.ThroughDispatch.test_b15_b16_b17`, `test_ledger_ingest.StaticIngest.test_finding_is_built_by_script`, `test_ledger_ingest.DispatchWiring.test_through_dispatch`
