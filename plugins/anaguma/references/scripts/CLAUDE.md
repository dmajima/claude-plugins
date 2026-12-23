# scripts/

## 目的

診断の判定・記録・送信を行う実行スクリプトを、業務ごとのフォルダに置く。入口は `entry/bb.sh` の 1 本で、Python は標準ライブラリだけを使う。

bb は本プラグインの内部の識別子の接頭辞である（`bb.sh`・`bb-start.sh`・スキーマの名前〔`bb.packet/1` など〕・`BB_` の環境変数・`bb_` の識別子・`.bb-probe`）。プラグインの名前は `core/names.py` の `PLUGIN_NAME` の 1 か所に置き、表示の接頭辞・状態の置き場所・通信の製品名はそこから組み立てる（シェルは各ファイルの先頭の 1 つの変数。一致は `checks/naming.py` が確かめる）。

## ファイル一覧（業務フォルダ）

| フォルダ | 内容 |
|---|---|
| `entry/` | `bb.sh`（唯一の入口。B01 は入口のスキル〔orchestrator-audit・maintain-references〕の起動の部品〔各スキルの `references/scripts/start/bb-start.sh`〕が渡す）・`cli.py`・`dispatch.py`（サブコマンドの表） |
| `core/` | 共通の部品（プラグインの名前と名前から組み立てる綴り〔names〕・注入口・safe_io・パス・登録簿・診断区間・環境変数の扱い・JSON・スキーマ・理由コード・封筒・固定文・知識資産・宛先の判定と 3 つの送信路の TLS の設定の決まり〔netpolicy〕・保持・retest の対象の指定の案内の文・AskUserQuestion の問の正規形と回答の記録の結び付け〔askbind〕・ネットワークや装置の場所を指す綴りの判定〔netspell〕・git の探索と .git の形の判定〔gitshape〕・作業ツリーの中の入れ子の .git の探りの確かめ〔gitprobe〕・表示と判定で共有する隠し文字の表〔hiddenchars。Python の版によらない書式の文字の判定〔is_format〕を含む〕・面の表と許可名の /2 の読み方と面の判定〔surface〕・IP アドレスの区分の表〔ipspecial。IANA の特別な用途のアドレスの登録簿に基づき、Python の版によらない。照会と点検の送信路と合成データの lint が使う〕・利用者が書く正規表現の、Python の版で読み方の違う書き方の検出〔userregex。範囲の登録と動的確認の送信路が同じ判定を使う〕） |
| `scope/` | 引数の検証・範囲・承諾・計画と計画ダイジェスト・質問と回答と承認の記録 |
| `probe/` | 動的確認の唯一の送信路（GET・HEAD）・witness の照合・遮断器 |
| `runlog/` | 実行記録（連番と前の行の SHA-256 の連鎖）と照合の集計 |
| `intel/` | lockfile の解析・照会の結果の解釈・OSV・KEV・EPSS への照会 |
| `ledger/` | 指摘台帳の唯一の書き手・指紋・状態の写像・重大度・受容・網羅の閉包・NSM・回帰の判定 |
| `inventory/` | 在庫・seed 走査・囲むシンボル・packet の発行と予算・取り込みの待ちの判定（実行記録を読むだけ） |
| `tree/` | 対象の事前・事後の比較・git の読み取り専用の呼び出し |
| `preflight/` | 開始前の検査・設定の基準・対話か非対話かの判定・版の読み取り |
| `report/` | 報告書 2 ファイルの生成・マスク |
| `refresh/` | 鮮度の走査・点検の取得 |
| `hooks/` | フックの入口のスクリプト（Claude Code のイベントごとの `claude-pre.sh`・`claude-post.sh`・`claude-end.sh`・`claude-start.sh` と、Codex の `codex-pre.sh`・`codex-post.sh`・`codex-end.sh`・`codex-start.sh`。Codex の 4 つは、この版では何もせずに 0 で終える）・フックの判定（guard.sh・guard.py）・封印（seal.sh。利用者が Claude Code の外の端末で打つ、残った封印を外す命令 `release` を含む。モデルは起動しない）・試験とフックの所要時間を測る道具（`tests/`）。guard.sh・seal.sh の外部の命令はすべて `command -p`（標準の PATH）で引き、対象の場所へ cd しない（「フックの外部の命令」の節）。それらを起こす入口のスクリプトの形は「フックの入口のスクリプト」の節、記録の形を変えるときの決まりは「制御面の記録の互換の規則」の節 |
| `checks/` | 決定論の検査（lint） |
| `setup/` | venv の構築と破棄（`requirements.txt` は空） |
| `run/` | 開発者が手で試験などを回すときに任意で使う、時間の上限つきの起動のラッパー（`run_via_job.sh`。bash の timeout で包む。Python を PowerShell から起動しないので Start-Job は使わない。診断の手順からは使わない） |
| `tests/` | 試験（unittest）・表・fixture・スタブ |

## 利用ルール

1. モデルはスクリプトを直接起動しない。シェルの道具（Bash）では、bb.sh の封筒の `next` にある命令の文字列をそのまま実行する（最初の `session start` だけは SKILL.md の命令で、起動の部品 `bb-start.sh` を通して呼ぶ）。0.1.0 で使える面は CLI と Desktop の Code の面（Local のセッション）だけで、Cowork とチャットは対象の外（入口のシェルの道具の確かめ〔FT-SF1〕か、B01・B03 の SURFACE_UNSUPPORTED で止まる。`../safety/window.md` の 11 章）。Codex も対象の外で、B01（C1）が、クラウドの印と入口の値の確かめより前に、作業フォルダもホームの下のものも作る前に SURFACE_UNSUPPORTED（細目 host_codex。bb.sh の環境に CODEX_THREAD_ID と CODEX_TOOL_CALL_ID の両方がある）で止まる（シェルの道具が無い Codex の面は FT-SF3。`../hosts/codex.md`）
2. bb.sh への引数に、利用者の文字列（パス・自由記入）を入れない。Write で inbox に書き、`--inbox <名前>` で渡す
3. Python は、bb.sh が記録した venv の python に `-I -B` を付けて起動する（`-B` はこのフォルダに __pycache__ を書かないため）。モデルが python を直接呼ばない。pip で何も入れない
4. ネットワークを使うのは `probe/probe_net.py`・`intel/intel_net.py`・`refresh/refresh_net.py` の 3 つだけ
5. git は `tree/git_ro.py` の固定の呼び出し表の読み取りだけを使う
6. 実行時にこのフォルダのファイルを書き換えない。修正はメンテナのレビューつきのコミットで行い、試験（`tests/`）と決定論の検査（`checks/`）を同じコミットで通す
7. 終了コードの扱い: 0 は完了（未実施・送信 0・遮断での停止も正当な終了）、1 は内部エラー、2 は使い方の誤り、10 は実行単位の停止（3 要素をそのまま出す）、12 は検査不能と対象の変化、13 は環境の不備。0 以外では手順を止めて封筒を示す。例外は B02（canary の発火）だけ: フックに道具の呼び出しを止められたとき（正常な自己試験）も、終了コード 13（フックが止めなかった）が返ったときも、止めずに封筒の next（B03）へ進む。B03 がフックの稼働の結果を記録し、止めなかったときは動的確認を HOOK_NOT_CONFIRMED で止める

## フックの入口のスクリプト

Claude Code のフックの設定は `../../adapters/claude-code.json`（`../../.claude-plugin/plugin.json` の hooks が指す。既定の置き場所の `hooks/hooks.json` は置かない）。各イベントの command は `"$BASH" "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<入口>.sh"` の形だけで、引数・前置き・制御構造を持たない（ハンドラの shell は bash。`$BASH` は command を動かしている bash〔Claude Code が起こした bash〕自身の絶対の綴りで、bash は環境の値を使わないので、command は PATH で bash を探さない。リポジトリの検査〔extension-toolkit の check.mjs〕が、Claude Code の shell が bash の設定に限って認める形）。入口のスクリプト（一段目）が制御面の記録を確かめてから、本体（guard.sh・seal.sh）を起こす。

| 項目 | 内容 |
|---|---|
| 入口 | `hooks/claude-pre.sh`（PreToolUse。matcher を置かず、すべての道具の呼び出しで動く）・`hooks/claude-post.sh`（PostToolUse。matcher は AskUserQuestion）・`hooks/claude-end.sh`（SessionEnd）・`hooks/claude-start.sh`（SessionStart）。名前の `claude-` が、入口を起こすホスト（Claude Code）を示す。ホストは環境変数でなく、起きた入口で決める |
| command の bash | command は、command を動かしている bash 自身（`$BASH`）で入口のスクリプトを起こし、PATH で bash を探さない（PATH に bash が無くても、PATH の先頭に別の bash があっても、同じ入口が動く）。外側のシェルが bash でない（`$BASH` が空）と、command は 0・2 の外の終了コード（127 など。止めないエラー）で終わり、canary（B02）を止められないので B03 が診断区間を始めない。入口から先（入口・guard.sh・seal.sh）も PATH によらない。試験は `tests/test_hooks_allowlist.py` の AdapterCommand（PATH に bash が無い・PATH の先頭に偽の bash がある・外側に `$BASH` が無い）と `hooks/tests/test_hooks.sh` の AD の節 |
| PATH の確かめ | bb.sh を起こすモデルの命令（`bash "<ENTRY>"`。Bash の道具）の bash は PATH で探すので、PATH に空・相対の項目（`.` を含む）・綴りに `.` か `..` の段がある絶対の項目（`/./`・`/../` を含む・末尾が `/.` か `/..`）・作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下の項目（WSL の `/mnt/<ドライブ>/` の下どうしは大文字小文字によらない）・仮想環境の中の項目があると、そこに置かれた bash が bb.sh より先に動き得て、それ自体は止められない。そこで canary の段の guard.sh（`guard_path_flag`）が、起動した時の PATH（`GUARD_PATH0`。フックの環境の PATH は、ふつうは Bash の道具と同じ項目を持つ）を組み込みだけで確かめ、項目があれば guard.py に渡す環境の印に R を足す（canary の記録の env_flags に残り、B03 が診断区間を始めない。HOOK_NOT_CONFIRMED。細目は env_flags。規則は bb.sh の B01 の `bb_python_env_ok` に作業ディレクトリの下を足したもの。B01 は作業ディレクトリの下を見ない〔bb.sh の外部の命令は PATH の整えで除いた PATH で引き、フックの入力の cwd は B01 では分からない〕）。PATH の不備を見つける確かめで、敵対する bash は見つけられない。試験は `tests/test_l2_hook_path.py`・`tests/test_hooks_flow.py` の CanaryNotConfirmed・`tests/test_hooks_guard.py` の Main（印の受け取り）・`hooks/tests/test_hooks.sh` の hk-c-path-*・hk-x-path-flag-spelling・hk-f3-*・`tests/test_entry_bbsh_surface.py` の B01 の表 |
| 理由 | (1) 制御面に記録が無いとき（診断していないふだんの作業）は、入口が bash の組み込みだけで終え、python と本体の bash を起動しない (2) 本体の bash を、BASH_ENV と ENV を空にした特権モード（`-p`）で起動し、環境変数が指す起動ファイルと環境の関数を読ませない |
| 許す中身 | プラグインの名前の変数（`name`。`checks/naming.py` の SHELL_FILES）・ホームの決め方（Windows の Git Bash と Cygwin は USERPROFILE、ほかは HOME。決められなければ `exit 0`）・制御面の記録の有無の確かめ（イベントごとに決めた綴りに、組み込みの `[ -e ]`・`[ -L ]` を当てるだけ）・記録があれば `BASH_ENV= ENV= exec "$BASH" -p` で `hooks/guard.sh`（PreToolUse は BASH_ENV・ENV があったかの印〔B・E・BE・空〕、PostToolUse は post）か `hooks/seal.sh`（end・start）を起動し、無ければ `exit 0`。PreToolUse だけは、BASH_ENV・ENV の印を最初の文で取る |
| 入れないもの | 外部の命令・python の起動・コマンドの置換・道具の入力（tool_input）の値の展開・cd・ほかのファイルの読み込み・道具の名前ごとの PreToolUse の入口（入口は matcher の無い 1 本だけ） |
| 変えたときに通す試験と検査 | `tests/test_hooks_allowlist.py`（AdapterJson〔設定の形・timeout・matcher・command〕・EntryScripts〔入口のコードの行の全体・組み込みだけ・名前の変数〕・AdapterCommand〔command を bash -c で起こす通し〕）・`hooks/tests/test_hooks.sh`（入口を起こした振る舞い・ホームの規則・AD の節の通し）・`tests/test_l2_hook_death.py`（入口が無い・CRLF の入口）・`checks/sh_rules.py`（bash の構文）・`checks/surface_lint.py`（PreToolUse の項目に matcher が無い・`hooks/hooks.json` を置かない・command が `"$BASH"` の形で shell が bash）・`checks/wording.py`（持ち込まない振る舞いの検査〔check_conduct〕の範囲に入口のスクリプトを入れる）・`checks/classc.py`（plugin.json の hooks）・`checks/naming.py`（名前の変数と置き場所の綴り）。自己試験（`entry/bb.sh selftest`）で全部が回る |
| 一緒に直すもの | 記録の綴りかホームの決め方を変えるときは、4 つの入口のスクリプト・`hooks/guard.sh`・`hooks/seal.sh`・`hooks/guard.py`・`entry/bb.sh` の同じ規則を同じコミットで直す |

Codex のフックの設定は `../../adapters/codex.json`（`../../.codex-plugin/plugin.json` の hooks が指す）。事象の並びは Claude Code の設定と同じ（PreToolUse・PostToolUse・SessionEnd・SessionStart）で、この版の入口は何もしない（Codex では B01・C1 が細目 host_codex で止まり、診断区間も封印も置かないので、検査も記録も要らない）。

| 項目 | 内容 |
|---|---|
| 入口 | `hooks/codex-pre.sh`・`hooks/codex-post.sh`・`hooks/codex-end.sh`・`hooks/codex-start.sh`。名前の `codex-` が、入口を起こすホスト（Codex）を示す。ホストは環境変数でなく、起きた入口で決める（Codex のフックにも CLAUDE_PLUGIN_ROOT が立つ） |
| command の形 | `bash "${PLUGIN_ROOT}/references/scripts/hooks/codex-<名前>.sh"` だけ（Codex は `${PLUGIN_ROOT}` を実行の前に文字として置き換える。Claude Code の `"$BASH"` の形は使わない〔Codex はフックをシェル（Windows は PowerShell）で起こし、`$BASH` が無い〕。この形は Codex のシェルが PATH で bash を探す）。matcher を置かない（`*` は正規表現として読めない）。ハンドラの欄は type・command・timeout だけ（Claude Code だけの shell を置かない）。timeout は PreToolUse・PostToolUse・SessionStart が 10 秒、SessionEnd が 3 秒（Codex の上限） |
| 許す中身 | 注記と `exit 0` の 1 行だけ。入力を読まず、何も書かず（標準出力・標準エラー・ファイル）、制御面（ホームの `.claude` の下）を見ず、guard.sh・seal.sh を起こさない。Claude Code の制御面に記録があっても同じで、ホームの下に何も作らない。名前を使わないので `checks/naming.py` の SHELL_FILES に置かない |
| 信頼 | 入れた直後の Codex のフックは未信頼で、利用者が信頼するまで動かない。信頼しても守りは増えず、道具の呼び出しのたびに、Codex のシェルが PATH で探した bash が動くだけなので、この版では信頼しなくてよい（`../hosts/codex.md` の 1 章）。次の版でスクリプトが変わるので、信頼はそのときにやり直す |
| 変えたときに通す試験と検査 | `tests/test_hooks_allowlist.py`（CodexAdapterJson〔設定の形・timeout・事象の並び〕・CodexEntryScripts〔コードの行の全体〕・CodexAdapterCommand〔command を bash -c で起こす通し。入力を読まない・何も書かない・Claude Code の記録に触れない〕）・`tests/test_l2_codex_start.py`（フックと B01・C1 の通し）・`checks/surface_lint.py`（規則 surface.codex）・`checks/classc.py`（Codex のマニフェスト）・`checks/sh_rules.py`・`checks/naming.py` |

## フックの外部の命令

| 項目 | 規則 |
|---|---|
| 引き方 | `hooks/guard.sh`・`hooks/seal.sh` の外部の命令（mv・rm・mkdir・date・cat・sleep・touch・sha256sum・shasum・cygpath）は、すべて `command -p` で引く（標準の PATH。同じ名前の関数も飛ばす）。PATH の中身（作業ディレクトリ・対象の下の bin・有効にした venv）によらず標準の場所の命令だけが動く。記録した python は絶対パスで起こす |
| 標準の場所に命令が無い環境 | 止める側に倒れる（診断区間の中は python の確かめができずに止める。SessionEnd は封印を移せず封印のまま。SessionStart は戻せなかった旨を知らせる）。例外は、命令が使えた間に sealed-ended へ移した封印を、命令が使えなくなった後の再開で戻せないときで、そのセッションは封印の外になる（まれ。`../ops/limits.md` の 1 章） |
| PATH の整え | guard.sh は、python を起こす直前（guard_run_python の最初）にだけ、python の段の子に渡す PATH から、入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd（そのセッション自身の場所）の下を除き（cd した後の綴りも比べる）、診断区間の印の対象の実体パスの下を綴りだけで除く。seal.sh は python を起動しないので PATH を整えない |
| cd | 対象の場所（診断区間の印と state.json の target_realpath）へは cd しない（つながらないネットワークの場所でフックが待ち、取り消されて封印が掛からない形にしない）。そのセッション自身の場所（ふつうは対象そのもの）へ cd するのは、guard.sh が python を起こす直前の PATH の整えだけ（guard.py が作業ディレクトリを使うので cd / はしない）。seal.sh は最初に組み込みの cd / で入り口の作業ディレクトリを離れ、ほかへは cd しない。/clear の持ち越しの鍵（入力の cwd）は、seal.sh と guard.sh が同じ規則で綴りだけでそろえる（区切り・MSYS の /c/・末尾の区切り。リンクを解かず、ファイルシステムに触れない） |
| 要の動きの順 | seal.sh は、要の動き（SessionEnd の封印の移しと /clear の持ち越しの記録・SessionStart の再開した印と封印を戻す扱いと持ち越し）を、片づけと知らせより前に行う。guard.sh は、封印のモードの判定・片づけ・/clear の持ち越しの段・診断区間の中の高速経路を、そのセッション自身の場所への cd より前に終える |
| 試験 | `tests/test_hooks_seal.py` の ClearSafePath（command -p と cd の位置の静的な確かめ）・CriticalFirst（対象の場所とそのセッション自身の場所への遅い cd、片づけの差し替え）と、`hooks/tests/test_hooks.sh` の作業ディレクトリの罠の行（作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下に同じ名前の命令の罠を置く。command -p を外した本体だけが罠に当たり、guard_safe_path を外した本体は python に渡す PATH に作業ディレクトリの下の項目が残る） |

## 制御面の記録の互換の規則

制御面（ホームの `.claude/.local/plugins/<プラグインの名前>/` の control・pending・sealed-ended・clear-handoff）の記録は、版の違うスクリプト（更新の前後・別の写し）が同じ場所で読み書きすることがある。記録の形を変えるときは次を守る。

| 項目 | 規則 |
|---|---|
| 読み手 | python（`core/window.py`・`hooks/guard.py`）は schema の形を厳密に確かめる（未知の欄・違う schema の値は壊れた記録）。bash の段（`hooks/guard.sh`・`hooks/seal.sh`）は決まった欄だけを正規表現で読み、schema の値を見ない。ただし残った記録の片づけ（`guard_tidy`・`seal_tidy`）は、今の版の形（`bb.window/1`・`bb.pending/1`）の記録だけを消す（/clear の持ち越しの記録は例外。下の「/clear の持ち越しの記録」の行） |
| 欄の追加 | 足す欄は任意（optional）にし、古い版が書いた記録（欄の無い形）を新しい版が今までどおり読めるようにする（後方互換）。新しい版が書いた記録を古い版の python が読むと未知の欄で壊れた記録になり、止める側に倒れる（診断区間の印は診断区間の外か封印のモード、封印は封印のモードのままで B31 を通さない）。新しい欄を書き始めるのは、読み手が新しい欄を受け付ける版を出した後にする |
| 欄の意味・型・名前の変更と削除 | しない。要るときは schema の値の版を上げ（`bb.window/2` など）、読み手が古い版の値も読める版を先に出してから、書き手を替える |
| 版の違う記録 | python は壊れた記録として扱い、B01 の掃除（`core/window.py` の sweep）は版の違う診断区間の印と pending を消す。bash の段の片づけは版の違う記録を消さない（その版のスクリプトに任せる）。例外は /clear の持ち越しの記録で、版によらず 120 秒より古いものを消す（下の行） |
| 封印と sealed-ended | 封印（`control/{sid}/seal.json`）は、置き場所に何かあれば中身によらず封印のモード（壊れていても止める側）。bash の段が読むのは run_id・session_id・carried_from・created_at の欄だけ（B31 の照合・/clear の持ち越し・release の一覧）。`sealed-ended/{sid}.json` は封印と同じ形で、SessionStart が中身を見ずに control へ戻す。封印は時間で外さない。SessionEnd のほかに外すのは、利用者が Claude Code の外の端末で打つ `seal.sh release`（SessionEnd と同じ扱い）か、利用者が手で外す手順（`../ops/incident.md` の 4 章）だけで、モデルは起動しない。release が外した事実は `sealed-ended/released/<sid>.<時刻>.<PID>.<通し番号>.json`（bb.seal-released/1。at・kind・run_id・session_id の 1 行）に残す（読む処理は無い。一段目の走査 `sealed-ended/*.json` に掛からない置き場所） |
| 残った封印の数え方 | 起動の知らせ（seal.sh の startup）と B01 の表示は同じ規則で数える: 自分でないセッションの `control/<sid>/seal.json`（壊れたものも含む）のうち、セッションのフォルダも封印もリンクでなく、診断区間の印が無く、/clear の続きのセッションの封印の carried_from に当たらず、封印の更新時刻と会話の記録（`<ホーム>/.claude/projects/*/<sid>.jsonl`。CLAUDE_CONFIG_DIR が空でなければその下も）の更新時刻がどちらも 8 時間（診断区間の最長）より前のもの（会話の記録が見つからないものは数える）。確かめられないもの（時刻を比べられない・CLAUDE_CONFIG_DIR が確かめられない値〔相対〈Windows でない OS のドライブ文字の綴りを含む〉・先頭の 2 文字がどちらも区切り〈/ と \〉・区切りと ? 2 つと区切りで始まる NT の名前空間・Windows〈MSYS・Cygwin〉で区切り 1 つで始まる・Windows でない OS で . と .. を字句どおりに解くと /net に入る・ホームの外〈区切りをそろえて比べ、Windows と macOS は ASCII の英字の大文字小文字によらない〉・ホームの後ろの . か ..・ホームから下の途中のリンクか junction。どれもその場所とリンクの先に触れない〈B01 は、対象の設定による環境変数の上書きを確かめる前にこの値を読むため〉。ホームの下の無い場所は、会話の記録の無い場所として扱う。CLAUDE_CONFIG_DIR が無いときの `<ホーム>/.claude` は、リンクでもその綴りのまま探す〕・projects がリンクか読めないか下にリンクがある・会話の記録がリンクか通常のファイルでない）は数えない。release の一覧は端末で打ったときだけ全部を出し（端末でない起動と CLAUDECODE がある起動は、件数と案内だけを出して終了コード 2）、手がかり（再開した印・8 時間の内の封印・8 時間の内の会話の記録・会話の記録が見つからない・確かめられないこと）のある封印は session_id の先頭 8 文字の入力を求める。2 つの数え方の端の差（どれも件数だけの差で、外すかどうかは release の一覧と確かめの入力で決まる）: 会話の記録の lstat が権限などで失敗したときは、B01 は数えず、seal.sh は無いものとして数える / 壊れた・版の違う・時刻が先の診断区間の印は B01 の掃除（sweep）が先に消すので、その封印は B01 だけが数え得る / 時刻を比べる基準のファイルを作れないとき（標準の場所に touch が無い・基点に書けない）は、seal.sh は数えず、B01 は数える / CLAUDE_CONFIG_DIR のホームから下の部分が、シンボリックリンクと junction のほかの reparse point のときは、B01 は確かめられないとして数えず、seal.sh は Git Bash の -L の判定に従う |
| /clear の持ち越しの記録 | ended・started は 1 行の JSON（cwd_key・epoch・project_key・run_id・schema〔`bb.clear-ended/1`・`bb.clear-started/1`〕・session_id）で、bash の段だけが読み書きする。cwd_key は、入力の cwd を綴りだけでそろえた作業フォルダ（区切り・MSYS の /c/・末尾の区切り。リンクを解かず、ファイルシステムに触れない）。実体パスに解いた綴りで書かれた記録や、リンクを通した作業フォルダとは cwd_key が食い違うが、/clear の前と後のセッションは同じプロジェクトの鍵（project_key）でも結び、鍵を決められないときは ? で結ぶ（止める側）。欄の無い古い形（project_key の無い記録）は「分からない」として結ぶ（止める側）。時刻の読めない記録は、一度結んでから broken へ移す。片づけ（`seal_tidy` と guard.sh の `guard_clear_handoff`。release も先に `seal_tidy` を通す）は schema の値を見ず、epoch が今と 120 秒（結ぶ時間の 2 倍）より離れた、読めるリンクでない通常のファイルの記録を、版によらず消す（60 秒の受け渡しの記録なので、消しても判定は弱まらない） |
| 診断の最中の更新 | 診断の最中は、プラグインの更新と /reload-plugins をしない（利用者向けの文書〔`../ops/incident.md` ほか〕に書く）。版が混ざったときも、上の規則で止める側に倒れる |
| 試験 | 記録の形を変えるコミットでは、古い版の形の記録を新しい版に読ませる行と、片づけ・release が版の違う記録（/clear の持ち越しの記録を除く）を消さない行を、試験に足す |

## 関連フォルダ

| フォルダ | 関係 |
|---|---|
| `../safety/` | 範囲・診断区間・量の上限の規則と、スクリプトが読む JSON |
| `../evidence/`・`../severity/`・`../fixed-text/`・`../knowledge/` | スクリプトが読む機械可読の資産 |
| `../provenance/` | 出典台帳と、引き継ぎの検査に使うハッシュ一覧 |
