# エージェント運用定義（audit-config）

## 利用可能なエージェント一覧

本スキルが起動できるのは、プラグインの `agents/` にある 4 体のうち `anaguma:config-auditor` だけである（診断区間のフックが `subagent_type` を名前空間つきの 4 つの名前との完全一致で照合する）。利用者の環境のエージェント（例: ホストの設定のフォルダにある役割のエージェント。ホストの補足の「packet の処理」）は使わない。ほかの 3 体の扱いは `anaguma:audit-static`（static-reviewer・finding-verifier）と `anaguma:audit-deps`（dependency-analyst）が持つ。

## このスキルで使用するエージェント

| ID | 役割 | 説明 |
|----|------|------|
| config-auditor | 設定監査担当 | packet の設定ファイルを P1 の 6 区分と P2 の 2 観点で判定し、根拠・修正方針・確かめ方・動的な再確認の手掛かり（dynamic_hint。書けるときだけ）と観点ごとの結果を返す |

## 起動の形

| 欄 | 値 |
|---|---|
| subagent_type | `data.packet.subagent_type`（`anaguma:config-auditor`。書き換えない） |
| description | `data.packet.description` |
| prompt | `data.packet.prompt`（スクリプトが作る。packet のファイルの絶対パスを含む） |
| 前景・背景の欄 | `data.packet` にあるとき（非対話の実行）だけ、その値のまま渡す。無いとき（対話のセッション）は入れない（欄の名前・値の形と、前景で動くか背景で動くかの違いは、ホストの補足の「packet の処理」。背景で動いたときの最終の応答の受け方は [procedures.md](procedures.md) の 3 章） |

- 1 回に起動するのは 1 体だけである。並列に起動しない。背景で動いたときも、結果が届くのを待ってから次へ進む
- 起動の回数と再発行の回数の上限はスクリプトが数える

## フェーズ定義

### Phase 1: 設定
- **実行エージェント**: config-auditor（packet ごとに逐次。静的の段の後、依存の段の前）
- **目的**: 設定監査 P1 の 6 区分（①〜⑥）と P2 の 2 観点（バックアップの分離・ログの保全）の判定
- **入力**: B16・B17 の `data.packet`（area が config）
- **出力**: 最終の応答（本文 + `bb.agent-output/1` の json ブロック）→ inbox → B20

### Phase 2: 検証（本スキルの外）
- **実行エージェント**: finding-verifier（`anaguma:audit-static` が扱う）
- **目的**: 設定の段で取り込んだ指摘も、静的・依存の指摘と同じく 7 問の関門で検証する
- **入力**: 検証キュー（スクリプトが作る）
- **出力**: 確定・撤回・確度の引き下げ・人の確認

```mermaid
flowchart LR
  S["静的の段（audit-static）"] --> C["Phase 1: config-auditor（本スキルの規則）"]
  C --> D["依存の段（audit-deps）"]
  D --> V["Phase 2: finding-verifier（audit-static）"]
```

- 各段の出力はスクリプト（ledger）が検査してから台帳に入る。モデルはエージェントの結果を統合・合議しない
