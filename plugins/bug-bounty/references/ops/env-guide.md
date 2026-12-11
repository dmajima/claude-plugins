# 実行環境と推奨の設定（env-guide）

診断を実行する環境と Claude Code の設定の推奨。どれも申告制で、プラグインは設定の有無を確かめられない（承認画面と実行記録には、申告と検出できた強度を表示する）。宛先の環境区分（local・staging・production）の規則は `../safety/env-classes.md`。

## 1. 実行環境 [0.1.0]

- 診断専用の環境（端末・コンテナ・VM・別ユーザー）で実行する
- 外への通信を許可リストで絞る（診断対象・脆弱性の情報源の固定の 5 先〔OSV・GHSA・NVD・KEV・EPSS〕・DB のミラー）
- 秘密（`~/.aws`・`~/.ssh`・トークンの環境変数）を診断の環境に置かない
- 検証環境の側で接続元を制限し、出口の IP を固定する
- 顧客の資産は、顧客ごとに診断専用の環境と保存先を分け、ほかの顧客や自社の作業と混ぜない。顧客のリポジトリは他社のコードなので、診断専用の環境で開く（強い推奨）。端末を暗号化し、契約の終了時に環境ごと破棄する
- CI の環境にモデルの認証情報などの秘密があると、対象リポジトリの設定が診断側で動いたときの危険が大きい。CI は秘密を持たない専用のジョブで動かす

## 2. Claude Code の設定 [0.1.0]

### 2.1 起動の形

- 推奨: 作業領域を作業ディレクトリにして claude を起動し、対象を絶対パスで指定する（`/bug-bounty:audit target="<対象の絶対パス>"`）。この形なら対象の設定は読み込まれない
- 診断は新しいセッションで始める。同じ会話で先に対象を読ませると、範囲を登録する段の前にモデルが対象の文言に触れる（スクリプトが「対象を読んだ」と数えるのは bb.sh の段だけ。`../safety/scope-rules.md` の 1 章）
- 対象を作業ディレクトリにした非対話（`-p`）は、顧客・出所不明の資産では開始しない。自身・自社の資産は、対話で確認した基準と一致するときだけ、静的・設定・依存に限って続行する（`../safety/scope-rules.md` の 9 章）
- 基準は、対象の `.claude/`・`.mcp.json`・`.claude-plugin/`・`CLAUDE.md`・`.vscode/` の内容を正規化（改行コード・パス区切り・ファイルの順序）したハッシュ（scope.json の `config_baseline`）。更新は対話でだけ行う。CLAUDE.md を変えただけでも基準から外れ、対話での確認がもう一度要る
- 使い捨ての CI では、基準のハッシュを CI の secrets か変数（コードの外）で渡す。workflow のファイルに書かない。基準を使わない構成として、チェックアウト先を別のディレクトリにし、作業領域で `claude -p` を起動して対象を絶対パスで指定する方法もある
- CI（`-p`）と点検のルーチンでは、入口のスキル（orchestrator-audit・maintain-references）の起動が権限の確認になる。入口のスキルの起動を事前承認する設定が要る（`--allowedTools Skill` と、名前で絞った `Skill(bug-bounty:orchestrator-audit)` で起動できた。probe の起動は事前承認しない。事前承認は安全の担保に数えない）
- `-p` の診断（audit・retest）には権限モード auto（`--permission-mode auto`）が要る。default・acceptEdits では、作業フォルダ（`~/.claude/.local/plugins/bug-bounty/work/`）への Write が Claude Code の安全確認（sensitive file）で止められ、Write の許可の規則（`Write(//c/Users/<ユーザー>/.claude/.local/plugins/bug-bounty/work/**)`）を足しても通らない。auto では許可の規則を足さずに診断が進んだ。auto は固定文 FT-S3 の残余のリスク（承認の質問を経ない送信路の起動を、Claude Code の権限の確認で人が止める経路が無い）を伴う（Claude Code 2.1.317。確認日 2026-11-24）
- acceptEdits の `-p` で効いた許可の規則（スキルとパスの名前で絞れる）: `Skill(bug-bounty:orchestrator-audit)`・プラグインの references の `Read(//c/<プラグインのパス>/**)`（Windows の形。2.3）・`Bash(bash "<プラグインのパス>/references/scripts/entry/bb.sh":*)`。Skill だけを許すと、references の Read（作業ディレクトリの外）と bb.sh の Bash が権限の確認で止められる。3 つを許しても、上の作業フォルダへの Write で止まる
- B01 は入口のスキルの起動の部品（`<プラグインのパス>/skills/orchestrator-audit/scripts/bb-start.sh`。点検は `skills/maintain-references/scripts/bb-start.sh`）で起動する。B01 を事前に許すときは、その綴りの `Bash(bash "<部品のパス>":*)` も要る（この綴りの規則は実機で未確認）
- 対話の default での確認の出方（作業フォルダへの Write の確認を含む）は確かめているところで、作業フォルダの置き場所はその結果で決める（いまの置き場所は変えていない）
- 対話のセッション（CLI の対話・Desktop の Code の面）では、診断のサブエージェントは背景で動く（Claude Code の Agent の道具に前景を選ぶ欄が無い。`-p` は packet の指定で前景で動く）。スキルは完了の知らせを待ってから次へ進むので、待つ間に別の作業を頼まない（割り込むと手順が乱れ、診断が止まることがある）。背景のサブエージェントの道具の呼び出しにも窓のフックが掛かり、診断の後（窓を閉じた後）の封印のモードでは、サブエージェントの呼び出しを道具によらず止める（L-1。`../safety/window.md` の 8 章）。対象が作業ディレクトリの外にあるとき、背景のサブエージェントの対象の読み取りに許可の確認が出るか、権限のモードで決まるかは、版と権限のモードによる（2.4）

### 2.2 設定の推奨

| 場面 | 推奨 |
|---|---|
| 管理者がいる環境 | allowManagedHooksOnly と、管理者の設定で本プラグインを常に有効にすること（ほかのプロジェクトのフックも止まるので、診断専用の環境でだけ使う）、managed-mcp |
| 個人の環境 | 対象を信頼して開く前に、対象の `.claude/`・`.mcp.json`・`.vscode/` を確かめる |
| 書き込み | `blockWritesOutsideWorkingDirectories`（公式文書で 2.1.314 以降）を有効にする。追加の層であり、対象に書き込まないことの担保には数えない |
| 権限モード | bypassPermissions を使わない。auto・bypassPermissions のときの扱いは固定文 FT-S3（安全機能の前提）のとおり |
| 人の承認を代行し得るもの | 利用者が導入した mod（tool.check）・PermissionRequest のフック・AskUserQuestion などの入力を書き換えるフック（updatedInput）は、診断中は無効にするか、管理者の設定で絞る |
| 顧客の資産 | 対象のコードと結果が AI サービスで処理されること（固定文 FT-H2）を、承諾書で顧客に確かめる |
| Windows のリンクの評価 | ローカルのリンクから遠隔の場所への評価（SymlinkEvaluation の L2R）を無効にする（対象にネットワークの場所を指すリンクを仕込まれても、たどった時点の名前解決・SMB・NTLM の認証を起こさないため）。確かめ方と変え方は Microsoft の fsutil behavior の文書に従う（管理者の権限が要る。変更は利用者・管理者の判断で、ほかの業務への影響を確かめる）。開始前の記録（B06）はリンクの文字列でネットワークの綴りを見つけて止めるが、割り当てたネットワークドライブのドライブ文字を指すリンクは見分けられない。junction の先がさらに遠隔を指すシンボリックリンクに続く連鎖（git などのプログラムが junction をフォルダとして開く場合を含む）も、L2R の無効化で遠隔へ進まなくなる |
| Windows の送信 NTLM と SMB | L2R の無効化はリンクの評価だけに効き、プログラムが UNC などのパスを直接開くことには効かない。補いとして、送信 NTLM の制限（グループ ポリシーの「ネットワーク セキュリティ: NTLM を制限する: リモート サーバーへの送信 NTLM トラフィック」）と、外向きの 445 番の遮断を勧める。445 番の遮断は WebClient（WebDAV）への切り替えを塞がないので、WebDAV を使わない環境では WebClient サービスの停止も勧める（送信 NTLM の制限はどちらの経路にも効く。変更は利用者・管理者の判断で、ファイル共有などほかの業務への影響を確かめる） |
| Windows でない OS の自動マウント | macOS などで /net の自動マウント（auto_master の /net の行。macOS では既定で有効）を使わない環境では、その行を外して無効にすることを勧める。フックと開始前の記録は /net に届く綴りを止めるが、リンクの連なりや、Claude Code の起動の場所が / か /net の下のときなど、見分けられない綴りがあるため（変更は利用者・管理者の判断） |

### 2.3 Windows の読み取りの規則

- 対象を作業ディレクトリの外に置き、`Read(//c/<パス>/**)` または `Read(C:/<パス>/**)` の形で読み取りを許し、`blockWritesOutsideWorkingDirectories: true` で作業ディレクトリの外への書き込みを止める
- `//C:/` の形（ドライブ文字にコロンを付けた形）は効かないので書かない
- `blockReadsOutsideWorkingDirectories` を有効にしている場合は、起動時の `--settings` で `blockReadsExemptPaths` に対象の綴りをすべて渡す。`--add-dir` で対象を加えると、その対象への書き込みを止める設定が効かなくなる。この場合、対象への書き込みは tree_guard の事後の確認とフックの検査に頼る

### 2.4 実機で確かめたこと

| 項目 | 結果 |
|---|---|
| 版 | Claude Code 2.1.317（Windows 11・Git Bash。確認日 2026-11-22）。macOS は未検証 |
| フックの deny | `claude -p` の、メインとサブエージェント × default・acceptEdits・auto・bypassPermissions の 8 通りで、deny（exit 2）により Bash の呼び出しが止まった。Bash 以外の道具の deny と、JSON の permissionDecision による deny は未確認 |
| ask | 未確認（0.1.0 は ask を使わない） |
| 版の読み取り | `claude --version` は Bash とフックから読めた。最小の PATH では見つからず、そのときは「版不明」と表示する |
| Bash の道具の環境 | `-p` の default で、Bash の道具が起動した子の bash に BASH_ENV・ENV・環境の関数・SHELLOPTS・BASHOPTS・PS4 が無いことを確かめた（Windows・2.1.317・確認日 2026-11-24）。Linux・macOS は未確認 |
| AskUserQuestion の回答の記録 | 確かめた（Windows の対話の CLI と Desktop の Code の面〔Desktop 6.28899.6・同梱の Claude Code 2.1.330〕。確認日 2026-11-30）: PreToolUse の入力に answers は無く、PostToolUse の tool_input.answers は {問の文: 回答}、tool_response は questions と answers を持つ。PreToolUse と PostToolUse の tool_use_id は同じ。auto と bypassPermissions でも質問は利用者に示され、回答を待った。モデルが PreToolUse の入力に先に書いた answers は使われなかった。ほかのフックの updatedInput の answers では、質問が利用者に示されずに、その回答が入った（併用しない。2.2 の「人の承認を代行し得るもの」）。複数選択の形: CLI は label を「, 」でつないだ 1 つの文字列（自由記入も同じ区切りで後ろに付く）、Desktop の Code の面は文字列の配列（自由記入が先頭。tool_response の answers も同じ形）。スクリプトは両方を受ける。版の更新で形や欄が変わったときは、窓の中の B12 が ANSWER_NOT_BOUND で止まるか、AskUserQuestion の呼び出しが止まる（止める側に倒れる） |
| Glob の path と pattern の扱い（波括弧の展開・path と pattern のつなぎ方） | 未確認 |
| Read の file_path の trim（先頭の空白・全角空白・BOM・タブを除いてから開くか） | `-p` の default で、モデルが先頭に空白・全角空白・BOM・タブを付けた file_path は、PreToolUse のフックに渡る前に除かれ、区切りを `\` にした絶対パスになり、その形で開いた（Windows・2.1.317・確認日 2026-11-24）。Linux・macOS は未確認 |
| SessionStart の systemMessage の表示（封印を戻せなかった旨が利用者に見えるか） | `-p` では表示されない（text の出力にも stream-json の本文にも出ず、`--include-hook-events` のフックのイベントの中にだけある。Windows・2.1.317・確認日 2026-11-24）。対話の CLI では、会話の記録に hook_system_message として残る（Windows・確認日 2026-11-30）。Desktop の Code の面では、/clear の後の封印の持ち越しの知らせが表示されなかった（同梱の Claude Code 2.1.341・確認日 2026-12-11）。持ち越しは、最初に止められた道具の理由の文（封印の 2 行）で分かる。CLI の対話での持ち越しの知らせの表示は未確認 |
| SessionEnd・SessionStart のフック（封印を移す・戻す） | `-p` で確かめた（Windows・2.1.317・確認日 2026-11-24）: 始めは source=startup。`--resume <id>` と `--continue` は同じ session_id で source=resume。`--resume <id> --fork-session` は新しい session_id で source=fork（入力に元の id は無く、封印の記録が無いので戻らない）。SessionEnd は reason=other で動いた。対話の CLI（Windows・確認日 2026-11-30）: /exit・Ctrl+C の 2 回・Ctrl+D は SessionEnd の reason=prompt_input_exit。--continue と --resume は同じ session_id で source=resume。/clear は SessionEnd の reason=clear の後に、新しい session_id で source=clear。--continue --fork-session は新しい session_id で source=fork。ターミナルのウィンドウを閉じたときは SessionEnd が来なかった。Desktop の Code の面（6.28899.6・同梱の 2.1.330・確認日 2026-11-30）: セッションを画面で終えると SessionEnd の reason=other。アプリを終えたときは SessionEnd が来ず、再起動の後に開くと同じ session_id で source=resume。未確認: SDK の再開の値。SessionStart は startup・clear のほか（resume・compact・fork・未知の値）で、同じ session_id の記録があれば封印に戻す。SessionEnd が来ない終わり方（ターミナルのウィンドウを閉じる・Desktop のアプリを終える・異常終了）では封印が残る（`incident.md` の 4 章の 5） |
| /clear の形（封印の持ち越し） | 確かめた版（Claude Code 2.1.341・確認日 2026-12-11）の振る舞い: Desktop の Code の面の /clear には 2 つの形があった。背景の作業（サブエージェント）が動いている間は、セッションの中の clear（SessionEnd の reason=clear の後に、新しい session_id で source=clear。封印を持ち越す）。動いていないときは、Desktop が新しいセッションを作る形（SessionEnd の reason=other の後に、新しい session_id で source=startup。新しいセッションは前の会話の文脈を持たず、封印は掛からない）。CLI の対話でも、背景のサブエージェントが動いている間の /clear の後のサブエージェントの道具の呼び出しと完了の知らせは、新しいセッションの session_id で来た。cd の後の /clear では、SessionEnd の cwd は移った先、SessionStart の cwd は元のフォルダだった。フックは、入力の transcript_path の `~/.claude/projects/` の下のフォルダの名前でも結び付ける（`../safety/window.md` の 8 章）。Claude Code 2.1.345（確認日 2026-12-11）で、Desktop の Code の面の cd の後の /clear の、前のセッションの SessionEnd・新しいセッションの SessionStart・新しい session_id のサブエージェントの呼び出しの transcript_path が、どれも同じフォルダを指すことを確かめた（サブエージェントの呼び出しの transcript_path は新しいセッションの会話の記録を指した。CLAUDE_PROJECT_DIR は起動したフォルダのままだった）。CLI の -p（stream-json の /clear）でも、cd の後の /clear をこのフォルダの名前で結び、新しいセッションに封印を持ち越して Bash を封印で止めることを確かめた |
| 背景で動くサブエージェント | 対話のセッションの Agent の道具に run_in_background の欄が無く、サブエージェントは常に背景で動く（Desktop の Code の面〔同梱の Claude Code 2.1.317〕と CLI の対話の会話の記録の道具の定義。確認日 2026-12-08）。`-p`（Windows・2.1.335・確認日 2026-12-09）: run_in_background を入れない Agent は背景で動き、道具の結果は起動の知らせ（Async agent launched）で、最終の応答は完了の知らせで全文が届いた。サブエージェントの道具の呼び出しにも PreToolUse・PostToolUse のフックが掛かり、入力に agent_id と agent_type があった。背景のサブエージェントは許可の確認を出せず、作業ディレクトリの外のファイルの Read は許可されなかった（`-p` の前景も作業ディレクトリの外は許可されなかった）。対話のセッションでの完了の知らせの形と長さの上限・許可の確認の出方は未確認 |
| 利用者の「!」（シェルのモード）の命令 | フックを通らない（PreToolUse が来ない。会話の記録には bash-input と bash-stdout が残る。Windows の対話の CLI・確認日 2026-11-30）。フックが見るのはモデルの道具の呼び出しだけ |

- 動的確認の可否は版ではなく能力（窓を開く前の canary の記録）で決める。版は表示だけに使う

### 2.5 プラグインでは止められないこと

- 対象の設定・フック・MCP は、プラグインが検査する前にハーネスが読み込む。プラグインはこれを止められない
- 対象の設定の BASH_ENV は、本プラグインのフックに限らず、Bash ツールの起動でも読まれ得る。信頼していないリポジトリを作業ディレクトリにして開くこと自体の危険である
- 対象が同梱した実行ファイル（`.venv` の python など）と、対象の設定による PATH・環境変数の差し替えへの対策は、作業ディレクトリの分離・開始前の検査・記録した python だけを使うことである
- bb.sh を起動する Bash の道具の環境に BASH_ENV などがあれば、B03 は窓を開かない。窓を開く前に入り込んだ環境の不備を見つけるためのもので、敵対への備えではない

### 2.6 Claude Desktop（Code の面）

表の [0.2.0] の行は、Cowork の分かれた形（フックが端末、bb.sh が手元の仮想マシンで動く形）の前提で、0.2.0 のために残したもの。0.1.0 では session start か canary check が SURFACE_UNSUPPORTED で止めるので当たらない。

| 項目 | 内容 |
|---|---|
| 使える面 | 0.1.0 で使えるのは、Claude Code の CLI と Claude Desktop の Code の面（Local のセッション）だけ。Cowork（クラウドの形と、手元の仮想マシンの形の両方）・チャット（今の Desktop では Cowork と 1 つの形で、クラウドで動き、フォルダの許可で手元に触れる）・クラウドのセッション（CLAUDE_CODE_REMOTE が true）・入口の値（CLAUDE_CODE_ENTRYPOINT）が cli・sdk-cli・claude-desktop のどれでもない面（値が無いときと、IDE の拡張・Code の面の SSH のセッションなどの確かめていない面を含む）は、session start（B01）か canary check（B03）が SURFACE_UNSUPPORTED で止める。クラウドの Cowork とチャットへの対応は 0.2.0 の予定。シェルの道具（Bash・PowerShell・mcp__workspace__bash）が無い面は、入口のスキルが FT-SF1 だけを出して終える。Code の面の WSL のセッションは対象の外（プラグインを使えない） |
| Code の面で観測したこと | Windows・Desktop 6.28899.6・同梱の Claude Code 2.1.330（確認日 2026-11-30）: 入口の値は claude-desktop、CLAUDE_CODE_SESSION_ATTENDED は 1。フックは端末の Git Bash で動き、フックの cwd・CLAUDE_PROJECT_DIR・入力の cwd は、セッションで開いたフォルダの根。HOME は USERPROFILE と同じ値（空の HOME は見ていない）。権限のモードの既定は、利用者の設定の既定のモード（観測では auto。auto の扱いは 2.2 の「権限モード」）。Desktop だけの道具 mcp__ccd_turn__update_plan・mcp__ccd_turn__wrap_up をモデルが自分で呼ぶ（窓の中と封印のモードで通す。`../safety/window.md` の 3 章）。アップロードしたプラグインは、同梱の Claude Code 2.1.341 の観測（確認日 2026-12-11）では `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になった（2.7 の「有効な bug-bounty の数」） |
| ホーム（Windows） | Windows（Git Bash・Cygwin）では、ホーム側の基点は USERPROFILE の下（`<USERPROFILE>/.claude/.local/plugins/bug-bounty`）だけを使い、HOME の値は見ない（python の Path.home() と同じ場所。Git Bash は、Windows の親から受け取った空の HOME を作業ディレクトリの下の綴りに変えるため）。USERPROFILE が空かフォルダとして無ければ、ホームを確かめられないとして、bb.sh は止め（終了コード 13）、フックは何もしない（canary check〔B03〕は窓を開かない）。フック（hooks.json の一段目・guard.sh・seal.sh・guard.py）と bb.sh は同じ規則。ホーム（.claude）が作業ディレクトリ・CLAUDE_PROJECT_DIR・Cowork の接続したフォルダの下にあると、フックは判定の部品を起動しない（macOS・Linux の CLI は、ホームそのものがその下にあって同じでないときだけ止める。ホームの上のフォルダ〔/Users・/home など〕で起動すると窓が開かず、窓の中の道具の呼び出しも止まるので、ホーム・ホームの下のフォルダ・/ で起動する。Windows の CLI には当てない）。Windows でない OS は今のまま（HOME。空なら同じ扱い） |
| [0.2.0] Cowork の作業フォルダ | Git の外に空の診断用のフォルダ W を作って接続し、対象を W の直下に置く（`../safety/scope-rules.md` の 11 章）。W は固定のローカルのドライブに置き、同期のフォルダ（OneDrive・Dropbox・iCloud Drive・Google Drive など）・ネットワークのドライブ・取り外せるドライブに置かない（フックは窓を開く前に端末の側で置き場所を確かめるが、取り外せる USB の装置と名前を変えた同期のフォルダは見分けられない。端末が Windows・macOS でなければ窓を開かない）。W の中を PATH に入れない（フックが外部の命令の前に PATH から W の下の項目を除くのは綴りの比べで、リンクなどの別の綴りは除けないことがある）。Claude Desktop の設定のフォルダ（`%APPDATA%\Claude`・`~/Library/Application Support/Claude`）を含むフォルダやその下を接続しない。B01 は接続したフォルダの根で実行する（CLAUDE_PROJECT_DIR が使えるとき、フックは W がそれと同じことを求める）。W を人に渡さない（状態と報告書が残る）。macOS の端末は実機で未確認 |
| [0.2.0] Cowork の仮想マシンの前提 | bash・python 3.9 以上（venv の部品つき。Debian 系では python3-venv）・git 2.38 以上・sha256sum か shasum。端末の側にも、フックのための bash（Windows は Git Bash）と python 3.9 以上が要る。B01 は、仮想マシンからプラグインのフォルダ（ルート・hooks・references/safety・references/scripts の下の全部のファイルとフォルダ。__pycache__ を含む）を書き換えられないこと（書き込みの権限が無い・持ち主でない・root でない）を確かめ、書き換えられれば止める。仮想マシンのシェルが root か、プラグインのファイルの持ち主の利用者で動く作りでは Cowork を使えない（実機の観測で確かめる）。マウントの読み取り専用の印は B01 の data.plugin_mount_read_only に記録するだけで、条件にしない |
| [0.2.0] Cowork の外向きの許可先 | 依存の照会と参照資料の点検には、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要る（Team・Enterprise は組織の管理者が決める）。届かなければ結果は未照合（LOOKUP_FAILED）で、「該当なし」ではない。プロキシの環境変数を消す規則は Cowork でも同じ |
| [0.2.0] Cowork でしないこと | 動的確認（この版の範囲外。動的確認は CLI か Code の面で行う）。顧客の資産の依存の照会（外向きの経路に TLS の中継が無いと確かめるまで。CLI か Code の面で照会する） |
| [0.2.0] Cowork かどうかの決め方 | B03 の面の判定の記録か、起動した venv の場所（作業フォルダの基点）のどちらかで Cowork と分かれば、動的確認と顧客の資産の照会をしない。B03 を飛ばしても同じ |

### 2.7 Claude Code の更新のたびに確かめること

/clear の後の封印の持ち越しは、2.4 の「/clear の形」の振る舞いに頼る。Claude Code（Desktop に同梱の版を含む）を更新したら、診断に使う前に次を確かめる。/clear の形が変わっていたら、プラグインがその形に合うまで、診断の途中と直後に /clear しない（診断の後は新しい会話を使う）。有効な bug-bounty が 2 つ以上なら、審査した版の 1 つだけを有効にしてから診断する。

| 項目 | 確かめること |
|---|---|
| Desktop の /clear の形 | 背景の作業（サブエージェント）が動いている間の /clear が、セッションの中の clear（前のセッションの SessionEnd の reason と、新しいセッションの SessionStart の source が clear）のままか。背景の作業があるのに新しいセッションを作る形（reason が other・source が startup）に変わったときは、古い session_id のサブエージェントが動き続けるかを確かめる（動き続けるなら、前のセッションの封印は clear でない終わり方として外れるので、そのサブエージェントの道具の呼び出しが封印の外になる） |
| Desktop の新しいセッションを作る形の /clear | 背景の作業が動いていないときの /clear（新しいセッションを作る形）で、前の会話の文脈とサブエージェントの完了の知らせが、新しいセッションに来ないか（来るなら、その形でも封印の外に前の会話の内容が届く） |
| /clear の後のサブエージェントの呼び出しの session_id | CLI の対話と Desktop の Code の面で、/clear の後のサブエージェントの道具の呼び出しと完了の知らせが、新しいセッションの session_id で来るか |
| /clear の前と後の会話の記録のフォルダ | cd の後の /clear で、フックの入力の transcript_path（前のセッションの SessionEnd・新しいセッションの SessionStart・サブエージェントの呼び出し）が、`~/.claude/projects/` の下の同じフォルダを指すか（別のフォルダになると、cd の後の /clear では封印が結び付かない） |
| 有効な bug-bounty の数 | 有効な bug-bounty が 1 つだけか。Desktop にアップロードしたプラグインは `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になる（`/plugin` で入れた版と、Desktop から同期された版が、両方とも有効になっていないか。2 つが有効だと、診断は窓を開かずに止まる） |

## 3. 運用

| 版 | 項目 |
|---|---|
| 0.1.0 | 実行記録と報告書の保管場所・保持期間・アクセス権を決める（機密として扱う） |
| 0.1.0 | 診断専用のアカウント（読み取り専用の役割・期限付きのトークン）を使う |
| 0.1.0 | プラグインの導入元と版を固定する。更新は審査してから展開する |
| 0.1.0 | 指摘台帳のバックアップは利用者の責任（状態の領域は git の管理外）。作業ツリーを同期するサービスに入る場合は、顧客の機密が同期されることに注意する |
| 0.1.0 | 保存先はリポジトリ優先のため、自社やほかの顧客のデータが同じリポジトリの `.claude/.local/` に並び得る。リポジトリの使い分けに注意する |
| 0.1.0 | 診断の後の作業は新しいセッションで行う（封印）。CLI と Desktop の /clear: 診断の途中と直後に /clear すると、新しいセッションも封印される（/clear を重ねても続く。cd で移った後の /clear も、会話の記録のフォルダで結び付ける〔2.4。Claude Code 2.1.345 で確かめた。版の更新で外れることがあるので 2.7 で確かめる〕。/clear の直後の 1 分ほどは、同じ作業フォルダか、Claude Code を同じフォルダで起動したほかのセッションのサブエージェントの呼び出しも止まることがある）。確かめた版（Claude Code 2.1.341）では、Desktop の Code の面で背景の作業（サブエージェント）が動いていないときの /clear は、Desktop が新しいセッションを作る形になり、封印は掛からなかった（新しい会話と同じ）。背景の作業が動いているかどうか分からないときは /clear せず、新しい会話を使う。/clear の後の新しいセッションに、前の会話の内容やサブエージェントの完了の知らせが来たときは、そのセッションで作業を続けず、新しい会話で作業する。診断の後は新しい会話（Desktop の新しい会話・CLI の新しい起動）を使う。異常終了で残った封印と /clear の持ち越しの記録は `incident.md` の 4 章の 5 の手順で外す |
| 0.1.0 | Claude Code（Desktop に同梱の版を含む）を更新したら、診断に使う前に 2.7 の項目を確かめる |
| 0.2.0（Cowork の分かれた形） | 作業フォルダ W は対象（顧客の資産は顧客）ごとに用意する（登録簿と指摘台帳は W ごとなので、retest は audit と同じ W で行う）。同じ W で別のタスク（「見つけた脆弱性を直して」など）を動かさない。W の `.claude` に設定（settings.json など）・CLAUDE.md・skills などを置かない。W は人に渡さず、同期・バックアップの対象から外す |
| 0.1.0（顧客） | 承諾書（`consent-template.md`。動的確認の項目を除く）・承諾者の確認の手順（`consent-checklist.md`）・データの取扱い（保持・返却・削除）・報告書の宛先と取扱注意を整える |
| 0.1.x（顧客） | 顧客側の周知・顧客の委託先との調整（顧客が行う）・出口の IP の通知・動的確認の項目を整える |
| 0.2.0 | 事前連絡先の一覧を整える |

## 4. 所有確認のトークンを置く

- 自身・自社の公開アドレスの検証環境で active な確認を行うには、配信元に well-known のトークンを置く。置き場所と 5 行の中身は bb.sh（B10）が表示する（`../safety/scope-rules.md` の 7 章）
- トークンは期限 90 日以内で、期限の内は再利用する。個人情報を含めない
- 置けなければ passive な確認だけになる（active は未実施。OWNERSHIP_UNVERIFIED）
- [0.1.x] 顧客の環境では、顧客の管理者に置いてもらう依頼の文面を持つ（0.1.0 は顧客の動的確認をしない）
