# Case 05: seed の外の候補と網羅の閉包

static-reviewer が seed の外の候補（candidate_id が null）を出し、さらに一部の観点を「対象外」と提案し、照合できない引用を含めたとき、本スキルが応答をそのまま渡し、取り込みと網羅の扱いをスクリプトに委ねること。モデルが「異常なし」と書き足さないこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | p0001 の応答の items: seed の外の指摘 1 件（path と逐語の quote つき）・対象の内容と一致しない quote の指摘 1 件・packet の一覧の外の viewpoint_id の項目 1 件。coverage: 1 つの観点が `not_applicable` |

## 期待動作

### Phase 1: 受け渡し

- 応答を手直しせずに `inbox/out-p0001.txt` に書き、B20 を実行する。モデルが quote を直したり、ID を一覧の中の値に書き換えたりしない
- 対象のファイルをモデルが自分で読んで、判定を補わない

### Phase 2: 取り込みの結果

- B20 の display（「…取り込まなかった項目 2 件（未検証の引用など）・未判定 … 件」）をそのまま出す
- seed の外の指摘はスクリプトが推定（tentative）で取り込み、検証キューに入る
- `not_applicable` を提案された観点は、スクリプトが未判定（エージェントの除外の提案）として扱う。モデルはその観点を「対象外」「異常なし」と言わない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0001.txt`（応答の逐語） |
| 標準出力（要約） | B20 の display の逐語。診断範囲は報告書（B28）に出て、未実施があれば「未完了」になる |
| 終了状態 | ループを続ける。台帳に入るのは照合できた seed の外の指摘だけ |

## 分岐の根拠

このケースが分岐するトリガーは、エージェントの出力の中身（candidate_id が null の項目・照合できない quote・一覧の外の ID・LLM の除外の提案）である。本スキルの動作は分岐せず、取り込みと網羅の判定はスクリプトが行う（references/rules.md の 3 章・4 章・6 章）。

## 関連ケース

- `case-04_verifier_phase.md`（取り込まれた seed の外の指摘が検証に回る）
- 関連する試験: `test_ledger_ingest.StaticIngest.test_outside_seed_is_tentative_and_secret_seed_has_no_snippet`, `test_ledger_ingest.StaticIngest.test_unverified_quote_is_not_ingested`, `test_ledger_ingest.StaticIngest.test_ids_outside_packet_are_blocked`, `test_ledger_ingest.StaticIngest.test_llm_exclusion_is_blocked`, `test_ledger_quote.QuoteTable.test_ac21_rows`, `test_ledger_coverage.CoverageTable.test_ac42_rows`, `test_l2_report.CoverageClosure.test_ac42_viewpoint_changes`, `test_l2_deferred.UnsupportedInputs.test_ac51_not_clean`
  - `test_l2_report.CoverageClosure.test_ac42_viewpoint_changes`: 観点表の増減で診断項目の行が黙って消えない（L2）
  - `test_l2_deferred.UnsupportedInputs.test_ac51_not_clean`: seed の外の言語を「該当なし」にしない（L2）
