# リリースの前の確かめ（release-checks）

メンテナ向け。このプラグインの守りの一部は、Claude Code の振る舞い（フックの入力・/clear の形・道具の欄）に頼る。リリースの前と、4 章の記録の版より新しい Claude Code（Claude Desktop に同梱の版を含む）で動作を確かめるときに、この文書の項目を確かめる。利用者は行わなくてよい（利用者には確かめる手段が無い）。確かめた結果は、項目ごとに 4 章の記録（版・日付・結果か、行わなかった理由）に書き、利用者向けの文書（`limits.md`・`env-guide.md`・`incident.md` と、プラグインの利用者向けの案内）の確かめた版と確認日をそれに合わせる。

## 1. Claude Code の振る舞いの確かめ

| 項目 | 確かめること | 変わっていたときの影響 |
|---|---|---|
| Desktop の /clear の形 | 背景の作業（サブエージェント）が動いている間の /clear が、セッションの中の clear（前のセッションの SessionEnd の reason と、新しいセッションの SessionStart の source が clear）のままか | 新しいセッションを作る形（reason が other・source が startup）に変わると、前のセッションの封印が clear でない終わり方として外れ、古い session_id のサブエージェントの道具の呼び出しが封印の外になり得る |
| Desktop の新しいセッションを作る形の /clear | 背景の作業が動いていないときの /clear（新しいセッションを作る形）で、前の会話の文脈とサブエージェントの完了の知らせが、新しいセッションに来ないか | 来るなら、その形でも封印の外に前の会話の内容が届く |
| /clear の後のサブエージェントの呼び出しの session_id | CLI の対話と Desktop の Code の面で、/clear の後のサブエージェントの道具の呼び出しと完了の知らせが、新しいセッションの session_id で来るか | 前の session_id で来ると、持ち越した封印が掛からない |
| /clear の前と後の会話の記録のフォルダ | cd の後の /clear で、フックの入力の transcript_path（前のセッションの SessionEnd・新しいセッションの SessionStart・サブエージェントの呼び出し）が、`~/.claude/projects/` の下の同じフォルダを指すか | 別のフォルダになると、cd の後の /clear では封印が結び付かない |
| Desktop の同期の写し | Desktop にアップロードしたプラグインが `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になるか | 2 つの写しが有効だと、canary check が診断区間を始めずに続ける（「anaguma が 2 つ有効です」の表示。静的・設定・依存の診断は続き、検証環境への動的確認はしない）。振る舞いが変わったら、`env-guide.md` の 2.6 と、利用者向けの案内の Claude Desktop での入れ方を直す |
| 道具の欄と回答の形 | Bash・PowerShell・AskUserQuestion・Agent の入力の欄と、AskUserQuestion の回答の形（CLI は「, 」でつないだ文字列・Desktop の Code の面は並び）が、許可名（`../safety/window-allowlist.json`）と合うか | 欄が増えると診断区間の中の呼び出しが止まり、回答の形が変わると ANSWER_NOT_BOUND で止まる（どちらも止める側に倒れる） |
| フックの設定の読み込みと道具ごとの発火 | plugin.json の hooks が指す `adapters/claude-code.json` が読み込まれ、matcher を置かない PreToolUse の項目が、すべての道具の呼び出し（Read・Write・Edit・Bash・Agent・Skill・AskUserQuestion・ToolSearch・TaskStop・WebFetch・NotebookEdit・MCP の道具〔`mcp__*`〕・Desktop の Code の面の道具〔`mcp__ccd_turn__*`〕など）で起きるか（2 章の公開の前のスモークと同じ起動の形で、PreToolUse の hook_response のイベントを道具ごとに見る） | 起きない道具があると、その道具の呼び出しは診断区間の中でも封印の後も検査されない（canary〔B02〕は Bash の呼び出しだけなので気づけない） |
| command の `$BASH` | フックの command（`"$BASH" "${CLAUDE_PLUGIN_ROOT}/…/claude-<名前>.sh"`）の `$BASH` が、Claude Code が起こした bash 自身（Windows は Git Bash の bash）を指し、PATH によらずに入口のスクリプトが動くか。公開の前のスモークの hook_response の終了コードが 0（127 などでない）で、診断を始めると canary check の hook が confirmed になるかを見る。Windows では、Git Bash の端末・PowerShell から起動した CLI と、Desktop の Code の面のそれぞれで、WSL の bash.exe（`C:\Windows\System32\bash.exe`）がある機械と、Git の導入の PATH の既定（Git の cmd だけが PATH にある形）でも確かめる | Claude Code がフックに bash 以外のシェルを使う形に変わると、すべての呼び出しが止めないエラー（127 など）で素通りする（canary が止められず、B03 が診断区間を始めない。診断したセッションの再開では封印が戻らない）。command の形と `../scripts/hooks-contract.md` の「フックの入口のスクリプト」の節を見直す |
| 作業フォルダへの書き込みと権限モード | auto で作業フォルダ（`~/.claude/.local/plugins/anaguma/work/`）に書けるか。default・acceptEdits での止まり方 | 利用者向けの文書の権限モードの記述と、固定文 FT-S3（`../fixed-text/fixed-texts.json`）を直す |
| 残った封印の知らせの表示 | ほかのセッションの封印を残した状態で新しいセッションを始め、起動の知らせ（SessionStart の startup の systemMessage）が CLI の対話と Desktop の Code の面で利用者に見えるか（`-p` では表示されない）。診断の開始（session start）の表示に、残った封印の件数と外し方の案内が出るか | 見えない面では、利用者は診断の開始の表示と `incident.md` の 4 章の 6 の確かめ方で気づく。`limits.md`・`incident.md`・`../safety/window.md` と利用者向けの案内の記述を観測に合わせる |
| release の端末の判定 | Claude Code の外の端末（Windows は Git Bash の端末と、Windows Terminal で開いた Git Bash。WSL の端末）で、`bash -p '<seal.sh の場所>' release` が確かめの入力を受け付けるか。Claude Code の中（「!」）とパイプでは受け付けず、一覧を出さずに件数と案内だけを出すか | 受け付けない端末があれば、`incident.md` の 4 章と利用者向けの案内を直す |

振る舞いが変わっていて、プラグインを直すまでに時間がかかるときは、その版での注意を `limits.md` と利用者向けの案内に書く。

## 2. 公開の関門

- 手元の CI: このプラグインの CI は GitHub Actions に登録せず、公開するコミットで、メンテナが手元で回す。プラグインのルート（リポジトリの `plugins/anaguma`）で、1 と 2 は Windows（Git Bash の端末）と Linux（WSL などの bash）の両方で、3 はどちらか一方で行う。WSL では、プラグインを Linux の側（例: /tmp）へ権限を写さずに写し（`cp -r --no-preserve=mode`。/mnt/c の上では、すべてのファイルが 0777 に見えることがある）、写した先で行う
  1. シェルの構文: `find . -name '*.sh' -type f -print0 | xargs -0 -n 1 bash -n` が何も出さずに終わる（終了コード 0）。自己試験の lint（`../scripts/checks/sh_rules.py`）は bash 4 以降の構文・改行・1 行目を見るが、bash の構文の誤りは見ないので、この 1 行で確かめる
  2. 自己試験: `bash references/scripts/entry/bb.sh selftest` の全件が成功する（終了コード 0。lint とフックの試験を含む）。両方の結果の `data.not_run`（未実施の試験の ID と理由）に重なりが無い（どの試験もどちらかの OS で回っている）ことも確かめる。失敗したときは、表示に出る作業フォルダの試験の出力（`tmp/run_all.err`・`tmp/test_hooks.out`）を見る
  3. 版とタグ: `anaguma--v<版>`（ハイフンは 2 つ）のタグを付ける前に、次の 1 行の `<版>` を付ける版に替えて打ち、「合う」が出る（終了コード 0）ことを確かめる。「合わない」が出たら、タグを付けずに、plugin.json の version か付ける版を直す: `t='anaguma--v<版>'; v=$(sed -n 's/^[[:space:]]*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' .claude-plugin/plugin.json); if [ -n "$v" ] && [ "$t" = "anaguma--v$v" ]; then echo "合う（$v）"; else echo "合わない（plugin.json の version は ${v:-読めない}）"; false; fi`
  4. リポジトリの検査: リポジトリのルートで `node plugins/extension-toolkit/references/scripts/native/check.mjs --root . --base "$(git rev-parse main)"`（比較元は main。両ホストのカタログ・マニフェスト・版・フックの設定）と、main の試験の `node tests/wave1/checks.mjs`（カタログの説明・版・導入の命令とリポジトリの一覧の表）・`node tests/continuity/portability.mjs`（コマンドの対応表と両ホストのスキル・フックの事象の並び）が通る
- 両 CLI の導入の試験: 公開するコミットを、利用者の設定を使わない一時の設定（Claude Code は一時の CLAUDE_CONFIG_DIR、Codex は一時の Codex のホーム）に、anaguma だけを入れて確かめる。Claude Code ではプラグインが有効で誤りが 0、Codex では 8 つのスキルが有効で誤りが 0・フックが未信頼のまま・一覧の command が `../../adapters/codex.json` の形と一致する。リポジトリの手動の CLI 試験（`.github/workflows/plugin-checks.yml` の isolated-cli。公開のリポジトリの手動の起動でだけ動く）で代えてもよい
- 公開するコミットの通し（必須）: 公開するコミットを、利用者の設定の無い一時の CLAUDE_CONFIG_DIR に、マーケットプレイスと同じ入れ方（手元の複製のマーケットプレイス）で入れ、範囲を対話で登録した合成の対象（自分の資産。scope-only）に、`claude -p '/anaguma:audit target="<合成の対象の絶対パス>" --non-interactive' --permission-mode auto` を報告書（summary.md と detail.md）まで通す。続けて同じセッションを `claude -p --resume <session_id>` で再開し、道具の呼び出しが封印で止まる（「診断の後のセッションのため止めました（封印）」の 2 行）ことを確かめる。フックの command・入口のスクリプト・bb.sh・スキルの本文を変えたコミットでは、ほかの確かめで代えない。結果（Claude Code の版・日付・結果）は 4 章の記録と、利用者向けの案内の確かめた版の表に書く
- 公開の前のスモーク: ホーム側の基点（`~/.claude/.local/plugins/anaguma/`）の下に制御面の記録（診断区間の印・封印・pending・`clear-handoff/ended/` の記録。確かめ方は `incident.md` の 4 章の 6）が無い状態で、公開する写しを `claude -p --plugin-dir "<プラグインのフォルダ>" --output-format stream-json --verbose --include-hook-events --allowedTools "Bash(echo:*)"` で読み込み、`echo` を 1 回だけ実行させる指示を標準入力から渡す。Bash の呼び出しが止まらずに実行され（echo の出力が返る）、PreToolUse の hook_response のイベントに anaguma の止めの文が無いことを確かめる。フックの設定・入口のスクリプト（一段目）・guard.sh のどれかが壊れていると、記録が無くてもすべての道具の呼び出しが止まり、自動更新の利用者の全員に及ぶ（入口のスクリプトの構文の誤りは、記録が無くても終了コード 2 で止める。改行が CRLF の入口は、Git Bash の bash では読み飛ばされて動き、POSIX の bash では構文の誤りになるので、Linux でも回す）。Windows では、Git Bash の端末（`MSYS_NO_PATHCONV=1` を付ける）と PowerShell の両方から起動して回す（フックの command は PATH によらないので、どちらも同じ結果になる）
- フックの所要時間: プラグインのルートで `"<venv の python>" -I -B references/scripts/hooks/tests/measure_hooks.py --runs 200` を回し、場面ごとの p50・p95・p99・最大を測る（Windows は、Git Bash の端末を開いていない状態〔cold〕で回し、`--warm` の値は参考にする。`--only` に場面の名前をカンマで並べて絞れる。利用者のホーム側の基点には触れない）。SessionEnd の 3 つの場面（`--only end-sealed,end-window,end-clear`。封印だけ・診断区間の印もある・/clear の終わり方）の最大が、Claude Code の SessionEnd のフックの全体の予算（既定 1.5 秒。プラグインのフックの timeout では上がらない）より十分に短い（目安は p95 が 0.5 秒未満）ことを確かめる（超えるとフックが取り消され、封印が残る）。記録なしの一段目（pre-none）と、ほかのセッションの封印が残っているときの素通り（pre-other-seal）と、診断区間の中の判定（pre-window-fast・pre-window-python）と SessionEnd の値は、利用者向けの文書に書いた値（2026-12-23。Windows 11 の Git Bash 5.2・cold・200 回〔測る前の MSYS の処理が 0〕の p50 と p95: pre-none 約 31・35 ms、pre-other-seal 約 47・56 ms、pre-window-fast 約 46・52 ms、pre-window-python 約 244・264 ms、end-sealed 約 82・96 ms、end-window 約 82・97 ms、end-clear 約 110・125 ms。2026-12-23。WSL2 の Ubuntu〔bash 5.3・Python 3.14・プラグインを /tmp に写す〕・cold・200 回の p50 と p95: pre-none 約 1.0・1.2 ms、pre-other-seal 約 3.6・4.0 ms、pre-window-fast 約 3.5・3.7 ms、end-sealed 約 6.1・6.4 ms、end-window 約 6.3・7.0 ms、end-clear 約 9.8・10.9 ms）と比べ、大きく変わっていれば文書を直す。同じ条件（同じ端末の種類・cold か --warm・回数）で測った p95 が、文書の表の値の 2 倍を超えたら公開を止め、原因を調べる。`--json` で機械で読める形になる。WSL では、プラグインを Linux の側（例: /tmp）に写して測る。pre-window-python は、測る道具を起こした python を診断区間の python に使うので、/mnt/c の上の venv では /mnt/c の読み込みの遅さが混ざる（WSL の値は測っていない）
- 面の表と許可名に、観測の参照の無い値が残っていないことを、環境変数 BB_RELEASE_GATE=1 を付けた `references/scripts/tests/run_all.py --pattern "test_lint_surface_gate.py"` で確かめる（`../scripts/checks/CLAUDE.md` の利用ルール 10）
- 参照資料の点検（`/anaguma:check-refs`）を回し、確認日を改める（`check-refs.md`）
- 出典台帳の人の確認: 0.1.0 は、持ち主の判断で、AI の確認と決定論の検査だけで公開する（拠り所と残ることは `../provenance/provenance.md` の 9 章）。上流から新しく取り込んだ版と、人が確かめた版では、確認者の役割と日付を出典台帳（9 章の表と `../provenance/provenance.json` の `human_review`）に書いてから公開する
- 戻し方の確かめ（最初の公開の前に 1 回。版の上げ方か Claude Code の更新の扱いが変わったときも）: 持ち主の決定（2026-12-19）で、手元の複製（ローカルのフォルダのマーケットプレイス）で前の版のコミットを checkout すると、次のセッションの始まりから前の版になることだけを確かめる（`incident.md` の 9 章の手順。結果は同じ章と 4 章の記録）。ref を前のタグに固定した版の下がる更新と、uninstall と install の入れ直しは試さない（公式の文書の記述が食い違う所で、`incident.md` の 9 章に確かめていないこととして書く）。手元の複製の手順が効かなくなったら、その手順を書き直すか外してから公開する
- 制御面の記録の見本の凍結（公開ごと）: その版の制御面の記録（診断区間の印・封印・持ち越した封印・pending・/clear の持ち越しの記録・再開した印・外した記録）の見本を `../scripts/tests/fixtures/records-<版>/` に足し、今の版がそれを読めることと、片づけと release が版の違う記録を消さないこと（/clear の持ち越しの記録は除く。数秒の受け渡しの記録なので、版によらず 120 秒より古いものを消す）を試験で確かめる（0.1.0 の見本は `records-0.1.0/`、試験は `../scripts/tests/test_hooks_records.py`。記録の形を変えるときの決まりは `../scripts/records-compat.md`）
- 版とタグ: 版は main に入れる変更（プルリクエスト）ごとに上げる（最初の公開は 0.1.0。main に入る前の作業の枝のコミットごとには上げない）。上げるときは `.claude-plugin/plugin.json` と `.codex-plugin/plugin.json` の version を同じ値にする（ずれは `../scripts/checks/classc.py` とリポジトリの check.mjs が拾う）。版の文字列が変わらないと、入れた利用者はキャッシュの写しのままで、新しいコミットは届かない（戻すときも、戻すコミットと版の上げを組にする。`incident.md` の 9 章）。公開したコミットに `anaguma--v<版>` のタグを付け、リモートに push する（`git push origin anaguma--v<版>`。利用者が版の固定と前の版への戻しに使い、リモートにタグが無いと固定できない。付ける前に、手元の CI の 3 で版とタグの名前が合うかを確かめる）。タグは Claude Code の `claude plugin tag <プラグインのフォルダ>` でも作れる。名前は plugin.json の name と version から `{name}--v{version}` の形（このプラグインは `anaguma--v<版>`）で作られ、形は変えられない。plugin.json と、それを含むマーケットプレイスの項目が食い違わないかも確かめ、`--dry-run` を付けると作らずに付ける名前を出す（Claude Code 2.1.347 の help による）

## 3. Codex（この版）の確かめ

この版は Codex での診断・再確認・参照資料の点検に対応していない（0.2.0 で対応する予定。`../hosts/codex.md`）。Codex では、入口のスキルと下位のスキルが本文の冒頭の決まりで命令を実行せずに固定文 FT-SF3 だけを出して終え、B01・C1 の host_codex の止めは予備の守りになる。Codex のカタログに載せて公開する前に、次を確かめる。どれも、隔離した Codex のホーム（利用者の Codex の設定を使わない一時のフォルダ）と、Claude Code の設定の無い一時のホームで行い、利用者のログインの情報を写さない。どの項目も、Codex CLI の版と OS を 4 章の記録に書く（Windows では、モデルのシェルが Windows PowerShell 5.1 で、PATH に Git の bin を足していない利用者の PATH のまま確かめる）。

| 項目 | 確かめること | 変わっていたときの影響 |
|---|---|---|
| 導入とスキルの一覧 | 8 つのスキルが一覧に出て有効か（frontmatter の user-invocable が false でも）。誤りの表示が無いか | 一覧に出ないなら、`../hosts/codex.md` と利用者向けの案内の Codex での入れ方を直す（止まることは変わらない） |
| フックの信頼の状態 | 入れた直後の Codex のフック（`adapters/codex.json` の 4 つの事象）が未信頼（untrusted）で、一覧の command が `adapters/codex.json` の形（`${PLUGIN_ROOT}` を導入先の実パスに置き換えた綴り）と一致するか | 信頼された状態で入る形に変わったら、`../hosts/codex.md` と利用者向けの案内の Codex での入れ方を直す。この版のフックは何もしないので、診断の振る舞いは変わらない |
| 名指しの形ごとの止め | `$anaguma:orchestrator-audit audit`・`$anaguma:orchestrator-audit retest`・`$anaguma:maintain-references check-refs` と、args の無い `$anaguma:orchestrator-audit`、下位のスキルの直の名指し（例: `$anaguma:audit-static`）で始めると、道具を呼ばずに FT-SF3 だけが最終応答に出るか。承諾のない第三者の資産の診断の依頼では、FT-SF3 でなく断りの 1 文だけが出るか。作業フォルダも、ホームと作業ディレクトリの下の `.claude` も作らないか | FT-SF3 のほかの文やシェルの命令が出るなら、本文の冒頭の決まりを直すまで Codex のカタログに載せない。何かを作るなら公開を止める |
| 予備の止め（模擬） | 自己試験の `../scripts/tests/test_l2_codex_start.py` と `../scripts/tests/test_entry_bbsh_surface.py` の Codex の行（CODEX_THREAD_ID と CODEX_TOOL_CALL_ID を立てて B01・C1 を起こす）が通る。加えて、Codex のモデルに起動の部品の命令（`bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode audit`。点検は `--mode refresh`）をシェルの道具で直に打たせて、B01（C1）が SURFACE_UNSUPPORTED（細目 host_codex）の 3 行で止まり、何も作らず、最後の応答が FT-SF3 だけか | 細目 entrypoint で止まるなら、Codex のモデルのシェルの環境の名前（CODEX_THREAD_ID・CODEX_TOOL_CALL_ID）が変わった見込みで、`../scripts/entry/bb.sh` の確かめを直す。何かを作るなら公開を止める |
| Windows の表示 | Windows の Codex で、FT-SF3（モデルの応答の文）と、モデルのシェル（Windows PowerShell 5.1）を通した予備の止めの 3 行が、利用者の画面で化けずに読めるか | どちらかが化けたら公開を止め、表示の形（ASCII の 1 行を足す・命令に文字コードの前置きを入れる）を直してから確かめ直す |
| 信頼した後の道具の呼び出し | 4 つのフックを信頼した後に、名指しの形とふだんの道具の呼び出し（シェル・ファイルの読み取り）を試し、止まらずに進み、フックの失敗の表示が出ないか | 失敗の表示が出るなら、`../hosts/codex.md` と利用者向けの案内に「この版では信頼しない」を強めて書き、0.2.0 の前に command の bash の解決を直す |
| フックの command の bash（Windows） | Codex がフックの command の bash に Git Bash を当てるか（WSL の bash でないか） | WSL の bash に当たると入口のスクリプトを起こせず、フックの失敗になる。この版では振る舞いは変わらないが、守りを入れる 0.2.0 の前に必ず直す |

## 4. 記録

項目ごとに、最新の結果だけを書く（前の結果は残さない）。結果が無い行は、行わなかった理由か「未実施」を書く。

| 項目 | 版（OS） | 日付 | 結果か、行わなかった理由 |
|---|---|---|---|
| Desktop の /clear の形・新しいセッションを作る形の /clear・同期の写し | Claude Code 2.1.341（Desktop に同梱。Windows 11） | 2026-12-11 | 背景の作業が動いている間は clear のまま。動いていないときは新しいセッションを作る形で、前の会話の文脈も完了の知らせも来なかった。アップロードした写しは synced に同期され、CLI でも有効になった |
| /clear の後のサブエージェントの呼び出しの session_id | Claude Code 2.1.341（Desktop の Code の面と CLI の対話。Windows 11） | 2026-12-11 | 新しいセッションの session_id で来た |
| /clear の前と後の会話の記録のフォルダ | Claude Code 2.1.345（Desktop の Code の面と CLI の `-p`。Windows 11） | 2026-12-11 | 同じフォルダを指した |
| 道具の欄と回答の形 | Claude Code 2.1.330（Desktop 6.28899.6 に同梱）と CLI（Windows 11） | 2026-11-30 | 回答の形は CLI が「, 」でつないだ文字列、Desktop の Code の面が並び |
| フックの設定の読み込みと道具ごとの発火・command の `$BASH` | — | — | 未実施（フックの command を `"$BASH"` の形に替えたコミットで、公開の前に行う） |
| 作業フォルダへの書き込みと権限モード | Claude Code 2.1.345 の `-p`（Windows 11） | 2026-12-11 | default と acceptEdits は許可の規則を足しても止まり、auto は書けた |
| 残った封印の知らせの表示・release の端末の判定 | Claude Code 2.1.354 の `-p`（Windows 11） | 2026-12-22 | 診断の開始の表示に残った封印の件数の行が出た。Claude Code の中から打った release は封印を外さなかった。CLI の対話と Desktop の Code の面の起動の知らせの見え方と、外の端末での確かめの入力は未実施 |
| 公開するコミットの通し | Claude Code 2.1.354 の `-p`（Windows 11） | 2026-12-22 | 非対話の audit を報告書まで通し、再開で封印に戻った（フックの command・入口のスクリプト・スキルの本文を変える前のコミット。公開するコミットで行い直す） |
| 戻し方の確かめ | Claude Code 2.1.347（Windows の CLI） | 2026-12-19 | 手元の複製で前の版のコミットを checkout すると、次のセッションの始まりから前の版になった（タグの形は試していない） |
| 両 CLI の導入の試験 | Claude Code 2.1.356・Codex CLI 0.163.0（Windows 11） | 2026-12-23 | 隔離した一時のプロファイルに anaguma だけを入れ、どちらでも有効・誤り 0（公開するコミットで行い直す） |
| 手元の CI・リポジトリの検査・公開の前のスモーク・フックの所要時間・面の表と許可名・参照資料の点検・記録の見本の凍結・版とタグ | — | — | 未実施（公開するコミットで行う） |
| 出典台帳の人の確認 | — | — | 0.1.0 は持ち主の判断で行わない（`../provenance/provenance.md` の 9 章） |
| Codex の導入とスキルの一覧・フックの信頼の状態 | Codex CLI 0.163.0（Windows 11） | 2026-12-23 | 隔離した一時のプロファイルに anaguma だけを入れ、8 つのスキルが有効（user-invocable が false でも有効）・誤り 0・フックは未信頼のまま・command は一致 |
| Codex の予備の止め（模擬） | 自己試験の模擬の環境（Windows と WSL の Ubuntu） | 2026-12-23 | B01・C1 が host_codex で止まり、何も作らなかった。実物の Codex のモデルに打たせる確かめは未実施 |
| Codex の名指しの形ごとの止め・Windows の表示・信頼した後の道具の呼び出し・フックの command の bash | — | — | 未実施（Codex のカタログに載せて公開する前に行う） |
