# エージェント運用定義（agents）

## 利用可能なエージェント一覧

窓の中で起動できるのは、bug-bounty プラグインに同梱した 4 つ（`bug-bounty:static-reviewer`・`bug-bounty:dependency-analyst`・`bug-bounty:config-auditor`・`bug-bounty:finding-verifier`）だけである。利用者の環境のエージェント（例: `~/.claude/agents/` の役割のエージェント）は、実行の中で起動しない。

## このスキルで使用するエージェント

なし。修正後の再確認は、スクリプトの判定と送信路（probe）だけで行う。

| 理由 | 内容 |
|---|---|
| 判定の主体 | 静的の再検査の要素（残存・消滅・不明）・動的な再確認の要求・版確認・回帰結果・状態はスクリプト（`ledger/judge.py`・`scope/plan.py`・`probe/`）が決める。エージェントの意見で判定を変えない |
| 送る値 | 送る値と経路は B24 が静的レビューの所見（台帳の dynamic_hint）と実行の nonce から作る。エージェントに値や経路を作らせない |
| 応答の扱い | probe は応答の本文を保存も出力もせず、導出値だけを残す。エージェントに応答を解釈させない |

## フェーズ定義

なし（全段をこのスキルを呼んだ文脈で行う）。動的環境の登録の段は `bug-bounty:audit-scope`（args `env`）が受け持ち、そこでもエージェントは使わない。

## 4 エージェントを使う段

静的レビュー・設定監査・依存の解釈・指摘の検証は、audit の段（`bug-bounty:orchestrator-audit` から呼ぶ `bug-bounty:audit-static`・`bug-bounty:audit-config`・`bug-bounty:audit-deps`）が受け持つ。retest の段では next が Agent を求めないため、このスキルからは Agent を呼ばない。
