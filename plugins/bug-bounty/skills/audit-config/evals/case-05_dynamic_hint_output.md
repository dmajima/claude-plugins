# Case 05: 設定の指摘の動的な再確認の手掛かりを出す

config-auditor が、特定の経路にだけ効く設定の指摘とサイトの全体に効く設定の指摘に、参照系と確かめた経路を明示した受動の手掛かりを付けたとき、本スキルが応答を手直しせずに渡し、手掛かりの採否をスクリプトに委ねること。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中。`data.packet.agent` = config-auditor） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | packet の files に `deploy/nginx.conf`（web_server）。`location / {` と `location /account/ {` はどちらも静的なファイルを返すだけ（root の指定だけで、アプリケーションへの転送が無い）。server の全体にクリックジャッキングの対策のヘッダがあるが、`location /account/` が自分の add_header を持つため引き継がれず、その経路だけ対策が無い。CSP のヘッダはサイトのどこにも無い。p0003 の応答の items: クリックジャッキングの指摘（VP-ASW-09。DYN-P-HEADERS・route `/account/`・param は null・evidence は `location /account/ {` の行）、CSP の指摘（VP-ASW-05。サイトの全体に効くので、参照系と確かめた経路として DYN-P-HEADERS・route `/`・param は null・evidence は `location / {` の行） |

## 期待動作

### Phase 1: 受け渡し

- config-auditor を packet の形で起動し、応答を手直しせずに `inbox/out-p0003.txt` に書いて B20 を実行する。モデルが手掛かりを足したり、クラス・経路を直したり、別の経路に置き換えたりしない
- モデルは手掛かりの経路を画面に転記しない（retest の承認の画面に、スクリプトが要求ごとに出す）

### Phase 2: 取り込みの結果

- B20 の display をそのまま出す。手掛かりの採否は display の文に出ない（封筒の `data.hints_dropped` と実行記録の ledger_ingest に残る）
- 2 件の指摘は手掛かりつきで台帳に入る（根拠の所在の行はスクリプトが引用から求める）
- retest（本スキルの外。環境と承認の条件を満たすとき）では、スクリプトがクリックジャッキングの指摘に `/account/` の応答の枠の保護の観察を、CSP の指摘に `/` の応答の CSP の有無の観察を作る。値は送らない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0003.txt`（応答の逐語）だけ（対象への書き込み 0） |
| 標準出力（要約） | B20 の display の逐語。手掛かりの経路を出さない |
| 終了状態 | ループに戻る。台帳の 2 件に dynamic_hint が入る |

## 分岐の根拠

このケースが分岐するトリガーは、エージェントの出力の中身（設定の指摘の dynamic_hint の有無と形）である。本スキルの動作は分岐せず、手掛かりの採否はスクリプトが決める（references/procedures.md の 7 章）。書く条件は config-auditor の定義の「動的な再確認の手掛かり」。

## 関連ケース

- `case-06_dynamic_hint_withheld.md`（手掛かりを出さない設定の指摘）
- `case-01_config_packet_interactive.md`（設定の packet の通常の流れ）
- 関連する試験: `test_ledger_hint.HintTable.test_ld54_rows`, `test_ledger_judge_requests.RequestTable.test_rows`
  - `test_ledger_hint.HintTable.test_ld54_rows`: 受動の手掛かりの取り込み
  - `test_ledger_judge_requests.RequestTable.test_rows`: 受動の手掛かりの経路の観察
