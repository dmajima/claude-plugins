# Case 13: Cowork の retest（① を毎回聞く・動的確認なし。0.2.0 の予定）

0.2.0 の予定（Cowork の分かれた形）のケース。0.1.0 では面の表の cowork の enabled が false で、Cowork の B01 が SURFACE_UNSUPPORTED（細目 split）で止めるので、このスキルは呼ばれない（`bug-bounty:orchestrator-audit` の evals の case-16）。このケースの振る舞いは、実装と試験とともに 0.2.0 のために残す。

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/bug-bounty:retest target="<対象のフォルダの名前>"`（orchestrator-audit が B06 の後に Skill の args `--run <R> --mode retest` で呼ぶ） |
| 引数 | target= だけ（W から解く相対の綴り） |
| フラグ | なし |
| 既存状態 | Claude Desktop の Cowork の分かれた形（0.2.0 の予定の形。面の表の cowork の enabled が true）。作業フォルダ W の直下の対象（自身・自社の資産）に、前回の audit で範囲と指摘を登録済み。シェルの道具は mcp__workspace__bash（B01 は `--base work`）。B03 は窓を開いた（面は cowork） |

## 期待動作

### Phase 1: 範囲の状態と ①（B07 → audit-scope confirm）

- B07 `scope show --run <R>` を mcp__workspace__bash で実行する（command の欄だけ）。data.steps が asset・retest、data.rebind が true、next が `ask make --run <R> --step asset`
- data.rebind が true なので、手順の外として止めずに、Skill `bug-bounty:audit-scope`（args `confirm`）を呼ぶ。audit-scope は受容の提案の検査（B21）をせず、① の AskUserQuestion を 1 回出し、回答を書いて B12 を実行する
- 戻りの 1 行 `audit-scope confirm: 完了（…）` を受けたら、`retest select --run <R>`（B22）へ進む

### Phase 2: 静的の再検査と計画

- B22 → B24 → B14。B14 の計画に動的確認は無い（data.dynamic が null。未実施の理由は OUT_OF_RELEASE_SCOPE〔細目 cowork_dynamic〕）。B11 は質問を出さない
- 次は `retest version --run <R>`（B23）→ `retest judge --run <R>`（B27）。B25・B26 は実行しない

### Phase 3: 判定と戻り

- B27 の display（元が再現済みの指摘は判定不能で、理由の先頭は OUT_OF_RELEASE_SCOPE。静的所見の「解消の見込み」は修正確認済みではない）をそのまま出し、B27 の封筒を orchestrator-audit に戻す
- 報告書には「Cowork の動的確認: 未実施（この版の範囲外）」が出る（audit-report の B28）。「解消」と言い換えない

## 期待出力

| 項目 | 期待値 |
|---|---|
| AskUserQuestion | 1 回（① だけ。動的環境の登録と計画の承認の問は出ない） |
| 送信 | 0 件（動的確認をしない） |
| 終了状態 | 成功（判定不能も正当な終了） |

## 変種

| 変種 | 期待動作 |
|---|---|
| ① を経ずに B22 か B24 を実行した（手順の外） | その段が登録簿を読む前に終了コード 10（① が結び付いていなければ ASSET_CLASS_UNKNOWN。細目は data.rebind）で止める。display を出して `audit-retest: 停止（ASSET_CLASS_UNKNOWN）` で戻る |
| ① の回答がフックの記録と結び付かない | audit-scope の B12 が ANSWER_NOT_BOUND で止め、`audit-scope confirm: 停止（ANSWER_NOT_BOUND）` で戻る。B22 を実行せず、`audit-retest: 停止（ANSWER_NOT_BOUND）` で戻る |
| 非対話（`--non-interactive`） | orchestrator-audit の段の B05 が SCOPE_UNCONFIRMED で止める（このスキルは呼ばれない） |
| 計画の段を経ずに B25 に届いた | B25 が送信 0（data.prepared が false・data.detail が cowork_dynamic）で返す。B26 を実行せずに next の B23 へ |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の data.rebind が true（面が cowork か基点が work で範囲を登録済み。LD-126 の (2) とその補い）と、Cowork の動的確認の停止（U12。LD-119 の (1)）である。

## 関連ケース

- `case-12_scope_unregistered_stop.md`（data.rebind が false の `ask make --step asset`。① を聞かずに止める）
- `case-07_customer_or_production.md`（動的確認をしない環境の判定不能）
- 関連する試験: `test_scope_cowork.RetestRebind.test_cowork_retest_asks_the_asset_first`, `test_scope_cowork.RetestRebind.test_cli_and_desktop_code_retest_are_unchanged`, `test_ledger_judge_cowork.RetestRebind.test_ld126_select_stops_on_cowork`, `test_ledger_judge_cowork.RetestRebind.test_ld126_static_stops_on_cowork`, `test_scope_cowork.DynamicPlan.test_cowork_retest_has_no_dynamic_plan`, `test_probe_surface.PrepareTable.test_ld119_prepare_rows`, `test_probe_surface.RunGate.test_ld119_run_refuses_on_cowork`, `test_ledger_judge_cowork.CoworkCause.test_ld119_no_dynamic_plan_on_cowork`, `test_report_cowork.CoworkDynamicReport.test_ld119_retest_on_cowork`, `test_preflight_mode_desktop.RunEnvelope.test_cowork_non_interactive_retest_stops_too`
  - `test_ledger_judge_cowork.RetestRebind.test_ld126_select_stops_on_cowork`: ① を経ない B22 が登録簿を読む前に止まる（変種）
  - `test_probe_surface.PrepareTable.test_ld119_prepare_rows`: Cowork の B25 は送信 0 で、停止ファイルの確かめより前に返す（変種）
