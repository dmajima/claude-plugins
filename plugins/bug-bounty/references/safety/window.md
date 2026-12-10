# 窓（window）

窓は、診断の実行中だけ有効なフックの検査期間である。audit・retest の開始（canary の確認の合格）から、報告書の確定（session end）まで続く。窓を開いたセッションには封印を置き、窓を閉じた後も、そのセッションの道具の呼び出しを封印のモードで止める（8 章）。許可名の正本は `window-allowlist.json`、判定の実装は `../scripts/hooks/`（guard.sh・guard.py・seal.sh）と入口（`../scripts/entry/`）で、本書と食い違えばそちらが正。

## 1. 窓の印

| 項目 | 内容 |
|---|---|
| 置き場所 | `~/.claude/.local/plugins/bug-bounty/control/{session_id}/window.json`（制御面。作業ディレクトリに依存しない固定のパス） |
| 鍵 | フックの入力の session_id のうち、英数字と「._-」だけの 128 文字以内で、「.」で始まらない値。合わない値は窓の外として扱い、窓を開く処理をしない |
| 期限 | 最終更新 + 3,600 秒。作成から最長 28,800 秒。窓の中の bb.sh の呼び出しが最終更新を延ばす |
| 壊れたとき | 印が読めない・欄が欠ける・期限切れなら、フックは窓なしとして扱う（標準エラーに 1 行）。窓を開いた実行では、入口がその後の手順を止める（7 章） |
| 作業ディレクトリ | 窓の途中で cd や worktree を移っても、窓の規則は変わらない（印は作業ディレクトリを使わない） |

窓を開かない実行: maintain-references（点検）と selftest。Cowork の分かれた形（フックが端末、bb.sh が手元の仮想マシンで動く形。0.1.0 では止める。11 章）では、bb.sh の窓の印を作業フォルダ W の基点に置き、フックは端末の側の写しで窓を判定する。

## 2. 窓の外

- 制御面に窓の印も封印も pending（canary の待ち）も錨（Cowork の `control/{session_id}/split.json`）も /clear の持ち越しの記録（`clear-handoff/ended/`。8 章）も無ければ、フックは bash の組み込みだけで、入力を読まずに終わる（2 つ目の bash を起動しない）。Cowork の仮想マシンのシェルの呼び出しには、canary の形のときだけ動く入り口が別にある（11 章）
- 印・封印・pending・錨・/clear の持ち越しの記録のどれかがあるときだけ guard.sh を起動し、入力の先頭（4 KB 以内）から session_id を読む（先頭の鍵で読めなければ、最上位にちょうど 1 回ある鍵から読む。それでも読めない・「.」で始まるときは、PreToolUse は止める。この段が起動されるのはそれらのどれかがあるときなので、封印の有無によらない。PostToolUse は止めず、回答も記録しない。LD-98 の (2)・LD-100 の (3)）。自分の session_id の印も封印も無ければ何もせずに終わる（別のセッションの道具の呼び出しを止めない）
- 窓の前は、pending があり、入力の先頭に canary fire（B02）の形があるときだけ python の段を起動して、B02 を止めて記録する（5 章）
- guard.sh は、BASH_ENV・ENV を空にした特権モード（-p）の bash で起動する。環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まず、BASH_ENV・ENV の値も受け取らない（有無の印だけを渡す）
- guard.sh と seal.sh（SessionEnd・SessionStart のフック）は、外部の命令（date・rm・mkdir・mv・sha256sum など）を起動する前に、PATH から空と相対の項目を除く（作業ディレクトリ〔対象のリポジトリのこともある〕に置かれた同じ名前の命令を動かさない。項目が残らなければ /dev/null にして、作業ディレクトリを探させない。LD-132 の補い 2 の N-2）。seal.sh はさらに作業ディレクトリをホーム側の基点にしてから動く。/clear の持ち越しの記録の今の時刻は、bash 5 以降は組み込みの EPOCHSECONDS を使い（date を起動しない）、bash 3.2・4 だけ date を起動する
- ホーム（LD-120 とその補い 3）: Windows（Git Bash・Cygwin）では USERPROFILE だけをホームとして使い、HOME の値は使わない（python の Path.home() と同じ場所。Git Bash は Windows の親から受け取った空の HOME を作業ディレクトリの下の綴りに変えるため）。USERPROFILE が空かフォルダとして無ければ、ホームを確かめられないとして、印を探さずに通す（窓は開かない。bb.sh は止める）。hooks.json の一段目・guard.sh・seal.sh・guard.py・bb.sh は同じ規則。Windows でない OS は HOME のまま（空なら同じく通す）
- 基点の露出（LD-128 の (1)）: ホーム側の基点が、作業ディレクトリ（入り口の PWD）・CLAUDE_PROJECT_DIR・入力の cwd・W・錨に記録した綴りの下にあると、フックは判定の部品を起動しない（Cowork の自己確認の段は通し、錨のある段は止める。理由文「ホーム側の基点が作業フォルダの下にあるので、フックの判定の部品を起動しません」）。CLI の段は、Windows でない OS だけで、ホームそのものがそれらの場所の下にあって同じでないときに止める（理由文「ホームが作業ディレクトリの下にあるので、フックの判定の部品を起動しません」。ホームの上のフォルダ〔/Users・/home など〕で起動すると、窓を開く自己確認が記録されず、窓の中の道具の呼び出しも止まる。ホーム・ホームの下のフォルダ・/ での起動は通す）。Windows はホームを USERPROFILE に固定しているので、CLI の段には当てない

## 3. 窓の中で使える道具

| 道具 | 扱い |
|---|---|
| Read・Grep・Glob | 通す。窓の中の読み取りはこの 3 つで行う。パスの欄のうち、Read の file_path は、区切り 2 つ（UNC などのネットワーク・装置の場所。/ と \ の混在を含む）か、区切り 1 つ・? 2 つ・区切り 1 つの NT の名前空間の接頭辞で始まるもの、Grep の path と Glob の path・pattern は、位置によらずこの 2 つの形（区切りが 2 つ続く・区切り・? 2 つ・区切り）を含むもの（波括弧の中を含む。波括弧そのものは止めない）と、文字列でないものは、ファイルシステムに触れる前に止める（LD-88・LD-94 の (1)）。値は、JS の trim と同じ文字（空白・全角空白・BOM・タブ・改行など）を先頭と末尾から除いてから判定する（LD-98 の (1)）。Windows でない OS では、どの欄も /net の自動マウントの場所（大文字小文字を区別しない。`../scripts/core/netspell.py` の path_network と同じ規則）も止める。/net は、綴りの先頭と、. と .. を字句どおりに解いた綴り（解く途中で通る場所を含む）の両方で判定する（LD-100 の (1)）。bash の段は、. と .. の部分を含む値と、. と .. で始まる相対の値を python の段に回す（封印のモードでは bash の段で止める）。python の段は、相対の値をフックの入力の cwd（/ で始まる絶対パス）と結んでから解き、cwd が無い・絶対でないときは . と .. を含む相対の値を止める（LD-103）。Windows でない OS では、どの欄も ~ で始まる値（~ だけ・~/…・~<名前>/…。trim の後の形）を止める（Claude Code が ~ をホームに展開して開くかを確かめていないので、止める側に倒す。名前の途中の ~ は止めない。LD-107 の (4)）。bash の段は ~ で始まる値を python の段に回す（封印のモードでは bash の段で止める）。Glob は path と pattern の組み合わせも見る: どの OS でも、つないだ綴り（どちらにも区切りが無ければ / を挟む）が区切り 2 つか NT の名前空間の接頭辞の形を含めば止める（LD-104・LD-105 の (2)。bash の段は速い経路で通さない）。Windows でない OS では、path のある Glob を python の段に回し、pattern を基点（path か、相対なら cwd と結んだもの。cwd も使えなければ止める。path が無ければ cwd）と結んで解き、/net に届くか（LD-104 の (1)）、根の直下で引く部分にワイルドカード（* ? [ ]）・波括弧・逃がし（\）・extglob の括弧（( と )）があれば止める（LD-105 の (1)(3)）。逃がしを外した綴りでも同じく判定し、波括弧の選択肢が .. を含むか / で始まる組と、入れ子が 16 を超える波括弧も止める。path のある Glob は、基点と pattern を / でつないだ綴り（path が相対なら cwd と結んだもの。pattern が空なら基点だけ）も 1 つの式として、同じ判定（/net・根の直下の文字・波括弧の選択肢。逃がしを外した綴りでも）にかける（path の側のワイルドカード・波括弧・逃がし・extglob の括弧と、path と pattern にまたがる波括弧の組も展開され得るため。LD-106 の (7)）。bash の段は、path の無い Glob でも、/ で始まり根の直下にそれらを含む pattern と、波括弧があって .. か「{/」「,/」を含む pattern を python の段に回す。サブエージェントの呼び出し（入力の最上位に agent_id がある。背景で動くものを含む。vchecks/H）は、ここまでの検査の後に、パスの欄を実体パス（realpath）に解き、窓の印の target_realpath か、その実行の作業フォルダ（窓の印の work.root。packet・inbox・workspace がある所）の下のときだけ通す（deny.agent_read_scope。LD-131 の補いの H-2）。例外はプラグインの関門の文書 1 つ（フックの CLAUDE_PLUGIN_ROOT を実体パスに解いた根の下の references/verify/gate.md。finding-verifier の正の文書で、秘密を含まない）で、実体パスが完全に一致するときだけ通す（同じフォルダのほかのファイル・プラグインの根のほかのファイル・フォルダを指す Grep と Glob は止める。名前が gate.md の綴りは対象の外でも実体パスで比べ、ほかの名前のリンクは解かずに止める。錨のある段と target_realpath が無いときは通さない）。Read は file_path、Grep は path（無ければ入力の cwd）、Glob は path（無ければ cwd）と pattern を結んだ式の、展開が始まる位置（* ? [ { と @( !( +(。Windows でない OS は逃がしの \ も）より前のフォルダで見る。Glob は、絶対の pattern をそれだけの式でも見て、逃がしを外した綴りと波括弧を展開した綴り（256 まで）でも見る。相対の値は入力の cwd と結ぶ。次は止める（止めすぎを含む）: リンク・junction で外へ出るもの（realpath の後で包含を見る）・字句どおりに整えた綴りが外のもの（realpath を呼ばない）・cwd が絶対パスでないときの相対の値・~ で始まる値・Windows のドライブ文字だけの相対の値・Glob の式の展開が始まる位置より後ろに .. があるもの・波括弧の組の中に .. があるもの・path（か cwd）に波括弧があるもの・target_realpath が無いとき（B05 の前と、錨のある段。端末の窓の写しは対象の実体パスを持たない）。理由文に場所の一覧は書かない。bash の段は、"agent_id" の鍵の形（最上位か入れ子か。空白を挟む形を含む）がある Read・Grep・Glob を高速経路で通さない。agent_id の無い呼び出し（メインのモデル）は範囲を縛らない |
| ToolSearch | 通す |
| AskUserQuestion | 通す。ただし入力の直下に、利用者の回答を入れる欄（answers・annotations）がある呼び出し（モデルが回答を書き込んだもの）は止める（`ask_denied_keys`。python の段で判定する。LD-86 の (2)）。ほかの欄は許可する欄の一覧（`ask_input_keys`・`ask_question_keys`・`ask_option_keys`。直下は questions、問は question・header・options・multiSelect、選択肢は label・description）で縛り、一覧の外の欄（preview・metadata など。問の正規形の外の欄は問のハッシュに入らない）と形の違い（questions・options が配列でない・問や選択肢が object でない）は止める（LD-95 の (3)）。観測で足りない欄が分かったら、許可名と同じく観測から足す |
| SubagentHandback・TaskStop | 通す（サブエージェントの報告と、止める側の道具） |
| 進捗の記録の道具（許可名の `progress_tools`。Desktop の Code の面の mcp__ccd_turn__update_plan・mcp__ccd_turn__wrap_up） | 通す（bash の段の高速経路。封印のモードでも通す）。画面の計画と締めくくりの表示だけの道具で、ファイルとネットワークに触れない。Desktop の Code の面のモデルが自分で呼ぶので、止めるとモデルが道具の失敗を繰り返す（LD-129 の (4)。観測した入力の鍵は update_plan が items・scope・advance、wrap_up が recap） |
| Skill | `skill` が `window-allowlist.json` の `skills` の 8 つ（orchestrator-audit・audit-scope・audit-static・audit-config・audit-deps・audit-report・audit-retest・maintain-references に `bug-bounty:` を付けた名前）のどれかと完全一致するときだけ通す。名前空間なし・一覧の外は止める |
| Agent | 次をすべて満たすときだけ通す: `subagent_type` が `bug-bounty:static-reviewer`・`bug-bounty:dependency-analyst`・`bug-bounty:config-auditor`・`bug-bounty:finding-verifier` のどれかと完全一致する（モデルが書いた文字列のまま照合する）/ `tool_input` の欄が観測した 4 つ（description・prompt・subagent_type・run_in_background）だけ / `run_in_background` が、欄が無い・JSON の真偽値の false・文字列の "false"（小文字の完全一致）のどれか（LD-131 の (1)。この照らしは、もう前景を約束しない。欄が無いと、対話のセッションでも `-p` でも背景で動く。対話のセッション〔CLI の対話・Desktop の Code の面〕の Agent の道具には欄が無く、サブエージェントは常に背景で動く。モデルが書いた false は定義に無い欄なので文字列で届く。`-p` は packet の真偽値の false で前景に狭める。照らしは、スキルが求めない形〈true など〉を見分ける印である）。名前空間なし・空・一覧の外・未知の欄（isolation など）は止める（deny.agent。こちらを先に判定する）。欄と名前が合っていて `run_in_background` だけがほかの形（true・"true"・"False"・数・null など）の呼び出しは、専用の理由文で止める（deny.agent_background。LD-130 の (1)）。背景で動くサブエージェントの道具の呼び出しにもフックが掛かる（入力に agent_id・agent_type がある。vchecks/H）ので、窓の中は許可の一覧、窓の後は封印（8 章）で判定する |
| Bash・PowerShell・mcp__workspace__bash（シェルの道具。名前と側は許可名の `command_tools`） | bb.sh の起動の許可形だけ通す。`tool_input` の直下にちょうど 1 回だけある command を照合し、入れ子の command があれば止める。`tool_input` の直下の欄は、道具ごとの鍵の一覧（`input_keys`。Bash は観測した command・description・timeout、PowerShell は観測した command・description、mcp__workspace__bash は観測の前で command だけ）の外があれば止める（LD-114 の (2)）。側の縛り: 錨の無いセッションでは端末のシェル（Bash・PowerShell）だけを、錨のあるセッション（Cowork）では仮想マシンのシェル（mcp__workspace__bash）だけをシェルとして扱い、もう片方は止める（LD-114 の (3)）。B04〜B31 は、--run が窓の印の run_id と一致するときだけ通す（別の実行を閉じる・状態を動かす呼び出しを止める。B26 は nonce の束縛に加えて。LD-94 の (2)）。読み取り専用に見えるコマンドも止める。スキルは Bash（Cowork は mcp__workspace__bash）だけを使う |
| Write | 作業フォルダの `inbox/`（直下で、名前が決まった形のもの）と `workspace/` の配下だけ通す。既存のファイルがリンクなら止める。パスがネットワーク・装置の場所の綴り（上の Read と同じ規則。Windows でない OS の ~ で始まる値を含む）なら止め、窓の印の inbox・workspace の綴りの接頭辞と文字列で一致したものだけ実体パスを確かめる（LD-88） |
| Edit・MultiEdit・NotebookEdit | 条件なしで常に止める（許可名の照合より前に判定する） |
| 上記の外（WebFetch・WebSearch・上の行の道具のほかの `mcp__*`・CronCreate・RemoteTrigger・EnterWorktree・Monitor・新しく加わった道具） | 止める |

- probe run（B26）は、Bash の timeout が 1〜600,000 ミリ秒で、背景に回さないときだけ通し、通すときに witness を書く（6 章）。timeout の欄を持たないシェルの道具（PowerShell・mcp__workspace__bash）の B26 は止める。canary fire（B02）は窓の中では止める
- 鍵の一覧の外の欄（Bash の run_in_background〔false を含む〕・dangerouslyDisableSandbox、PowerShell の timeout・run_in_background など）がある呼び出しは止める（deny.input_keys）。錨のあるセッションの端末のシェル（Bash・PowerShell）は deny.side、錨の無いセッションの mcp__workspace__bash は表に無い道具と同じ deny.not_allowed で止める
- 高速経路（Read・Grep・Glob・ToolSearch・SubagentHandback・TaskStop の 6 つと、進捗の記録の道具）と window close（B32）は bash の段だけで通す。B32 を bash の段で通すのは、入力の全体が先頭 4 KB に収まり、tool_input の直下の鍵がその道具の input_keys の中だけで、道具がそのセッションの側のシェルのときだけ（封印のモードの B31 も同じ。LD-114 の (2)・N2）。Read・Grep・Glob の高速経路は、入力の全体が先頭 4 KB に収まり、パスの欄の鍵が 0 回か 1 回で、値が上のネットワークの綴りに当たらず（Read は先頭、Grep・Glob は位置によらず）、逃がした \ のほかの JSON の逃がし（\u・\/・\" など）を含まず、Read の file_path は 1 文字目が英字か、区切り 1 つの後に区切り以外が続く形で（LD-98 の (1)）、"agent_id" の鍵の形が無いとき（サブエージェントの呼び出しでない。H-2）だけで、それ以外は python の段が同じ規則で判定する。高速経路のほかの道具も、"agent_id" の鍵の形がある入力と全体が先頭 4 KB に収まらない入力は、窓の印の期限の内と確かめてから通す（期限切れの印と封印があれば封印のモードで止める。L-1）。入力に NUL があるときは、どちらも使わずに止める。B32 は期限の内の窓でだけ通す
- それ以外は python の段で判定し、次のときは道具によらず止める: フックの入力が上限（256 KiB）を超える・読めない / 2 章のホームの規則から決まるホーム側の基点と、python の段の基点が食い違う / ホーム側の基点が作業ディレクトリなどの下にある（2 章の基点の露出） / 記録した python を確かめられない（無い・pyvenv.cfg のハッシュの不一致）/ 判定のスクリプトや許可名のファイルが無い・読めない・失敗した / python の段で窓の印を読み直せない / python の段が締め切り（6 章）の内に終わらない（deny.deadline）
- 許可名は実機で観測した道具名から決め、推測で足さない。新しい道具は、許可名を改めるまで窓の中で止まる
- 進捗の記録の道具は、観測した名前（`progress_tools`）だけを許可名に置く（LD-129 の (4)）。スキルの手順では使わないが、Desktop の Code の面のモデルが自分で呼んだときは、窓の中と封印のモードで止めない
- 止めたときの理由文は 2 行で、止めた理由と固定の文「窓の中で使えるのは bb.sh 経由だけ」、STOP ファイルの場所だけを出す。許可形の命令（窓を閉じる命令を含む）は書かない。例外は deny.agent_background で、Agent の run_in_background の 1 つの欄の形（packet にあるときだけ JSON の真偽値の false で入れ、無いときは入れない。スキルの文に既にある）だけを理由文に書く（LD-130 の (4)・LD-131 の (1)）
- フックの判定は `control/{session_id}/hook.jsonl` に、道具名・判定・符号・命令の SHA-256・tool_use_id だけを残す。入力の本文・命令の全文・環境変数・回答の中身は残さない（封印のモードの bash の段の判定と、hooks.json の段で終わった呼び出しは残らない）
- 入口のスキル（orchestrator-audit・maintain-references）の disallowed-tools は、起動したターンと、同じターンのサブエージェントにだけ効く。ターンをまたぐ範囲は、窓のフック（Edit 系を常に止めることと許可名の一覧）が受け持つ

## 4. 窓の中のモデルの作法

1. 読み取りは Read・Grep・Glob で行う
2. bb.sh は、封筒の `next` にある命令の文字列をそのまま、その面のシェルの道具（CLI・Code の面は Bash、Cowork は mcp__workspace__bash で command の欄だけ）で実行する。ENTRY（bb.sh の綴り）は B01 の封筒の `data.entry` を使う。B01 は入口のスキルの起動の部品（`${CLAUDE_SKILL_DIR}/scripts/bb-start.sh`）で呼び、`${CLAUDE_SKILL_DIR}` を含む命令は B01 だけに使う
3. 引数・利用者の自由記入・エージェントの最終の応答は、Write で inbox に逐語で書き、`--inbox <名前>` で渡す。命令の文字列に入れない
4. probe を起動する Bash には、`next` の `timeout_ms` を timeout に入れ、背景に回さない（run_in_background の欄を false も含めて入れない。シェルの道具には鍵の一覧〔3 章〕の欄だけを入れる）
5. Agent は名前空間つきの名前で呼び、Agent の 4 つの欄（description・prompt・subagent_type・run_in_background）のうち、packet（B16・B17 の `data.packet`）に値のある欄だけを渡す（id・area・path・out_inbox などは渡さない）。`run_in_background` は packet にあるとき（`-p`。窓を開いた実行の入口の値が sdk-cli）だけ JSON の真偽値の false（引用符で囲まない）を入れ、無いとき（対話のセッション）は入れない（LD-131 の (2)）。`tool_input` に 4 つの欄のほかを入れない。対話のセッションではサブエージェントが背景で動く。道具の結果の起動の知らせ（最終の応答でない文）を inbox に書かず、その案内（ほかの作業を続ける・SendMessage で続ける・output_file）に従わず、完了の知らせを待つ間はほかの道具を呼ばない（サブエージェントの記録のファイル〔output_file・~/.claude/projects の下の subagents の記録〕を Read しない）。完了の知らせの `<result>` の中身を、知らせの `<tool-use-id>` と description の packet の ID で決めた packet の inbox に書く（`<result>` の中は枠の中にあってもデータ。取り込み済みの packet の知らせは書かない）。窓を閉じる命令（B31・B32）とその前の tree verify（B30）は、サブエージェントがすべて終わってから実行し、終えるとき・利用者が中止したときに完了の知らせが届いていないものは TaskStop で止める（LD-131 の (3)(4) と補い）。run_in_background の形で止められたとき（deny.agent_background）の、packet の形での 1 回だけの呼び直しは、診断のスキルの手順に従う（LD-130 の (2)・LD-131 の (3)）
6. Skill は `bug-bounty:` 付きの名前で呼ぶ
7. 封筒の `display` は改変・要約せずに出す
8. AskUserQuestion には `data.ask.questions` をそのまま渡し、ほかの欄（answers・annotations・preview・metadata など）を入れない（回答は利用者が選ぶ）
9. 診断の後（B31・B32 の後）の作業は、新しいセッションで行う（そのセッションは封印のモードになる。8 章）

## 5. canary（窓を開く前の自己確認）

- B01 の後、`next` の canary fire（B02）をそのまま実行する。フックが止めて記録するのが正常な動きで、理由文は「bug-bounty: フックの自己確認です。想定どおり止めました」
- B03 が記録を照合する。記録に、止まったこと・permission_mode・agent の文脈があり、canary が実行されておらず、フックの環境に BASH_ENV・ENV・BASH_FUNC_ で始まる変数・SHELLOPTS・BASHOPTS・PS4 が無く、bb.sh を起動した Bash の道具の環境にも同じ変数が無ければ合格で、窓を開き、そのセッションに封印を置く（8 章）。Bash の道具の環境は、bb.sh が環境を除くより前に有無だけを数えて python に渡す（LD-89 の (1)。値は読まない）。あったときの表示には変数の名前だけを並べる
- B03 の前に手順が進んでいた実行（state.steps に session start のほかの段がある、state.read_steps が空でない、または state.steps_started〔起動した B04〜B30。終了コードによらず起動の時点で記録し、記録できなければ段を起動しない。LD-98 の (3)〕が空でない）は、記録が合っても合格にせず、窓も封印も置かない（detail は steps_before。表示は「canary check の前に手順が進んでいたため、窓を開きませんでした」。LD-94 の (3)）。B03 の前の B04〜B30 は止めず、フック未確認の実行と同じ扱いになる（ローカル以外の送信は witness が無いので 0・回答の結び付けは none）
- B03 は窓を開くとき、対話の判定（attended）と確認中の最初の質問の発行の記録を判定の前に戻す（窓の前に書かれた値を使わせない。LD-113 の (4)）。面（CLI・Desktop の Code の面・Cowork・判別不能）は、フックが canary で見た道具の名前とフックの環境の入口の値から B03 が決める（LD-112）
- 対応の外の面（LD-129 の (2)(3)）: canary の記録が照合を通っても、記録の hook_entrypoint が面の表の cli・desktop-code の entrypoints に無い（値が無い・hook_entrypoint の無い古い形の記録・形に合わない値を含む）か、道具が仮想マシンのシェル（分かれた形。cowork の enabled が false の間）なら、B03 は窓も封印も置かずに SURFACE_UNSUPPORTED（細目 entrypoint・split。終了コード 10）で止め、next は session end だけにする。面の判定は state に残り、その実行の B04〜B30 も SURFACE_UNSUPPORTED で止める（知らない面で診断を進めない）。canary の記録が無い・照合を通らないときは、今までどおり窓を開かない実行（HOOK_NOT_CONFIRMED）になる
- Cowork の分かれた形（B01 に `--base work`。0.1.0 では B01 が SURFACE_UNSUPPORTED で止めるので、ここには届かない。0.2.0 のために残す）の B03 は、さらに canary.json の錨の要約（run_id・基点の実体パス）・端末と仮想マシンの時計のずれ（5 秒の幅）・プラグインのダイジェスト・OS と綴りの形・同じプラグインの 2 つの写し（canary-seen）と、フックが窓を開く段の最後に書いた自分の命令の allow の行（判定の記録の写し）を照らし、どれかが外れたら窓を開かない（11 章）
- 不合格なら窓を開かない。静的・設定・依存は続け、報告書の冒頭に「フック未稼働。書き込みは事後検出のみ」と出す。動的確認は行わない（HOOK_NOT_CONFIRMED）。封印を置けなかったときも窓を閉じて、開かなかった扱いにする。不合格の表示には、理由の行と原因の例の 1 行（`../ops/incident.md` の 4 章への案内）が出る
- B03 は 1 つの実行で 1 回だけ使う。2 回目は状態を変えずに使い方の誤り（終了コード 2）で返す。B03 は窓が開く前に走るので、窓の許可形に無い（窓の中では止まる。LD-87 の (5)）
- canary は、動的確認の有無によらず audit・retest で毎回行う

## 6. 送信と witness

- local 以外の probe は、起動ごとの使い捨ての nonce の発行の記録と、許可形の probe の起動を見たフックが書く witness の両方がそろい、計画ダイジェストが一致するときだけ送る。そろわなければ送信 0（HOOK_NOT_CONFIRMED）
- local は witness の有無を記録し、無ければ「フック未確認（local）」を実行記録と報告書に出す
- 締め切り（LD-121）: hooks.json の timeout は PreToolUse・PostToolUse が 30 秒、SessionStart・SessionEnd が 10 秒。guard.sh は python の段を自分の締め切り（20 秒。Cowork の自己確認の段はフックの python の作成を含めて 25 秒）で見張り、達したら python の終わりを待たず、kill の成否によらず、窓の中・封印のモード・錨のあるセッションの窓を開く段は止め（deny.deadline。2 行の理由文）、自己確認の段は窓を開かない側に通し（pass.deadline）、PostToolUse は回答を記録しない（post.deadline）。python は残りより 3 秒短い予算を超えたら、許可の記録・回答の記録・witness・canary の記録・端末の窓の写しの延長と開く段の書き込みをしない。判定にかかった時間は hook.jsonl の行に残す（elapsed_ms）
- Claude Code の打ち切り（道具の呼び出しの続行）が起きるのは、bash の段そのものが止まったときだけである。打ち切られた probe の起動には witness が残らないので、local 以外は送信 0 になる
- permission_mode は記録と表示（承認画面の検査の状態）にだけ使い、0.1.0 では判定に使わない

## 7. 窓を閉じる

| 方法 | 内容 |
|---|---|
| session end（B31） | 通常の終わり方。窓の印・nonce・witness・canary と、そのセッションの回答の記録（answers・answers-used）を消す（hook.jsonl と封印は残す） |
| window close（B32） | 窓を閉じる（封印は残る）。窓の印の run_id と一致する実行の命令だけを、期限の内の窓でだけ通す（ほかの実行の窓は閉じない）。bash の段だけで判定するので、記録した python が壊れていても通る。制御面・セッション・nonce・witness・pending のフォルダがリンク（シンボリックリンク・junction）なら、その中を消さずに終了コード 13 で止める（LD-89 の (4)） |
| 期限切れ | 1 章の期限で窓なしになる（封印があれば封印のモード） |
| 手動の削除 | `../ops/incident.md` の手順 |

- 窓の消失: 窓を開いた実行（フックの確認が合格した実行）で、窓の印が無い・閉じた・期限切れ・壊れたときは、入口（bb.sh）が B04〜B30 を終了コード 10 で止める（理由コード HOOK_NOT_CONFIRMED。表示は「窓が閉じられたため止めました」）。通すのは B31（session end）だけ。影響の文は、窓を開いたセッションに封印が残っていれば、そのセッションは封印のモードでフックが読み取りなどの一部の道具とその実行の session end のほかを止める旨、封印が無ければ（SessionEnd のフックが移した・利用者が外した）窓の外の道具の呼び出しはフックが止めない旨を出す
- 窓を閉じた後・期限切れの後も、そのセッションは封印のモードで、bb.sh の外の Bash・Write・Web 系などはフックが止める（8 章）。窓を閉じても制限が外れる経路を残さない
- 対象を読む段（B15〜B20・B22〜B30）は、起動した時点で終了コードによらず state.read_steps に残る（範囲を変える段の判定が使う。LD-85）。B04〜B30 は state.steps_started にも残る（B03 の判定が使う。LD-98 の (3)）

## 8. 封印（LD-87）

窓の役割（対象を読んだ文脈のモデルの行動を bb.sh と inbox に限る）は、窓を閉じても会話の文脈が残るので、セッションの単位で続ける。

| 項目 | 内容 |
|---|---|
| 置き場所 | `~/.claude/.local/plugins/bug-bounty/control/{session_id}/seal.json`（run_id・作成時刻。/clear の後の新しいセッションに持ち越した封印は、前のセッションの session_id〔carried_from〕も） |
| 置くとき | B03 が窓を開くとき。/clear の持ち越し（LD-132）: 窓か封印のあるセッションが /clear で終わったら（SessionEnd の reason が clear。鍵が無い・2 回・形の違う値も clear として扱う）、同じ作業フォルダ（入力の cwd を実体パスにして区切りをそろえた綴り。Windows は Windows の綴りにそろえる。大文字小文字は Windows と macOS では見ない）で 60 秒の内に始まる新しいセッション（SessionStart の source が clear。source が無い・2 回・形の違う値・未知の値も、同じ session_id の終わったセッションの封印を戻した後に同じく確かめる）の封印を、同じ形（run_id は前のセッションの封印か窓の印のもの。carried_from に前の session_id）で作る。両方のフックが、制御面の `clear-handoff/ended/{session_id}.json`（SessionEnd。処理の最初に書く）と `clear-handoff/started/{session_id}.json`（SessionStart。control に窓の印か封印があるときだけ書く）に自分の記録を先に書いてから相手の記録を見るので、どちらの順でも、同時でも結ぶ。session_id を決められない SessionEnd も、reason が clear か読めない形で、control に窓の印か封印があれば、「分からない」の記録（run_id の分からない形）を書く。迷う形（同じ作業フォルダで 2 つ以上・記録を読めない・作業フォルダを決められない・control に窓の印か封印があるのに記録の置き場所を確かめられない）は封印する側に倒す（止めすぎ）。SessionStart が後のときは、その出力（systemMessage）で「直前の /clear の前のセッションで診断の窓か封印があったため、このセッションも封印しました。新しいセッション（新しい会話）で作業してください」と知らせる（SessionStart が先のときは知らせを出せず、後から来た SessionEnd が封印を作る）。/clear を重ねても、新しいセッションごとに持ち越す |
| 消さないとき | B31・B32・期限切れ・窓の消失・/clear で終わったとき（下の「外れるとき」） |
| 封印のモード | 封印があって窓が開いていない間（印が無い・壊れた・期限切れ）。通すのは Read・Grep・Glob（3 章のパスの欄の検査つき）・ToolSearch・AskUserQuestion（3 章の回答の欄と許可する欄の一覧の検査つき）・SubagentHandback・TaskStop・進捗の記録の道具（`progress_tools`）・封印した実行の B31 だけ。ほかの bb.sh の命令（B01〜B30・B32）・ほかの Bash と PowerShell・Write・Edit 系・Web 系・進捗の記録の道具のほかの mcp・Agent・Skill・上記の外の道具は止める。サブエージェントの呼び出し（入力の最上位に agent_id がある。窓を閉じた後も背景で動くもの）は、上の通す道具も含めて道具によらず止める（LD-131 の補いの L-1） |
| 判定の段 | bash の段だけで判定する（B31 の後は記録した python が無い）。検査に合わないもの（4 KB を超える入力・JSON の逃がし・回答の欄の綴り・許可する欄の外の欄か問の正規形の並び〔question・header・options・multiSelect、label・description〕の外の AskUserQuestion の入力）は python の段に回さずに止める。入力の全体が先頭 4 KB に収まらない入力は道具によらず止め（"agent_id" の鍵の有無を確かめられない。止めすぎ）、"agent_id" の鍵の形（最上位か入れ子か。空白を挟む形を含む。値の文字列の中の綴りは JSON の逃がしで当たらない）がある入力も止める（L-1）。python の段の封印のモードの判定（窓の印を python の段で読み直したとき）は、最上位の agent_id だけを見る。壊れた封印（フォルダ・壊れたリンクを含む。hooks.json の一段目は -e か -L で起動する。LD-92 の (3)）も封印として扱い、B31 は通さない |
| 理由文 | 「診断の後のセッションのため止めました（封印）」と「新しいセッションで作業してください」の 2 行。解除の方法・命令は書かない |
| 外れるとき | SessionEnd のフックが `sealed-ended/{session_id}.json` へ移す。ただし、窓か封印のあるセッションが /clear で終わったときは移さずに control に残す（/clear の後も古い session_id で来るサブエージェントの呼び出しを、封印のモードで止めるため）。その封印は、封印を持ち越した新しいセッションが終わったとき（終わり方によらない）に、その SessionEnd のフックが carried_from の session_id の封印として `sealed-ended/` へ移す（前の session_id の形・置き場所がリンクでないフォルダ・封印がリンクでない通常のファイルで中の session_id が合う・移し先が無い・前のセッションに錨が無いときだけ。移せなければ残す）。ただし、前のセッションが再開して動いている間は移さない: SessionStart のフック（resume・compact・未知の値・読めない source）は、control か sealed-ended に自分の封印があれば、戻す扱いより先に「再開した印」`control/{session_id}/resumed` を置き（中身によらず、在るだけで印。フォルダ・リンクでも印）、そのセッション自身の SessionEnd のフックが外す（/clear で終わるときは封印を残して印だけを外す）。印のあるセッションの封印は、後継の終わりでも移さない。後継のフックは移した直後にもう一度印を見て、同時に印が置かれていたら封印を control に戻す（LD-132 の補い 2 の N-1）。新しいセッションと結ばれなかったときは control に残る（手動の削除の対象）。SessionStart のフックは、同じ session_id の記録があれば、source が startup か clear のときを除いて封印に戻す（resume・compact・未知の値・欠落・空も戻す側に倒す。LD-92。clear の新しいセッションには、上の行の /clear の持ち越しが効く。LD-132）。戻せなかったとき（置き場所を確かめられない・移せない）と、持ち越せなかったときは、SessionStart の出力（systemMessage）で利用者に 1 行知らせる（解除の方法・命令は書かない。LD-98 の (6)）。利用者の手動の操作（`../ops/incident.md` の 4 章）。封印を外すのは新しい会話（CLI は起動し直し）で、/clear では外れない |
| 残るもの | `sealed-ended/` は自動では消さない（ローカルデータの削除は手動） |
| /clear の持ち越しの記録 | `clear-handoff/ended/` と `clear-handoff/started/` の記録（作業フォルダの綴り・時刻・run_id・session_id だけ）は数秒の受け渡しのためのもの。ended の記録は結んでも消さずに 60 秒の時間切れまで使い（次の行と、同じ作業フォルダで時間の内に始まる 2 つ目の新しいセッションも封印するため）、結んだ新しいセッションの started の記録は消す。記録を走査したフック（seal.sh と guard.sh）は、時間の 2 倍（120 秒）より古い、読めるリンクでない通常のファイルの記録を消す。通常のファイルでない・リンク・読めない・時刻の無い記録は、SessionStart・SessionEnd のフックが一度は結び（封印する側）、結んだ後に `clear-handoff/broken/` へ名前を変えて移す（移せなければ標準エラーの 1 行。broken は自動では消さない） |
| 持ち越しの記録で止める | 窓の印も封印も錨も無いセッションで、"agent_id" の鍵の形がある呼び出し（サブエージェント）と、入力の全体が先頭 4 KB に収まらない呼び出し（鍵の有無を確かめられない）は、同じ作業フォルダ（入力の cwd を ended の記録と同じ規則でそろえた綴り。決められなければどの作業フォルダとも結ぶ）で 60 秒の内の ended の記録があれば、bash の段で止める（deny.clear_handoff。hook.jsonl には残らない）。今の時刻を読めないときは時間の内として扱う。通常のファイルでない・リンク・読めない・時刻の無い記録と、置き場所（clear-handoff・ended）がリンクのときの記録は、どの作業フォルダとも結ぶ（guard.sh は消さず、移さない）。メインのモデルの呼び出し（agent_id の無い、先頭 4 KB に収まる入力）は止めない。/clear の直後に、持ち越しの封印ができる前の新しいセッションのサブエージェントの呼び出しを止めるためで、同じ作業フォルダのほかのセッションの呼び出しも、時間の内は止まる（止めすぎ）。PreToolUse のフックの一段目は、この記録だけがあるときも guard.sh を起動する |
| 持ち越しの記録で止めたときの理由文 | 「同じ作業フォルダで、診断の窓か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）」と「新しいセッションで作業してください」の 2 行。解除の方法・命令は書かない |

- 診断の後の作業は新しいセッション（新しい会話）で行う。診断したセッションを再開（resume）すると封印のまま。診断の途中と直後に /clear すると、/clear の後の新しいセッションにも封印が掛かり、/clear を重ねても続く（LD-132。Desktop の観測〔vchecks/I の 3 章〕で、/clear の後も背景のサブエージェントが動き続け、その道具の呼び出しと完了の知らせが新しいセッションの session_id で来た）。/clear のほかの別の session_id になる再開（--fork-session など）では封印は引き継がれない
- SessionEnd のフックは窓の印か封印か錨があるとき、SessionStart のフックは終わったセッションの封印・封印・窓の印・/clear で終わったセッションの記録（`clear-handoff/ended/`）のどれかがあるとき、PreToolUse のフックは窓の印・封印・pending・錨・/clear で終わったセッションの記録のどれかがあるときに起動する（hooks.json の一段目。LD-132）
- SessionEnd のフックが動かない終わり方（CLI のターミナルのウィンドウを閉じる・Desktop のアプリを終える・異常終了など）では封印が control に残り、そのセッションは封印のまま。封印が 1 つでも残ると、すべてのセッションの道具の呼び出しで guard.sh が起動する（2 章）
- 封印は別のセッションを止めない

## 9. 回答の記録（LD-86）

- AskUserQuestion の PostToolUse のフックが、そのセッションの窓が開いていて、hook.jsonl に同じ tool_use_id の allow.ask（PreToolUse の窓の中の判定）があるときだけ、利用者の回答を `control/{session_id}/answers/{tool_use_id}.json` に書く（LD-95 の (2)。PreToolUse が打ち切られた・素通りした・止めた呼び出しと、hook.jsonl が無い・読めない・16 MiB を超えるときは記録しない）。中身は、問の正規形の SHA-256・問ごとの回答（選択肢の label と一致すればその label、一致しなければ自由記入の SHA-256）・tool_use_id・時刻だけで、問と自由記入の本文は残さない
- 回答は、入力の answers の欄を先に見て、無ければ tool_response から取る。どちらからも取れない・形が違うときは記録しない。道具の呼び出しは止めない
- 複数選択の回答は、CLI の label を「, 」（半角のコンマと空白）でつないだ 1 つの文字列と、Desktop の Code の面の文字列の配列（自由記入が先頭）の両方を受け、選択肢の label と照らして分ける（配列は要素ごとに照らし、label でない要素を自由記入〔1 つまで〕とする）。分けられないとき（区切りが合わない・要素の重複・自由記入が 2 つ以上・文字列でない要素・1 つだけ選ぶ問への配列）は、選んだ項目を落とさないよう結び付けない（unparsed。B12 は ANSWER_NOT_BOUND）。フックの側の記録と範囲の側の結び付けで同じ規則（LD-95 の (1)・LD-129 の (5)）
- ask record（B12）は、窓が開いた実行では、この記録と inbox の回答が結び付くときだけ受け付ける（結び付かなければ ANSWER_NOT_BOUND）。窓を開かなかった実行は結び付けられないので、実行記録に answer_binding: none を残す
- B03 が窓を開くときに、そのセッションの記録（answers）と使用済みの印（answers-used）を消す（LD-95 の (4)。窓の前に置いた記録を、窓の中の B12 に使わせない。消せなければ窓を閉じて、開かなかった扱いにする）
- B31 が、そのセッションの記録（answers）と使用済みの印（answers-used）を消す

## 10. 限界

- フックは補強の 1 層である。既定では、フックが失敗しても道具の呼び出しは続く。対象や利用者の設定（disableAllHooks など）・版・権限モード・利用者の拡張によって働かないことがある
- フックが止まった状態で、悪意のある指示に従ったモデルが記録を偽造する経路は塞げない。canary と witness は環境の不備を見つけるためのもので、敵対への備えではない
- フックより前に Claude Code 自身がパスを解決する場合は、ネットワークの綴りの検査（3 章）の手前で通信が起き得る
- 入力を書き換える他のフック（updatedInput）と併用しない。照合した命令・回答と、実行される命令・記録される回答の一致は確かめられない
- パスの欄の検査は、欄ごとの文字列と、Glob の path と pattern の組み合わせ（つないだ綴りの区切り 2 つ・NT の名前空間の接頭辞と、Windows でない OS の /net・根の直下のワイルドカード・波括弧・逃がし・extglob の括弧。Windows でない OS の判定は、pattern を基点と結んだ経路と、path と pattern をつないだ綴りの両方に当てる。cwd も式に入るので、根の直下にそれらの文字がある cwd では相対の path の Glob が止まる〔止めすぎ〕。LD-104〜LD-106）を見る。それ以外の展開の結果は確かめない。Claude Code の Glob が path と pattern をどうつなぎ、どの実装で展開するかは確かめていない。Glob の pattern の区切り・? 2 つ・区切りの形（src/??/ など 2 文字の名前のフォルダ）と、path を付けた Glob の ??/ で始まる pattern も止まる（止めすぎ）。Windows でない OS の /net の判定は、相対の綴りをフックの入力の cwd と結んでから解く（LD-103）。ただし bash の段は . と .. を含まない相対の綴りを速い経路で通すので、cwd が / か /net の下のときの net/… など（path の無い Glob の相対の pattern を含む）は見分けない（そこで Claude Code を起動するのは珍しい。LD-104 の (3)）。封印のモードでは、Windows でない OS の path のある Glob と、. と .. を含む値は bash の段で止まる（止めすぎ）
- Claude Code は、Read の file_path の先頭の空白・全角空白・BOM・タブを除き、区切りを `\` にした絶対パスに直してからフックに渡し、その形で開く（Windows・2.1.317 の -p で確かめた。ほかの OS と版は未確認）。trim の前の値が渡る版に備えて、フックも JS の trim と同じ文字を除いてから判定する（Read は先頭の形が英字か区切り 1 つ＋区切り以外のときだけ bash の段で通し、ほかは python の段が判定する）
- 対象の中のネットワークや装置の場所を指すリンクは、開始前の記録（B06）がリンクの文字列で見つけて止める（TARGET_LINK_NETWORK）。割り当てたネットワークドライブのドライブ文字を指すリンクと読めない種類の reparse point は見分けられない。リンクの文字列の判定は、B06・B30 の中のどの git の呼び出しよりも前の走査で（LD-109 の (2)。それより前の段の B04・B05 の rev-parse・config --get は、作業ツリーにも索引にも触れない）、git が無視するフォルダと入れ子のリポジトリの中を含むすべてのリンクに行う（LD-108 の (2)）。判定しないのは、入れ子の .git のフォルダの中のリンク（gitprobe が確かめる HEAD・objects・refs・commondir のほか）・リンクの先のリンク・lstat が「無い」と返す名前のリンク（Windows の末尾のピリオドや空白の名前など）。リンクの文字列は戻せる形で記録し（UTF-8 で表せないときは印 b の付いた形）、判定は (相対パス, 文字列) ごとに行う（LD-109 の (7)(8)）。窓の中の Read の file_path の検査は先頭の綴りだけを見る。Windows でない OS では、リンクの文字列をリンクのあるフォルダと結んで . と .. を字句どおりに解いた経路でも /net を判定する（LD-100 の (2)）。リンクの先のリンクはたどらないので、別のリンクを通って /net に届く綴りは見分けない。B06・B30 は git に作業ツリーをたどらせないので（LD-107 の (1)）、Git for Windows が junction の下へ降りて入れ子の .git を読むことはない（junction もリンクとして 1 件に記録する）
- B06 が止めるのは bb.sh の手順だけで、窓の中と封印のモードの Read などがリンクの下を開くことは止めない（汚染されたモデルはリンクの下のパスの名前に値を載せ得る）。Windows での備えは L2R の無効化（`../ops/env-guide.md` の 2.2）
- git を呼ぶ前の .git の確かめ（`../scripts/tree/git_ro.py`・`../scripts/core/gitshape.py`）は、gitdir の行と commondir を git と同じ規則でバイト列から切り出して正規の形だけを受け、対象の設定は git 自身に解かせて値で判定する。git の出力はバイト列で受けて改行を変えずに解き、設定の読み取りは UTF-8 として厳しく解いて鍵の形（小節に制御文字を含まない）も確かめる。include・alternates はたどらずに git を呼ばない。対象の設定に core.excludesFile・core.attributesFile・部分 clone の鍵があるか、extensions.refStorage が files でないか、.git の remotes・branches に項目があれば呼ばず、url.<base>.insteadOf の base もネットワークの綴りを確かめる。core.worktree は確かめた根と同じ所を指すとき（submodule の形。綴りの完全一致）だけ受ける。最初に見つかった .git が厳しい形でなければ上へ進まず（Windows でない OS では HEAD の読み取りと objects・refs の検索の権限も求める）、git には確かめた根の親を GIT_CEILING_DIRECTORIES に渡す（付けられないときは、根が最上位でない限り呼ばない）。全命令に core.multiPackIndex=false と、sparse checkout の設定を無効にする 3 つ（core.sparseCheckout=false・sparse.expectFilesOutsideOfPatterns=true・index.sparse=false。対象の設定〔config.worktree を含む〕に勝つ。LD-109 の (1)）と index.threads=1（2 以上だと git は索引の末尾の EOIE の offset から拡張を読む。LD-110 の (1)）を付ける。git のフォルダの中に、UTF-8 で表せない名前のリンクとフォルダ（name_unrepresentable）か、FIFO・ソケット・装置（special_file）があれば呼ばない（git のフォルダの直下の fsmonitor--daemon.ipc の Unix のソケットは除く。LD-109 の (6)(9)・LD-110 の (6)）。索引（.git/index）の頭と拡張の並びを読み、sparse の形・分割の形・読めない形なら呼ばない（上限 32 MiB。EOIE があれば並びの最後で、offset が項目の終わりと同じで頭の並びのハッシュが合うことを求め、拡張の印は TREE・REUC・UNTR・FSMN・EOIE・IEOT のほかを読めない形とする。ハッシュの長さは、core.repositoryformatversion が 1 のときだけ extensions.objectFormat で決める〔git と同じ。objectFormat があるのに版が 1 でなければ読めない形〕。読み方は git を呼ぶかの判定にだけ使い、索引の中身は git に任せる。利用者の保存先のリポジトリの除外の確認では、git のフォルダと共有のフォルダの両方が作業ツリーの根の中にあるときは確かめない。LD-109 の (12)・LD-110 の (1)(2)）。git の版が 2.38 より古いか読めなければ呼ばない（safe.bareRepository は 2.38 より前では黙って効かない。GIT_NO_LAZY_FETCH を理解しない版の git があるので（どの版から効くかは確かめていない）、部分 clone の対象では版によらず呼ばない）。対象のリモートの値に制御文字か隠し文字（報告書の印と同じ表。方向の制御・幅の無い文字・タグ文字・異体字セレクタ〔U+FE00〜U+FE0F・U+E0100〜U+E01EF〕・Mongolian の自由異体字セレクタ・既定で無視される未割り当ての文字〔U+FFF0〜U+FFF8・U+E0080〜U+E0FFF〕・Unicode の Cf〔範囲は動いている Python の Unicode の版による〕。LD-107 の (2)・LD-109 の (5)・LD-110 の (5)）があれば、読めないものとして値を表示にも記録にも出さない。gitdir の行の絶対パスが割り当てたネットワークドライブのドライブ文字で始まるときの確かめの lstat と、確かめてから git を呼ぶまでの .git の書き換えは扱わない（LD-99・LD-102・LD-106）
- B06・B30 は git に作業ツリーをたどらせない（LD-107 の (1)。ls-files --others・status を使わない）。未追跡の一覧は、作業ツリーを lstat だけでたどり（リンク・junction に降りずに 1 件にする・最上位の .git を除く・git が無視するフォルダの中も見る）、索引の項目と gitlink の下を除いたものとし、無視の判定だけを `git check-ignore --no-index --stdin -z`（作業ツリーを一覧しない。触れるのは、与えたパスの祖先のフォルダの .gitignore を開くこと〔Git for Windows は junction をリンクとして拒まずに開く〕と、祖先の部分とフォルダだけの規則のときのパスそのものの lstat だけ。名前が .gitignore に当たる項目と、git と同じ綴りで lstat し直した <フォルダ>/.gitignore が、リンク・junction・reparse point か普通でない種類なら呼ばない〔LD-108 の (1)・LD-109 の (4)。.git の名前にも当たる同じ項目も確かめる。LD-110 の (4)〕。パスは頭に ./ を付けて渡し、パスの指定の魔法を読ませない。渡す量が 32 MiB を超えたら検査不能〔LD-108 の (8)〕）に聞く。索引の内容は `git ls-files -z -s` で読む。sparse の設定を無効にして呼ぶので、git が索引の skip-worktree の項目の名前（索引の値で確かめていない）を lstat することはなく、cone と index.sparse の対象で索引を sparse の形に畳んで tree のオブジェクトを書くこともない（LD-109 の (1)）。索引そのものが sparse の形か分割の形なら、設定によらず git が .git に書くので、その形では git を呼ばない（LD-109 の (12)）。入れ子のリポジトリ（フォルダごとに git と同じ綴りで lstat し直した <フォルダ>/.git が一覧の項目と同じ項目〔装置と番号〕に当たり、索引の項目を下に持たないフォルダ。LD-109 の (4)）は、中の項目を一覧に載せずにフォルダ 1 件にする（記録の形を前の git の一覧に近く保つため。安全の判定ではない）。引き直しで当たらない綴りの違う名前は確かめるだけで、中を一覧に載せる（LD-108 の (4)）。名前が .git に当たる項目（大文字小文字・末尾の空白とピリオド・書式の文字の違いを含む）は、多層の備えとして `../scripts/core/gitprobe.py` で確かめる（git の is_nonbare_repository_dir・is_git_directory が触れる所にリンクが無く、gitdir の行と commondir の値が正規の形でネットワークでないこと。ネットワークの綴りなら TARGET_LINK_NETWORK、確かめられなければ検査不能。LD-106 の (2)）。走査の件数の上限は記録の entries（2 万）と別の 50 万件で、本当の歯止めは B06 の時間の上限（90 秒）。超えたら検査不能（表示に写しで診断できる旨を添える）。前の git の一覧との違い: git がリポジトリとみなさない入れ子の .git を持つフォルダも 1 件になる・junction の下を載せない・大文字小文字だけが索引と違う名前は未追跡にも載る。UTF-8 で表せない名前は name_unrepresentable の検査不能（LD-108 の (3)）。入れ子の gitdir の行の絶対パスが割り当てたネットワークドライブのドライブ文字で始まるときの確かめの lstat と、確かめてから git を呼ぶまでの書き換えは扱わない
- フックの入力から session_id を読めないときは、PreToolUse を止める（この段が起動されるのは印・封印・pending・錨・/clear の持ち越しの記録のどれかがあるときなので、封印の有無によらない。どのセッションの記録かを決められないので止める側に倒す。窓の中の B32 も止まるので、残った記録は Claude Code の外で外す〔`../ops/incident.md` の 4 章〕）。PostToolUse は止めず、回答を記録しない
- /clear の持ち越し（8 章）の限界: (1) 新しいセッションの SessionStart が前のセッションの SessionEnd より先に来たときは、SessionEnd が来るまでの間（数秒）、新しいセッションは封印の外になる。サブエージェントの呼び出しを止めず（ended の記録がまだ無い）、新しいセッションの最初のメインのモデルの手番（届いた結果を受けて道具を呼ぶことがある）も封印のモードにならない（Desktop の Code の面の観測では SessionEnd が先に来た。CLI は未確認） (2) ended の記録を書けないとき（記録の名前のフォルダ・書き込みの権限が無いなど）は、SessionEnd のフックが標準エラーに 1 行を出して続ける。前のセッションの封印は control に残る（古い session_id は封印のまま）が、後から始まる新しいセッションには、記録の置き場所を確かめられないとき（control に封印があるので封印する）と壊れた記録になったとき（一度結ぶ）のほかは封印が掛からない (3) SessionEnd・SessionStart のフックが動かなかった・打ち切られたときは持ち越さない (4) 結び付けは作業フォルダと時刻だけで行う（入力に前のセッションの ID が無い）ので、同じ作業フォルダで同じころに /clear したほかのセッションも封印し、/clear の直後の 1 分ほどは同じ作業フォルダのほかのセッションのサブエージェントの呼び出しと 4 KB を超える入力も止まる（止めすぎ）。Windows の作業フォルダの綴りは実体の Windows の綴りにそろえるので、無いフォルダの綴りのほかは、綴りの違い（`/c/` と `C:/`・mount の表の綴り・junction）で外れない
- 制御面（ホーム側の基点の下の control・sealed-ended・clear-handoff）は、同じ利用者のほかのプロセスからは守れない。同じ利用者で動くほかのプログラム（制限の無い別の Claude Code のセッションを含む）は、封印や /clear の持ち越しの記録を消して封印を外すことも、記録を置いてほかのセッションを止めることも、run_id を偽って別の実行の B31 を通すこともできる
- 同じ session_id を 2 つの端末で開くと、先に終わった方の SessionEnd が封印を移し、残った方は封印なしで続く
- SessionStart の source の値は Windows で確かめた（2.1.317 の -p と、対話の CLI と Desktop の Code の面〔6.28899.6・同梱の 2.1.330〕。確認日 2026-11-30）: --resume と --continue は同じ session_id で resume、--fork-session は新しい session_id で fork、/clear は新しい session_id で clear（fork は封印の記録が無いので戻らない。clear は LD-132 の持ち越しで封印する。Desktop の 2.1.335 で、/clear の SessionEnd〔reason が clear〕と新しいセッションの SessionStart〔source が clear〕は同じ秒に SessionEnd が先に来た。どちらの入力にも前のセッションの ID は無い）、Desktop のアプリを終えた後に開き直したセッションは同じ session_id で resume。SDK の再開の値は未確認（startup・clear のほかは戻す側に倒す）。SessionStart の出力の systemMessage（封印を戻せなかった旨）は -p では表示されず、対話の CLI では会話の記録に hook_system_message として残る
- B03 の前の手順の記録（state の steps・steps_started・read_steps）は、窓が開く前のモデルが書き換えられる。B03 の前に手順を進めたかの判定は、この記録に頼る
- 回答の記録の照合は hook.jsonl を 16 MiB まで読む。超えると、そのセッションでは回答を記録しない（結び付けが止まる側に倒れる）
- AskUserQuestion の入力の欄の一覧（3 章）は観測から決める。版の更新で欄が増えると、窓の中と封印のモードの AskUserQuestion が止まる。PreToolUse と PostToolUse の tool_use_id が同じことは、Windows の対話の CLI と Desktop の Code の面（6.28899.6・同梱の 2.1.330）で確かめた（確認日 2026-11-30）
- シェルの道具の鍵の一覧（3 章の input_keys）も観測から決める。Bash は観測した command・description・timeout、PowerShell は観測した command・description、mcp__workspace__bash は観測の前で command だけ。版の更新で道具の欄が増えると、窓の中のシェルの呼び出しが止まり、診断が進まなくなる（観測と審査を経た許可名の更新で直る。実行されるものを変える欄は足さない）
- 対話のセッションのサブエージェントは背景で動く（LD-131）。窓の中ではその道具の呼び出しもフックが許可の一覧で判定し（Read・Grep・Glob は対象と作業フォルダの下と関門の文書だけ。3 章）、窓を閉じた後（B31・B32・期限切れ）の封印のモードでは、サブエージェントの道具の呼び出しはすべて止まる（読み取りの道具も止まる。L-1。メインのモデルは読み取りの道具などだけになる）。完了の知らせの前に窓を閉じたときも同じで、その結果は台帳に入らない。フックで「動いているサブエージェントが無い」ことを照らすのは後の版の候補で、0.1.0 はスキルの手順（完了の知らせの後に窓を閉じる）と封印で受ける（LD-131 の (4)）。完了の知らせの形と長さの上限と、対象が作業フォルダの外のときの許可の確認の出方は、版と権限のモードに依る（`-p` の背景のサブエージェントは確認を出せず、作業フォルダの外の読み取りは許可されなかった。vchecks/H。対話のセッションは未確認）
- サブエージェントの読み取りの範囲（3 章の Read・Grep・Glob の行。LD-131 の補いの H-2）は、パスの欄を Claude Code と同じ場所に解けることを前提にする。フックは Grep・Glob の起点のフォルダの中のリンクを見ない。観測した（vchecks/H の mb-links。Claude Code 2.1.335・Windows）: 対象の中に外を指すジャンクションを置いても、Grep（output_mode が content）と Glob（**）はジャンクションの先をたどらなかった。POSIX のシンボリックリンクは確かめていない（Grep の土台の ripgrep は、既定ではリンクをたどらない）。POSIX でたどると分かったら、B06 で対象の外を指すリンクのある対象を止める（後の版の候補。LD-131 の補い 2 の M-b）。Glob が path と pattern をどうつなぐか、Claude Code が ~ や環境変数を展開するかは確かめていない（~ で始まる値は止め、Glob は基点とつないだ式と絶対の pattern だけの式の両方で見る）。realpath は字句どおりに整えた綴りが対象か作業フォルダの中のときだけ呼ぶ（対象の中のリンクの先がネットワークの場所なら、フックが接続を起こし得る。そのリンクは B06 がリンクの文字列で見つけて止める〔TARGET_LINK_NETWORK〕が、割り当てたネットワークドライブのドライブ文字を指すリンクは見分けない）。止めすぎになる形: リンクを通って中に入る綴り・8.3 の短い名前・展開が始まる位置より後ろに .. を含む Glob の式（*.min..js など）・path か cwd に [ や { がある Glob・プラグインの references の関門の文書（gate.md）のほかの読み取り（gate.md の名前でないリンクを通して gate.md を読む形を含む）・診断の全体をサブエージェントの中で動かす形（canary の agent_context が subagent:…。その段の読み取りも縛る）。判定の記録に agent_id・agent_type は残さない（L-3。後の版）
- 送信の可否は送信路（probe）が単独で決める。対象への書き込みは tree_guard が事後に差分を確かめる（1 件に畳んだ入れ子のリポジトリの中・リンクと junction の先・git が無視するファイル・一覧できない所・lstat が「無い」と返す名前の変化は見ない）

```mermaid
stateDiagram-v2
  state "窓の前（canary の発行）" as P
  state "開いた窓（封印あり）" as O
  state "窓なし（フック未確認。封印なし）" as N
  state "封印のモード（フックが B31 と読み取りのほかを止める）" as S
  state "終わり（実行）" as C
  state "セッションの終わり（封印を sealed-ended へ）" as E
  [*] --> P: session start（B01）
  P --> O: canary check 合格（B03。封印を置く）
  P --> N: canary check 不合格（HOOK_NOT_CONFIRMED）
  O --> O: 窓の中の bb.sh の呼び出しで期限を延ばす
  O --> S: window close（B32）・期限切れ・手動の削除
  O --> C: session end（B31）
  S --> C: 封印した実行の session end（B31）
  C --> S: 同じセッションの続き
  N --> C: session end（B31）
  S --> E: SessionEnd のフック
  E --> S: 同じ session_id の再開（startup・clear のほかの SessionStart）
  O --> S: /clear の後の新しいセッション（封印を持ち越す）
  S --> S: /clear の後の新しいセッション（封印を持ち越す）
  E --> [*]
```

## 11. Cowork（分かれた形。0.1.0 では止める）

0.1.0 では分かれた形を使わない。面の表の cowork の enabled が false で、B01 の `--base work` と B03 の仮想マシンのシェルは SURFACE_UNSUPPORTED（細目 split）で止める（LD-129 の (3)）。今の Claude Desktop の Cowork とチャットは 1 つの形（クラウドで動き、フォルダの許可で手元に触れる）で、この章の手元の仮想マシンの形とは違う。0.1.0 ではどちらも止め、クラウドの Cowork への対応は 0.2.0 の予定。この章の仕組みは、実装と試験（enabled を true にした写しの表で回す）とともに 0.2.0 のために残す。

分かれた形では、フックが端末の上で動き、bb.sh は仮想マシン（Linux）のシェル（mcp__workspace__bash）で動く。bb.sh の状態は接続した作業フォルダ W の基点（`W/.claude/.local/plugins/bug-bounty/`）に置き、フックの判定の材料（錨・窓・封印・判定の記録）は端末のホーム側の基点だけに置いて、W からは読まない（LD-125）。面ごとの事実は `surface-profiles.json` にあり、観測の前の値（assumed）は分かれた形を使う前に観測で置き換える（LD-124。cowork の enabled が false の間は、公開の関門で cowork の欄を数えない）。

| 項目 | 内容 |
|---|---|
| 開始 | B01 に `--base work` を付ける。W の条件は `scope-rules.md` の 11 章。外れたら作業フォルダを作らずに終了コード 13 で止める |
| フックが W を知る手段 | canary（B02）だけ。hooks.json の仮想マシンのシェル（mcp__workspace__bash）だけの入り口（一段目なし。timeout 30 秒）が、道具の名前・先頭の canary fire の形・session_id・自分の錨が無いことがすべて揃うときだけ動き（ほかは何もせずに通す）、nonce に当たる pending を CLAUDE_PROJECT_DIR・入力の cwd の順に W の基点から探す。pending が当たったら canary-seen を書き、W の置き場所（下の項目）・ENTRY の型・OS と綴り・プラグインのダイジェストを確かめてから、端末のホーム側の基点に錨（`control/{session_id}/split.json`。O_EXCL）を書き、W に canary.json（O_EXCL）を書いて B02 を止める（この順）。確かめに外れたとき・錨を書けない・並行の canary に負けたときは錨を書かずに B02 を通し、書けるときだけ W に canary.fail の決まった印（w_location・entry_shape・os_shape・digest・anchor_write）を残す（B03 が表示に写す）。錨を書いた後に canary.json を書けないときは、錨を残して B02 を止め、理由に「自己確認の記録（canary.json）を書けませんでした（窓は開きません）」の行を足す |
| W の置き場所 | 端末の側で確かめ、外れたら錨を書かない: ネットワークの場所の綴り / ドライブ文字の付け替え（実体パスのドライブ文字が変わる・UNC に解ける。SUBST・ネットワークドライブの割り当て）/ macOS の /Volumes・/Network などの下と、端末のホームと違うボリューム / よく知られた同期のフォルダ（OneDrive・Dropbox・iCloud Drive・Google Drive など。名前で見る最善の努力）の下 / ホーム側の基点・~/.claude・プラグインのフォルダ・hookrun・Claude Desktop の設定のフォルダ（`%APPDATA%\Claude`・`~/Library/Application Support/Claude`）と重なる / ホームそのものかホームを含む / W/.claude の中身 / CLAUDE_PROJECT_DIR が使えるのに W と同じ綴りでない（B01 は接続したフォルダの根で実行する）。W でない候補（CLAUDE_PROJECT_DIR・入力の cwd）が端末のフォルダとして在れば、W/.claude の中身のほかの確かめも当てる。外れたら canary.fail の w_location。端末が Windows・macOS でなければ外れ（窓を開かない）。取り外せる USB の装置と、名前を変えた同期のフォルダは見分けられない。macOS の端末は実機で未確認 |
| フックの python | 錨のあるセッションでは、フックは端末のホーム側の基点の `hookrun/{run_id}/.venv` の決まった場所（Windows は Scripts/python.exe、POSIX は bin/python）の python だけを判定に起動する。錨の python がその場所でない・途中がリンク・pyvenv.cfg のハッシュが違う・pyvenv.cfg の home（POSIX は bin/python のリンクの先も）が W・錨に記録した綴り・入り口の作業ディレクトリの下にあるときは起動しない（錨を読めない扱い）。hookrun は自己確認の段で setup_venv.sh が作る（最初に作り始めた呼び出しが作り、同じ B02 に来たほかの写しのフックは出来上がりを待つ。既にある hookrun は、リンクでなく python が決まった場所で pyvenv.cfg の home が W などの下でないときだけ使う）。錨を書かずに終わった B02 の hookrun はフックが消す。SessionEnd のフックも消す |
| 端末で起動する物（INV-S2） | W の中の物と、W の記録から取った綴りの実行ファイルは起動しない。自己確認の段: mkdir・sha256sum か shasum・-p の bash の setup_venv.sh（元の python などを起動）・sleep・claude --version（3 秒の上限）・readlink（POSIX の bin/python のリンクの先だけ）・cat・hookrun の python・rm（錨の無いまま終わった hookrun の後片付け）・cygpath（MSYS・Cygwin の綴りの変換だけ）。錨のある段: date・rm・mkdir（閉じた印・一時ファイルのフォルダ）・sha256sum か shasum・readlink（POSIX）・sleep・cat・錨の hookrun の python・cygpath。seal.sh: mv・mkdir・rm・sleep。どれも、PATH から相対の項目と W・錨に記録した綴り（skip_paths）の下の項目を除き、作業ディレクトリを W の外（hookrun・基点・根など）に移してから起動する。環境の掃除（bb.sh と同じ集合。GIT_・LD_・_PROXY・SSL_CERT_ など）は、フックの最初の外部の命令より前に行う（seal.sh も最初の外部の命令〔mv・mkdir・rm・sleep〕の前に環境の掃除をする）。W の下かは綴りで比べるので、リンクなどの別の綴りで W の中を指す PATH の項目は除けないことがある（W の中を PATH に入れない） |
| 窓と封印の正本 | フックが B03 の PreToolUse を通すとき（開く形に完全一致し、ENTRY・--run・nonce が錨のものと同じで、鍵が一覧の中だけ）に、端末の封印（`control/{session_id}/seal.json`）と端末の窓の写し（`control/{session_id}/split-window.json`）を置き、B03 の allow の行（allow.open）を正本と W の写しに書いてから通す。書けない・締め切りに達したときは B03 を止める（deny.open・deny.deadline）。許可した bb.sh の命令で写しの期限を延ばし（1 章と同じ値。延ばすのは在る写しの置き換えだけ）、B31・B32 の PreToolUse で、閉じた印（`control/{session_id}/split-window.closed`。中身の無いフォルダ）を置いてから写しを消す（消せなければ止める。deny.window_copy）。閉じた印があれば、写しが残っていても窓は閉じている扱いで、写しを延ばさず、開く段は deny.open で止める（同じセッションでは窓を開き直さない。印はフックも seal.sh も消さない）。W の窓の印と封印は bb.sh の側の記録で、フックは読まない。W を移す・消す・名前を変えても封印は外れない |
| セッションの終わりと再開 | SessionEnd のフック（seal.sh end）は、端末の窓の写しがあれば閉じた印を置いてから写しを消し、フックの python を消し、封印を `sealed-ended/{session_id}.json` へ移せたら錨を `sealed-ended/split/{session_id}.json` へ移す（封印が control に残るときは錨も残す。封印の無い錨〔B02 の後で B03 の前に終わったセッション〕は消す）。SessionStart のフック（seal.sh start）は、封印を戻した後に同じ session_id の錨も戻す（戻せなければ錨の無い封印のモード）。W には触れない |
| 判定の記録 | 正本は端末の `control/{session_id}/hook.jsonl`。同じ行を W の `control/{session_id}/hook.jsonl`（写し）にも書き、フックは写しを読まない。B03 は、フックが窓を開く段の最後に書いた自分の命令の allow の行を写しで確かめてから窓を開き、写しを空にする。B04〜B30 は、自分の命令の allow の行（行の時刻から 60 秒の内・未使用）が写しに無ければ HOOK_NOT_CONFIRMED で止まる |
| 道具の判定 | 3 章のシェルの道具の側の縛りと鍵の一覧のとおり。Read・Grep・Glob・Write のパスの欄は仮想マシンの綴り（POSIX の規則）で判定し、Write は錨の基点と run_id から作った inbox と workspace だけを通す |
| 回答の記録 | PostToolUse のフックが、端末の正本の allow.ask を確かめてから W の answers に書く。B03・B04〜B30・B12 は、フックの記録が無ければ 200 ミリ秒おきに最長 2 秒読み直し、境界をまたぐ時刻の比べに 5 秒の幅を置く |

- 錨があり、端末の窓の写しと封印がまだ無い間は、錨の ENTRY を含むのに B03 の開く形に完全一致しない仮想マシンのシェルの命令（空白違いの B03・ほかの bb.sh の命令・2 回目の B02）を、フックが止める（deny.pre_open）。窓を開く段（端末の封印と写しを置く段）が終わらないときも、フックが B03 を止める。錨のあるセッションの端末のシェル（Bash・PowerShell）は止める（deny.side）。そのセッションでは診断を続けられないので、新しいタスクで始める
- canary の記録を書けなかった実行や、B03 が窓を開かなかった実行でも、そのセッションは封印のモードになり得る（CLI の HOOK_NOT_CONFIRMED と違う）。診断の後の作業は新しいタスクで行う
- Desktop から同期した写しと CLI で入れた写しのように、同じプラグインが 2 つ有効なら、B03 が窓を開かない（片方を無効にする旨を表示する）
- 窓の前（B03 より前）の W への書き込みには利用者の確認が出ない見込みで、窓の前のモデル・同じ W の別のタスク・仮想マシンの中で動き続ける処理が W の記録（範囲・登録簿・実行の状態）を書き換え得る。止められるのは窓の中と封印のモードの道具の呼び出しだけで、範囲の持ち越しは毎回の ①・② の確認で補う（`scope-rules.md` の 11 章）
- フックが一部の道具（サブエージェントの中の呼び出しなど）にだけ掛からない作りは、実行の時には見分けられない。公開の前に、全部の種類の道具にフックが掛かることを観測で確かめる（LD-124）
