# Case 05: Cowork の顧客の資産は照会しない（自身・自社は照会し、届かなければ許可先の案内。0.2.0 の予定）

0.2.0 の予定（Cowork の分かれた形）のケース。0.1.0 では面の表の cowork の enabled が false で、Cowork の B01 が SURFACE_UNSUPPORTED（細目 split）で止めるので、この段には届かない（`bug-bounty:orchestrator-audit` の evals の case-16）。このケースの振る舞いは、実装と試験とともに 0.2.0 のために残す。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | Claude Desktop の Cowork で "/bug-bounty:audit target=<対象のフォルダの名前> areas=deps" |
| 引数 | `target=<対象のフォルダの名前>`（作業フォルダ W から解く相対の綴り）・`areas=deps` |
| フラグ | なし |
| 既存状態 | Cowork の分かれた形（0.2.0 の予定の形。面の表の cowork の enabled が true。シェルの道具は mcp__workspace__bash。B01 は `--base work`）。対象は W の直下にある受託開発先の顧客の資産で、承諾の記録がある。対象に requirements.txt（公開の依存 10 件）。面の表の外向きの TLS の中継は未観測（unknown） |

## 期待動作

### Phase 1: 承認と照会（B12 → B16 → B19）

- 承認で「照会して実行」を選んでも、B19 は顧客の資産の照会を送らない（宛先を空にし、送信 0）。全件を未照合（out_of_release_scope）として記録する
- `display` に「10 件のパッケージは照会していません（この版の範囲外。未照合で、『該当なし』ではありません）」と「Cowork では、外向きの経路に TLS の中継が無いと確かめるまで、顧客の資産の依存を照会しません（何も送っていません）」と 3 要素が出る。改変せずに出す。`reasons` に OUT_OF_RELEASE_SCOPE（`data.release_scope` の細目 egress_tls_relay）
- 送るための操作（承認の取り直し・scope の書き換え・B19 の繰り返し・WebFetch や curl での照会）をしない。B16 の `next` の 2 つ目（`work next`）へ進む

### Phase 2: 以後

- 照会の結果が無いので、依存の解釈は侵害版の一致だけになる。報告書に「照会していない依存（Cowork の顧客の資産）」の件数が出る（スクリプトが書く）。「該当なし」と言い換えない

## 期待出力

| 項目 | 期待値 |
|-----|---|
| 送信 | 0 件 |
| B19 の `data` | `counts.out_of_release_scope` が 10・`approval.allowed` が空・`approval.refusal` が OUT_OF_RELEASE_SCOPE |
| 終了状態 | 成功（未照合も正当な終了） |

## 変種

| 変種 | 期待動作 |
|-----|---|
| 対象が自身・自社の資産 | 今のとおり照会する。届かなかったときは「N 件のパッケージが判定不能で、『該当なし』ではありません」の後に「Cowork では、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要ります（組織の管理者の設定による）」の 1 行が出る。改変せずに出し、許可先の設定を変えさせる操作や別の照会の手段を試さない |
| CLI か Desktop の Code の面の顧客の資産 | 今のとおり照会する（このケースに当たらない） |

## 分岐の根拠

このケースが分岐するトリガーは、面が cowork か基点が work で、資産区分が顧客であり、面の表の外向きの TLS の中継が none と観測されていないこと（`surface.customer_lookup_allowed` が偽。LD-119 の (2)(3)）である。

## 関連ケース

- `case-01_interactive_query.md`（CLI の照会）
- `case-03_non_interactive_partial.md`（照会の失敗の表示）
- 関連する試験: `test_intel_surface.CoworkQuery.test_ld119_customer_on_cowork_sends_nothing`, `test_intel_surface.CoworkQuery.test_ld119_customer_on_cli_queries_as_before`, `test_intel_surface.CoworkQuery.test_ld119_self_on_cowork_queries_and_guides_on_failure`, `test_intel_surface.CoworkQuery.test_ld119_base_kind_work_without_record`, `test_report_cowork.WithheldIntelReport.test_ld119_withheld_packages_are_counted`, `test_ledger_judge_cowork.Parts.test_ld119_lookup_code_for_withheld_packages`
  - `test_intel_surface.CoworkQuery.test_ld119_self_on_cowork_queries_and_guides_on_failure`: 自身・自社は照会し、失敗のときだけ許可先の案内を出す（変種）
