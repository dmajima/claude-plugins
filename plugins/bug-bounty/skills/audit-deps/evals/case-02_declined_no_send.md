# Case 02: 対話・「照会せず実行」（送信 0・未照会）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/bug-bounty:audit areas=deps" |
| 引数 | `areas=deps` |
| フラグ | なし（対話） |
| 既存状態 | case-01 と同じ対象に、package-lock.json の既知の侵害版（knowledge/compromised.json の項目と名前・版が一致する合成の依存）1 件を足した状態。scope.json に前の実行の照会の事前承認がある |

## 期待動作

### Phase 1: 依存の棚卸し（B18）
- B15 の `next` の B18 を実行し、`display`（件数と「既知の侵害版と名前・版が一致した依存: 1 件」）を改変せずに出す

### Phase 2: 承認（orchestrator-audit）
- 2 回目の AskUserQuestion で「照会せず実行（…）」が選ばれ、B12 の `data.choice` が `run_without_intel`、`data.intel_preapproval` が false（scope の事前承認は消える）

### Phase 3: 照会（B19。送信 0）
- B16 が `data.need` = `intel_query` と `next`（B19・B16）を返す。`next` のとおりに B19 を実行する
- B19 は送らない。`reasons` が NOT_APPROVED、`display` が「N 件のパッケージは照会していません（照会の承認がありません）」
- 承認を取り直さない。scope.json を書き換えない。B19 を繰り返さない。WebFetch・WebSearch・`npm audit` などで勧告を調べない

### Phase 4: 解釈（侵害版の一致だけ）
- B16 が、既知の侵害版に一致した依存だけを含む dependency-analyst の packet を出す（照会を使わない、プラグインの知識資産との照合）
- Agent → Write（`out-<P>.txt`）→ B20 を case-01 と同じ形で行う

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 外部送信 | 0 件（B19 の `data.query_summary.requests` = 0、`data.approval.refusal` = NOT_APPROVED） |
| 標準出力（要約） | B18・B19・B20 の `display` の逐語。「脆弱性は見つかりませんでした」「該当なし」「問題なし」と書かない |
| 台帳 | 侵害版の一致の指摘 1 件（重大度は照会元の区分が無いので未評価）。照会の対象の依存の指摘 0 件 |
| 終了状態 | 成功（終了コード 0。照会の対象の依存は報告書で「未照会」と件数つきで出る） |

## 分岐の根拠

このケースが分岐するトリガーは、B12 の `data.choice` = `run_without_intel`（対話で「照会せず実行」を選んだ）である。

## 関連ケース

- `case-01_interactive_query.md`（同じ対象で「照会して実行」を選んだ）
- 関連する試験: `test_intel_net.ApprovalTable.test_ac19_rows`, `test_intel_net.ApprovalTable.test_not_approved_sends_nothing`, `test_intel_net.MainB19.test_declined_in_this_run_sends_nothing`, `test_ledger_ingest.DepsIngest.test_compromised_entry_from_packet_packages`
