# retest の段の順

orchestrator-audit が retest（修正後の再確認）を進める順を定める。封筒の next があれば next を先に実行し、next が空のときは表の「next が空のときの次」の欄の命令を実行する。命令の形・記号は [flow-audit.md](flow-audit.md) の冒頭と同じ。5 の前に Skill `bug-bounty:audit-retest`（args `--run <R> --mode retest`）を呼び、5〜10 はその手順で進める。本スキルに戻るのは、B27 の封筒（next に report render）か、0 以外の終了コードのとき（[handoff.md](handoff.md) の 2 章）。next の report render（B28）は実行せず、11 で audit-report を呼ぶ（B28 は audit-report だけが実行する）。B06 の後に止めるときは、[envelope.md](envelope.md) の 2 章の「終える前の事後の確認」で B30 を実行してから B31 に進む。

関連: [procedures.md](procedures.md)・[flow-audit.md](flow-audit.md)・[handoff.md](handoff.md)・[envelope.md](envelope.md)・[tools-in-window.md](tools-in-window.md)

## 1. 基本の順（対話・自身または自社・動的環境を登録済み）

| 順 | 段 | 実行するもの | next が空のときの次 | 担当 |
|---|---|---|---|---|
| 1〜4 | 開始〜開始前の検査 | flow-audit.md の 1〜4 と同じ（B01 は `session start --mode retest`） | B06 の後は 5 | 本スキル |
| 5 | 対象の選択 | B22 `retest select --run <R>` | `retest static --run <R>` | audit-retest |
| 6 | 静的の再検査 | B24 `retest static --run <R>` | `plan make --run <R>` | audit-retest |
| 7 | 計画と承認 | B14 `plan make --run <R>` → next の B11 `ask make --run <R> --step retest` → AQ → W `answer-retest.json` → B12 | `probe prepare --run <R>` | audit-retest（AQ の作法は本スキル） |
| 8 | 動的な再現確認 | B25 `probe prepare --run <R>` → next の B26 `probe run --run <R> --plan-hash <H> --nonce <N>`（3 章） | `retest version --run <R>` | audit-retest |
| 9 | 版確認 | B23 `retest version --run <R>` | `retest judge --run <R>` | audit-retest |
| 10 | 判定 | B27 `retest judge --run <R>` | 11（next の B28 は実行しない） | audit-retest |
| 11 | 報告書 | Skill `bug-bounty:audit-report`（args `--run <R> --mode retest`）。B28 `report render --run <R>` は audit-report が 1 回だけ実行する | 戻ったら（終了コードによらない）`tree verify --run <R>` | audit-report |
| 12 | 事後の確認 | B30 `tree verify --run <R>` | `session end --run <R>` | 本スキル |
| 13 | 終了 | B31 `session end --run <R>` | 終わり | 本スキル |

- retest の指定は修正の申告として扱われ、対象の指摘は修正確認待ちになる（スクリプトが行う）
- 表に当てはまらない封筒の next が空のときは、推測で命令を作らず、12 の B30 を経て `session end --run <R>` で終える

## 2. 条件による違い

| 条件 | 違い |
|---|---|
| 引数なし | 7 の AQ は ① 対象（既定は最新の報告の未解消すべて。変種は 2 つまで）と ② 承認の 2 問を 1 回で出す |
| 引数あり（finding-id・ids=・report=） | 7 の AQ は ② 承認の 1 問 |
| 動的環境が未登録（初回） | 7 の next に `ask make --step env` が出る。Skill `bug-bounty:audit-scope`（args `env`）を呼び、動的環境の登録をその手順で行う（local は質問なし。local 以外は step=env を 1 回、要れば step=layers をもう 1 回）。戻りが「完了」なら B11 `--step retest`、「停止」なら 12 → 13 |
| 非対話 | 7 の B11 は質問を出さない。8 の B25 は送れない理由（NON_INTERACTIVE）を返し、B26 を実行しない。静的の再検査は続ける |
| フック未確認 | local 以外の送信は 0（HOOK_NOT_CONFIRMED）。B25 の封筒に従う |
| 顧客の環境・本番 | 動的確認は質問を出さずに止まる（CUSTOMER_DYNAMIC_UNSUPPORTED・PROD_UNSUPPORTED）。静的の再検査は続ける |
| 8 の B25 の next に B26 が無い | B26 を実行せずに 9 へ |
| 受容済みの指摘を指定した | B22 の display（対象外の警告）をそのまま出して続ける |
| 7 で「実施しない」を選んだ | 動的確認なし（NOT_APPROVED）。B12 の next に従う |

## 3. probe の起動（B26）

1. B26 は B25 の next にあるときだけ実行する。承認の記録が無いまま、または自分で組み立てた B26 を実行してはならない
2. Bash の timeout には、next の timeout_ms（1〜600000 の整数）をそのまま入れる
3. run_in_background を指定しない（背景に回さない）
4. 実行の前に、B25 の display（STOP ファイルの作り方を含む）をそのまま出す
5. B26 の封筒の照合（計画・送信・応答・計画外 0・停止理由）を含む display をそのまま出す。遮断で止まった（BREAKER_TRIPPED）・停止ファイルで止まったも正当な終了（終了コード 0）として次へ進む

## 4. AskUserQuestion の回数（retest）

| 場面 | 回数 |
|---|---|
| 動的環境を登録済み | 1 回（② だけ、または ① と ②） |
| 初回・local | 1 回（local の申告は承認の選択肢の説明に含まれる） |
| 初回・local 以外 | 2 回（step=env と step=retest） |
| 初回・第三者が関与する環境 | 3 回（step=env・step=layers・step=retest） |
| 非対話 | 0 回 |

- 1 実行の上限は 2 回。step=layers の質問を出した実行だけ 3 回。上限を超える next が来たら出さずに `session end --run <R>` で止め、上限に当たったことを伝える
- 7 の承認の記録の後（実行中）は 0 回

```mermaid
flowchart TD
  S["1-4 開始・canary・引数・開始前の検査"] --> SEL["5 対象の選択（B22）"]
  SEL --> ST["6 静的の再検査（B24）"]
  ST --> PL["7 計画（B14）"]
  PL -->|"動的環境が未登録"| ENV["動的環境の登録（audit-scope）"]
  ENV --> AQ["7 承認（B11・B12）"]
  PL --> AQ
  AQ --> PR["8 probe prepare（B25）"]
  PR -->|"next に B26"| RUN["8 probe run（B26。timeout は next の値）"]
  PR -->|"送れない理由"| V["9 版確認（B23）"]
  RUN --> V
  V --> J["10 判定（B27）"]
  J --> R["11 報告書（B28）"]
  R --> T["12 事後の確認（B30）"]
  T --> E["13 終了（B31）"]
```
