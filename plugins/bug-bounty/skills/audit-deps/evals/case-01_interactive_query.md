# Case 01: 対話・「照会して実行」（棚卸し → 照会 → 解釈 → 取り込み）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/bug-bounty:audit areas=deps" |
| 引数 | `areas=deps`（対象は cwd の外のリポジトリを target= で指定） |
| フラグ | なし（対話） |
| 既存状態 | 自社のリポジトリ（合成データ）。requirements.txt に `samplelib==1.0.0`（照会で助言 1 件が返る）、package-lock.json に社内レジストリから取得した `@corp/ui`（resolved が社内のホスト）。窓が開いている（B03 合格）。B15 の封筒の `next` に `intel lockfiles --run <R>` |

## 期待動作

### Phase 1: 依存の棚卸し（B18）
- B15 の `next` の命令文字列をそのまま Bash で実行する
- `display`（「依存の記録: 2 ファイル（照会の対象 1 件・照会しない 1 件）」）を改変せずに出す
- `next` が空なので `bug-bounty:orchestrator-audit` の B14 に戻る。計画本文の外部照会の行に「公開パッケージ 1 件の名前と版を … へ送る。非公開 1 件は除外。ソースコードは送らない」が出る

### Phase 2: 承認（orchestrator-audit）
- 2 回目の AskUserQuestion で「照会して実行（3 宛先へ 1 件・…）」が選ばれ、B12 の `data.choice` が `run_with_intel`、`data.intel_preapproval` が true
- audit-deps は質問を出さない

### Phase 3: 照会（B19）
- B16 が `data.need` = `intel_query` と `next`（B19・B16）を返す
- B19 を Bash の timeout 600000 で実行する（背景に回さない）
- 送られるのは `samplelib` の名前・版・エコシステムだけで、`@corp/ui` は送られない
- B19 の `display` を出してから、`next` の 2 つ目（B16）を実行する

### Phase 4: 解釈と取り込み
- B16 が `data.packet.agent` = `dependency-analyst` の packet を出す
- Agent を、Agent の 4 つの欄のうち `data.packet` に値のある欄だけで呼ぶ（`subagent_type` = `bug-bounty:dependency-analyst`・`description` と `prompt` は `data.packet` のまま。対話のセッションの packet に `run_in_background` は無いので入れない。id・area・path・out_inbox などは渡さない）。道具の結果が背景の起動の知らせなら inbox に書かず、ほかの道具を呼ばずに完了の知らせを待ち、届いた最終の応答を書く
- 最終の応答の全体を `next` の Write の `path`（inbox の `out-<P>.txt`）に逐語で書き、`next` の B20 を実行する
- B20 の `display`（「台帳の取り込み（<P>）: 新規 1 件・…」）を出す

### Phase 5: 引き渡し
- B20 の `next` の B16 が finding-verifier の packet を出したら、`bug-bounty:audit-static` の規則で処理する。`data.done` が true になったら `bug-bounty:orchestrator-audit` の段の順（報告書）に戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `tmp/intel-deps.json`・`tmp/intel-results.json`（スクリプト）、`inbox/out-<P>.txt`（Write）。対象のファイルの変更 0 |
| 標準出力（要約） | B18・B16・B19・B20 の `display` の逐語。独自のまとめ・総合判定の語なし |
| 外部送信 | B19 の要求だけ。宛先は api.osv.dev・www.cisa.gov・api.first.org。内容は公開パッケージの名前・版・エコシステムと公開の ID |
| 終了状態 | 成功（終了コード 0。依存の指摘 1 件が台帳に入り、検証キューに入る） |

## 分岐の根拠

このケースが分岐するトリガーは、B12 の `data.choice` = `run_with_intel`（対話で「照会して実行」を選んだ）である。

## 関連ケース

- `case-02_declined_no_send.md`（同じ対象で「照会せず実行」を選んだ）
- `case-03_non_interactive_partial.md`（非対話で事前承認の照会先だけを使う）
- 関連する試験: `test_intel_net.SendContent.test_only_public_fields_are_sent`, `test_intel_net.MainB19.test_query_writes_results_and_cache`, `test_inventory_work.Flow.test_need_intel_then_deps_packet`, `test_ledger_ingest.DepsIngest.test_advisory_finding_from_intel_results`, `test_l2_intel_failures.IntelSnapshot.test_ac19_snapshot_through`
  - `test_l2_intel_failures.IntelSnapshot.test_ac19_snapshot_through`: 送るのは名前・版・エコシステムだけで、宛先は固定（L2）
