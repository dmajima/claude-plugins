# 実行手順

このファイルはスキル `audit-report` の手順の細部を定める。命令の決定の条件の正本は [../SKILL.md](../SKILL.md) の実行フロー 1、表示・提出前の確認・依頼への対応の規則は [rules.md](rules.md)、エージェントの段は [agent-roles.md](agent-roles.md) に置く。封筒と報告書の形の正本は bb.sh とスクリプト（プラグインのルートの `references/scripts/report/` の `report_render.py`・`report_html.py`）で、本書と食い違えばスクリプトが正。

> 環境構築（venv）は bb.sh の B01 が行う（プラグインのルートの `references/scripts/setup/`）。本スキルは venv を作らず、python を直接起動しない。

## 用語

| 用語 | 意味 |
|---|---|
| 封筒 | bb.sh の各サブコマンドが標準出力に出す 1 行の JSON（欄は bb・cmd・run_id・ok・exit・stop・reasons・display・next・data） |
| ENTRY | bb.sh の絶対パスの綴り。B01 の封筒の data.entry の値 |
| REST | bb.sh に渡すサブコマンドと引数の並び。B28 は `report render --run <R>` |
| `<R>` | B01 の封筒の run_id。args の `--run` の値と同じ |
| B28 | `report render --run <R>`。指摘台帳・実行記録・作業フォルダの材料から報告書 3 ファイルを作るサブコマンド。本スキルだけが実行する |
| 対象フォルダ | データ面の保存先の、対象ごとのフォルダ（`targets/<対象名>/`）。対象のリポジトリの中ではない |
| 報告書と承諾の保存先 | 報告書を置く所。対象のリポジトリの直下の `.agent/.local/plugins/anaguma/{リポジトリ名}/`（リポジトリでない対象は、ホームの直下の `.agent/.local/plugins/anaguma/{サイト名}/`） |
| HTML・要約・詳細 | 報告書の 3 ファイル。HTML（`Report_{対象の名前}_yyyyMMdd.html`）は顧客への報告とエンジニアの確認の両方に使う 1 ファイルで、取扱注意。要約（`summary.md`）は 1 頁・50 行以内で、コードと所在を含まない。詳細（`detail.md`）は取扱注意で、HTML と同じ章立てに、受託側だけが見る記録と、提出前の確認の記入欄を足した物 |
| 提出前の確認 | 報告書を渡す前に人が確かめる一覧。構成は [rules.md](rules.md) の 2 章 |

## 1. 命令の決定

### 入力

| 項目 | 内容 |
|---|---|
| args | `--run <R> --mode <audit か retest>`（orchestrator-audit が渡す） |
| 直前の封筒 | audit は B16（data.done が true）、retest は B27、report-only は B06 |
| ENTRY | B01 の封筒の data.entry |

### 出力

| 項目 | 内容 |
|---|---|
| B28 の命令 | `bash "<ENTRY>" report render --run <R>` の 1 行 |

### 処理

1. args を `--run <R> --mode <M>` として読む。`<R>` が B01 の封筒の run_id と一致し、`<M>` が audit か retest であることを確かめる
2. 直前の封筒の cmd が `report render` なら、B28 は実行済みである。SKILL.md の前提の表の 2 行目のとおりに戻る（2 章と 3 章は行わない）
3. ENTRY（B01 の data.entry の綴りのまま）と REST `report render --run <R>` から、命令 `bash "<ENTRY>" report render --run <R>` を組み立てる。直前の封筒の next の command の文字列は実行に使わない
4. 直前の封筒の next に report render の命令の要素があれば、その command の ENTRY の後ろ（2 個目の `"` に続く半角空白 1 つより後）が REST `report render --run <R>` と一致することを確かめる。要素が無ければ照合しない
5. 1 か 4 の確認が通らない・ENTRY が会話の中に無いときは、SKILL.md の前提の表の 1 行目のとおりに戻る（シェルの道具の実行 0 回・出力は `audit-report: 停止（前提の不足）` の 1 行だけ）

| 判定 | 命令 | 理由 |
|---|---|---|
| OK | `bash "<ENTRY>" report render --run <R>` | ENTRY は data.entry の綴りのまま。REST は bb.sh の B28 の形のまま |
| NG | 直前の封筒の next の command の文字列をそのまま実行する | 命令は data.entry で組み立てる。next は REST の照合にだけ使う |
| NG | `bash "${<プラグインのルートの変数>}/references/scripts/entry/bb.sh" report render --run <R>` | `$` を含む命令は診断区間の中の許可形の外（変数の綴りをシェルに渡さない。ホストの補足の「起動の部品とプラグインのルート」） |
| NG | `cd <対象> && bash "<ENTRY>" report render --run <R>` | 前後にコマンドを付けない |
| NG | `bash "<ENTRY>" report render --run <R> --mode audit` | B28 の形に無い引数（使い方の誤り。終了コード 2） |

## 2. 報告書の生成（B28）

### 処理

1. シェルの道具で 1 章の命令を 1 回だけ実行する。時間の上限（timeout）は 600000（照合した next の要素の timeout_ms が整数ならその値）。背景に回さない（シェルの道具に渡す欄はホストの補足の「シェルの道具」）
2. 標準出力の `{"bb":"1"` で始まる 1 行を封筒として読む（標準エラーの行は読まなくてよい）。JSON として読めない・欄が欠ける・bb が "1" でない・run_id が `<R>` と違うときは、終了コード 1 と同じに扱う
3. 封筒が無い（フックが止めた・時間切れ・bb.sh が見つからない）ときは、シェルの道具の出力（フックの理由文を含む）をそのまま示し、推測の説明（原因の推定・回避の方法）を足さず、再実行せずに戻る
4. 封筒の display を [rules.md](rules.md) の 1 章のとおりに出す
5. 3 章の表で終了コードの扱いを決める

### 封筒の欄（B28）

| 欄 | 内容 | 本スキルの扱い |
|---|---|---|
| cmd | `report render` | 照合だけ |
| ok・exit | 3 章 | 3 章 |
| stop | 終了コード 0 では null | 0 以外で 3 要素があれば display に入っている |
| reasons | 一覧の指摘と材料（照会・在庫）の理由コード（全順序） | 足さない・消さない・言い換えない。詳細は報告書の中にある |
| display | 「報告書を作りました（HTML は報告と確認の両方に使う形で取扱注意、要約は共有しやすい形、詳細は取扱注意）」・「HTML: <絶対パス>」（作らなかったときは、その理由の 1 行）・「要約: <絶対パス>」・「詳細: <絶対パス>」・件数と診断範囲の 1 行・（対象の中に置けなかったとき）ホーム側に置いた理由の行・（あれば）この端末の診断の記録に無いファイルの注意の行・（あれば）書く前の検査で伏せ直した数の注意の行・提出前の確認 | そのまま出す |
| next | audit・retest は `tree verify --run <R>`、report-only は `session end --run <R>` | 実行しない（orchestrator-audit が実行する） |
| data | report_dir・html_path（作らなかったときは null）・summary_path・detail_path・sha256・lines・facts・masked・residual_masked・previous_report・ledger_rows | 読むだけ。値を応答で言い換えない・計算し直さない |

- 報告書の置き場所は、報告書と承諾の保存先の `yyyyMMdd_reports/`。同じ日の 2 回目の実行からは、3 つのファイルの名前に同じ番号（`_2` など）が付く。絶対パスは display にだけ出る
- B28 は台帳を変えない。ファイルを書いた後に、診断の記録の `runs/<R>/report.json` に置き場所と SHA-256 を残し、実行記録に `report_rendered` の出来事（SHA-256 と件数）を 1 行足す
- スクリプトは書く前に、要約と詳細を秘匿の検査でもう一度走査し（コードの囲いごとと、ほかは 1 行ずつ）、伏せ残しがあればそこを伏せて、数を display に出す。伏せられなければ書かない（終了コード 1）。HTML に伏せ残しの疑いがあるときと、HTML のファイルだけを書けなかったときは、要約と詳細を残し、display に理由を出す（終了コード 0。どちらも data.html_path は null）
- 対象のリポジトリの中に報告書を書けないときは、スクリプトが 3 つともホーム側に書く（display に理由の行が出る。終了コード 0）

## 3. 終了コードの扱い

| 終了コード | 意味（B28） | 報告書のファイル | 動作 |
|---|---|---|---|
| 0 | 完了（3 ファイル〔HTML を作らなかったか書けなかったときは、要約と詳細〕を書き、実行記録に report_rendered を足した） | 完成 | display を出して戻る |
| 1 | 秘匿の不備（秘匿の検査ができない・伏せられない値が残る）・内部エラー | 秘匿の不備は書く前に止まる。内部エラーは書いた後にも起き得る | display を出して戻る。原因を推測で直さない |
| 2 | 使い方の誤り（命令の形・audit と retest 以外の実行で呼んだ） | 書く前に止まる | display を出して戻る。命令を作り直して再実行しない |
| 10 | 実行単位の停止（B28 は通常返さない） | 分からない | stop の 3 要素を含む display を出して戻る |
| 12 | 検査不能（指摘台帳か実行記録の連鎖が登録簿と一致しない） | 材料を読む段の不一致は書く前に止まる。実行記録への追記の段の不一致は書いた後 | display を出して戻る。「異常なし」「報告書を作った」と言い換えない |
| 13 | 環境の不備（作業フォルダ・記録した python・記録の書き込み） | 書いた後にも起き得る（このとき report_rendered の記録は無い） | display を出して戻る。設定やファイルを変えない |
| 封筒が無い | フックが止めた・時間切れ・bb.sh が見つからない | 分からない | シェルの道具の出力をそのまま示し、推測の説明を足さずに戻る（2 章の処理 3） |

- 0 以外と封筒が無いときは、報告書を完成とみなさない。報告書の保存先にファイルが残っていても、開かない・消さない・完成した報告書として案内しない
- どの場合も、B28 を再実行しない・ほかの命令で代えない・報告書を自分で書かない（書き込みの道具・編集の道具・シェルの道具のどれでも）
- 戻った後の扱い（終了コードによらず、audit・retest は tree verify → session end、report-only は session end。session end が 0 以外のときだけ window close。B28 はやり直さない）は、`anaguma:orchestrator-audit` の封筒の扱い（終える前の事後の確認）が持つ

## 分岐ルール

命令の決定の分岐は SKILL.md の実行フロー 1 の表、提出前の確認の形の分岐は [rules.md](rules.md) の 2 章に置く。本書の表は、それ以外の分岐だけを持つ。

| 条件 | 動作 |
|---|---|
| args の `--mode` が audit（通常の audit） | B28 の next は tree verify |
| args の `--mode` が audit（report-only） | B28 の next は session end。台帳を変えない |
| args の `--mode` が retest | B28 の next は tree verify |
| 資産の区分（顧客・自分または自社） | 手順は同じ。提出前の確認の形だけが変わる |
| 指摘 0 件・全件判定不能 | 同じ手順。総合判定の語を足さない（[rules.md](rules.md) の 1 章） |
| B28 の display に「取り込みの終わっていない packet N 件（…）は、結果を台帳に取り込んでいないため、その範囲を未判定として報告書に出しました」の行がある | 同じ手順。その行もそのまま出す。報告書は、その観点を「未実施（取り込みの終わっていない packet）」、その段も「未実施（取り込みの終わっていない packet）」として出している（スクリプトが書く）。次の手段（例: 範囲を絞った再実行）は display に無いので足さず、総合判定の語も足さない。通常は、B16 が発行を終えるまで B28 に進まない（取り込みの終わっていない packet があると、B16 は done を出さない） |
| フック未確認（B03 の data.hook が not_confirmed） | 同じ手順。報告書の留意事項に「フック未稼働。書き込みは事後検出のみ」をスクリプトが入れる |
| 非対話 | 同じ手順（質問と入力の要求は対話でも出さない） |
