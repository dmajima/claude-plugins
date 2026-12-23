# フックの入口のスクリプトと外部の命令（scripts）

フックの設定（`../../adapters/` の 2 つの JSON）が起こす入口のスクリプト（一段目）の形と、フックの本体（`hooks/guard.sh`・`hooks/seal.sh`）が外部の命令を引く規則。scripts の原則と索引は [CLAUDE.md](CLAUDE.md)、制御面の記録の形を変えるときの規則は [records-compat.md](records-compat.md) にある。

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

Codex のフックの設定は `../../adapters/codex.json`（`../../.codex-plugin/plugin.json` の hooks が指す）。事象の並びは Claude Code の設定と同じ（PreToolUse・PostToolUse・SessionEnd・SessionStart）で、この版の入口は何もしない（この版の Codex では、8 つのスキルが本文の冒頭の決まりで命令を実行せずに固定文 FT-SF3 だけを出して終え、予備の守りとして B01・C1 が細目 host_codex で止まる。診断区間も封印も置かないので、検査も記録も要らない）。何もしない入口を置くのは、0.2.0 で守りを入れるときと同じ事象の並びを今から保ち、リポジトリの両ホストの検査（ホストごとのフックの事象の並びの一致）に合わせるため。

| 項目 | 内容 |
|---|---|
| 入口 | `hooks/codex-pre.sh`・`hooks/codex-post.sh`・`hooks/codex-end.sh`・`hooks/codex-start.sh`。名前の `codex-` が、入口を起こすホスト（Codex）を示す。ホストは環境変数でなく、起きた入口で決める（Codex のフックにも CLAUDE_PLUGIN_ROOT が立つ） |
| command の形 | `bash "${PLUGIN_ROOT}/references/scripts/hooks/codex-<名前>.sh"` だけ（Codex は `${PLUGIN_ROOT}` を実行の前に文字として置き換える。Claude Code の `"$BASH"` の形は使わない〔Codex はフックをシェル（Windows は PowerShell）で起こし、`$BASH` が無い〕。この形は Codex のシェルが PATH で bash を探す）。matcher を置かない（`*` は正規表現として読めない）。ハンドラの欄は type・command・timeout だけ（Claude Code だけの shell を置かない）。timeout は PreToolUse・PostToolUse・SessionStart が 10 秒、SessionEnd が 3 秒（Codex の上限） |
| 許す中身 | 注記と `exit 0` の 1 行だけ。入力を読まず、何も書かず（標準出力・標準エラー・ファイル）、制御面（ホームの `.claude` の下）を見ず、guard.sh・seal.sh を起こさない。Claude Code の制御面に記録があっても同じで、ホームの下に何も作らない。名前を使わないので `checks/naming.py` の SHELL_FILES に置かない |
| 信頼 | 入れた直後の Codex のフックは未信頼で、利用者が信頼するまで動かない。信頼しても守りは増えず、道具の呼び出しのたびに、Codex のシェルが PATH で探した bash が動くだけなので、この版では信頼しなくてよい（`../hosts/codex.md` の 1 章）。0.2.0 でスクリプトが変わるので、信頼はそのときに行う |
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
