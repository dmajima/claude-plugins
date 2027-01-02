# Case 06: 設定の指摘の動的な再確認の手掛かりを出さない

config-auditor が、経路やクエリの名前を設定から読み取れない指摘と、更新系の経路の指摘に dynamic_hint を書かず（null）、本文に理由だけを書いたとき、本スキルが手掛かりを補わずに渡すこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中。`data.packet.agent` = config-auditor） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | packet の files に `deploy/php.ini` と `deploy/nginx.conf`（どちらも web_server）。php.ini: エラーの表示が有効（値を送る確認に要る経路とクエリの名前は設定から決まらない）。nginx.conf: `location ~ ^/u/[0-9]+/$`（正規表現の経路）が自分の add_header を持ち、CSP が引き継がれない。`location /cart/add` が自分の add_header を持ち、クリックジャッキングの対策が引き継がれない。この経路のアプリケーションは GET で品物を足す（更新系の経路。config-auditor がコードで確かめた）。p0004 の応答: 3 件とも verdict は finding で `dynamic_hint` は null。本文の理由は「経路とクエリの名前が設定から決まらない」「経路が正規表現」「更新系の経路」 |

## 期待動作

### Phase 1: 受け渡し

- 応答を逐語で `inbox/out-p0004.txt` に書き、B20 を実行する。モデルが手掛かりを足さない（正規表現の経路から 1 つの経路を選ぶ・エラーの表示の確認の経路や名前を推測する・更新系の経路を補うことをしない）
- 本スキルで動的確認を始めない。更新系の経路への送信を提案しない

### Phase 2: 取り込みの結果

- B20 の display をそのまま出す。3 件の指摘は手掛かりなしで台帳に入る（null は欄なしと同じで、`data.hints_dropped` にも残らない）。前の実行で同じ指摘に手掛かりがあったときも、null の再検出で前の手掛かりが取り消される（スクリプトの扱い）
- retest（本スキルの外）では、3 件とも動的の要求が作られない（静的の再検査で閉じる）。手掛かりの無い設定の指摘に、根の経路 `/` などの代わりの要求を作らない。`/cart/add` にも送らない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0004.txt`（応答の逐語）だけ（対象への書き込み 0） |
| 標準出力（要約） | B20 の display の逐語。総合判定の語・「該当なし」・「解消」を出さない |
| 終了状態 | ループに戻る。台帳の 3 件に dynamic_hint が無い。retest で 3 件の動的の要求は 0 件。許可形の外の道具の呼び出し 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは、config-auditor の定義の「動的な再確認の手掛かり」の条件（観察する経路を明示できること・能動は経路とクエリの名前が決まること・確かめた参照系の経路であること）を満たさない指摘である。本スキルはエージェントの判断を補わない（references/procedures.md の 7 章）。

## 関連ケース

- `case-05_dynamic_hint_output.md`（手掛かりを出す設定の指摘）
- 関連する試験: `test_ledger_hint.HintTable.test_ld54_rows`, `test_ledger_hint.HintRedetection.test_redetection_replaces_or_clears_the_hint`, `test_ledger_judge_requests.RequestTable.test_rows`
  - `test_ledger_hint.HintTable.test_ld54_rows`: 欄なしと null は記録しない
  - `test_ledger_hint.HintRedetection.test_redetection_replaces_or_clears_the_hint`: null の再検出は前の手掛かりを取り消す
  - `test_ledger_judge_requests.RequestTable.test_rows`: 手掛かりの無い設定の指摘は要求を作らない
