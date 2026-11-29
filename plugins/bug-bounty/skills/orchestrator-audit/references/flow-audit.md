# audit の段の順

orchestrator-audit が audit（診断一式）を進める順を定める。封筒の next があれば next を先に実行し、next が空のときは表の「次」の欄に従う。ただし next の report render（B28）は実行せず、9 で audit-report を呼ぶ（B28 は audit-report だけが実行する）。命令の形は `bash "<ENTRY>" <REST>`（ENTRY は B01 の data.entry、`<R>` は run_id）。「W」は inbox への Write、「AQ」は AskUserQuestion、「AG」は Agent（同期）。下位のスキルの呼び方と戻りの合図は [handoff.md](handoff.md) の 2 章。

関連: [procedures.md](procedures.md)・[flow-retest.md](flow-retest.md)・[handoff.md](handoff.md)・[envelope.md](envelope.md)・[tools-in-window.md](tools-in-window.md)

## 1. 基本の順（対話・自身または自社・cwd が対象の外）

| 順 | 段 | 実行するもの | 次 | 担当 |
|---|---|---|---|---|
| 1 | 開始 | B01 `session start --mode audit`（SKILL.md の起動の部品の命令。Cowork は末尾に `--base work`） | next の B02・B03 | 本スキル |
| 2 | canary | B02 `canary fire …` → B03 `canary check …`（どちらも next の command のまま） | 3 | 本スキル |
| 3 | 引数 | W `args.txt`（引数の逐語）→ B04 `args validate --run <R> --inbox args.txt` | next の B05（空なら `preflight run --run <R>`） | 本スキル |
| 4 | 開始前の検査 | B05 `preflight run --run <R>` → B06 `tree snapshot --run <R>` | B05 の後は next の B06（空なら `tree snapshot --run <R>`）、B06 の後は 5（report-only は 9） | 本スキル |
| 5 | 範囲の確定 | Skill `bug-bounty:audit-scope`（args `confirm`）。audit-scope が B07 scope show・B21 acceptance check（登録済みの対象のとき）・B11 `--step asset`（再実行で差分があれば `--step rerun`）・AQ 1 回目・B12 と、顧客の B08 consent template・入力の要求・B09 consent check を実行する | 戻りの 1 行が「完了」なら 6（scope-only は 7）、「停止」なら 11 | audit-scope |
| 6 | 在庫 | B15 `inventory scan --run <R>` → Skill `bug-bounty:audit-deps`（args `--run <R> --mode audit`）→ B15 の next の B18 `intel lockfiles --run <R>` | B18 の後は 7 | B15 は本スキル・B18 は audit-deps |
| 7 | 計画と承認 | Skill `bug-bounty:audit-scope`（args `approve`）。audit-scope が B14 plan make・B11 `--step approve`・AQ 2 回目・B12 を実行する | 「完了」なら 8（scope-only は 11）、「停止」なら 11 | audit-scope |
| 8 | 診断と検証 | 最初の B16 `work next --run <R>` を本スキルが実行し、data.packet.area の担当のスキル（2 章）を Skill で読み込んで、そのスキルの手順で packet のループ（AG → W `out-<P>.txt` → B20 → B16）を進める | ループの終わり（B16 の data.done が true で next に report render）で 9。next の B28 は実行しない | audit-static・audit-config・audit-deps |
| 9 | 報告書 | Skill `bug-bounty:audit-report`（args `--run <R> --mode audit`）。B28 `report render --run <R>` は audit-report が 1 回だけ実行する | 戻ったら（B28 の封筒か停止の 1 行。終了コードによらない）10（report-only は 11） | audit-report |
| 10 | 事後の確認 | B30 `tree verify --run <R>` | 11 | 本スキル |
| 11 | 終了 | B31 `session end --run <R>` | 終わり | 本スキル |

- 下位のスキルの戻りが「停止」のとき、停止の display はそのスキルが出している。本スキルは B06 の後なら 10 の B30（[envelope.md](envelope.md) の 2 章の「終える前の事後の確認」）を経て、11 の B31 を実行し、B31 の display を出して終える
- 表の「11」へ進む行（停止・中止・引数の誤りなど）も同じで、B06 の後なら B30 を先に実行する（report-only・scope-only を除く）
- 下位のスキルを呼ばずに、そのスキルの段の命令（B07・B14・B11・B12・B08・B09）を本スキルが続けて実行してはならない

## 2. 診断と検証（8）の packet の担当

| 最初の B16 の封筒 | 担当（Skill で読み込む） |
|---|---|
| data.packet.area が static か verify | `bug-bounty:audit-static`（args `--run <R> --mode audit`） |
| data.packet.area が config | `bug-bounty:audit-config`（args `--run <R> --mode audit`） |
| data.packet.area が deps、または data.need が intel_query（next に intel query） | `bug-bounty:audit-deps`（6 で読み込み済み。その手順に従う） |
| data.done が true（next に report render） | 9 へ（packet が無い） |
| 終了コードが 0 以外（LIMIT_EXCEEDED など） | [envelope.md](envelope.md) の 2 章 |

- ループの中で別の area の packet が出たときの受け渡しは、担当のスキルどうしの手順に従う（audit-static・audit-config・audit-deps が互いを読み込む）
- 本スキルに戻るのは、ループの終わり（data.done が true）か、0 以外の終了コードのとき

## 3. 条件による違い

| 条件 | 違い |
|---|---|
| 顧客（初回） | 5 の中で、audit-scope が B08 の雛形の入力の要求（返事は W `consent-1.txt`。再提示は 1 回だけ `consent-2.txt`）と B09 を行う。7 の AQ は ③⑤⑥ と ② の 4 問を 1 回で出す |
| 顧客（承諾を記録済み。scope-only の事前の登録を含む） | 入力の要求なし。7 の AQ は ② の 1 問（③⑤⑥ は、その実行で承諾を入力したときだけ出る） |
| 非対話 | 5 と 7 も呼ぶ（B07・B14 は実行し、質問を出さない）。入力の要求をしない。承認記録つきの scope が無ければ 4 の B05 が終了コード 10（SCOPE_UNCONFIRMED） |
| 再実行で差分あり | 5 の質問は `--step rerun`（1 問） |
| 再実行で差分なし | 5 の質問なし |
| Cowork（面が cowork か基点が work。範囲の持ち越しに毎回の確認を求める） | 5 の B07 は登録した範囲でも ① を先に求める（data.rebind が true）。5 の質問は ①（前回との差分があれば ① と差分の 2 問を 1 回で出す）、7 は ②。② の問の文には範囲の記録の要点（区分・顧客名・承諾書・期間）と、自身・自社では対象の中の Claude Code の設定の数と相対パスの先頭が入る。顧客の資産で対象の中に Claude Code の設定があれば、5 の B12 が CWD_IN_TARGET（細目 cowork_target_config）で止める。8 の依存の照会は自身・自社の資産だけ（顧客の資産は送らずに未照合）。動的確認はしない |
| Cowork の非対話 | 4 の B05 が終了コード 10（SCOPE_UNCONFIRMED）。登録した範囲を確認済みとして使わない |
| 確認中（B05 の data.attended_provisional が true。Desktop の面で CLAUDE_CODE_SESSION_ATTENDED が無い） | 5 の B07 は登録した範囲でも ① を先に求める。① の回答がフックの記録と結び付けば対話に上がり、7 へ進む。結び付かなければ 5 の B12 が ANSWER_NOT_BOUND で止める（11）。確認中のまま 2 回目の質問を求めると、B11 が MODE_UNDETERMINED（終了コード 10）で止める（質問を出し直さずに 11） |
| cwd が対象の配下（対話・自身または自社） | 7 の計画本文に検査の結果と基準が出る。承認すると基準を記録する（スクリプトが行う） |
| cwd が対象の配下（顧客・非対話の一部） | 4 の B05 が終了コード 10（CWD_IN_TARGET・TARGET_CONFIG_CHANGED・TARGET_ENV_OVERRIDE）。display の起動手順（対象の実際の絶対パス入り）をそのまま出して 11 |
| report-only | 1〜4 → 9 → 11（台帳を変えない。10 を行わない） |
| scope-only | 1〜5 → 7 → 11（6 と 8〜10 を行わない）。動的環境は登録しない（必要になる最初の retest で登録する） |
| 7 で「照会せず実行」 | 8 の B16 は、照会して実行のときと同じく need（intel_query）と next の intel query（B19）・B16 を返す。B19 を飛ばさずに next のとおり実行する（承認の記録が無いので送信 0〔NOT_APPROVED〕で終わり、次の B16 が先へ進む）。B19 を飛ばすと同じ要求が繰り返し返る |
| 7 で「中止」 | audit-scope の戻りが「停止（NOT_APPROVED）」。送信 0 で 11 |
| フック未確認（2 の B03 の data.hook が not_confirmed） | 続ける。動的確認は行わない（HOOK_NOT_CONFIRMED）。窓が無いので next が空の封筒が増える。表の「次」の欄で進める |
| 引数で対象が決まらない（3 の B04 の data.need_target が true） | display を示して対象の絶対パスの入力を求め、返事を W `target.txt` → next の B04 |
| 引数の誤り（B04 が終了コード 10・ARG_INVALID） | display（有効な引数の一覧を含む 3 要素）を出して 11 |
| audit-scope の戻りが「停止（段の外の手順）」 | audit の段の手順に無い命令（retest の動的環境の登録の step=env など）が next に出た。display を出して 11 |
| audit-scope の戻りが「停止（ANSWER_NOT_BOUND）」か「停止（SCOPE_CHANGE_AFTER_READ）」 | 回答が、利用者が AskUserQuestion で答えた記録と結び付かなかった・対象を読んだ後に範囲を変えようとした。display を出して 11（質問・入力要求を出し直さない。範囲を足す別の手段を試さない） |

## 4. AskUserQuestion の回数（audit）

| 場面 | 回数 |
|---|---|
| 自身・自社の初回 | 2 回（各 1 問。対象の中に受容の提案ファイルがあれば 1 回目が 2 問） |
| 顧客の初回 | 2 回（1 回目 1 問、2 回目 4 問）。承諾の記録の入力の要求は数えない |
| 顧客・承諾を記録済み | 2 回まで（各 1 問） |
| 再実行・差分あり | 2 回（rerun 1 問 + 承認） |
| 再実行・差分なし | 1 回（承認） |
| Cowork と確認中の再実行（範囲を登録済み） | 2 回（① + 承認。前回との差分は ① と同じ呼び出しの 2 問目） |
| scope-only | 2 回まで（区分 + 承認） |
| report-only・非対話 | 0 回 |

- 1 実行の上限は 2 回。下位のスキルの段で出した回数も数える。3 回目を求める next が来たら出さずに 11 で止め、上限に当たったことを伝える
- 7 の承認の記録の後（実行中）は 0 回

## 5. 非対話の順

1〜4 → 5（質問なし）→ 6 → 7（質問なし）→ 8 → 9 → 10 → 11。依存の照会は scope に事前に記録した照会先だけに送る（スクリプトが決める）。

```mermaid
flowchart TD
  S["1-2 開始と canary"] --> A["3 引数（B04）"]
  A --> P["4 開始前の検査（B05・B06）"]
  P -->|"report-only"| R["9 報告書（audit-report・B28）"]
  P --> SC["5 範囲の確定（audit-scope confirm）"]
  SC -->|"停止"| E["11 終了（B31）"]
  SC -->|"scope-only"| AP["7 計画と承認（audit-scope approve）"]
  SC --> I["6 在庫（B15・audit-deps の B18）"]
  I --> AP
  AP -->|"停止・scope-only"| E
  AP --> W["8 診断と検証（B16 と packet のループ）"]
  W --> R
  R -->|"report-only"| E
  R --> T["10 事後の確認（B30）"]
  T --> E
```
