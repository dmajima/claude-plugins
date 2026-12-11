# Case 20: 回答のファイルの誤りで B12 が終了コード 2 を返した

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:audit target="<対象>"` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の引数 `confirm`） |
| フラグ | なし（対話。B03 で窓を開いた実行） |
| 既存状態 | 初回（対象は登録簿に無い）。「対象の区分」で利用者が「自分または自社の資産 #<末尾 4 桁>」を選んだが、`answer-asset.json` の `selected` に、封筒の label から末尾の `#` と 4 桁を落とした文字列を書いた |

## 期待動作

### Phase 1: 質問と回答の記録

- B07 → `ask make --step asset` → AskUserQuestion 1 回 → `answer-asset.json` を書き、`next` の `ask record` を実行する

### Phase 2: 終了コード 2

- B12 が終了コード 2（発行していない選択肢）を返す。question_hash が違うときと、記録済みの回答の使い回しのときも同じく終了コード 2
- display を出す。回答を書き直して `ask record` を再実行しない。「対象の区分」を出し直さない。区分をモデルが決めない
- `audit-scope confirm: 停止（終了コード 2）` を出して戻る（orchestrator-audit が B30 → B31 で終える）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 1 回（出し直しなし） |
| `ask record` の実行 | 1 回（書き直した回答での再実行なし） |
| スクリプトの記録 | scope.json なし（資産区分を記録しない） |
| 戻りの 1 行 | `audit-scope confirm: 停止（終了コード 2）` |
| 終了状態 | 停止 |

## 分岐の根拠

このケースが分岐するトリガーは、B12 の終了コード = 2（回答の形の誤り。発行していない選択肢・違う question_hash・使い回し）である（references/procedures.md の 1.4 の表の最後の行、references/answers.md、references/envelope.md の 3 章）。終了コード 2 は本スキルの使い方の誤りで、命令や回答を作り直して再実行せずに停止として戻す。回答は AskUserQuestion の結果の label を逐語で書くのが手順で（case-01）、「対象の区分」の自由記入と「それ以外・分からない」は終了コード 10・ASSET_CLASS_UNKNOWN の別の分岐（case-04）である。

## 関連ケース

- `case-04_asset_unknown_stop.md`（「対象の区分」の自由記入。終了コード 10）
- `case-01_self_first_audit.md`（回答を label の逐語で書いたとき）
- 関連する試験: `test_scope_flow.AnswerChecks.test_wrong_hash_reuse_and_foreign_label`
  - `test_scope_flow.AnswerChecks.test_wrong_hash_reuse_and_foreign_label`: 発行していない label・違う question_hash・使い回しは終了コード 2
