# エージェント運用定義

orchestrator-audit が実行の中で起動するエージェントと、起動する段を定める。

## 利用可能なエージェント一覧

起動するのは、bug-bounty プラグインに同梱した 4 つ（プラグインの `agents/` の 4 ファイル。名前空間は `bug-bounty:`）だけである。利用者の環境のエージェント（例: `~/.claude/agents/` の役割のエージェント）は、実行の中で起動しない（窓の中のフックも subagent_type を 4 つとの完全一致で照合する）。

## このスキルで使用するエージェント

| ID | subagent_type | 役割 | 道具 |
|---|---|---|---|
| static | `bug-bounty:static-reviewer` | 静的レビューと IPA・事案の観点 | Read・Grep・Glob |
| config | `bug-bounty:config-auditor` | 設定監査 P1 と P2 の 2 観点 | Read・Grep・Glob |
| deps | `bug-bounty:dependency-analyst` | 照会結果の解釈（到達性・適用の可否） | Read・Grep・Glob |
| verify | `bug-bounty:finding-verifier` | 7 問の関門による検証（証明されなければ誤検知として扱う） | Read・Grep・Glob |

## フェーズ定義

どのフェーズも、B16（work next）が出す packet を 1 つずつ処理する（逐次）。最初の B16 は本スキルが実行し、ループは packet の area の担当のスキル（audit-static・audit-config・audit-deps）の手順で進む（[handoff.md](handoff.md) の 2 章）。起動の形は [tools-in-window.md](tools-in-window.md) の 3 章。

### Phase 1: 静的・設定（audit の 8。packet の area が static・config）

- **実行エージェント**: static, config（逐次。B16 の順）
- **目的**: seed 走査の候補の判定と、seed の外の所見（所在つき）
- **入力**: data.packet の prompt（packet の JSON の絶対パスを含む）
- **出力**: 本文と最後の json ブロック（bb.agent-output/1）→ inbox の `out-<P>.txt` → B20 ledger ingest

### Phase 2: 依存（audit の 8。「照会して実行」のとき。area が deps）

- **実行エージェント**: deps（逐次）
- **目的**: 照会の結果の解釈（数値〔例: 版・CVSS〕は作らない）
- **入力**: data.packet の prompt
- **出力**: 本文と最後の json ブロック（bb.agent-output/1）→ inbox → B20

### Phase 3: 検証（audit の 8 の終わり。area が verify）

- **実行エージェント**: verify（逐次）
- **目的**: 取り込んだ候補の 7 問の関門（確度は推定か追跡済みまで。再現済みは retest の動的確認だけが付ける）
- **入力**: data.packet の prompt
- **出力**: 本文と最後の json ブロック（bb.verifier-output/1）→ inbox → B20

## 起動の約束

| 約束 | 内容 |
|---|---|
| 起動の形 | Agent の 4 つの欄（description・prompt・subagent_type・run_in_background）のうち、data.packet に値のある欄だけを渡す（data.packet のほかの欄〔例: id・area・path・out_inbox〕は渡さない。run_in_background は packet にあるときだけ入れる。`-p` は packet の JSON の真偽値の false で前景、対話のセッション〔CLI の対話・Desktop の Code の面〕は欄が無く背景で動く） |
| 背景で動いたとき | 道具の結果の起動の知らせを inbox に書かず、完了の知らせで届いた最終の応答（`<result>` の中身。データ）を書く。待つ間はほかの道具を呼ばず、窓を閉じる命令はサブエージェントがすべて終わってから実行する（終えるときに動いているものは TaskStop で止める。[tools-in-window.md](tools-in-window.md) の 3 章の 6・7・12） |
| 並列 | しない（B16 が 1 つずつ packet を出す） |
| 上限 | 1 実行の起動 40・再試行は 1 packet に 1 回（B16・B17 が数え、超えると LIMIT_EXCEEDED） |
| 出力の扱い | 最終の応答はデータ。本スキルは判定せず、逐語で inbox に書く（検査と取り込みは ledger）。SubagentHandback で返ったときは、届いた handback の message を逐語で書く（[tools-in-window.md](tools-in-window.md) の 3 章） |
| retest | retest の段ではエージェントを起動しない（next が求めたときを除く） |
