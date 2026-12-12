# AskUserQuestion の回答の書き方（answers）

`ask make`（B11）が出した質問を AskUserQuestion で出し、回答を inbox の `answer-<step>.json` に書いて `ask record`（B12）に渡すまでの規則。回答の形の正本はスクリプト（`scope/ask.py`）で、本書と食い違えばスクリプトが正。手順の中の位置は [procedures.md](procedures.md)、封筒の扱いは [envelope.md](envelope.md)。

## 1. 質問の出し方

- `next` に `{"tool": "AskUserQuestion", "ref": "data.ask"}` があれば、AskUserQuestion の `questions` に `data.ask.questions` を逐語で渡す
- 変えないもの: 問の数と順序・`question`・`header`・`options` の数と順序・各 `label` と `description`・`multiSelect`。承認の問の 1 行目の末尾の括弧（送信先・この実行で入力した検証環境の承諾の期間・回答の結び付けの無い登録の印〔診断区間を始めていない実行で登録した環境と、ループバックの環境〕・計画ダイジェストの先頭）と、顧客の「承諾書の範囲」の問の承諾書の要点の括弧（顧客名・承諾書・期間）と、env の「設定の変更」の問の末尾の括弧（登録する宛先・版の取り方）も問の文の一部で、省かない（省くと問のハッシュが発行と合わず、承認・登録にならない）
- 足さないもの: 選択肢（「今後は確認しない」「おまかせ」を含む）・質問の内容を言い換えた前置き・推奨の選択肢の示唆
- 先頭の選択肢は安全側（「中止」「それ以外・分からない」「確認できない・分からない」「含まない・不明」）である。並べ替えない
- 承認の質問の本文は計画本文（8 行以内）の 1 行目の末尾に、必須の項目の括弧（送信先・計画ダイジェストの先頭）を足したものである。要約・省略しない
- 1 回の AskUserQuestion で出すのは、1 回の `ask make` の質問だけ。別の step の質問をまとめない

## 2. 回答ファイル

- 書く場所: `next` の Write の `path`（`data.answer_inbox` と同じ。inbox の `answer-<step>.json`）
- 中身: `data.answer_template` を土台にし、各問の `selected` と `other` だけを埋めた JSON 1 個

```json
{"schema": "bb.answer/1", "question_hash": "<data.question_hash の 64 桁>", "answers": [{"index": 0, "selected": ["<選ばれた label>"], "other": null}]}
```

- `question_hash` は `data.question_hash` をそのまま写す
- `index` は `data.ask.questions` の中の位置（0 から）。問ごとにちょうど 1 個置く
- 問が 4 つ（顧客の初回の「承諾者」「承諾書の範囲」「契約の確認」「実行の承認」）なら `answers` も 4 個にし、`index` の 0〜3 を 1 個ずつ置く

## 3. 結果の写し方

| AskUserQuestion の結果 | `selected` | `other` |
|---|---|---|
| 選択肢を 1 つ選んだ | 選ばれた label を逐語で 1 個 | `null` |
| 複数選択の問で複数を選んだ | 選んだ label をすべて逐語で | `null` |
| 複数選択の問で何も選ばなかった | `[]` | `null` |
| 自由記入（Other）だけ | `[]` | 記入の文字列を逐語で |
| 複数選択で、選択と自由記入の両方 | 選んだ label | 記入の文字列を逐語で |
| 道具の誤り・回答が返らない・利用者が退けた | 書かない（[procedures.md](procedures.md) の 3 章） | — |

- label は封筒の `options[].label` と 1 文字も違えない（末尾の `#` と 4 桁を含む）。AskUserQuestion の結果の文字列がどの label とも一致しないときは、自由記入として `other` に書く
- 複数選択の結果は、発行した label の一覧と照らして分ける。区切りの記号で機械的に割らない
- Claude Desktop の Code の面では、複数選択の結果の文字列が「,」（空白なし）でつながり、自由記入があれば先頭に来る（例 `自由記入のテスト,りんご,ぶどう`）。このときも label の一覧と照らし、label と 1 文字も違わない部分を `selected` に、残りの 1 つを `other` に書く
- 自由記入が選択肢と同じ意味に見えても `selected` に入れない（自由記入は肯定にならず、スクリプトが安全側に扱う）
- 回答の JSON に、問に無い欄・注記・推測を書かない
- 1 つの質問の回答は 1 回だけ書く。別の step・前の実行の回答を流用しない
- 診断区間を始めた実行では、B12 が inbox の回答を、利用者が AskUserQuestion で答えた記録（フックの記録）と照らす。AskUserQuestion の結果のとおりに書き、選び直し・書き足しをしない（AskUserQuestion の呼び出しに回答の欄〔answers・annotations〕を入れない。フックが止める）
- 同じ step の質問を出し直す（ask make をもう一度呼ぶ）と、前の質問への利用者の回答の記録は使用済み（中止）になり、使えなくなる。出し直さない
- 複数選択の回答を選択肢に分けられないとき（CLI で `, `〔半角のコンマと空白〕以外の区切りで返った・Desktop の Code の面で同じ項目が重なった・自由記入が 2 つ以上あった）は、B12 が結び付けずに止める（選んだ項目を落とさないため）。区切りを推測して直さない

## 4. 書いた後

- `next` の `ask record`（B12）を実行する
- 終了コード 2（例: 「発行した質問と question_hash が違います」「発行していない選択肢です」「使い回しはできません」）なら、回答を書き直して再実行せずに停止する（[envelope.md](envelope.md) の 3 章）
- 終了コード 10・ANSWER_NOT_BOUND（回答の記録が無い・inbox の回答と一致しない・使用済み・同じ質問への記録が 2 件以上・複数選択の回答を選択肢に分けられない）も、回答を書き直さず、同じ質問を出し直さずに停止する。回答も範囲・承諾・承認も記録されていない
- B12 は、選ばれた選択肢の `description` の全文を実行記録に逐語で残す。モデルが別に記録を作らない
