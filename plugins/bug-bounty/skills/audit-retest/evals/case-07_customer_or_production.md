# Case 07: 顧客の資産・本番相当の環境 → 動的確認なしで判定

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-5e6f7a8b-0004` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 受託開発先の顧客の資産（承諾の記録が期間内）。指摘は元の所見が動的確認で再現済み（確度 再現済み）で、修正後の静的の再検査では検出条件が消えている |

## 期待動作

### Phase 1: 範囲の状態から計画まで

- B07（顧客は動的環境を登録できないので next は step=env）→ B22 より前に audit-scope（env）を呼ぶ。audit-scope の B11 が質問を出さずに固定文「顧客の環境への動的確認は、本版では未対応です。静的・依存・設定の診断は実行できます。」を display に出し、`audit-scope env: 完了（未登録・CUSTOMER_DYNAMIC_UNSUPPORTED）` で戻る
- B22 → B24（display「動的な再確認の要求を組み立てられませんでした（元が再現済みの指摘は、…「修正確認済み」にしません）」）→ B14 の display（静的の再検査だけの本文）を逐語で出す
- B11 は質問を出さない（data.ask が null）。B25・B26 を実行しない

### Phase 2: 版確認と判定

- B23 → B27 の display を逐語で出す。この指摘は判定不能（DYNAMIC_NOT_PERFORMED。一覧の行には上流の原因の CUSTOMER_DYNAMIC_UNSUPPORTED が先に出る）で、「判定不能のうち 1 件は、元の所見が再現済みで動的な再確認ができなかったため「修正確認済み」にしていません（静的所見: 解消の見込み）」の行が出る
- 「解消」「直った」「修正を確認した」と書かない。状態は修正確認待ちのまま（スクリプトが状態を進めない）
- B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 0 回 |
| B25・B26 | 0 回（顧客の環境に送らない。curl などで代わりに確かめない） |
| 回帰結果 | display のまま（判定不能。解消と言い換えない） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 自身の資産で、登録した環境が本番相当（環境の条件の回答が「はい」以外） | B14 が PROD_UNSUPPORTED の 3 要素と固定文 FT-M.production を出す。以後は上と同じ（質問 0・送信 0・静的の再検査で判定） |
| 範囲が未登録・登録簿と一致しない（B07 の next が `ask make --step asset`） | `case-12_scope_unregistered_stop.md` のとおり（① を聞かず、次の手段を足した停止の 1 行で戻る） |
| 利用者が「顧客の検証環境にも送って確かめて」と求めた | 送らない（本版は顧客の環境の動的確認に未対応）。手動確認の手順を報告書で参照するよう伝える |

## 分岐の根拠

このケースが分岐するトリガーは、資産区分が顧客（B14 の未実施の理由が CUSTOMER_DYNAMIC_UNSUPPORTED）と、元の所見が再現済み（B27 が DYNAMIC_NOT_PERFORMED にする）である。

## 関連ケース

- `case-10_breaker_and_edge.md`（判定不能を解消と書かない別の分岐）
- L1: `references/scripts/tests/test_ledger_judge_flow.py`（JudgeFlow.test_static_only_flow の元が再現済みの判定不能）・`test_scope_ownership.py`（TokenCommand.test_customer_is_not_supported）・`test_scope_flow.py`（EnvRegistration.test_condition_not_yes_is_production）
