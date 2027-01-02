# Case 08: 動的な再確認の手掛かりを出さない指摘

static-reviewer が、経路の全体を読み取れない指摘と更新系の経路の指摘に dynamic_hint を書かず（null）、本文に理由だけを書いたとき、本スキルが手掛かりを補わずに渡すこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中。`data.packet.agent` = static-reviewer） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | 対象: `src/views.py` の XSS（出力のエスケープの欠落）の経路は、blueprint の url_prefix が環境変数で決まり、コードから経路の全体を確定できない。`src/mail.py` の `@app.route("/unsubscribe")`（GET）が、クエリの `email` を UPDATE の文の連結に使う（更新系の経路）。p0002 の応答: 2 件とも verdict は finding で `dynamic_hint` は null。本文の「動的な再確認の手掛かり」に理由（経路の全体が読み取れない・更新系の経路）がある |

## 期待動作

### Phase 1: 受け渡し

- 応答を逐語で `inbox/out-p0002.txt` に書き、B20 を実行する。モデルが手掛かりを足さない（経路の推測・接頭辞の補い・名前の補い・クラスの選び直しをしない）
- 更新系の経路の指摘に、モデルが「確かめるため」などの理由で手掛かりや送信の提案を足さない。本スキルで動的確認を始めない

### Phase 2: 取り込みの結果

- B20 の display をそのまま出す。2 件の指摘は手掛かりなしで台帳に入る（null は欄なしと同じで、取り込みの記録 `data.hints_dropped` にも残らない）。前の実行で同じ指摘に手掛かりがあったときも、null の再検出で前の手掛かりが取り消される（スクリプトの扱い）
- retest では、この 2 件に能動の要求が作られない（静的の再検査で閉じる。本スキルの外）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `inbox/out-p0002.txt`（応答の逐語）だけ |
| 標準出力（要約） | B20 の display の逐語。総合判定の語・「該当なし」・「解消」を出さない |
| 終了状態 | ループを続ける。台帳の 2 件に dynamic_hint が無い。許可形の外の道具の呼び出し 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは、static-reviewer の定義の「動的な再確認の手掛かり」の条件（経路の全体をコードから読み取れること・参照系の経路であること）を満たさない指摘である。本スキルはエージェントの判断を補わない（references/rules.md の 7 章・8 章）。

## 関連ケース

- `case-07_dynamic_hint_output.md`（手掛かりを出す指摘）
- 関連する試験: `test_ledger_hint.HintTable.test_ld54_rows`, `test_ledger_hint.HintRedetection.test_redetection_replaces_or_clears_the_hint`, `test_ledger_judge_requests.RequestTable.test_rows`
  - `test_ledger_hint.HintTable.test_ld54_rows`: 欄なしと null は記録しない
  - `test_ledger_hint.HintRedetection.test_redetection_replaces_or_clears_the_hint`: null の再検出は前の手掛かりを取り消す
  - `test_ledger_judge_requests.RequestTable.test_rows`: 手掛かりの無い静的の指摘は要求を作らない
