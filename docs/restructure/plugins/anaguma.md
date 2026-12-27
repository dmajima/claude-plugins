# anaguma の移行の記録（0.1.1 → 1.0.0）

旧構成（main の `plugins/anaguma`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/anaguma/core/README.md) にある。

## 1. 動作の差

フックの動作の差は、この章の「フック」にある。

| 項目 | 旧構成（0.1.1） | 新構成（1.0.0） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex（Codex の版は「対応していない」と答えて終えるだけ） | Claude Code だけ | 利用者の決定 |
| スキル・エージェント・コマンド | 8・4・3 | 同じ。エージェント 4 つとコマンド 3 つの中身は 1 文字も変わらない。スキルの `user-invocable`・`disallowed-tools` も同じ（配布物で見比べた） | 差なし |
| 要るもの | Bash・Python 3.9・Git 2.38・`sha256sum` か `shasum` | 加えて Node.js 24 以上（フックが使う） | 動作要件の変更 |
| Bash の版 | 定めなし（同梱のシェルは 3.2 の書き方） | 4 以上。フックは `/bin/bash`（Windows は Git Bash のもの）で動くので、PATH の bash が新しくても、`/bin/bash` が古ければ診断は始まらない | 動作要件の変更 |
| macOS | 未検証（動くことはある） | 対象外。既定の `/bin/bash`（3.2）では、開始の前の確かめで止まる。手順の文書から macOS の例を外した | 動作要件の変更。公開の知らせに、macOS で 0.1.x を使っている人は、更新の前に封印を外すか、プラグインを無効にすることを書く（封印などの記録が残ったまま更新すると、診断していない会話の道具の呼び出しも止まるため） |
| Node.js が無いとき | 関係しない | 診断・再確認・自己試験は、作業フォルダも記録も作る前に終了コード 13 で止まる。参照資料の点検は、フックを使わないので進む | 動作の変更（下の「Node.js を先に確かめる理由」） |
| `bb.sh` の場所 | `<プラグイン>/references/scripts/entry/bb.sh` | `<プラグイン>/scripts/entry/bb.sh`。許可の規則にこの綴りを書いている利用者は、書き直しが要る（`references/ops/limits.md` の 8 章の例は直した） | 場所の変更 |
| 封印を外す命令の場所 | `…/references/scripts/hooks/seal.sh release` | `…/scripts/hooks/seal.sh release`。セッションの始まりの知らせと手順の文書は、新しい場所を示す | 場所の変更 |
| 版の固定と、前の版への戻し方 | プラグインごとのタグ（`anaguma--v<版>`）か、コミットで固定する | 公開したコミットの SHA で固定する。版ごとのコミットを探す命令を `incident.md` の 9 章に書いた | 文面の変更（利用者の決定） |
| 自己試験の 1 回の上限 | 30 分 | 60 分。通る試験の結果は変わらない | 動作の変更（利用者の決定） |
| 起動の部品 | 各スキルの `references/scripts/start/bb-start.sh` | 各スキルの `scripts/start/bb-start.sh` | 場所の変更（利用者は意識しない） |
| HTML の報告書の素材 | プラグイン直下の `assets/` | `skills/audit-report/assets/`。作られる報告書は同じ | 利用者の決定 |
| Codex のシェルから `bb.sh` を動かしたとき | 何も作らずに `SURFACE_UNSUPPORTED` で止まる | 同じ。文は「この版の Codex では…」から「Codex では…始められない（このプラグインを使えるのは Claude Code だけ）」に変えた | 文面の変更 |
| スキルの冒頭の「Codex では対応していない」の段落と、固定文 `FT-SF3` | ある | 無い（配布先に Codex が無い） | 文面の変更 |
| 実機で確かめた版の示し方 | README の表・`env-guide.md`・`release-checks.md` の記録 | README と `release-checks.md` には書かず、マーケットプレイスの README を指す。`env-guide.md` の 2.4 の表は、Claude Code の振る舞いの観測の記録（版と確認日つき）として残した。固定文 `FT-S7` の「最低版と実機の確認の節の表のとおり」も「マーケットプレイスの README にあります」に変えた | 文面の変更 |
| 「0.1.0 は…」「0.2.0 で対応する予定」の文 | 固定文・理由コード・文書に散在 | 「この版は…」か、今の事実だけにした。知識資産・固定文・理由コードの `release`・`since` の値は、区分の名前としてそのまま残し、文書で定義した | 文面の変更 |
| 評価例（`evals/`） | 配布物に入る | 入らない。配布物の文書から評価例へのリンクは消した | 決まりどおり |
| `plugin.json` の `category`・`dependencies` | `security`・空の並び | 無い。区分は `adapter.json` の `display.category` に移り、カタログの掲載に使う。依存するプラグインは、どちらの版も無い | 決まりどおり |
| `plugin.json` の `homepage` | `…/plugins/anaguma` | `https://github.com/dmajima/claude-plugins` | 決まりどおり |
| README | 1 つのファイルに両ホスト | 節の順を決まりに合わせ、導入・使える面・コマンド・自己試験を Claude Code 用の節に分けた | 文面の変更 |
| README の、書き込みの拒否の設定の勧めと、「このプラグイン自身の CI」の項 | 設定の名前（`blockWritesOutsideWorkingDirectories`）つきの勧めと、メンテナの検査の項がある | どちらの項も無い。勧めは「限界」の動作要件の行に残り、設定の名前と使い方は `env-guide.md` の 2.2、メンテナの検査は `release-checks.md` の 2 章にある | 文面の変更 |
| 8 つの `SKILL.md` の `compatibility` | 無い | ある（要るランタイムを 1 文で書く） | 決まりどおり |
| HTML の報告書の中の注記 | 埋め込む CSS と JS の先頭の注記に `references/scripts/report/…` | `scripts/report/…`。CSP のハッシュも変わる。見た目と中身は同じ | 文面の変更 |

コマンドの引数、`bb.sh` のサブコマンドと封筒の形、固定文（上に書いたものを除く）、理由コードの名前、報告書の形、台帳と記録の書式は変えていない。

### Node.js を先に確かめる理由

診断の開始は、フックが止めるための記録（`pending`）を置く。その後で Node.js が無いと、守りは「判定できない」として、診断していないセッションも含むすべての道具の呼び出しを止め、記録を片づけるフックも動かない。そこで `bb.sh` は、記録を置く前に、フックと同じランチャーから `scripts/entry/node_version.mjs` を起こして、24 以上であることを確かめる。

### フック

| 機能 ID | 種類 | イベントと matcher | 秒数（自分で終える上限） | 宛先 | 失敗したとき | 要るランタイム |
|---|---|---|---|---|---|---|
| `window-guard` | 守り（必須） | `PreToolUse`。matcher なし | 30（23。python の段は 19） | 止めるときだけ、理由がモデルに届く | 止める（終了コード 2） | Node.js 24、Bash。診断区間の中は、記録した Python |
| `answer-record` | 開始と終了（必須） | `PostToolUse`（`AskUserQuestion`） | 30（23） | 無い（記録だけ） | 何もしない | 同じ |
| `session-end` | 開始と終了（必須） | `SessionEnd` | 10（7） | 無い | 何もしない（封印は残る） | Node.js 24、Bash |
| `session-start` | 開始と終了（必須） | `SessionStart` | 10（7） | 利用者（`systemMessage`）。封印を戻せない・印を置けない・持ち越した・残った封印がある、の 4 つのとき | 何もしない | 同じ |

イベント・matcher・秒数は、基準の `static.json` と同じ。登録の `onFailure` は、守りだけが `block`。

| 項目 | 旧構成 | 新構成 | 扱い |
|---|---|---|---|
| 要るもの | Bash と標準の命令（`sha256sum` など） | Node.js 24 が要る。無いか古いと、診断の記録がある間は守りが全ての道具を止める | 動作要件の変更。開始前に B01 が確かめる |
| `/bin/sh` が dash の Linux（Debian など） | 実機では、フックが 1 つも動かない。Claude Code は登録の行を `/bin/sh` で起こし、dash では `$BASH` が空なので、`"$BASH" -p …` が終了コード 127 で終わる。守りは止めず、自己確認に合格しないので診断も始まらない | 動く（実機の Claude Code 2.1.358 で、封印の停止・ほかのセッションの素通り・Node.js が無いときの停止を確かめた） | 不具合の修正 |
| ホーム | 環境変数（Windows は `USERPROFILE`、ほかは `HOME`）。確かめられなければ通す | OS のアカウント。求められなければ、記録が無くても、全てのセッションの全ての道具を止める（`HOME_UNKNOWN`） | 動作の変更。`bb.sh` と `seal.sh release` は環境変数のまま |
| HOME（Windows は `USERPROFILE`）が、アカウントのホームと違う環境（HOME を替えたコンテナ・`sudo -E` など） | 診断でき、守りも封印も働く | 診断（audit・retest）は、何も作る前に終了コード 13 で止まる。リンクの綴りの違いは同じ場所とみなす。参照資料の点検と自己試験は止めない | 動作の変更（旧構成で動いていた環境が止まる）。フックがアカウントのホームを見るので、そのまま始めると守りも封印も働かない。`README`・`incident.md`・`limits.md`・`env-guide.md` に書いた |
| 部品が欠けて、判定の処理を起こせないとき | 終了コード 127 などで、止めずに通していた | 記録があれば止める | 動作の変更（厳しい側） |
| JSON として読めない・NUL・不正な UTF-8・道具の名前が無い・イベントの名前が違う入力 | 診断区間の中は止め、ほかは綴りで判定 | 記録があれば、どのセッションでも `[window-guard] blocked: INPUT_INVALID` で止める | 動作と文面の変更（厳しい側。文は共有の入口のもの） |
| `session_id` が重なり、綴りで読んだ値と JSON の値が違う | 先頭の値で判定 | 止める。回答は記録しない | 動作の変更（厳しい側） |
| `agent\u005fid` のように、逃がしで書いた鍵 | サブエージェントと見ない | サブエージェントとして止める | 動作の変更（厳しい側） |
| JSON として読めない・理由か始まり方が重なる、終わりと始まりの入力 | 綴りで読めた値で動く | 「/clear かもしれない・分からない」として、封印を残す側に扱う | 動作の変更（厳しい側） |
| `guard.py` が理由なしで 2 を返した | 文なしで止める | 「判定のスクリプトが失敗しました」を付けて止める。canary では記録したとみなさない | 動作の変更 |
| `guard.py` の標準エラー出力 | 全部をモデルに返す | 決まった頭の行だけを返す（python 自身の失敗の表示には、端末の場所が入る） | 文面の変更 |
| PATH の整え（python に渡すもの） | 作業ディレクトリ・プロジェクト・入力の cwd・対象の下を、綴りで除く。ホームと根は除く場所にしない | 作業ディレクトリ・プロジェクト・それを含むリポジトリ・入力の cwd の下を、実体で除く（ホームと根も例外にしない）。対象の下は綴りで除く | 動作の変更 |
| 作業ディレクトリが `/` かホームのとき | 動く | 根では node が見つからず、記録があれば止まる。ホームでは、ホームの下に入れた node を使えない | 動作の変更（共有のランチャーの決まり） |
| PATH の印（R） | フックの環境の PATH と、フックの作業ディレクトリで確かめる | 絞る前の PATH と、入力の cwd・プロジェクトで確かめる。フックの作業ディレクトリは入口から分からないので、入力の cwd を使えないとき、ランチャーが除いた項目のうち入力の cwd とプロジェクトで説明できないものがあるときも、印を付ける | 動作の変更（厳しい側）。ただし、フックの作業ディレクトリと入力の cwd が違い、両方が同じ Git の中にあるときは、作業ディレクトリの下の項目に印が付かないことがある（緩い側。Claude Code 2.1.358 では、この 2 つはいつも同じで、当たらない） |
| `CLAUDE_PLUGIN_ROOT` | そのまま命令の照合に使う | 動いている入口の場所と同じときだけ使う。`guard.py` にも確かめた値だけを渡す | 動作の変更（厳しい側） |
| 制御面の `control`・`pending` がリンクのとき | 先の記録を片づける | 片づけない | 動作の変更 |
| 権限が無くて、記録を読めないとき（自分のセッションのフォルダ・/clear の持ち越しの置き場所など） | 通す | 止める（`MARKER_UNREADABLE`・`CHECK_FAILED`）。/clear の持ち越しの置き場所を読めなければ、/clear で始まったセッションを封印する | 動作の変更（厳しい側） |
| `guard.py` が空のとき | 通す（python が何もせずに 0 で終わる） | 止める | 動作の変更（厳しい側） |
| 32 MiB を超える入力 | 先頭の綴りで判定する（ほかのセッションの記録だけなら通す） | 記録があれば、どのセッションでも止める（`INPUT_TOO_LARGE`） | 動作の変更（厳しい側） |
| 使い終えた `control/<session_id>/` が多いときの、ふだんの呼び出し（Windows） | 1 フォルダあたり 0.3〜0.4 ミリ秒 | 約 3 倍（0.7〜1.3 ミリ秒） | 動作の変更（遅くなる。13 章）。`README` と `limits.md` に、値と片づけ方がある |
| 止めたときに、止めの文のほかにモデルへ届くもの（Claude Code が、文の前に登録の行を付ける） | 入口のスクリプトの場所 | ランチャーと入口の場所、目印の 4 つの綴り（記録の置き場所。ホームからの相対） | 受け入れる（目印の渡し方を変えるには、共有のランチャーの決まりを変える。変えるかは、利用者が決める）。`limits.md` の 1 章に書いた |
| 端末の時計が戻ったとき | python の段を待つ秒数を 19 秒に丸める | 同じ（19 秒） | 同じ |
| 基準のファイル `.seal-ref.*` | 始まりのフックと release が作る | release だけが作る。フックは更新時刻を直接比べる | 動作の変更（見えるのは一時のファイルの有無だけ） |
| 何もしなかった理由 | 残らない | 標準エラー出力に `[機能] not checked: 理由`（終了コード 0 なので、誰にも届かない） | 動作の変更 |
| 停止ファイルの場所（送信の恐れのある止めと、判定の失敗のときの行） | ホームの絶対パス | ホームからの綴り（`ホームの .claude/.local/plugins/anaguma/control/STOP`） | 文面の変更（止めの文はモデルに届く）。端末でそのまま使える書き方は `incident.md` の 2 章 |
| ほかの止めの文・知らせの文 | — | 固定文のまま。標識 `[anaguma:<機能>]` は付けない | 文は変えていない |

「止める側に倒れていた入力」の対応:

| 入力 | 旧（綴り） | 新 |
|---|---|---|
| 先頭 4,096 バイトに収まらない高速許可・B31・B32 | bash の段では通さない（診断区間の中は python の段、封印のモードは止める） | 同じ（Node.js の段） |
| `tool_name`・`tool_input`・`command` が 2 回以上、入れ子だけにある、順が違う | 同じ | 同じ |
| 命令の鍵の一覧の外の欄 | 同じ | 同じ |
| パスの欄のネットワークの綴り、`\` の逃がし、読めない値、重なり | 同じ | 同じ |
| `session_id` が無い・形が違う・2 回・先頭に収まらない | 止める | 同じ |
| NUL | 診断区間の中だけ止める | 記録があれば止める |
| 質問の回答の欄・`\u` の鍵・並びの違い（封印のモード） | 止める | 同じ |
| 壊れた印・読めない持ち越しの記録・リンクの記録 | 封印のモードか、直後とみなして止める | 同じ |

### 残した別言語と理由

| ファイル | 理由 |
|---|---|
| `guard.py` | 診断区間の中の判定・canary・回答の記録は、診断の本体（Python の `core/`）と同じ部品で行う。記録した python を絶対パスで、引数の配列で、締め切り付きで起こす |
| `seal.sh`（`release`） | 利用者が端末で打つ命令で、端末かどうかの確かめが要る。Windows の Node.js からは、Git Bash の端末が端末と見えない |
| `scripts/hooks/tests/test_hooks.sh` | 自己試験の Bash の段。Node.js の台を起こすだけ |

## 2. 未除外の箇所

止まる箇所は、旧構成から無い。報告書と承諾の記録は、`.gitignore` に入っていなくても置き、診断の終わりに警告する（利用者の決定。今のまま）。

### フック

フックの持ち場に当たる `停-xx`・`確-xx` は無い。鍵の形の値は使っていない。

## 3. 保存先の変化

無い（`inventory-storage.md` の AN-01〜AN-27 の場所・名前・書式のまま）。

### フック

無い。場所・名前・書式は変えていない（`records-0.1.0` の見本の試験が通る）。

## 4. 消したファイルと理由

| ファイル | 理由 |
|---|---|
| `.codex-plugin/plugin.json`・`adapters/codex.json`・`adapters/claude-code.json`・`references/hosts/`（3 件） | Codex に配らない。Claude Code の分は、生成物（`hooks/hooks.json`・`references/host.md`）になった |
| `scripts/hooks/{claude,codex}-*.sh`・`guard.sh` | フックの移植 |
| 直下の `assets/` 2 件 | `skills/audit-report/assets/` へ移した（利用者の決定） |
| `scripts/tests/test_demo_verify.py` | 評価例のデモ（配布物に入らない）の試験なので、`tests/v100/plugins/anaguma/evals/` へ移した |
| 評価例 4 件（`orchestrator-audit` の case-40・41、`maintain-references` の case-10、`audit-static` の case-15） | Codex で読み込まれたときの例。配布先に無い |

足したファイル: `scripts/entry/node_version.mjs`（上の確かめ）、`tests/v100/plugins/anaguma/` の 8 件。

### フック

| ファイル | 理由 |
|---|---|
| `scripts/hooks/guard.sh` | `guard.mjs` へ移した |
| `scripts/hooks/claude-{pre,post,end,start}.sh` | 目印の判定は共有のランチャーがする |
| `scripts/hooks/codex-{pre,post,end,start}.sh` | Codex には配らない |

`seal.sh` は `release` だけにした（2,005 行 → 1,171 行）。

## 5. 旧い試験の行き先

**期待を変えたもの**

| 試験 | 変えたこと | 理由 |
|---|---|---|
| `test_lint_*`・`test_core_*` ほかの置き場 | `references/scripts/` → `scripts/`、`adapters/claude-code.json` → `hooks/hooks.json` など | 置き場の変更 |
| `test_l2_codex_start.py` | 「Codex のフックは何もしない」の部分を外し、`bb.sh` の止めだけを見る | Codex のフックは配布先に無い |
| `test_core_surface.py` の `test_guard_sh_tool_names` | 「`guard.sh` の道具の名前の定数が、許可名の表と同じ」を、「フックの処理は、道具の名前を許可名の表から読み、別の一覧を持たない」に替えた | 定数が無くなった |
| `test_entry_session.py` の 3 件 | 残った封印の数え方と知らせの文の突き合わせ先を、`seal.sh` の関数から、セッションの始まりのフックの出力に替えた。期待する件数は同じ | 起動の知らせが Node.js に移った |
| `test_core_safe_io_append.py` | 同時の追記の相手を、Bash の書き手から Node.js の書き手に替えた。行の数と期待は同じ | 締め切りの行を書くのが Node.js になった |
| `test_entry_bbsh_surface.py` | Node.js の確かめ 5 件を足した（無い・古いか読めない・作業ディレクトリの中だけ・使える・フックの下限との一致） | 新しい動作 |

### フック

同梱の試験で、期待を変えた行（どれも上の表の動作の変更によるもの）:

| 試験 | 変えたこと |
|---|---|
| `test_hooks.sh` の `hk-w-nul`・`hk-w-nonutf8`・`hk-w-no-tool-name` | 理由が `INPUT_INVALID` |
| `hk-o-noperm`（記録の場所を見られない。Linux） | 通す → `MARKER_UNREADABLE` で止める |
| `hk-w-python-says-2`・`hk-dl-stderr-copied` | 理由を足す・決まった頭の行だけを写す |
| `hk-w-env-scrub-names` | `MSYS_NO_PATHCONV` を渡さない（シェルを通さない）。`CLAUDE_PLUGIN_ROOT` は確かめた値 |
| `hk-m1-home-*`・`hk-m1-root-*` | ホームの下の bin も除く。根では `NODE_MISSING` |
| `hk-home-live-*` | フックは環境の `HOME`・`USERPROFILE` によらない |
| `hk-ad-no-outer-bash` | 外側に `$BASH` が無くても、登録の行が動いて止める（旧は 127 で素通り） |
| `hk-w-deny-has-stop`・`hk-w-nul-stop-note`・`hk-home-live-*`、`test_hooks_guard.py` の `DenyText`・`StopLine`、`test_hooks_allowlist.py` の `test_lines_agree` | 停止ファイルの場所が、ホームからの綴り |
| `test_hooks_seal.py` の空の PATH の行 | 守りは `NODE_MISSING` で止め、ほかは何もしない |
| `test_l2_hook_death.py` の部品の不足 | 素通り（`dead`）→ 全ての道具を止める（`stopped`） |

止めてよい旧い試験: 無い（全部移した）。`test_hooks_guard.py` の、配布物に入らない `evals/demo.sh` を読む 1 件は、`tests/v100/plugins/anaguma/evals/test_demo_verify.py` へ移した。

## 6. 確かめていないこと

- 実際の Claude Code での動き: 導入・コマンドの起動・診断の通し・フックの発火・封印・再開・`/clear`・Claude Desktop。旧構成で確かめた項目は、末尾の「旧構成の実機の記録」のとおり。新構成では 1 つも行っていない
- Node.js 24 ちょうどの版での動き（Windows は 24.16.0、Linux は 24.24.0 で動かした）
- Python 3.9〜3.13 での動き（Windows は 3.14.4、Linux は 3.11.2 で動かした。動作要件は 3.9 以上のまま）
- 参照資料の点検・依存の照会・動的確認の、外部への通信（同梱の偽の応答だけを使った）
- 出典台帳の人の確認（旧構成でも行っていない）

### フック

- 実際の Claude Code から起こすこと（登録の行は本物のホームの記録を見るので、開発機では動かしていない）。捨ててよいホームのコンテナで、登録の行のままの通し（止める・移す・戻す・持ち越す）までを確かめた
- Windows の、登録の行のままの通し（`V100_DISPOSABLE_HOME=1` の試験。使い捨ての Windows が要る）
- macOS、デスクトップアプリ
- フックの環境の PATH にだけ Node.js が無い端末での動き（12 章の 3。実機での確認はフェーズ 3 へ申し送る）
- `release` の、本物の端末での対話（処理は移していない。端末の確かめを差し替えた試験だけ）
