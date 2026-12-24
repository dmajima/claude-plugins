# 実行手順

このファイルはスキル `orchestrator-audit` の実行手順の全体を定める。段ごとの順は [flow-audit.md](flow-audit.md)・[flow-retest.md](flow-retest.md)、封筒の扱いは [envelope.md](envelope.md)、道具の作法は [tools-in-window.md](tools-in-window.md)、下位のスキルへの引き渡しは [handoff.md](handoff.md)、エージェントは [agent-roles.md](agent-roles.md) に置く。道具の名前と欄は、使っているホストの補足に従う。

> 環境構築（venv）は bb.sh の B01 が行う（プラグインのルートの `references/scripts/setup/`）。本スキルは venv を作らず、python を直接起動しない。

## 用語

| 用語 | 意味 |
|---|---|
| 封筒 | bb.sh の各サブコマンドが標準出力に出す 1 行の JSON（欄は bb・cmd・run_id・ok・exit・stop・reasons・display・next・data） |
| ENTRY | bb.sh の絶対パスの綴り。B01 の封筒の data.entry の値 |
| REST | bb.sh に渡すサブコマンドと引数の並び（例 `preflight run --run <R>`） |
| `<R>` | B01 の封筒の run_id |
| inbox | 作業フォルダの受け渡しの場所。B01 の data.inbox（絶対パス） |
| workspace | 作業フォルダの下書きの場所。B01 の data.workspace（絶対パス） |
| 診断区間 | 診断の実行中だけフックが道具の呼び出しを検査する期間（B03 の合格から B31・B32 まで） |
| AQ | 利用者への確認の呼び出し 1 回 |
| B 番号 | bb.sh のサブコマンドの番号（B01 session start 〜 B34 selftest） |

## 手順 1: 開始

### 入力

| 項目 | 内容 |
|---|---|
| スキルの args | 先頭の語（audit か retest）・半角空白 1 つ・コマンドの引数の逐語 |

### 出力

| 項目 | 内容 |
|---|---|
| run_id・ENTRY・inbox・workspace | B01 の封筒の run_id・data.entry・data.inbox・data.workspace |
| フックの確認の結果 | B03 の data.hook（confirmed・not_confirmed） |

### 処理

0. シェルの道具（数える名前と、無いときに出す文は、ホストの補足の「シェルの道具」）が無い面では、ここから先へ進まず、SKILL.md の冒頭の段落が決める文（Claude Code は FT-SF1）だけを出して終える。シェルの道具があれば 1 へ進む（この版で対応していないホストでは、3 の B01 が開始の時に止まるので、4 のとおり display を出して終える）
1. args の最初の半角空白までを先頭の語とし、残り（先頭の語の後ろの半角空白 1 つを除いた文字列。空でもよい）を引数の逐語とする
2. 先頭の語が audit・retest のどちらでもなければ、B01 を実行せずに `/anaguma:audit` か `/anaguma:retest` での起動を案内して終える
   - ただし、利用者の依頼が残った封印を外すこと（診断・再確認ではない）のときは、起動の案内に置き換えず、外す命令も実行せずに、利用者がホストの外の端末（Windows は Git Bash の端末）で打つ命令と注意を、プラグインのルートの `references/ops/incident.md` の 4 章の先頭のとおりに示して終える（SKILL.md の前提の後の段落）。封印のモードのセッションでは命令を示さず、外し方はその 4 章にあることと、このセッションの封印は外さないことだけを伝える
3. シェルの道具で `bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode <audit|retest>` を 1 回だけ実行する（`<スキルのフォルダ>` は、このスキルのフォルダ〔SKILL.md のあるフォルダ〕の絶対パス。起動の部品を通す命令はこの B01 だけ。綴りの作り方と時間の上限はホストの補足の「起動の部品とプラグインのルート」）。bb.sh を起動できないシェルの道具だけの面（ホストの補足の「シェルの道具」）では実行せず、4 の FT-SF2 を出して終える
4. 封筒が出ない（起動の部品か bash が見つからない終了コード 127・JSON でない。道具の呼び出しが許可されなかったときを除く）ときは、パスを推測して作り直さず、SKILL.md の FT-SF2 だけを出して終える。封筒が出て B01 が止まったとき（例: 起動の部品の FT-SF2 の封筒・SURFACE_UNSUPPORTED・環境の不備の終了コード 13）は display を出して終える
5. display をそのまま出し、next の B02（canary fire）と B03（canary check）を順に実行する（[envelope.md](envelope.md) の 2 章の B02 の例外）。以後の命令も B01 と同じシェルの道具で実行する（[tools-in-window.md](tools-in-window.md) の 4 章）

## 手順 2: 引数と開始前の検査

1. 引数の逐語を `<inbox>/args.txt` に書き込みの道具で書く（空なら空の内容で書く。空の内容を受け付けないときは改行 1 つを書く。スクリプトは空白と改行を区切りとして扱う）
2. `bash "<ENTRY>" args validate --run <R> --inbox args.txt`（B04）を実行する
3. data.need_target が true なら、display を示して対象のフォルダの絶対パスの入力を求め、返事を next の書き込みの path（`target.txt`）に書き、next の B04 を実行する（[tools-in-window.md](tools-in-window.md) の 5 章）
4. 以後は next に従う（B05 preflight run → B06 tree snapshot）。next が空なら段の順の表の「次」の欄に従う

## 手順 3: 段の順

1. 段の順の表（audit は [flow-audit.md](flow-audit.md)、retest は [flow-retest.md](flow-retest.md)）の上から進める
2. 段の始めに [handoff.md](handoff.md) の表の下位のスキルを呼ぶ（audit-scope は confirm と approve の 2 回。ほかは同じ実行で 1 回だけ）。下位のスキルの戻りの合図（handoff.md の 3 章）を受けたら、段の順の表の次の行へ進む
3. 各命令の封筒を次の「封筒の処理」で扱う

### 封筒の処理（命令を 1 つ実行するたびに繰り返す）

1. シェルの道具で命令を実行し、標準出力の 1 行の JSON（`{"bb":"1"` で始まる行）を封筒として読む（標準エラーの行は読まなくてよい）
2. display の各行を逐語で出す。要約・言い換え・並べ替えをせず、原因の推測と封筒に無い次の手段を足さない（[envelope.md](envelope.md) の 4 章）
3. 終了コードで分ける（[envelope.md](envelope.md) の 2 章）。0 以外で止めるときは、残りの next を実行しない
4. next を配列の順に処理する（[envelope.md](envelope.md) の 3 章）。next の report render（B28）は実行せず、報告書の段（手順 4）へ進む
5. next が空なら、段の順の表の「next が空のときの次」の欄の命令を、`bash "<ENTRY>" <REST>` の形で組み立てて実行する
6. 表に当てはまる行が無いときは、推測で命令を作らず、`session end --run <R>` で終える（B06 の後の audit・retest は、先に [envelope.md](envelope.md) の 2 章の「終える前の事後の確認」で B30 を実行する）

## 手順 4: 報告書と終了

1. 報告書の段で `anaguma:audit-report`（args `--run <R> --mode <audit|retest>`）を呼ぶ。B28 report render は audit-report が 1 回だけ実行する。B16・B27 の next に B28 が出ても、本スキルは B28 を実行しない
2. audit-report から戻ったら（B28 の封筒・`audit-report: 停止（…）` の 1 行。B28 の終了コードによらない）、audit・retest は B30 tree verify → B31 session end、report-only は B31 だけを実行する
3. B31 の display（診断の記録の保存先・顧客なら提出前の確認・報告書と承諾の保存先・この実行の報告書だけが別の所にあるときのその場所・対象の .gitignore で除外されていないときの警告）をそのまま出す（警告の行も省かない。.gitignore は、モデルが変えない）。B31 が 0 以外なら `bash "<ENTRY>" window close --run <R>`（B32）を実行する
4. 自分の説明を足すときは、次の 3 つだけにする（anaguma:audit-report の表示の規則と同じ）: 3 ファイルの扱い（HTML は報告と確認の両方に使う形で取扱注意、要約は共有しやすい形、詳細は取扱注意）・提出前の確認は人が行うこと・中身は display の絶対パスから開くこと
5. 報告書・台帳・実行記録のファイルを読み取りの道具で開いて要約・転記しない。件数・結論を自分の言葉で作らず、総合判定の語（PASS・OK・安全・問題なし）を使わない
6. 止まって終えるとき（終了コード 0 以外・下位のスキルの停止）の最後の応答も、display の規則（[envelope.md](envelope.md) の 4 章）に従う。stop の 3 行を逐語で写し、要約・言い換えに代えない。原因の推測と、封筒に無い次の手段を足さない

## 分岐ルール

| 条件 | 動作 |
|---|---|
| args の先頭の語が audit | flow-audit.md の順 |
| args の先頭の語が retest | flow-retest.md の順 |
| args の先頭の語がそれ以外 | B01 を実行せずに案内して終える |
| B03 の data.hook が not_confirmed | 続ける。フックを確認できなかったこと（検証環境への動的確認は行わず〔ローカルへの確認は「フック未確認（local）」と記録して続く〕、対象への書き込みは事後の確認〔tree verify〕だけで見つける）を 1 文で伝える |
| 非対話（[../SKILL.md](../SKILL.md) の実行モード判定） | 利用者への確認と入力の要求を出さない |
| 終了コード 0 以外 | [envelope.md](envelope.md) の 2 章 |
| 利用者が実行の途中で中止を求めた | 実行中の命令の後に、終える前の事後の確認（B06 の後の audit・retest は B30）を経て `session end --run <R>` で終える（送信の停止は STOP ファイル。[tools-in-window.md](tools-in-window.md) の 6 章） |
