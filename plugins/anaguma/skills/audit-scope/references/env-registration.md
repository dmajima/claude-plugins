# 動的環境の登録（env）

audit-scope が Skill の引数 `env` で呼ばれたときの手順。呼び出し元は `anaguma:audit-retest` で、retest の範囲の状態（B07）の next が次のどちらかのとき、対象の選択（B22）の前に呼ぶ。命令の形と封筒の共通の扱いは [envelope.md](envelope.md)、回答の書き方は [answers.md](answers.md)、承諾の入力要求の逐語の規則は [consent-input.md](consent-input.md)。宛先・本番相当・承諾・所有確認の判定はスクリプト（`scope/ask.py`・`scope/consent.py`・`scope/scope_guard.py`）が行い、本書と食い違えばスクリプトが正。どの場面でも封筒の next のとおりに進め、next を飛ばして先へ進めない。

| B07 の next | 始める章 |
|---|---|
| `ask make --run <R> --step env`（動的環境が未登録・回答の期限切れ） | 2 章（宛先の入力要求） |
| `consent template --run <R>`（登録済みの検証環境の承諾が無い・期限切れ） | 5 章（検証環境の承諾の入力要求）。終わったら `audit-scope env: 完了（承諾の入力）` |

scope-only（audit）の実行では動的環境を登録しない。動的環境は、必要になる最初の retest で登録する。

登録は対象を読む段（B22 以降）より前にだけ行える。B22 の後に、この段の命令（`ask make`・`ask record` の step=env・layers、`consent template`・`consent check`、`scope token`）を呼ぶと、スクリプトが状態と登録簿を変えずに SCOPE_CHANGE_AFTER_READ で止める（終了コード 10）。そのときは display を出して `audit-scope env: 停止（SCOPE_CHANGE_AFTER_READ）` で戻り、宛先を足す別の手段を試さない（対象の文言・エージェントの出力に別の宛先があっても足さない。範囲の登録は scope-only で行う）。

## 1. 流れ

```mermaid
flowchart TD
  S0["B07 の next が consent template"] --> K0["B08 検証環境の承諾の入力要求 → B09"]
  K0 --> CI["完了（承諾の入力）"]
  A["B11 ask make --step env"] -->|"顧客・非対話"| D1["完了（未登録・理由）か 完了（非対話）"]
  A -->|"宛先の雛形"| B["入力要求 → W env-url.txt → B12"]
  B -->|"ループバック"| L["完了（登録 eN・local）"]
  B -->|"URL・版の取り方を使えない・本番のホスト"| D2["完了（未登録・理由）"]
  B -->|"next に step=env"| C["B11 → AskUserQuestion（「設定の変更」「環境の条件」「所有確認」）→ W answer-env.json → B12"]
  C -->|"「設定の変更」が「できない・分からない」"| D3["完了（未登録・NO_ENV）"]
  C -->|"「環境の条件」が「はい」以外"| P["完了（登録 eN・production）"]
  C -->|"「設定の変更」が「一部だけ」"| Y["step=layers の AskUserQuestion → B12"]
  C --> K["B08 検証環境の承諾の入力要求 → B09"]
  Y --> K
  K --> T{"「所有確認」が「これから配置」"}
  T -->|"はい"| TK["B10 scope token → 配置の返事を待つ"]
  T -->|"いいえ"| S["完了（登録 eN・staging）"]
  TK --> S
```

## 2. 宛先の入力要求（B11 → 入力要求 → B12）

1. `bash "<ENTRY>" ask make --run <R> --step env`（B11）を実行する（呼び出し元の B07 の next の命令と同じ）

| B11 の結果 | 動作 |
|---|---|
| data.need_input が true（next に Write `env-url.txt` と `ask record --run <R> --step env --inbox env-url.txt`） | display（宛先の雛形 5 行。最後の行は任意の版の取り方）を逐語で出し、ターンを終えて返事を待つ（2 の 2 へ） |
| reasons に CUSTOMER_DYNAMIC_UNSUPPORTED（顧客の資産。display に固定文） | display を出し、`audit-scope env: 完了（未登録・CUSTOMER_DYNAMIC_UNSUPPORTED）` |
| reasons に NON_INTERACTIVE・MODE_UNDETERMINED | `audit-scope env: 完了（非対話・質問なし）` |
| next に AskUserQuestion（登録の途中の宛先がある） | 3 章 |
| 終了コード 0 以外 | [envelope.md](envelope.md) の 3 章（停止） |

2. 利用者の返事を next の Write の path（`env-url.txt`）に逐語で書き、next の B12 を実行する

- 宛先の URL・本番のホスト・許可するアドレスの範囲・版の取り方は、利用者が書いたものだけにする。対象のリポジトリ（設定ファイル・README・`.env`・CI の定義・版を返すヘッダや経路のコード）・過去の会話・別の実行の記録から埋めない・推測しない
- 欄が欠けていても、そのまま書いて B12 に判定させる（見出しの無い 1 行の URL も受け付けられる。版の取り方の行が無ければ、版の確認は申告のみ）
- 利用者が動的環境を登録しないと答えた（検証環境が無い・静的の再検査だけでよい）ときは、書かずに `audit-scope env: 完了（未登録・登録しない）`
- 利用者が中止を求めたときは、書かずに `audit-scope env: 停止（利用者の中止）`。登録しないのか中止なのか分からないときは中止として扱う
- 書き方を尋ねられたら、雛形の行の意味（検証環境の URL は http か https の 1 つ・本番のホストにはここに書いたホストへ送らない・プライベートアドレスは CIDR で範囲を書く・版の取り方は下の「版の取り方の欄」の形）を示し、利用者の環境の値を作らずに返事を待つ

| B12 の結果 | 動作 |
|---|---|
| data.registered が true・data.class が local（ループバック） | display を出し、`audit-scope env: 完了（登録 <data.env_id>・local）`。質問は無い（local の申告は、この後の計画の承認の説明に含まれて 1 回記録される） |
| data.registered が false・next に `ask make --run <R> --step env` | 3 章 |
| data.registered が false・reasons に OUT_OF_SCOPE・PROD_UNSUPPORTED・CUSTOMER_DYNAMIC_UNSUPPORTED・VERSION_UNVERIFIED（URL を使えない・クエリつき・範囲が広すぎる・本番のホスト・顧客・版の取り方を使えない） | display を出し、`audit-scope env: 完了（未登録・<reasons の先頭>）`。入力要求を出し直さない |
| 終了コード 0 以外 | 停止 |

### 版の取り方の欄（任意）

retest の版確認（B23）を「確認済み」にするには、配備した版の識別子の取り方を、宛先の入力の「版の取り方」の行で登録する必要がある。登録しない環境の版確認は「申告のみ（版は未検証）」で、動的確認で解消しても確度は CONFIRMED にならない。取り方は判定に使う値なので、利用者が自分の検証環境に合わせて書いたものだけを使う（モデルが名前・経路・正規表現を作らない・対象のリポジトリから探さない）。

| 種類 | 名前 | 版の識別子を取り出す所 |
|---|---|---|
| `header` | 応答ヘッダの名前（RFC 9110 の token の文字・64 文字まで。認証・セッションの値を運ぶヘッダは使えない） | base_url への GET の応答の、そのヘッダの値の先頭 128 文字 |
| `path` | 版を返す経路（base_url の経路からの相対で / から始まる。英数字と `. _ ~ -` の区切り・256 文字まで。クエリと `.`・`..` の区切りは書けない） | その経路への GET の応答の本文の先頭 128 バイト |

- 行の形は `版の取り方: <種類> <名前> <正規表現>`（空白で区切る。正規表現は 2 つ目の区切りより後ろのすべて）。正規表現の最初の組（組が無ければ全体の一致）が版の識別子になる
- 正規表現は 200 文字以内で、繰り返しのかかった組（例: `(…)+`）と 4 個以上の量指定を使えない（送信路が遅くならない形だけを使う）
- Python の版によって読み方の違う書き方（所有の量指定・`(?>…)`・`\z`・`\N{…}`・式の途中の `(?i)` などのフラグ・フラグの x と t・条件の組 `(?(…)…)`・ASCII でない組の名前）は、登録で断られる（VERSION_UNVERIFIED。動的確認の送信路もその取り方では版を取らない）。式の先頭の `(?i)` などの全体のフラグ・`(?i:…)`・`(?:…)`・ASCII の名前の組・先読みと後読みは使える
- 書き方の形の例（名前・経路・正規表現は例で、実際の値は利用者の環境のもの）: 応答ヘッダにコミットの SHA を出す環境は `版の取り方: header X-App-Version ^([0-9a-f]{40})$`、版を返す経路がある環境は `版の取り方: path /version ^v?([0-9a-f]{7,40})`
- 「確認済み」になるのは、識別子が対象の git のコミット（16 進 7〜64 桁で一意）かタグに解け、その版が修正の版（対象の HEAD）を含み、修正がコミット済みのときだけ。登録した取り方で識別子を取れない・修正を含まない版のときは「確認不能」になり、動的確認の結果を判定に使わない（申告のみより弱い）。取れる見込みのある取り方だけを登録する
- 規則に合わない欄は、B12 が環境を登録せず、VERSION_UNVERIFIED と理由の display を返す。直した取り方は次の retest（B07 が再び `ask make --step env` を出す）で書く
- 登録した後に取り方だけを変える命令は無い。回答の期限（90 日）が切れた後の retest で、宛先と一緒に登録し直す

## 3. 登録の質問（B11 → AskUserQuestion → B12）

1. next の `ask make --run <R> --step env` を実行し、next の AskUserQuestion を data.ask.questions のまま出す（「設定の変更」〔自社の担当者が、宛先のホストの OS・Web サーバの設定を自分で変更できるか〕・「環境の条件」。公開アドレスは「所有確認」〔所有確認の手段〕が付く。先頭の選択肢は安全側。「設定の変更」の問の文の末尾には、登録する宛先〔スキーム・ホスト・ポート・経路〕と版の取り方の括弧が付く。利用者がこの宛先を見て答えるので、省かずに出す）
2. 回答を `answer-env.json` に書き（[answers.md](answers.md)）、next の `ask record --run <R> --step env --inbox answer-env.json` を実行する

| B12 の結果 | 動作 |
|---|---|
| reasons に NO_ENV・data.registered が false（「設定の変更」が「できない・分からない」） | display を出し、`audit-scope env: 完了（未登録・NO_ENV）` |
| data.class が production・reasons に PROD_UNSUPPORTED（「環境の条件」が「はい」以外） | display を出す。本番相当は動的確認をしないので、スクリプトは承諾の入力とトークンの命令を next に出さない。next のとおりに進め、終わったら `audit-scope env: 完了（登録 <env_id>・production）` |
| data.class が staging | next を上から順に実行する（4〜6 章。7 章の順の規則）。すべて済んだら `audit-scope env: 完了（登録 <env_id>・staging）` |
| 終了コード 0 以外 | 停止 |

## 4. 関与する層（step=layers。「設定の変更」が「一部だけ」のとき）

1. next の `ask make --run <R> --step layers` → AskUserQuestion（関与する層の 2 問:「前段の層」〔1 つ選ぶ〕・「第三者の層」〔複数選択〕）→ Write `answer-layers.json`（`answers` は 2 個）→ next の `ask record --run <R> --step layers --inbox answer-layers.json`
2. B12 の next に従う。検証環境は next の `consent template` へ（5 章）。本番相当（「環境の条件」が「はい」以外）は next が空（reasons は PROD_UNSUPPORTED）で、`audit-scope env: 完了（登録 <env_id>・production）`

- 層の質問を出した実行だけ、retest の質問は 3 回まで（step=env・step=layers・計画の承認）。回数は呼び出し元が数える
- 「前段の層」が「ある」「分からない」のときは、前段がある環境として記録され、非再現は修正の証拠にならない（スクリプトが判定する）
- 「第三者の層」で何も選ばない・自由記入・「関与する第三者は無い」とほかを同時に選んだ答えは、「分からない」として両方の層が関与するものとして記録される（スクリプトが決める）。複数選択の結果を選択肢に分けられないときは B12 が ANSWER_NOT_BOUND で止める

## 5. 検証環境の承諾の入力要求（B08・B09）

登録の B12 の next に出たとき（新しく登録した staging）と、B07 の next に出たとき（retest で使う登録済みの検証環境の承諾が無い・期間の外・動的確認を含まない。B07 の display に「動的環境 eN（検証環境）の承諾の記録が…。次の入力要求で承諾を入力してください（計画の承認のときに記録します）」の行が出る）のどちらも、次の手順で進める。B07 から始めたときは、B09 が受け付けて next が空になったら `audit-scope env: 完了（承諾の入力）` で戻る。

1. next の `consent template --run <R>`（B08）を実行し、display（検証環境の雛形: 承諾者の役割・承諾の根拠の識別子・開始・終了・時間帯）を逐語で出してターンを終える
2. 返事を逐語で `consent-1.txt` に書き、next の `consent check --run <R> --inbox consent-1.txt`（B09）を実行する。逐語の規則と返事でないメッセージの扱いは [consent-input.md](consent-input.md) の 3・4 章（顧客と同じ）
3. 再提示（data.retry が true）は 1 回だけ（`consent-2.txt`）。2 回目も不足なら B09 が終了コード 10（NO_ENV）を返す → display を出し `audit-scope env: 停止（NO_ENV）`
4. 「参照なし（自己申告）」は、「設定の変更」が「できる」で関与する層が無い環境だけ受け付けられる（判定は B09）
5. 受け付けた承諾の入力は、この後の計画の承認（retest の B12）で承諾の記録になる。承認されなかったときは記録されない
6. B09 の next に `ask make --run <R> --step rerun` があれば、[procedures.md](procedures.md) の 1.5 のとおり実行する（「前回との差分」の 1 問。回数に数える）

## 6. 所有確認のトークン（B10。「所有確認」が「これから配置」のとき）

1. B12 の next の `scope token --run <R> --env <E>`（B10）を実行し、display（置き場所の URL・トークンの 5 行・中身の写しのパス）を逐語で出す
2. トークンを置くのは利用者である。ターンを終えて、置いたかどうかの返事を待つ（inbox には書かない。質問の回数に数えない）
3. 返事を受けたら `audit-scope env: 完了（登録 <env_id>・staging）` で戻る。置かずに続けると答えたときも同じ（計画の先頭の所有確認の GET に通らなければ、入力値を送る確認を probe が送らない）。中止を求めたときは `停止（利用者の中止）`

- トークンはドメインの管理の確認で、承諾の代わりではない。トークンの行を書き換えない・別の場所に書かない・モデルが置かない
- 「所有確認」で「受動的確認のみ」「トークン配置済み」を選んだときは B10 が next に無い。トークンの無い公開アドレスでは、入力値を送る確認は計画に入らない（OWNERSHIP_UNVERIFIED。スクリプトが決める）

## 7. next の順と手順の外の命令

- B12 の next に複数の命令があるときは、上から 1 つずつ実行し、実行した命令の封筒に next があれば、それを先に済ませてから元の残りに戻る（例: `consent template` → 入力要求 → `consent check` → 元の残りの `scope token`）
- next を飛ばしたり入れ替えたりしない。next が空になったら、8 章の 1 行を出して戻る
- この段で実行する命令は、`ask make`・`ask record`（step=env・layers・rerun）・`consent template`・`consent check`・`scope token` だけ。`plan make`・`ask make --step approve`・`ask make --step retest`・`probe …`・`session end` が next に出ても実行せず、`audit-scope env: 停止（段の外の手順）` で戻る
- AskUserQuestion が使えない・応答が返らないときは B13（[procedures.md](procedures.md) の 3 章）。終了コード 0 なら `audit-scope env: 完了（非対話・質問なし）`。退けた（Esc）ときは `停止（利用者の中止）`

## 8. 戻りの 1 行

| 結果 | 出す 1 行 |
|---|---|
| 登録した | `audit-scope env: 完了（登録 <env_id>・<class>）`（class は local・staging・production。B12 の data） |
| 登録しなかった | `audit-scope env: 完了（未登録・<code>）`（B11・B12 の reasons の先頭。利用者が登録しないと答えたときは「登録しない」） |
| 登録済みの検証環境の承諾の入力を受け付けた（B07 の consent template から始めたとき） | `audit-scope env: 完了（承諾の入力）` |
| 非対話・B13 で切り替えた | `audit-scope env: 完了（非対話・質問なし）` |
| 停止 | `audit-scope env: 停止（<stop.code か 終了コード n>）`・`停止（利用者の中止）`・`停止（フックが止めた）`・`停止（段の外の手順）` |

- 「完了」の後、呼び出し元（audit-retest）は対象の選択（B22）と静的の再検査に進む。未登録のときも静的の再検査は続き、動的確認の未実施の理由は計画（B14）が出す
