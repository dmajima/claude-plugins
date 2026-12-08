# 下位のスキルへの引き渡し

orchestrator-audit が段の始めに下位のスキルを呼ぶ時点・呼び方・戻りの合図を定める。下位のスキルは段の命令の扱いの詳細を持ち、本スキルは実行の全体の順と、全段に共通の作法を持つ。

関連: [procedures.md](procedures.md)・[flow-audit.md](flow-audit.md)・[flow-retest.md](flow-retest.md)・[tools-in-window.md](tools-in-window.md)

## 1. 呼び方

- Skill ツールで `bug-bounty:<スキル名>` を呼ぶ。args は 2 章の表のとおり
- ENTRY・inbox・workspace は B01 の封筒（data.entry・data.inbox・data.workspace）の値で、会話の中にある。args に入れない
- 呼ぶのは 2 章の「呼ぶ時点」で、その段の最初の命令を実行する前
- audit-scope は段ごとに args を変えて呼ぶ（audit は confirm と approve で同じ実行に 2 回。retest は audit-retest が env で 1 回まで、Cowork の retest は confirm で 1 回）。ほかのスキルは同じ実行で 1 回だけ呼び、2 回目からはすでに読み込んだ手順に従う

## 2. 段と担当

| 段 | 呼ぶ時点 | スキル | args | 戻りの合図 |
|---|---|---|---|---|
| 範囲の確定（区分・承諾の記録・受容の採用・再実行の差分） | audit の 5（B06 の後） | `bug-bounty:audit-scope` | `confirm` | 1 行 `audit-scope confirm: 完了（…）` か `audit-scope confirm: 停止（…）` |
| 依存の棚卸し（B18） | audit の 6 の B15 の後（B15 の next に intel lockfiles） | `bug-bounty:audit-deps` | `--run <R> --mode audit` | B18 の封筒（next が空） |
| 実行の承認（B14・B11・B12） | audit の 7（B18 の後。scope-only は confirm の完了の後） | `bug-bounty:audit-scope` | `approve` | 1 行 `audit-scope approve: 完了（…）` か `audit-scope approve: 停止（…）` |
| 静的と検証（static-reviewer・finding-verifier の packet） | 最初の B16 の data.packet.area が static か verify | `bug-bounty:audit-static` | `--run <R> --mode audit` | B16 の data.done が true（next に report render）か、0 以外の終了コード |
| 設定（config-auditor の packet） | 最初の B16 の data.packet.area が config | `bug-bounty:audit-config` | `--run <R> --mode audit` | 同上 |
| 依存の照会と解釈（B19・dependency-analyst の packet） | packet のループの中（audit-static・audit-config が audit-deps の規則で扱う）。最初の B16 が deps か intel_query なら、読み込み済みの audit-deps の手順で本スキルが進める | `bug-bounty:audit-deps` | （読み込み済み） | 同上 |
| 報告書（B28・提出前の確認の表示） | audit の 9・retest の 12（B16 の data.done・B27 の next に report render が出たとき。B28 は実行せずに呼ぶ）。report-only は B06 の後 | `bug-bounty:audit-report` | `--run <R> --mode <audit か retest>` | B28 の封筒（終了コードによらない）か、1 行 `audit-report: 停止（…）` |
| retest（B07・B22・動的環境の登録の受け渡し・B24・計画と承認・B25・B26・B23・B27） | retest の 5（B06 の後） | `bug-bounty:audit-retest` | `--run <R> --mode retest` | B27 の封筒（next に report render）か、1 行 `audit-retest: 停止（…）` |
| 動的環境の登録（宛先の入力要求・step=env・layers・検証環境の承諾・所有確認のトークン） | retest の中で、B07 の next に `ask make --run <R> --step env` か `consent template --run <R>` が出たとき（B22 の前。audit-retest が呼ぶ。本スキルは呼ばない） | `bug-bounty:audit-scope` | `env` | 1 行 `audit-scope env: 完了（…）` か `audit-scope env: 停止（…）`（audit-retest が受ける） |
| Cowork の retest の ①（資産区分。範囲の持ち越しに毎回の確認を求める） | retest の中で、B07 の next が `ask make --run <R> --step asset` で data.rebind が true のとき（B22 の前。audit-retest が呼ぶ。本スキルは呼ばない） | `bug-bounty:audit-scope` | `confirm` | 1 行 `audit-scope confirm: 完了（…）` か `audit-scope confirm: 停止（…）`（audit-retest が受ける） |

- 本スキルが自分で実行する命令: B01〜B06・B15・最初の B16・B30・B31・B32。B28 は実行しない（audit-report だけが実行する）
- report-only では audit-scope・audit-deps・audit-static・audit-config を呼ばない。非対話でも audit-scope の confirm と approve は呼ぶ（質問なしで B07・B14 を実行させる）

## 3. 戻りの合図の扱い

| 戻り | 動作 |
|---|---|
| 「完了」の 1 行・段の終わりの封筒 | 段の順の表の次の行へ進む |
| 「停止」の 1 行（理由コード・終了コード・利用者の中止・フックが止めた・段の外の手順・前提の不足・範囲の確認が要る・質問の上限。audit-scope・audit-retest の 1 行） | 停止の display はそのスキルが出している。本スキルは B06 の後の audit・retest なら B30（[envelope.md](envelope.md) の 2 章の「終える前の事後の確認」）を経て `session end --run <R>` を実行し、その display を出して終える |
| audit-report の B28 の封筒（0 以外を含む） | audit・retest は B30 → B31、report-only は B31。B28 をやり直さない |
| audit-report の 1 行 `audit-report: 停止（…）` | 「停止」の 1 行と同じ（B28 は実行されていない） |
| 0 以外の終了コードの封筒 | [envelope.md](envelope.md) の 2 章 |

- audit-scope の戻りの 1 行は、`audit-scope` で始まり「完了」か「停止」を含む行として読む。段の名前（confirm・approve・env）の有無と、括弧の中の書式（区分・承認・理由コード）の違いでは扱いを変えない
- audit-scope の手順が、「完了」「停止」のどちらも含む 1 行を出さずに終わったときは、「停止」と同じに扱う
- audit-report の停止は、`audit-report` で始まり「停止」を含む 1 行として読む
- audit-retest の停止は、`audit-retest` で始まり「停止」を含む 1 行として読む。B27 の封筒を返さず、停止の 1 行も出さずに終わったときは「停止」と同じに扱う
- audit-deps（B18）・audit-static・audit-config・audit-retest（B27）・audit-report（B28）は、表の「戻りの合図」の封筒で戻りを判断する

## 4. 呼んだ後も守ること

下位のスキルの段の中でも、次は本スキルの規則に従う。下位のスキルの手順と食い違うときは、送らない・聞かない・止める側に従う。

| 規則 | 参照 |
|---|---|
| display・stop を改変・要約せずに出す | [envelope.md](envelope.md) の 4 章 |
| AskUserQuestion は next が求めたときだけで、回数は実行の全体で数える | [tools-in-window.md](tools-in-window.md) の 2 章 |
| Agent は bug-bounty: 付きの 4 つの名前で、Agent の 4 つの欄のうち data.packet に値のある欄だけを渡す（背景で動いたときは完了の知らせを待つ） | [tools-in-window.md](tools-in-window.md) の 3 章 |
| Bash は bb.sh の命令だけ | [tools-in-window.md](tools-in-window.md) の 4 章 |
| 終了コードの扱い | [envelope.md](envelope.md) の 2 章 |

## 5. 失敗したとき

| 状況 | 動作 |
|---|---|
| Skill の起動が失敗した（スキルが無い・エラー） | SKILL.md を Read して代わりに振る舞わない。失敗の内容を示し、`session end --run <R>` で止める（0 以外なら `window close --run <R>`） |
| 下位のスキルの手順が、窓の外の道具や段の順の表に無い命令を求めた | 実行しない。`session end --run <R>` で止めて報告する |
