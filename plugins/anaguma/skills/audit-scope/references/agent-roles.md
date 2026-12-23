# エージェント運用定義（audit-scope）

## このスキルで使用するエージェント

なし。範囲の確定と実行の承認は、利用者の回答とスクリプトの判定だけで行う。

| 理由 | 内容 |
|---|---|
| 判定の主体 | 資産区分・承諾・開始の可否・承認の束縛はスクリプト（`scope/`）が判定する。エージェントの意見で判定を変えない |
| 診断区間の中の制限 | 診断区間の中で通る packet の処理は anaguma の 4 エージェント（`anaguma:static-reviewer`・`anaguma:dependency-analyst`・`anaguma:config-auditor`・`anaguma:finding-verifier`）だけで、どれも範囲・承諾を扱わない |
| 値の出どころ | 承諾の記録の値は利用者が書いたものだけを使う。エージェントに値を作らせない・探させない |

## フェーズ定義

なし（全段をこのスキルを呼んだ文脈で行う）。

## 4 エージェントを使う段

静的レビュー・設定監査・依存の解釈・指摘の検証の段は、`anaguma:orchestrator-audit` とそこから呼ぶスキル（`anaguma:audit-static`・`anaguma:audit-config`・`anaguma:audit-deps`）が受け持つ。このスキルからはエージェントを起動しない（packet の処理をしない）。
