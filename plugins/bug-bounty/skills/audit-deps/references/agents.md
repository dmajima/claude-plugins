# エージェント運用定義

このファイルは `audit-deps` で、どの段でどのエージェントが何のために動くかを定義する。手順の細部は [procedures.md](procedures.md)、規則は [rules.md](rules.md) に置く。

## 利用可能なエージェント一覧

診断の窓の中で起動できるのは、プラグイン同梱の 4 エージェント（プラグイン直下の `agents/` の static-reviewer・config-auditor・dependency-analyst・finding-verifier）だけである。subagent_type は名前空間つきの名前（例: `bug-bounty:dependency-analyst`）と完全一致させる。グローバルのエージェント（`~/.claude/agents/`）と、プラグインの外のエージェントは使わない（窓のフックが止める。プラグインが利用者の環境に依存しないため）。

## このスキルで使用するエージェント

| ID | 役割 | 説明 |
|---|---|---|
| dependency-analyst | 照会の結果の解釈 | packet の依存（勧告のある依存・既知の侵害版に一致した依存）ごとに、適用の可否と到達性を lockfile と対象のコードの所在・逐語の引用で示し、`bb.agent-output/1` の 2 部の応答を返す。数値（例: 版・CVSS）を作らない。道具は Read・Grep・Glob だけ |

後段（このスキルは起動しない）:

| ID | 役割 | 説明 |
|---|---|---|
| finding-verifier | 敵対的な検証 | 依存の指摘も検証キューに入り、B16 が検証の packet を出す。起動と取り込みは `bug-bounty:audit-static` の手順 |

## フェーズ定義

### Phase 1: 依存の棚卸し

- **実行エージェント**: なし（スクリプト B18）
- **目的**: lockfile を読み、送る一覧（公開の依存）と送らない依存・未確認の形式・読めない形式を分ける
- **入力**: 在庫（B15）
- **出力**: 依存の一覧（`tmp/intel-deps.json`）と件数の `display`

### Phase 2: 照会

- **実行エージェント**: なし（スクリプト B19）
- **目的**: 承認された照会先へ、公開パッケージの名前・版・エコシステムだけを送り、勧告・KEV・EPSS を得る。承認が無ければ送らない
- **入力**: 依存の一覧・登録簿と照合した計画と scope
- **出力**: 照会の結果（`tmp/intel-results.json`）と影響の件数の `display`

### Phase 3: 照会の結果の解釈

- **実行エージェント**: dependency-analyst（逐次。packet ごとに 1 回。`run_in_background` は `data.packet` にあるとき〔`-p` の実行。JSON の真偽値の false で前景〕だけ入れ、対話のセッションでは入れない〔背景で動き、完了の知らせを待つ〕。不正な出力のときだけ B17 で同じ packet をもう 1 回）
- **目的**: 勧告がこの対象に当てはまるか（適用の可否）と、対象のコードから使われているか（到達性）を、所在と逐語の引用で示す
- **入力**: packet（packages・advisory_ids・viewpoint_ids・files・do_not_read・links・instructions）
- **出力**: 2 部の応答（見出しの本文と最後の json ブロック）→ inbox → B20 が検査して台帳に入れる

### Phase 4: 検証（後段）

- **実行エージェント**: finding-verifier（`bug-bounty:audit-static` の手順）
- **目的**: 依存の指摘を 7 問の関門で検証する。証明されなければ誤検知として扱い、却下には所在が要る
- **入力**: 検証の packet（B16 が検証キューから作る）
- **出力**: `bb.verifier-output/1` の応答 → inbox → B20

## 並列にしない理由

- B16 は packet を 1 つずつ発行し、B20 の取り込みの後に次を出す。指摘台帳のハッシュの連鎖と、エージェントの起動と再試行の予算（起動 40・再試行 10・1 packet に 1 回）が逐次を前提にしている
- Agent は packet の形で呼び、最終の応答が届くまで次へ進まない（背景で動いたときは完了の知らせを待つ。待たずに次へ進むと、取り込みの順が乱れる。受け方は [procedures.md](procedures.md) の 4 章）
- 多角的な判断は、dependency-analyst の解釈と finding-verifier の敵対的な検証の 2 段で行う。ほかのレビューのエージェントを足さない
