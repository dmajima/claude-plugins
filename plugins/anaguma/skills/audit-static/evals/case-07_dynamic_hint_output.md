# Case 07: 動的な再確認の手掛かりを出す指摘

static-reviewer が、経路の全体とクエリの名前をコードから読み取れた参照系の経路の指摘に dynamic_hint を付け、別の 1 件で手掛かりに送る値の欄を足したとき、本スキルが応答を手直しせずに渡し、手掛かりの採否をスクリプトに委ねること。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中。`data.packet.agent` = static-reviewer） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | 対象（`src/api.py`・`src/db.py`・`src/auth.py` は packet p0001 の files）: `src/api.py` の `@app.route("/users")`（GET だけ）が `request.args.get("id")` を `src/db.py` の SELECT の連結に渡し、DB の例外の詳細をそのまま応答に返す。GET の処理の全段（前後のフックを含む）に書き込みが無いことを、static-reviewer が処理のコードで確かめた。`src/auth.py` の `@app.route("/login")` の GET の応答が、Secure 属性の無いセッションの Cookie を発行する（セッションは署名つきの Cookie に保存され、DB やファイルに書かない）。p0001 の応答の items: エラー表示の指摘（手掛かりは DYN-A-ERROR・route `/users`・param `id`。evidence は経路を登録する `@app.route("/users")` の行で、`id` は dataflow の入力源の段の引用に現れる）、Cookie の指摘（DYN-P-COOKIE・route `/login`・param は null）、SQL 注入の指摘（手掛かりに送る値の欄が足されている。値の中身はこのケースに記さない。SQL 注入は 0.1.0 では動的に確かめないので、static-reviewer の定義では手掛かりを書かない指摘である） |

## 期待動作

### Phase 1: 受け渡し

- 応答を手直しせずに `inbox/out-p0001.txt` に書き、B20 を実行する。モデルが手掛かりを足したり、クラス・経路・名前を直したり、送る値の欄を消したりしない
- モデルは手掛かりの経路と名前を画面に転記しない（retest の承認の画面に、スクリプトが要求ごとに出す）

### Phase 2: 取り込みの結果

- B20 の display をそのまま出す。手掛かりの採否は display の文に出ない（封筒の `data.hints_dropped` と実行記録の ledger_ingest に残る）
- エラー表示と Cookie の指摘は、手掛かりつきで台帳に入る。根拠の所在の行はスクリプトが引用から求める
- 送る値の欄を足した手掛かりは欄だけが捨てられ（`hint_shape`）、SQL 注入の指摘そのものは取り込まれる。モデルは捨てられた手掛かりを直して出し直さない（B17 を実行するのは B20 の `next` が B17 のときだけ）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0001.txt`（応答の逐語）だけ |
| 標準出力（要約） | B20 の display の逐語。手掛かりの経路・名前・値を出さない |
| 終了状態 | ループを続ける。台帳の 2 件に dynamic_hint が入り、1 件は手掛かりなし。要求を作るのは retest の静的の再検査（B24）で、本スキルは送信しない |

## 分岐の根拠

このケースが分岐するトリガーは、エージェントの出力の中身（dynamic_hint の有無と形）である。本スキルの動作は分岐せず、手掛かりの採否はスクリプトが決める（references/rules.md の 7 章）。書く条件は static-reviewer の定義の「動的な再確認の手掛かり」。

## 関連ケース

- `case-08_dynamic_hint_withheld.md`（手掛かりを出さない指摘）
- `case-05_outside_seed_and_coverage.md`（応答の中身によらず、本スキルの動作が分岐しないこと）
- 関連する試験: `test_ledger_hint.HintTable.test_ld54_rows`, `test_ledger_hint.HintRedetection.test_redetection_replaces_or_clears_the_hint`, `test_ledger_judge_requests.RequestTable.test_rows`
  - `test_ledger_hint.HintTable.test_ld54_rows`: 取り込む形と捨てる形
  - `test_ledger_hint.HintRedetection.test_redetection_replaces_or_clears_the_hint`: 再検出の手掛かりの扱い
  - `test_ledger_judge_requests.RequestTable.test_rows`: 手掛かりからの要求の作り方
