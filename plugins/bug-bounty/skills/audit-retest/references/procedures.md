# 実行手順（procedures）

このファイルはスキル `audit-retest` の段ごとの手順と分岐を定める。命令の形の正本はプラグインの bb.sh とスクリプト（`${CLAUDE_PLUGIN_ROOT}/references/scripts/`。entry/dispatch.py・ledger/judge.py・scope/plan.py・scope/ask.py・probe/）で、本書と食い違えばスクリプトが正。probe の起動の作法は [probe.md](probe.md)、表示と依頼への対応は [rules.md](rules.md)。

> 環境構築（venv）は bb.sh の B01 が行う。本スキルは venv を作らず、python を直接起動しない（環境構築の手順は持たない）。

| 記号 | 意味 |
|---|---|
| `<ENTRY>` | B01（session start）の封筒の data.entry（bb.sh の絶対パスの綴り） |
| `<R>` | B01 の封筒の run_id |
| AQ | AskUserQuestion の呼び出し 1 回 |
| W | inbox への Write（next の Write の path に書く） |

## 1. 封筒の扱い（全段で共通）

### 1.1 読み方

- 命令は `bash "<ENTRY>" <REST>` の形だけ。Bash の標準出力の `{"bb":"1"` で始まる 1 行を封筒として読み、標準エラーの行は読まない
- 封筒を受け取るたび、次の道具を呼ぶ前に display の各行をそのまま出す（言い換え・要約・省略・行の結合をしない。[rules.md](rules.md) の 1 章）
- timeout は next の timeout_ms が整数ならその値（B26 は必ず）、null か next に無い命令なら 600000。run_in_background を指定しない
- next の `"tool": "Bash"` は、その面のシェルの道具を指す。Cowork（B01 を mcp__workspace__bash で実行した実行）では mcp__workspace__bash に command の欄だけを入れ、timeout を入れない（Cowork は動的確認をしないので B26 に届かない）

### 1.2 終了コード

| 終了コード | 動作 |
|---|---|
| 0 | display を出し、next に従う（「未実施（理由）」「送信 0（理由）」「遮断で停止」も正当な終了） |
| 10 | 3 要素を含む display を出し、next を実行せずに `audit-retest: 停止（<stop.code>）` で戻る |
| 1・2・12・13 | display を出し、next を実行せずに `audit-retest: 停止（終了コード <n>）` で戻る。命令を作り直して再実行しない |

- 窓を開いた実行で窓が閉じられた・期限切れになったときは、入口（dispatch）が終了コード 10（HOOK_NOT_CONFIRMED）で止める。上の表のとおり戻す
- 道具の呼び出しがフックに止められたとき（理由文「窓の中で使えるのは bb.sh 経由だけ」など）は、同じ呼び出しを繰り返さず、形を変えて試さず、理由文を示して `audit-retest: 停止（フックが止めた）` で戻る

### 1.3 next の扱い

- next はどの場面でも配列の順に 1 つずつ実行する。実行した命令の封筒に next があれば、それを先に済ませてから元の残りに戻る。next を飛ばしたり入れ替えたりして先へ進めない
- next の command を書き換えない（引数・空白・引用符を変えず、前後にコマンドを付けない）
- B27 の next の report render（B28）は実行しない（戻りの合図として orchestrator-audit に返す）
- next に session end（B31）・window close（B32）・tree verify（B30）が出たら、実行せずに停止として戻す（それらは orchestrator-audit が行う）。B07 の next の `ask make --step asset` も実行せずに止める（data.rebind が true のときは audit-scope の confirm に任せる。2.1）

### 1.4 next が空のときの次

| 直前の封筒 | 次に実行する REST |
|---|---|
| B07 `scope show` | `retest select --run <R>` |
| audit-scope env の「完了」の 1 行 | `retest select --run <R>` |
| audit-scope confirm の「完了」の 1 行（Cowork の ①） | `retest select --run <R>` |
| B22 `retest select` | `retest static --run <R>` |
| B14 `plan make`（非対話。data.dynamic が null） | `retest version --run <R>` |
| B11 `ask make --step retest`（data.ask が null） | `retest version --run <R>` |
| B12 `ask record --step retest`（data.approved が true） | `probe prepare --run <R>` |
| 上記にない封筒 | 推測で命令を作らない。`audit-retest: 停止（段の外の手順）` で戻る |

## 2. 範囲の状態と対象の選択（B07・B22）

### 2.1 範囲の状態（B07）

`bash "<ENTRY>" scope show --run <R>` を実行し、display（範囲の要約・動的環境の一覧・前回からの差分）を出す。

| B07 の next | 動作 |
|---|---|
| 空 | 2.2 の B22 へ（動的環境を登録済みで承諾も足りる・非対話） |
| `ask make --run <R> --step env`（動的環境が未登録・回答の期限切れ） | 3 章で audit-scope に任せ、「完了」なら 2.2 の B22 へ |
| `consent template --run <R>`（登録済みの検証環境の承諾が無い・期限切れ。display に「動的環境 eN（検証環境）の承諾の記録が…。次の入力要求で承諾を入力してください」の行・data.env_consent） | 3 章で audit-scope に任せ、「完了」なら 2.2 の B22 へ（入力した承諾は計画の承認のときに記録される） |
| `ask make --run <R> --step asset` で data.rebind が true（Cowork。面が cowork か基点が work で、範囲を登録済み。B07 の data.steps は asset・retest） | 範囲の持ち越しに毎回の ① を求める実行（LD-126 の (2)）。B22 の前に Skill `bug-bounty:audit-scope`（args `confirm`）を呼んで ① を 1 回聞き、戻りの 1 行（`audit-scope confirm: …`）が「完了」なら 2.2 の B22 へ、「停止」なら `audit-retest: 停止（<audit-scope の括弧の中>）` で戻る。動的環境の登録・検証環境の承諾と、受容の提案の検査（B21）は行わない |
| `ask make --run <R> --step asset` で data.rebind が false（範囲が未登録・登録簿と一致しない） | retest の手順の外（retest は audit で範囲と指摘を登録した対象が前提。① を聞くと retest の質問の上限も超える）。実行せず、B22 も実行しない。B07 の display をそのまま出してから、停止の 1 行で戻る（下の規則） |

- 停止の 1 行: B07 の display に次の手段（3 要素の「次の手段」の行）があれば `audit-retest: 停止（範囲の確認が要る）`。無ければ（B07 は「範囲: 未登録（…）」「範囲: 記録が登録簿と一致しないため使いません（未確認）」の行だけを出す）、次の手段を足して `audit-retest: 停止（範囲の確認が要る。次の手段: 先に /bug-bounty:audit で範囲を確定してから /bug-bounty:retest を実行する）` を出す。それ以外の説明は足さない
- B07 の data.steps・data.summary・data.rebind はスクリプトの判定で、モデルが作り変えない
- Cowork で ① を経ずに B22・B24 を実行すると、その段が登録簿を読む前に終了コード 10（① が結び付いていなければ ASSET_CLASS_UNKNOWN、確認中は MODE_UNDETERMINED、非対話は SCOPE_UNCONFIRMED。細目は data.rebind）で止める。1.2 の表のとおり停止として戻す

### 2.2 対象の選択（B22）

`bash "<ENTRY>" retest select --run <R>` を実行し、display（対象の選び方の 1 行・対象の件数・対象外の件数・受容済みの警告・使わなかった報告の件数）を逐語で出す。

- 対象の指摘を修正確認待ちにする（修正の申告として扱う）のはスクリプト。受容済み・誤検知・修正確認済み・台帳に無い ID は対象外として表示される
- 指摘 ID・ids=・report= が無いとき（target= だけのときを含む。target= は対象のフォルダを決める引数で、指摘を選ばない）の既定の対象は、最新の報告（報告の完了の記録の台帳の時点が最も新しいもの）の時点で台帳にあった指摘のうち、いま未対応・修正確認待ちのもの（LD-77）。対象を選ぶのはスクリプトで、モデルが一覧を作らない
- 既定の選び方で 0 件のときは、display に 3 要素（何が起きたか・影響・次の手段〔指摘の ID を指定して retest する〕）が出る。そのまま逐語で示す
- data.selected が空でも止めない（B24 へ進む。判定は B27 が行う）

## 3. 動的環境の登録と承諾の入力（audit-scope env）

| 条件 | 動作 |
|---|---|
| B07 の next が `ask make --run <R> --step env` か `consent template --run <R>` | B22 の前に Skill `bug-bounty:audit-scope`（args `env`）を呼ぶ |
| B07 の next が空 | 呼ばずに 2.2 の B22 へ |

- audit-scope が B07 の next の命令から始め、宛先の入力要求・登録の質問（local は質問なし）・関与する層・検証環境の承諾の入力要求・所有確認のトークン（B10）を、封筒の next のとおりに進める。本スキルはその段の命令を自分で実行しない
- 戻りの 1 行（`audit-scope env: …`）の扱い:

| 戻り | 動作 |
|---|---|
| 「完了」を含む（登録した・登録しなかった・承諾を入力した・非対話） | 2.2 の B22 へ。登録しなかったときも静的の再検査は続ける（動的確認は B14 が未実施の理由を出す） |
| 「停止」を含む・どちらも含まない 1 行で終わった | `audit-retest: 停止（<audit-scope の括弧の中>）` で戻る（B22 を実行しない） |

- この段で出した AQ（step=env・layers・rerun と、Cowork の audit-scope confirm の ①）は、retest 全体の回数に数える（4.3）
- B22 の後に audit-scope（args env）を呼ばない。呼んでも、範囲を変える段はスクリプトが SCOPE_CHANGE_AFTER_READ で止める（戻りの「停止（SCOPE_CHANGE_AFTER_READ）」は上の表の「停止」の行のとおり）

## 4. 静的の再検査・計画・承認（B24・B14・B11・B12）

### 4.1 静的の再検査（B24）

`bash "<ENTRY>" retest static --run <R>` を実行し、display（要素ごとの残存・消滅・不明の件数・動的な再確認の要求の件数）を出す。next の `plan make --run <R>` へ進む。

- 要素の判定（残存・消滅・不明）と、動的な再確認の要求（経路・パラメータ・送る値）はスクリプトが作る。「パターンが消えた」を「直った」と言い換えない

### 4.2 計画（B14）

next の `plan make --run <R>` を実行し、display をそのまま出す。

- 計画本文（retest）の欄: 1 対象（区分・ホスト・承諾）/ 2 内容（指摘・GET / HEAD のみ・件数と、要求ごとの経路・パラメータ・確認のクラス・件数。送る値は出ない）/ 3 上限 / 4 中断の文（FT-B3）/ 5 データ / 6 記録先 / 7 検査の状態（B2）/ 8 承認の注意（FT-B1。ローカルは出ない）
- 2 行目は、群（指摘・確認のクラス・メソッド・経路・パラメータの名前が同じ要求）ごとの「<指摘 ID> <確認のクラスの名前>: GET <経路> のパラメータ <名前>・<件数> 件」の並び（版の識別子の要求は「版の確認」、所有確認の GET は「所有確認」）。群が多い・経路が長いときは、確認のクラスごとの件数にまとまり、「要求ごとの経路とパラメータは記録先の plan.json の dynamic.requests」と示される
- 静的レビューの所見の手掛かり（経路とパラメータ）から作った要求があるときは、どちらの形でも「状態を変える要求・…は送らない」の直前に「参照系の確認は監査の時点 <run_id> のコード。」が入る（監査の run_id は 3 件まで「・」で並び、残りは「ほか N 件」。版の確認と所有確認の要求には付かない）。例（群ごとの形）:

```text
内容: GET / HEAD のみ・計 6 件（版の確認: GET /・1 件／BB-1a2b3c4d-0001 <確認のクラスの名前>: GET /search のパラメータ q・1 件／BB-1a2b3c4d-0002 <確認のクラスの名前>: GET /items のパラメータ id・4 件）。参照系の確認は監査の時点 r20261120T010203Z-1a2b3c4d のコード。状態を変える要求・ログイン・フォーム送信・負荷・総当たりは送らない
```
- 本スキルは plan.json を開いて書き写さない。利用者が詳細を求めたら、B14 の data.plan_file（plan.json の絶対パス）を示し、利用者が開く
- 動的確認ができないとき（data.dynamic が null）は、静的の再検査だけの本文と、未実施の理由の 3 要素（NO_ENV・NON_INTERACTIVE・HOOK_NOT_CONFIRMED・PROD_UNSUPPORTED・CUSTOMER_DYNAMIC_UNSUPPORTED・Cowork の OUT_OF_RELEASE_SCOPE〔細目 cowork_dynamic〕など）が display に出る。止めずに進む

### 4.3 承認の質問（B11 → AQ → W → B12）

1. next の `ask make --run <R> --step retest`（B11）を実行する。data.ask が null（動的確認の計画が無い）なら質問を出さずに 6 章の B23 へ
2. 出す前に、この実行で出した AQ の回数（audit-scope の env の段の step=env・layers・rerun と、Cowork の confirm の ① を含む）を数える。出すと上限（2 回。step=layers を出した実行は 3 回）を超えるときは、出さずに `audit-retest: 停止（質問の上限）` で戻る
3. data.ask.questions をそのまま AQ に渡す（① 対象は指摘 ID・ids=・report= が無く〔target= だけのときを含む〕変種があるときだけ。② 計画の承認の問は、計画本文の 1 行目の末尾に、送信先・計画ダイジェストの先頭（その実行で入力した検証環境の承諾の期間と、結び付けの無い登録の印〔窓を開いていない実行で登録した環境と、ループバックの環境〕があればそれも）の括弧を足したもの。括弧を省かない）。questions のほかの欄（answers・annotations・preview・metadata など）を入れない。回答の書き方は [rules.md](rules.md) の 2 章
4. 回答を next の Write の path（`answer-retest.json`）に書き、next の `ask record --run <R> --step retest --inbox answer-retest.json`（B12）を実行する

| AQ の結果 | 動作 |
|---|---|
| 回答が返った（自由記入を含む） | 3・4 のとおり書いて B12 へ |
| 道具が無い・誤りを返す・応答が返らない | 回答を書かず `mode downgrade --run <R>`（B13）。終了コード 0 なら以後は非対話として 6 章の B23 へ（B25・B26 を実行しない）、0 以外なら 1.2 の表のとおり停止 |
| 利用者が退けた（Esc・却下） | 回答を書かず、B13 にせず、`audit-retest: 停止（利用者の中止）` で戻る。同じ質問を出し直さない |

### 4.4 承認の結果（B12）

| B12 の結果 | 動作 |
|---|---|
| 終了コード 0・data.approved が true（next が空） | display（承認の記録）を出し、5 章の B25 へ |
| 終了コード 0・NOT_APPROVED・next が `retest version --run <R>`（② で「実施しない」・計画の作成から 600 秒を過ぎた・同じ時刻。後の 2 つは display に「この実行は動的確認をせず、静的の再検査を続けます（…retest をやり直してください）」が入る） | display を出し、next の B23 へ（6 章。動的確認なし。静的の再検査で判定する。承認と local の申告と検証環境の承諾は記録されない） |
| 終了コード 0・NOT_APPROVED・next が session end（① 対象で「中止」〔再確認をしない選択〕・計画が質問の後に変わった・範囲が登録簿と一致しない） | display を出し、session end を実行せずに `audit-retest: 停止（NOT_APPROVED）` で戻る（orchestrator-audit が B30 → B31 で終える） |
| 終了コード 10・ANSWER_NOT_BOUND（回答が、利用者が AskUserQuestion で答えた記録と結び付かない） | display を出し、回答を書き直さず、同じ質問を出し直さずに `audit-retest: 停止（ANSWER_NOT_BOUND）` で戻る（承認・local の申告・検証環境の承諾は記録されない。静的の再検査に進まない） |
| 終了コード 2（回答の形・使い回し） | 1.2 の表のとおり停止。回答を書き直して再実行しない |

- どの行も next のとおりに進む。質問を出し直さない・計画を作り直さない（質問の回数の上限があるため）

## 5. 動的な再現確認（B25・B26）

[probe.md](probe.md) の手順で行う。B25 の後は、次のどちらかで 6 章へ進む。

- B25 の next に B26 がある → B26 を実行し、その next の `retest version --run <R>`
- B25 の next が `retest version --run <R>` だけ（送れない理由を 3 要素で表示）→ B26 を実行しない

## 6. 版確認・判定・戻し方（B23・B27）

### 6.1 版確認（B23）

`bash "<ENTRY>" retest version --run <R>` を実行し、display（確認済み・申告のみ・確認不能・対象外）を出す。next の `retest judge --run <R>` へ進む。

- 版の判定（識別子の取得・git の祖先関係）はスクリプトが行う。版の NG は動的な再確認の結果だけに効き、静的の再検査は独立に判定される

### 6.2 判定（B27）

next の `retest judge --run <R>` を実行し、display（回帰結果の件数・判定不能の理由・誤検知候補・判定しなかった指摘・本番は確認していない旨）をそのまま出す。

- 状態の更新（解消 → 修正確認済み / 未解消・一部解消 → 未対応 / 判定不能 → 修正確認待ちのまま）はスクリプトが台帳に書く
- Cowork の retest では動的確認をしないので、元が再現済みの指摘は判定不能（修正確認待ちのまま）で、理由の先頭は OUT_OF_RELEASE_SCOPE（この版の範囲外）。静的の再検査で検出条件が消えていれば「静的所見: 解消の見込み」と出るが、修正確認済みにはならない。元が静的の指摘は、静的の再検査で消えていれば今のとおり解消（確認の範囲は静的のみ）。どれも display のまま出し、「解消」と言い換えない
- B27 の next の report render（B28）は実行しない。B27 の封筒を戻りの合図として返す

### 6.3 戻りの 1 行

| 結果 | 出すもの |
|---|---|
| B27 が終了コード 0 | B27 の封筒（display を出し終えた状態）。1 行は足さない |
| 前提の不足 | `audit-retest: 停止（前提の不足）` |
| 終了コード 10 | `audit-retest: 停止（<stop.code>）` |
| 終了コード 1・2・12・13 | `audit-retest: 停止（終了コード <n>）` |
| 範囲が前提を満たさない（2.1） | `audit-retest: 停止（範囲の確認が要る）`。B07 の display に次の手段が無いときは `audit-retest: 停止（範囲の確認が要る。次の手段: 先に /bug-bounty:audit で範囲を確定してから /bug-bounty:retest を実行する）` |
| audit-scope env の停止・Cowork の ① の audit-scope confirm の停止 | `audit-retest: 停止（<audit-scope の括弧の中>）` |
| ① 対象で「中止」 | `audit-retest: 停止（NOT_APPROVED）` |
| 質問の上限 | `audit-retest: 停止（質問の上限）` |
| 利用者の中止・質問を退けた | `audit-retest: 停止（利用者の中止）` |
| フックが止めた | `audit-retest: 停止（フックが止めた）` |
| 1.4 の表に無い封筒 | `audit-retest: 停止（段の外の手順）` |

- 停止の 1 行の後は手順を続けない。B30・B31 と最後の表示は orchestrator-audit が行う

## 7. 流れ

```mermaid
flowchart TD
  S07["B07 scope show"] -->|"next が asset・data.rebind が false"| STOP["停止（範囲の確認が要る）"]
  S07 -->|"next が asset・data.rebind が true（Cowork）"| ASSET["audit-scope confirm（① を 1 回）"]
  ASSET -->|"完了"| S22
  ASSET -->|"停止"| STOP4["停止（audit-scope の理由）"]
  S07 -->|"next が step=env・consent template"| ENV["audit-scope env（動的環境の登録・承諾の入力）"]
  S07 -->|"next が空"| S22["B22 retest select"]
  ENV -->|"完了"| S22
  ENV -->|"停止"| STOP2["停止（audit-scope の理由）"]
  S22 --> S24["B24 retest static"]
  S24 --> S14["B14 plan make"]
  S14 -->|"data.dynamic が null"| S23["B23 retest version"]
  S14 --> S11["B11 ask make step=retest → AQ → W → B12"]
  S11 -->|"承認（next が空）"| S25["B25 probe prepare"]
  S11 -->|"next が retest version"| S23
  S11 -->|"next が session end（① で中止）"| STOP3["停止（NOT_APPROVED）"]
  S25 -->|"next に B26"| S26["B26 probe run（timeout = timeout_ms）"]
  S25 -->|"送れない理由"| S23
  S26 --> S23
  S23 --> S27["B27 retest judge"]
  S27 --> RET["B27 の封筒を返す（B28 は audit-report）"]
```
