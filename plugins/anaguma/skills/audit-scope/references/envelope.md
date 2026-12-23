# 封筒の扱い（envelope）

audit-scope が実行する bb.sh の命令の出力（封筒）の読み方と、`next`・`display`・終了コードの扱い、呼び出し元への戻し方。封筒の形の正本はプラグインの `references/scripts/`（`entry/bb.sh`・`entry/dispatch.py`・`core/output.py`）で、本書と食い違えばスクリプトが正。

段ごとの手順は [procedures.md](procedures.md)、回答の書き方は [answers.md](answers.md)、承諾の入力要求は [consent-input.md](consent-input.md)。

## 1. 封筒の形

bb.sh の各命令は、標準出力に 1 行の JSON（封筒）を 1 個だけ出す。シェルの道具の出力に標準エラーの行（`anaguma:` で始まる人向けの行）が混ざっても、読むのは `{"bb":` で始まる 1 行だけにする。

| 欄 | 使い方 |
|---|---|
| `exit`・`ok` | 終了コード（3 章）。`ok` は `exit` が 0 のとき true |
| `display` | 利用者に見せる行。上から順に、改変・要約・省略・並べ替え・言い換えをせずに出す |
| `next` | 次に実行する道具の並び（2 章）。上から順に実行する |
| `stop` | 実行単位の停止の 3 要素。同じ内容が `display` に「何が起きたか / 影響 / 次の手段」の 3 行で入っている |
| `reasons` | 判定不能・未実施の理由コード。先頭が主な理由 |
| `data` | 命令ごとの値（例: `data.ask`・`data.question_hash`・`data.answer_template`・`data.inbox`・`data.steps`・`data.attended`） |

`display` の出し方:

- 封筒を受け取るたび、次の道具を呼ぶ前に `display` の行を逐語で出す。非対話（ホストの非対話の実行を含む）でも省かない
- 原因の推測（例: 「〜が原因の可能性」「〜のためと思われる」）と、封筒の `display`・`next` に無い次の手段（例: 権限の設定・許可の変更、別の起動の形）を足さない。止まった理由・影響・次の手段は、`stop` の 3 行の文をそのまま使う
- 最後の応答（非対話の実行では結果として残る文）でも同じにする。止まった理由や次の手段に触れるときは `stop` の 3 行を逐語で写し、言い換えた要約に代えない（4 章の 1 行は `display` を出し終えてから出す）

## 2. next の 3 種類

項目の言い方と、ホストごとの綴り（項目の `tool` の値）の対応は、ホストの補足の「next の項目」にある。

| next の項目 | 実行のしかた |
|---|---|
| next の命令（`command` と `timeout_ms` を持つ項目） | `command` の文字列をそのまま、B01 と同じシェルの道具で実行する（ホストの補足の「シェルの道具」）。`cd`・`&&`・`;`・環境変数の前置・リダイレクト・引用符の付け替え・空白の変更をしない。`timeout_ms` が数値なら時間の上限（timeout）に入れ、背景に回さない |
| next の確認（`ref` が `data.ask` の項目） | `ref` が指す `data.ask` の `questions` をそのまま利用者への確認に渡す（[answers.md](answers.md) の 1 章） |
| next の書き込み（`path` を持つ項目） | `path` の絶対パスに、書き込みの道具で書く。中身は段ごとに決まる（回答は [answers.md](answers.md)、承諾の返事は [consent-input.md](consent-input.md)）。`path` を変えない・別の名前にしない |

- `next` に複数の命令があるときは上から 1 つずつ実行し、実行した命令の封筒に `next` があれば、それを先に済ませてから元の残りに戻る（例: env の段の B12 の `next` の `consent template` → その `next` の入力要求と `consent check` → 元の残りの `scope token`）
- `next` に無い bb.sh の命令は、[procedures.md](procedures.md) に書いた形（B07・B21・B14・B13 と、1.7 の rerun の補い）と、env の段の最初の命令（呼び出し元の B07 の `next` の `ask make --run <R> --step env` か `consent template --run <R>`）だけを `bash "<ENTRY>" <REST>` の形で実行する。`next` を飛ばしたり入れ替えたりして先へ進めない。`<ENTRY>` は B01 の `data.entry`、`<R>` は `run_id`。プラグインのルートを指す変数の綴り（ホストの補足の「起動の部品とプラグインのルート」）を含む命令を、診断区間の中で使わない
- `next` に `session end`（B31）があっても、このスキルでは実行しない（4 章の停止として戻し、呼び出し元が実行する）
- 診断区間の中のフックがシェルの道具や書き込みの道具の呼び出しを止めたとき（例: 理由文「診断区間の中で使えるのは bb.sh 経由だけ」）は、命令の形を変えて試し直さない。止められた旨と理由文を出し、停止として戻す
- 書き込みの道具が「既にあるファイルは先に読む必要がある」の誤りで失敗したときは、そのファイルを、ファイルを読む道具で読んでから、同じ中身で書き直す（読んだ中身は使わない）。書き込みの `path` は変えない

## 3. 終了コード

| 終了コード | 意味 | 動作 |
|---|---|---|
| 0 | 完了（「未実施（理由）」も正当な完了） | `display` を出し、`next` を続ける。`next` が空ならその段を終える |
| 10 | 実行単位の停止（`stop` に 3 要素） | `display` を逐語で出し、`next` を実行せずに停止として戻す |
| 2 | bb.sh の使い方の誤り（スキルの誤り。回答の形・使い回しの誤りを含む） | `display` を出し、停止として戻す。命令や回答を作り直して再実行しない |
| 1・12・13 | 内部エラー・検査不能（例: 登録簿の不一致）・環境の不備 | `display` を出し、停止として戻す |

- 終了コード 0 でも、`reasons` が NOT_APPROVED のとき（中止・計画の変化・期限切れ）は停止として戻す
- 終了コード 0 で `reasons` に NON_INTERACTIVE か MODE_UNDETERMINED があるとき（非対話）は、質問と入力要求を出さずにその段を終える
- 終了コード 10 の `stop` の `code` と `others` を、モデルが別のコードに言い換えない。一覧に無いコードを作らない
- SCOPE_CHANGE_AFTER_READ（対象を読む段の後に範囲を変える段を呼んだ）も 10 の停止で、同じ命令・入力要求・質問を出し直さず、範囲を足す別の手段を試さない（[procedures.md](procedures.md) の冒頭）
- ANSWER_NOT_BOUND（inbox の回答が、利用者が確認に答えた記録と結び付かない）も 10 の停止で、回答を書き直さず、同じ質問を出し直さない（[answers.md](answers.md) の 4 章）
- MODE_UNDETERMINED の 10 の停止（`data.provisional` が fresh・issued・failed。確認中の 2 回目の質問・最初の問の外の回答・対話の根拠の照らし直しに落ちた後）も同じ扱いで、質問を出し直さず、`display` を出して停止として戻す

## 4. 戻し方

段の終わりに、呼び出し元（confirm・approve は `anaguma:orchestrator-audit`、env は `anaguma:audit-retest`）が読む 1 行を出す。行の前に `display` を出し終えておく。下の表の `<段>` は、スキルの引数（`confirm`・`approve`・`env`）に置き換える。env の段の「完了」の書式の細部は [env-registration.md](env-registration.md) の 8 章。

| 結果 | 出す 1 行 | 括弧の中の値の出どころ |
|---|---|---|
| confirm が終わった（「対象の区分」を聞いた） | `audit-scope confirm: 完了（区分 <asset_class>）` | step=asset の B12 の `data.asset_class`（`self`・`customer`） |
| confirm が終わった（「対象の区分」を聞いていない。範囲が記録済み） | `audit-scope confirm: 完了（区分 <asset_class>・記録済み）` | B07 の `data.summary.asset_class`（`self`・`company`・`customer`） |
| confirm が終わった（非対話） | `audit-scope confirm: 完了（非対話・質問なし）` | — |
| approve が終わった | `audit-scope approve: 完了（承認 <choice>）` | B12 の `data.choice`（`run_with_intel`・`run_without_intel`） |
| approve が終わった（非対話） | `audit-scope approve: 完了（非対話・承認の質問なし）` | — |
| env で動的環境を登録した | `audit-scope env: 完了（登録 <env_id>・<class>）` | B12 の `data.env_id`・`data.class`（local・staging・production） |
| env で登録しなかった | `audit-scope env: 完了（未登録・<code>）` | B11・B12 の `reasons` の先頭（NO_ENV・OUT_OF_SCOPE・PROD_UNSUPPORTED・CUSTOMER_DYNAMIC_UNSUPPORTED・VERSION_UNVERIFIED）。利用者が登録しないと答えたときは「登録しない」 |
| env で登録済みの検証環境の承諾の入力を受け付けた | `audit-scope env: 完了（承諾の入力）` | B07 の `next` の consent template から始め、B09 が受け付けたとき |
| env が終わった（非対話・B13 で切り替えた） | `audit-scope env: 完了（非対話・質問なし）` | — |
| 終了コード 10・NOT_APPROVED | `audit-scope <段>: 停止（<code>）` | `stop.code`、無ければ `reasons` の先頭 |
| 終了コード 1・2・12・13 | `audit-scope <段>: 停止（終了コード <n>）` | 封筒の `exit` |
| 利用者が中止を求めた・確認を退けた | `audit-scope <段>: 停止（利用者の中止）` | — |
| フックが止めた | `audit-scope <段>: 停止（フックが止めた）` | — |
| ホストの権限の仕組みが道具の呼び出しを許可しなかった（利用者が呼び出しの許可を断った・権限の設定が拒んだ） | `audit-scope <段>: 停止（許可されなかった）` | — |
| 段の手順の外の命令が `next` に出た（例: confirm・approve の段の step=env、env の段の plan make・ask make --step approve・retest・probe） | `audit-scope <段>: 停止（段の外の手順）` | — |
| 呼ばれた段の前提がそろっていない | `audit-scope <段>: 停止（前提の不足）` | — |

- `run_with_intel` は「照会して実行」で、呼び出し元は依存の照会（B19）に進む。`run_without_intel` は「照会せず実行」「実行（外部照会なし）」「登録する」で、照会を送らない
- 停止の 1 行の後は、このスキルの手順を続けない。session end（B31）と最後の表示は呼び出し元が行う
