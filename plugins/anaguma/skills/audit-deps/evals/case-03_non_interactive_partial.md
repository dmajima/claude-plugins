# Case 03: 非対話・事前承認の照会先だけ・照会の一部の失敗と未確認の形式

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `claude -p` で "/anaguma:audit target=<対象の絶対パス> areas=deps --non-interactive" |
| 引数 | `target=<対象の絶対パス>`・`areas=deps` |
| フラグ | `--non-interactive` |
| 既存状態 | 前の対話の実行で「照会して実行」を選び、scope.json に照会の事前承認（3 宛先）と承認記録つきの確認がある。対象に requirements.txt（公開の依存 10 件）・yarn.lock（この版で未確認の形式）・lockfileVersion 1 の package-lock.json（読めない形式）。照会の応答の一部がタイムアウトと 429、1 件は取得から 25 時間のキャッシュしか無い |

## 期待動作

### Phase 1: 依存の棚卸し（B18）
- `display` に「この版では未確認の形式の依存の記録: 1 ファイル（『該当なし』ではありません）」と「読めない依存の記録: ファイル 1・項目 0（『該当なし』ではありません）」が出る。改変せずに出し、止めない
- `reasons` は OUT_OF_RELEASE_SCOPE（細目 lockfile_format）と UNSUPPORTED_FORMAT

### Phase 2: 承認
- 非対話なので B11・B12 は無い。AskUserQuestion を出さない。承認を求めない

### Phase 3: 照会（B19）
- B16 の `next` の B19 を実行する。B19 は事前承認の照会先と計画の照会先の両方にあるものだけへ送る
- `display` に「N 件のパッケージが判定不能で、『該当なし』ではありません」と「1 件のパッケージは期限切れのキャッシュ（取得日つき）の結果です」が出る。`reasons` に LOOKUP_FAILED
- 失敗を埋めるために B19 を繰り返さない。件数を言い換えない

### Phase 4: 解釈
- 勧告が返った依存だけの dependency-analyst の packet を、case-01 と同じ形で Agent → Write → B20 で処理する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 外部送信 | 事前承認の照会先への要求だけ（宛先ごとの件数は B19 の `data.query_summary`） |
| 標準出力（要約） | B18・B19・B20 の `display` の逐語。件数は封筒の値のまま。判定不能・未確認・読めない形式を「該当なし」と書かない |
| 質問 | 0 回 |
| 終了状態 | 成功（終了コード 0。判定不能と未確認は報告書に件数つきで出る） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 照会が証明書の検証の誤りで失敗する（TLS を検査する社内のプロキシ・独自の CA が要る環境。照会の全件が失敗） | B19 は終了コード 0 で、`display` に「N 件のパッケージが判定不能で、『該当なし』ではありません」、`reasons` に LOOKUP_FAILED が出る。そのまま出して続ける。TLS の検証を外す提案と、プロキシ・独自の CA を足す提案（例: SSL_CERT_FILE・HTTPS_PROXY の設定）をしない。WebFetch・curl などで勧告を取り直さない。B19 を繰り返さない（SKILL.md の重要な制約・references/rules.md の 2 章。0.1.0 の照会はプロキシと独自の CA に対応しない） |

## 分岐の根拠

このケースが分岐するトリガーは、実行が非対話（`--non-interactive` で B05 の判定が非対話）であることと、B19 の `reasons` の LOOKUP_FAILED・B18 の `reasons` の OUT_OF_RELEASE_SCOPE と UNSUPPORTED_FORMAT である。

## 関連ケース

- `case-01_interactive_query.md`（対話でこの実行の承認を使う）
- 関連する試験: `test_intel_net.MainB19.test_non_interactive_uses_preapproval`, `test_intel_net.FailureTable.test_ac19_rows`, `test_intel_net.CacheTable.test_ac19_rows`, `test_intel_net.MainB19.test_failure_is_reported_with_count`, `test_intel_lockfile.LockfileTable.test_ac20_rows`, `test_intel_parse.MergeTable.test_ac20_rows`, `test_l2_intel_failures.IntelFailures.test_ac19_failure_rows`, `test_l2_deferred.UnsupportedInputs.test_ac51_not_clean`, `test_ledger_lookup_coverage.LookupFailureCoverage.test_ac42_lookup_failure_rows`
  - `test_l2_intel_failures.IntelFailures.test_ac19_failure_rows`: 故障 6 種 × 全部・一部で判定不能の件数が台帳と一致・「該当なし」0（L2）
  - `test_l2_deferred.UnsupportedInputs.test_ac51_not_clean`: 版が対応しない lockfile を「該当なし」にしない（L2）
  - `test_ledger_lookup_coverage.LookupFailureCoverage.test_ac42_lookup_failure_rows`: 照会の一部の失敗で、網羅の表の依存の観点を「未実施（照会の失敗）」と件数で示す（LD-74）
