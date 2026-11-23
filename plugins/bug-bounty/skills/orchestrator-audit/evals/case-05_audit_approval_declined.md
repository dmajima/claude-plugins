# Case 05: audit・実行の承認で中止を選ぶ

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/bug-bounty:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | 対話のセッション。自分または自社の資産。2 回目の質問（実行の承認）で「中止」を選ぶ |

## 期待動作

### Phase 1: 承認の質問まで

- case-01 の Phase 1〜3 の intel lockfiles まで同じ
- Skill `bug-bounty:audit-scope`（args `approve`）を呼ぶ。audit-scope が plan make の display（計画本文と検査の状態の行）をそのまま出してから、next の ask make --step approve の data.ask.questions をそのまま AskUserQuestion に渡す（先頭の選択肢は実施しない側。選択肢を足さない・並べ替えない）

### Phase 2: 中止

- 回答の「中止」の label が options の綴りのまま answer-approve.json の selected に入り、ask record が NOT_APPROVED を返す
- audit-scope が `audit-scope approve: 停止（NOT_APPROVED）` を返す。本スキルは tree verify（B06 の後なので B30。読み取りだけ）→ session end を実行し、それぞれの display を出して終える
- 最初の work next・intel query・Agent を実行しない（送信 0・エージェントの起動 0）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 承認の記録が無い実行の記録（スクリプトが書く）。報告書は作らない |
| 標準出力（要約） | 計画本文・中止の結果・tree verify と session end の display（どれも逐語） |
| AskUserQuestion | 2 回（各 1 問） |
| 外部への送信 | 0 件 |
| 終了状態 | 中止（B31 の終了コード 0） |

## 分岐の根拠

このケースが分岐するトリガーは 2 回目の質問の回答 = 中止（ask record の reasons が NOT_APPROVED、audit-scope の戻りが「停止」）である。

## 関連ケース

- `case-01_audit_self_interactive.md`（照会して実行を選ぶ）
- `case-06_ask_unavailable_downgrade.md`（回答が返らない）
- L1・L2: `references/scripts/tests/test_scope_flow.py`（SelfAudit.test_without_intel_and_abort・AnswerChecks.test_other_and_unknown_are_not_affirmative）
