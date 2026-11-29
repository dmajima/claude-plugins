# retest の段の順

orchestrator-audit が retest（修正後の再確認）を進める順を定める。命令の形・記号は [flow-audit.md](flow-audit.md) の冒頭と同じ。1〜4 は本スキルが実行し、B06 の後に Skill `bug-bounty:audit-retest`（args `--run <R> --mode retest`）を呼んで、5〜11 はその手順で進める（動的環境の登録は、audit-retest が `bug-bounty:audit-scope` を args `env` で呼ぶ）。本スキルに戻るのは、B27 の封筒（next に report render）か、1 行 `audit-retest: 停止（…）` のとき（[handoff.md](handoff.md) の 2・3 章）。next の report render（B28）は実行せず、12 で audit-report を呼ぶ（B28 は audit-report だけが実行する）。B06 の後に止めるときは、[envelope.md](envelope.md) の 2 章の「終える前の事後の確認」で B30 を実行してから B31 に進む。

関連: [procedures.md](procedures.md)・[flow-audit.md](flow-audit.md)・[handoff.md](handoff.md)・[envelope.md](envelope.md)・[tools-in-window.md](tools-in-window.md)

## 1. 基本の順（対話・自身または自社・動的環境を登録済み）

| 順 | 段 | 実行するもの | next が空のときの次 | 担当 |
|---|---|---|---|---|
| 1〜4 | 開始〜開始前の検査 | flow-audit.md の 1〜4 と同じ（B01 は `session start --mode retest`） | B06 の後は 5（Skill `bug-bounty:audit-retest` を呼ぶ） | 本スキル |
| 5 | 範囲の状態 | B07 `scope show --run <R>`。next が `ask make --step env`・`consent template` なら、audit-retest が Skill `bug-bounty:audit-scope`（args `env`）を呼ぶ。Cowork で next が `ask make --step asset` かつ data.rebind が true なら、audit-scope（args `confirm`）で ① を聞く（2 章） | `retest select --run <R>` | audit-retest（登録と ① は audit-scope） |
| 6 | 対象の選択 | B22 `retest select --run <R>`（対象を修正確認待ちにするのはスクリプト） | `retest static --run <R>` | audit-retest |
| 7 | 静的の再検査 | B24 `retest static --run <R>` | next の `plan make --run <R>` | audit-retest |
| 8 | 計画と承認 | B14 `plan make --run <R>` → next の B11 `ask make --run <R> --step retest` → AQ → W `answer-retest.json` → B12 | 承認を記録できたら（next が空）`probe prepare --run <R>`。動的確認の計画が無いときは `retest version --run <R>`。承認されなかったときは B12 の next に従う | audit-retest（AQ の作法は本スキル） |
| 9 | 動的な再現確認 | B25 `probe prepare --run <R>` → next の B26 `probe run --run <R> --plan-hash <H> --nonce <N>`（3 章） | next の `retest version --run <R>` | audit-retest |
| 10 | 版確認 | B23 `retest version --run <R>` | next の `retest judge --run <R>` | audit-retest |
| 11 | 判定 | B27 `retest judge --run <R>` | 12（next の B28 は実行しない） | audit-retest |
| 12 | 報告書 | Skill `bug-bounty:audit-report`（args `--run <R> --mode retest`）。B28 `report render --run <R>` は audit-report が 1 回だけ実行する | 戻ったら（終了コードによらない）`tree verify --run <R>` | audit-report |
| 13 | 事後の確認 | B30 `tree verify --run <R>` | `session end --run <R>` | 本スキル |
| 14 | 終了 | B31 `session end --run <R>` | 終わり | 本スキル |

- 5〜11 の命令の扱い（next の入れ子・終了コード）は audit-retest の手順が持つ。どの段も封筒の next のとおりに進め、next を飛ばさない。本スキルは audit-retest の段の命令を自分で続けて実行しない
- 表に当てはまらない封筒の next が空のときは、推測で命令を作らず、13 の B30 を経て `session end --run <R>` で終える

## 2. 条件による違い

| 条件 | 違い |
|---|---|
| 引数なし（target= だけのときを含む） | 8 の AQ は ① 対象（既定は最新の報告の未解消すべて。変種は 2 つまで）と ② 承認の 2 問を 1 回で出す |
| 引数あり（finding-id・ids=・report=。target= と併せても同じ） | 8 の AQ は ② 承認の 1 問 |
| 対象の決まり方（3 の B04） | target= があればその対象（指摘 ID・ids=・report= はその対象の中から選び、別の対象の ID は B04 が ARG_INVALID で止める）。無ければ指摘 ID・報告 ID の対象、どれも無ければ作業ディレクトリの Git のルート（Git の外なら flow-audit.md と同じ入力の要求） |
| 作業ディレクトリから決めた対象に範囲が未登録（target=・指摘 ID・report= が無い） | B04 は終了コード 0 で、display に 3 要素（次の手段: target= で対象を指定する）が出る。そのまま出して next の B05 へ。範囲の無い対象は、非対話なら B05 の SCOPE_UNCONFIRMED、対話なら 5 の B07（下の「範囲が未登録」の行）で止まる。止めた封筒（B05・B13）の display と next にも同じ次の手段が入り、起動手順の target= は作業領域のパスではなく置き場所の文になる（LD-91） |
| 動的環境が未登録（初回）・回答の期限切れ | 5 の B07 の next に `ask make --run <R> --step env` が出る。audit-retest が B22 の前に Skill `bug-bounty:audit-scope`（args `env`）を呼び、登録をその手順で行う（宛先の入力要求。local は質問なし。local 以外は step=env を 1 回、① が「一部だけ」なら step=layers をもう 1 回。検証環境の承諾の入力要求・公開アドレスの所有確認のトークン）。戻りが「完了」なら 6、「停止」なら audit-retest が停止の 1 行で戻る。B22 の後に登録しようとすると、スクリプトが SCOPE_CHANGE_AFTER_READ で止める（範囲の登録は audit の scope-only で行う） |
| 登録済みの検証環境の承諾が無い・期限切れ | 5 の B07 の next に `consent template --run <R>` が出る。audit-retest が B22 の前に audit-scope（args `env`）を呼び、承諾の記録の入力要求だけを行う（質問の回数に数えない） |
| Cowork（面が cowork か基点が work。範囲の持ち越しに毎回の確認を求める） | 5 の B07 の next が `ask make --step asset` で data.rebind が true のときは手順の中として扱い、audit-retest が Skill `bug-bounty:audit-scope`（args `confirm`）で ① を 1 回聞く（AskUserQuestion は ① の 1 回だけ。受容の提案の検査〔B21〕はしない。動的環境の登録の問・検証環境の承諾の入力要求・計画の承認の問は出ない）。① の後は 6 の B22 へ。8 の計画に動的確認は無く（OUT_OF_RELEASE_SCOPE の細目 cowork_dynamic）、B11 は問を出さない。静的の再検査を続ける。① を経ずに B22・B24 を実行すると、その段が終了コード 10（ASSET_CLASS_UNKNOWN など。data.rebind に細目）で止まる |
| Cowork の非対話 | 4 の B05 が終了コード 10（SCOPE_UNCONFIRMED）。登録した範囲を使わない |
| 範囲が未登録・登録簿と一致しない（B07 の next が `ask make --step asset` で data.rebind が false） | retest の手順の外（① は聞かない）。audit-retest が B07 の display を出し、B22 を実行せずに停止の 1 行（次の手段「先に /bug-bounty:audit で範囲を確定してから /bug-bounty:retest を実行する」を含む）で戻る。13 → 14 |
| 非対話 | 5 の B07 の next は空。8 の B14 は動的確認の計画を作らず（NON_INTERACTIVE の 3 要素）、B11・B25・B26 を実行しない。静的の再検査で判定まで進む |
| フック未確認 | local 以外は 8 の B14 が計画を作らない（HOOK_NOT_CONFIRMED）。local は計画を作り、B25・B26 の display に「フック未確認（local）」が出る |
| 顧客の環境・本番相当 | 動的確認は質問を出さずに未実施（CUSTOMER_DYNAMIC_UNSUPPORTED・PROD_UNSUPPORTED）。静的の再検査で判定まで進む |
| 8 で ② に「実施しない」・承認を記録できない（計画の作成から 600 秒超など） | B12 は NOT_APPROVED で next に `retest version --run <R>` を出す。audit-retest は next のとおり 10 へ進む（「静的の再検査は続けます」のとおり）。B25・B26 は実行しない |
| 8 で ① に「中止」・計画や範囲が登録簿と食い違う | B12 の next は session end で、audit-retest がそれを実行せずに `audit-retest: 停止（NOT_APPROVED）` で戻る。13 → 14 |
| 8 の B12 が終了コード 10・ANSWER_NOT_BOUND（回答が、利用者が AskUserQuestion で答えた記録と結び付かない） | audit-retest が display を出し、回答を書き直さず、同じ質問を出し直さずに `audit-retest: 停止（ANSWER_NOT_BOUND）` で戻る。承認は記録されない。13 → 14 |
| 9 の B25 の next に B26 が無い（送れない理由） | B26 を実行せずに 10 へ |
| 9 の B25 が終了コード 13（停止ファイルが残っている） | audit-retest が停止の 1 行で戻る。13 → 14（停止ファイルを消すのは利用者） |
| 受容済みの指摘を指定した | B22 の display（対象外の警告）をそのまま出して続ける |

## 3. probe の起動（B26）

1. B26 は B25 の next にあるときだけ実行する。承認の記録が無いまま、または自分で組み立てた B26 を実行してはならない
2. Bash の timeout には、next の timeout_ms（1〜600000 の整数）をそのまま入れる
3. run_in_background を指定しない（背景に回さない）
4. 実行の前に、B25 の display（停止ファイルの作り方を含む）をそのまま出す。B25 と B26 の間で利用者の返事を待たない（nonce は 300 秒で失効する）
5. B26 の封筒の照合（計画・送信・応答・計画外 0・停止理由）を含む display をそのまま出す。遮断で止まった（BREAKER_TRIPPED）・停止ファイルで止まったも正当な終了（終了コード 0）として次へ進む

## 4. AskUserQuestion の回数（retest）

| 場面 | 回数 |
|---|---|
| 動的環境を登録済み | 1 回（② だけ、または ① と ②） |
| 初回・local | 1 回（local の登録は質問なし。local の申告は承認の選択肢の説明に含まれる） |
| 初回・local 以外 | 2 回（step=env と step=retest） |
| 初回・第三者が関与する環境 | 3 回（step=env・step=layers・step=retest） |
| 動的確認の計画が無い・非対話 | 0 回（動的環境の登録で出した回数だけ） |
| Cowork | 1 回（① だけ。動的確認をしないので、動的環境の登録と計画の承認の問は出ない） |

- 1 実行の上限は 2 回。step=layers の質問を出した実行だけ 3 回。audit-scope の env の段で出した回数も数える。上限を超える質問は出さずに止める（audit-retest が `audit-retest: 停止（質問の上限）` で戻り、本スキルが 13 → 14 で終える）
- 宛先・検証環境の承諾の入力要求と、所有確認のトークンの配置の返事は回数に数えない
- 8 の承認の記録の後（実行中）は 0 回

```mermaid
flowchart TD
  S["1-4 開始・canary・引数・開始前の検査"] --> SC["5 範囲の状態（B07）"]
  SC -->|"範囲の確認が要る"| T["13 事後の確認（B30）"]
  SC -->|"Cowork（next が asset・data.rebind が true）"| ASSET["① の確認（audit-scope confirm）"]
  ASSET -->|"完了"| SEL
  ASSET -->|"停止"| T
  SC -->|"next が step=env・consent template"| ENV["動的環境の登録・承諾の入力（audit-scope env）"]
  SC -->|"next が空"| SEL["6 対象の選択（B22）"]
  ENV -->|"完了"| SEL
  ENV -->|"停止"| T
  SEL --> ST["7 静的の再検査（B24）"]
  ST --> PL["8 計画と承認（B14・B11・B12）"]
  PL -->|"承認"| PR["9 probe prepare（B25）"]
  PL -->|"計画なし・next が retest version"| V["10 版確認（B23）"]
  PL -->|"① で中止"| T
  PR -->|"next に B26"| RUN["9 probe run（B26。timeout は next の値）"]
  PR -->|"送れない理由"| V
  RUN --> V
  V --> J["11 判定（B27）"]
  J --> R["12 報告書（audit-report・B28）"]
  R --> T
  T --> E["14 終了（B31）"]
```
