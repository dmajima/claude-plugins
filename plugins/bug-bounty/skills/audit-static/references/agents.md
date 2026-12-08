# エージェント運用定義（audit-static）

## 利用可能なエージェント一覧

本スキルが起動できるのは、プラグインの `agents/` にある 4 体だけである（窓のフックが `subagent_type` を名前空間つきの 4 つの名前との完全一致で照合する）。グローバルのエージェント（`~/.claude/agents/`）は使わない。

| subagent_type | 役割 | 起動する段 |
|---|---|---|
| `bug-bounty:static-reviewer` | 静的レビュー（コードの seed の候補の全件判定・seed の外の候補・観点の網羅） | 静的 |
| `bug-bounty:config-auditor` | 設定監査 P1・P2（規則は `bug-bounty:audit-config`） | 設定 |
| `bug-bounty:dependency-analyst` | 照会の結果の解釈（規則は `bug-bounty:audit-deps`） | 依存 |
| `bug-bounty:finding-verifier` | 7 問の関門による敵対的な検証 | 検証 |

## このスキルで使用するエージェント

| ID | 役割 | 説明 |
|----|------|------|
| static-reviewer | 静的レビュアー | packet の候補を finding・clean・blocked に判定し、根拠・経路・修正案・動的な再確認の手掛かり（dynamic_hint。書けるときだけ）と観点ごとの結果を返す |
| finding-verifier | 指摘の検証者 | 取り込んだ指摘を 7 問の関門で確定・撤回・確度の引き下げ・人の確認に判定する |

config-auditor と dependency-analyst の packet も同じループで回るが、観点と扱いの規則は担当スキル（`bug-bounty:audit-config`・`bug-bounty:audit-deps`）が持つ。

## 起動の形（全段で共通）

| 欄 | 値 |
|---|---|
| subagent_type | `data.packet.subagent_type`（`bug-bounty:` 付き。書き換えない） |
| description | `data.packet.description` |
| prompt | `data.packet.prompt`（スクリプトが作る。packet のファイルの絶対パスを含む） |
| run_in_background | `data.packet` にあるとき（`-p` の実行）だけ、その値（JSON の真偽値の false。引用符で囲まない。前景で動き、道具の結果が最終の応答）。無いとき（対話のセッション）は入れない（エージェントは背景で動き、最終の応答は完了の知らせで届く。受け方は [procedures.md](procedures.md) の 6 章） |

- 1 回に起動するのは 1 体だけである（B16 は 1 回に 1 つの packet を発行する）。並列に起動しない。背景で動いたときも、完了の知らせを待ってから次へ進む（結果を待たずに次へ進むと、取り込みの順が乱れる）
- 起動の回数と再発行の回数の上限はスクリプトが数える。超えると LIMIT_EXCEEDED で止まる

## フェーズ定義

### Phase 1: 静的
- **実行エージェント**: static-reviewer（packet ごとに逐次）
- **目的**: コードの seed の候補の全件判定と、seed の外の候補の発見
- **入力**: B16 の `data.packet`（area が static）
- **出力**: 最終の応答（本文 + `bb.agent-output/1` の json ブロック）→ inbox → B20

### Phase 2: 設定
- **実行エージェント**: config-auditor（packet ごとに逐次。規則は `bug-bounty:audit-config`）
- **目的**: 設定監査 P1 の 6 区分と P2 の 2 観点の判定
- **入力**: B16 の `data.packet`（area が config）
- **出力**: Phase 1 と同じ形 → inbox → B20

### Phase 3: 依存
- **実行エージェント**: dependency-analyst（packet ごとに逐次。規則は `bug-bounty:audit-deps`）
- **目的**: 照会の結果の解釈（到達性・適用の可否）
- **入力**: B19 の後の B16 の `data.packet`（area が deps）
- **出力**: Phase 1 と同じ形 → inbox → B20

### Phase 4: 検証
- **実行エージェント**: finding-verifier（packet ごとに逐次。Phase 1〜3 の後）
- **目的**: 取り込んだ指摘の 7 問の関門による検証（証明されなければ誤検知として扱う）
- **入力**: B16 の `data.packet`（area が verify。検証キューから作られる）
- **出力**: 最終の応答（本文 + `bb.verifier-output/1` の json ブロック）→ inbox → B20

```mermaid
flowchart LR
  P1["Phase 1: static-reviewer"] --> P2["Phase 2: config-auditor"]
  P2 --> P3["Phase 3: dependency-analyst"]
  P3 --> P4["Phase 4: finding-verifier"]
  P4 --> D["done（B16）→ orchestrator-audit の報告書の段（B28 は audit-report だけが実行）"]
```

- 計画の areas に無い段は飛ばされる（スクリプトが packet を出さない）
- 各段の出力はスクリプト（ledger）が検査してから台帳に入る。モデルはエージェントの結果を統合・合議しない（統合は台帳と報告書が行う）
