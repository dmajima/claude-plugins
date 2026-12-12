# エージェント運用定義（audit-report）

このファイルは `audit-report` で、どの段でどのエージェントが何のために動くかを定義する。手順の細部は [procedures.md](procedures.md)、規則は [rules.md](rules.md) に置く。

## 利用可能なエージェント一覧

診断区間の中で起動できるのは、プラグイン同梱の 4 エージェント（プラグイン直下の `agents/` の static-reviewer・config-auditor・dependency-analyst・finding-verifier）だけである。subagent_type は名前空間つきの名前（例: `anaguma:static-reviewer`）と完全一致させる。グローバルのエージェント（`~/.claude/agents/`）と、プラグインの外のエージェントは使わない（診断区間のフックが止める。プラグインが利用者の環境に依存しないため）。4 エージェントは audit の packet のループで指摘の候補を扱うためのもので、報告書の段では使わない。

## このスキルで使用するエージェント

なし。本スキルは Agent を起動しない。

| ID | 役割 | 説明 |
|---|---|---|
| — | — | 使用しない |

## フェーズ定義

### Phase 1: 報告書の生成（B28）

- **実行エージェント**: なし（本スキルを呼んだ文脈が Bash で B28 を 1 回実行する）
- **目的**: 指摘台帳と実行記録から報告書 2 ファイルを作らせ、display を出す
- **入力**: B01 の data.entry で組み立てた B28 の命令（直前の封筒の next は REST の照合にだけ使う）
- **出力**: B28 の封筒の display（報告書は B28 が書く）

## エージェントを使わない理由

| 理由 | 内容 |
|---|---|
| 本文と判定はスクリプト | 報告書の本文・件数・状態の表示・固定文・マスクは `${CLAUDE_PLUGIN_ROOT}/references/scripts/report/report_render.py` と `mask.py` が決める。エージェントに書かせる・直させる・要約させるものが無い |
| 本文をモデルが変えない | 報告書の本文をモデルもエージェントも書き換えない（`${CLAUDE_PLUGIN_ROOT}/references/evidence/CLAUDE.md` の利用ルール 3） |
| 診断区間の中の制限 | 診断区間の中で通る Agent は同梱の 4 エージェントだけで、どれも報告書を扱わない |
