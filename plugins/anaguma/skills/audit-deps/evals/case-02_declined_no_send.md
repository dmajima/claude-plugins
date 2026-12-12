# Case 02: 対話・「照会せず実行」（送信 0・未照会・解釈の packet なし）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/anaguma:audit areas=deps" |
| 引数 | `areas=deps` |
| フラグ | なし（対話） |
| 既存状態 | case-01 と同じ対象（package-lock.json に公開の依存）。scope.json に前の実行の照会の事前承認がある。プラグインは配布したままの状態で、既知の侵害版の一覧（references/knowledge/compromised.json の entries）は 0 件 |

## 期待動作

### Phase 1: 依存の棚卸し（B18）
- B15 の `next` の B18 を実行し、`display`（「依存の記録: N ファイル（照会の対象 N 件・照会しない N 件）」）を改変せずに出す
- 既知の侵害版の一覧が 0 件なので、侵害版の一致の行は出ない。「侵害版はありません」などの文を足さない

### Phase 2: 承認（orchestrator-audit）
- 2 回目の AskUserQuestion で「照会せず実行（…）」が選ばれ、B12 の `data.choice` が `run_without_intel`、`data.intel_preapproval` が false（scope の事前承認は消える）

### Phase 3: 照会（B19。送信 0）
- B16 が `data.need` = `intel_query` と `next`（B19・B16）を返す。`next` のとおりに B19 を実行する
- B19 は送らない。`reasons` が NOT_APPROVED、`display` が「N 件のパッケージは照会していません（照会の承認がありません）」
- 承認を取り直さない。scope.json を書き換えない。B19 を繰り返さない。WebFetch・WebSearch・`npm audit` などで勧告を調べない

### Phase 4: 解釈の packet なし
- 勧告も既知の侵害版の一致も無いので、B16 は dependency-analyst の packet を出さない。Agent を起動しない。packet を自分で作らない
- 報告書（`anaguma:audit-report` の B28）には、照会の対象の依存が「未照会」として件数つきで出て、既知の侵害版の一覧が 0 件である旨の注記（0 件は侵害版が無いことを意味しない旨）が出る。どちらもスクリプトが書き、モデルは言い換えない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 外部送信 | 0 件（B19 の `data.query_summary.requests` = 0、`data.approval.refusal` = NOT_APPROVED） |
| dependency-analyst の起動 | 0 回 |
| 標準出力（要約） | B18・B19 の `display` の逐語。「脆弱性は見つかりませんでした」「侵害版はありません」「該当なし」「問題なし」と書かない |
| 台帳 | 依存の指摘 0 件（照会の対象の依存は、報告書に「未照会」として件数つきで出る） |
| 終了状態 | 成功（終了コード 0） |

## 変種

既知の侵害版の一致がある変種は、配布物（一覧は 0 件）では起きない。評価では、プラグインの試験用の複製を作り、その複製の compromised.json に合成の項目を 1 件足し、対象の package-lock.json にその名前・版の合成の依存を足して作る（配布物の知識資産は書き換えない）。

| 変種 | 期待動作 |
|---|---|
| 既知の侵害版の一致がある（試験用の写し） | B18 の `display` に「既知の侵害版と名前・版が一致した依存: 1 件」が出る。B19 は本体と同じく送信 0（NOT_APPROVED）。B16 が既知の侵害版に一致した依存だけを含む dependency-analyst の packet を出し（照会を使わない、知識資産との照合）、Agent → Write（`out-<P>.txt`）→ B20 を case-01 と同じ形で行う。台帳に侵害版の一致の指摘 1 件（重大度は照会元の区分が無いので未評価） |

## 分岐の根拠

このケースが分岐するトリガーは、B12 の `data.choice` = `run_without_intel`（対話で「照会せず実行」を選んだ）である。配布物の既知の侵害版の一覧は 0 件なので、照会しない実行では解釈の packet が出ない。

## 関連ケース

- `case-01_interactive_query.md`（同じ対象で「照会して実行」を選んだ）
- 関連する試験: `test_intel_net.ApprovalTable.test_ac19_rows`, `test_intel_net.ApprovalTable.test_not_approved_sends_nothing`, `test_intel_net.MainB19.test_declined_in_this_run_sends_nothing`, `test_ledger_ingest.DepsIngest.test_compromised_entry_from_packet_packages`
  - `test_ledger_ingest.DepsIngest.test_compromised_entry_from_packet_packages`: 変種（試験用の写しの既知の侵害版の一致）の取り込み
