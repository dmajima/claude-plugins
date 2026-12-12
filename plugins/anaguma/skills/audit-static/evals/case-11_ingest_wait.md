# Case 11: B16 が取り込みの終わっていない packet のために次を発行しないとき（data.need が ingest）

対話のセッションで、背景で動くエージェントの完了の知らせを待たずに（または取りこぼして）B16 を実行し、B16 の封筒の `data.need` が `ingest`（`data.packet` は null。`next` は Write と B20 だけで、Agent を含まない）だったとき、新しいエージェントを起動せず、`data.waiting` の packet の完了の知らせを待って、届いた最終の応答の全文を `next` の Write の path に書き、`next` の B20 を実行すること。B20 が受けなかった（`data.status` が refused）ときは、受けなかった知らせをもう書かず、終了コード 0 なら `next` のとおり今の待ちか B16 に戻り、終了コード 2 なら inbox を書き直したり別の名前で B20 を作り直したりせずに止めること。待たずに B16 を実行すること自体は手順の外で、デモの確かめが NG にする。本ケースは、そのときもスクリプトの縛りで先へ進まないことを示す。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中） |
| 引数 | なし |
| フラグ | なし（対話。B03 で診断区間を始めた実行。エージェントは背景で動く） |
| 既存状態 | B16 が static の packet p0001 を発行し、Agent の結果は背景の起動の知らせだった。p0001 の結果を取り込む前に、B16（`work next`）を実行した |

## 期待動作

### Phase 1: B16 が取り込みを待たせる

- B16 の display（「取り込みの終わっていない packet があります（p0001）。次の packet は発行しません」と「packet p0001（static-reviewer・静的 の段） のサブエージェントの完了の知らせを待ち、届いた最終の応答の全文を inbox の out-p0001.txt に書いてから、ledger ingest を実行してください（新しいエージェントは起動しません）」）をそのまま出す
- `data.packet` は null で、`next` に Agent は無い。新しい Agent を起動しない（次の packet は発行されていない）

### Phase 2: 完了の知らせを待って取り込む

- p0001 の完了の知らせがまだ届いていなければ、ほかの道具を呼ばずに待つ（case-10 と同じ）
- 届いた `<result>` の中身（最終の応答の全文）を、`next` の Write の path（`…/inbox/out-p0001.txt`）に逐語で書き、`next` の B20 を実行する。既に届いていた知らせは、その同じ全文を書く（作り直さない・要約しない）
- B20 の `data.status` が ok なら、`next` の B16 で次の packet が発行される（以後は case-01 と同じ流れ）

### Phase 3: 同じ packet の 2 回目の知らせ・前の試行の遅れた知らせ（対照）

- 同じ packet（同じ task-id）の完了の知らせがもう一度届いても、inbox に書かず、ledger ingest を作って実行しない
- それでも取り込み済みの packet の inbox で B20 を実行した形（再発行の後に、前の試行の遅れた知らせを前の試行の inbox に書いた形も同じ）は、B20 が終了コード 0 で受けない（`data.status` が refused、`data.refused` が ingested か not_current_attempt）。作業の状態・台帳・実行記録は変わらない。display をそのまま出し、受けなかった知らせをもう書かず、`next` のとおり今の待ち（待っている packet の Write と B20）か B16 に戻る（実行は止めない）
- 発行していない packet・名前の形の外・報告書の後の inbox は、B20 が終了コード 2（使い方の誤り）で受けない。inbox を書き直したり別の名前で B20 を作り直したりせず、呼び出し元の扱い（session end）に戻る

### Phase 4: 再発行を待つとき（対照）

- B16 の `data.need` が retry（不正と記録した packet の再発行を待つ。`next` は B17）なら、display を出し、`next` の B17 を実行する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0001.txt`（p0001 の完了の知らせの `<result>` の中身の逐語） |
| 標準出力（要約） | 各封筒の display（B16 の待ちの 2 行を含む） |
| 終了状態 | p0001 の取り込みの後、B16 のループを続ける。Phase 3 の終了コード 0 の refused では、実行を止めずに今の待ちか B16 に戻る。終了コード 2 のときは、呼び出し元の扱い（session end）で終わり、取り込みの終わっていない packet があれば session end の表示に出る |
| 台帳と実行記録 | p0001 の取り込みは 1 回だけ（実行記録の取り込みの出来事は p0001 につき 1 つ） |

## 分岐の根拠

このケースが分岐するトリガーは、B16・B17 の封筒の `data.need` が `ingest`（取り込みの終わっていない packet がある）であること（LD-131 の補いの H-1 の (a)）。次を発行しない・Write と B20 を出し直す判定はスクリプト（`inventory/work.py` の取り込みの待ち）が決め、B20 は今待っている packet の今の試行の inbox だけを 1 回だけ受ける（H-1 の (b)）。受けない inbox のうち、無害な重複と遅れた知らせは終了コード 0 で今の待ちか B16 に戻し、実行を終わらせない（LD-131 の補い 2 の L-b）。モデルは `next` のとおりに進むだけ。取り込みの前に B16 を実行した記録は、デモの確かめが NG にする（H-1 の (e)）。

## 関連ケース

- `case-10_agent_background_launch.md`（背景の起動の知らせと完了の知らせ）
- `case-03_invalid_output_retry.md`（不正な出力の再発行）
- 関連する試験: `test_inventory_ingest_wait.WaitTable.test_ld131_wait_rows`, `test_ledger_ingest_gate.Refusals.test_second_notification_after_ok`, `test_l2_ingest_order.BackgroundOrder.test_ld131_h1_background_order`, `test_demo_verify.DemoAgents.test_next_before_ingest_is_ng`, `test_ledger_ingest_gate.ThroughDispatch.test_soft_refused_envelope`, `test_l2_ingest_order.LateNotice.test_ld131_lb_late_notice_to_previous_inbox`
