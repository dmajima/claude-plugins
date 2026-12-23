# 実行環境と推奨の設定（env-guide）

診断を実行する環境と Claude Code の設定の推奨。どれも申告制で、プラグインは設定の有無を確かめられない（承認画面と実行記録には、申告と検出できた強度を表示する）。宛先の環境区分（local・staging・production）の規則は `../safety/env-classes.md`。

## 1. 実行環境

- 診断専用の環境（端末・コンテナ・VM・別ユーザー）で実行する
- 外への通信を許可リストで絞る。宛先は、診断の照会が api.osv.dev・www.cisa.gov・api.first.org の 3 つの https の 443 番（正本は `../scripts/core/netpolicy.py` の INTEL_HOSTS）、修正後の再確認が承諾した検証環境、参照資料の点検が出典一覧で自動の点検を許した出典の取得先（正本は `../knowledge/sources.json`。点検はメンテナの環境だけで使う）
- 秘密（`~/.aws`・`~/.ssh`・トークンの環境変数）を診断の環境に置かない
- Python は 3.9 以上（3.9 は 2025 年 10 月にサポートが終わったので、推奨は 3.13 以上）。TLS の証明書の確かめと暗号の強さには、どの版でも同じ決まり（3.13 以上の既定と同じか、それより厳しいもの）を付ける。3.9 では、同梱の OpenSSL が古いので厳しい検証で確かめる項目が少なく、OS の全体の設定の暗号の強さも読めないので、効き目の弱い所が残る。3.9.0〜3.9.2 は、ssl の OpenSSL が 1.1.1l より古いと https の送信をしない（3.9 は 3.9.3 以上を使う。`limits.md` の 11 章）。3.13 以上は、同梱の OpenSSL と Unicode の表が新しい。試験で確かめたのは 3.14 と 3.9.8（Windows）。Windows で 3.9 を使うと、パスの長さの上限に当たりやすい（2.8）。同じ対象の audit から retest までは、同じ版の Python で実行する（OS によらない。指摘の指紋と retest の照合が Python の Unicode の表に頼るため。Windows では 3.10 以前と 3.11 以降で対象の鍵も変わる。`limits.md` の 11 章）
- Python の仮想環境を有効にしていない端末から Claude Code を起動する。session start と自己試験（selftest）は、作業フォルダと venv を作る前に、有効な仮想環境（VIRTUAL_ENV・CONDA_PREFIX）と、起動した時の PATH の空・相対の項目（綴りに `.` か `..` の段がある絶対の項目〔`/./`・`/../` を含む・末尾が `/.` か `/..`〕も相対の項目に数える）と、親のフォルダに pyvenv.cfg がある項目（仮想環境の bin・Scripts）を組み込みの命令だけで確かめ、どれかがあれば終了コード 13 で止める（対象の中の python や bash などを動かさないため）。仮想環境を無効にして（deactivate など）PATH を直した端末から起動し直す。フックの環境の PATH は、canary check が同じ規則に作業ディレクトリ・CLAUDE_PROJECT_DIR・フックの入力の cwd の下の項目を足して確かめ、どれかがあれば診断区間を始めない（2.5。作業ディレクトリと CLAUDE_PROJECT_DIR の下の項目は session start では止めず、静的・設定・依存の診断は続く）
- この確かめは、PATH の各項目の親のフォルダに pyvenv.cfg があるかを見るので、各項目の親のフォルダに触れる（`//` で始まる綴りの項目は中を見ない）。ドライブ文字を割り当てたネットワークのドライブや、自動マウントの場所（macOS の /net など）にある項目では、つながるまで待つことがある。つながらない場所の項目は、Claude Code を起動する端末の PATH から外す
- conda の base の環境を自動で有効にする端末では、CONDA_PREFIX があるので、この確かめで止まる。`conda deactivate` で base を無効にした端末から Claude Code を起動する
- 検証環境の側で接続元を制限し、出口の IP を固定する
- 顧客の資産は、顧客ごとに診断専用の環境と保存先を分け、ほかの顧客や自社の作業と混ぜない。顧客のリポジトリは他社のコードなので、診断専用の環境で開く（強い推奨）。端末を暗号化し、契約の終了時に環境ごと破棄する
- CI の環境にモデルの認証情報などの秘密があると、対象リポジトリの設定が診断側で動いたときの危険が大きい。CI は秘密を持たない専用のジョブで動かす

## 2. Claude Code の設定

### 2.1 起動の形

- 推奨: 作業領域を作業ディレクトリにして claude を起動し、対象を絶対パスで指定する（`/anaguma:audit target="<対象の絶対パス>"`）。この形なら対象の設定は読み込まれない
- 作業領域は、対象のリポジトリとは別の空のフォルダでよい（例: ホームの下に作った `anaguma-work`）。作業領域がリポジトリの外なら、保存先はホーム側（`~/.claude/.local/plugins/anaguma/`）になる（リポジトリなら、そのルートの `.claude/.local/plugins/anaguma/`。そのリポジトリの .gitignore が `.claude/.local/` を除外していなければホーム側）
- 診断は新しいセッションで始める。同じ会話で先に対象を読ませると、範囲を登録する段の前にモデルが対象の文言に触れる（スクリプトが「対象を読んだ」と数えるのは bb.sh の段だけ。`../safety/scope-rules.md` の 1 章）
- 対象を作業ディレクトリにした非対話（`-p`）は、受託開発先の顧客の資産と出所不明の資産では開始しない。自分または自社の資産は、対話で確認した基準と一致するときだけ、静的・設定・依存に限って続行する（`../safety/scope-rules.md` の 9 章）
- 基準は、対象の `.claude/`・`.mcp.json`・`.claude-plugin/`・`CLAUDE.md`・`.vscode/` の内容を正規化（改行コード・パス区切り・ファイルの順序）したハッシュ（scope.json の `config_baseline`）。更新は対話でだけ行う。CLAUDE.md を変えただけでも基準から外れ、対話での確認がもう一度要る
- 使い捨ての CI では、基準のハッシュを CI の secrets か変数（コードの外）で渡す。workflow のファイルに書かない。基準を使わない構成として、チェックアウト先を別のディレクトリにし、作業領域で `claude -p` を起動して対象を絶対パスで指定する方法もある
- `-p` での入口のスキル（orchestrator-audit・maintain-references）の起動の扱いは、権限モードで違う。auto の `-p` では、許可の規則を足さずに入口のスキルが起動した（CI の診断はこの形で動かす。権限モードは次の項）。auto でない `-p`（acceptEdits など。参照資料の点検〔`claude -p "/anaguma:check-refs"`。点検はメンテナが必要なときに実行し、定期の実行には登録しない〕をその権限モードで動かすとき）では、入口のスキルの起動が権限の確認になり、起動を事前承認する設定が要る（acceptEdits の `-p` で、`--allowedTools Skill` と、名前で絞った `Skill(anaguma:orchestrator-audit)` で起動できた。probe の起動は事前承認しない。事前承認は安全の担保に数えない）
- 診断（audit・retest）には権限モード auto（`--permission-mode auto`）が要る。対話のセッションも `-p` も同じ。default・acceptEdits では、作業フォルダ（`~/.claude/.local/plugins/anaguma/work/`）への Write が Claude Code の保護（.claude の下への書き込みの確認。sensitive file）の対象になり、Write の許可の規則（`Write(//c/Users/<ユーザー>/.claude/.local/plugins/anaguma/work/**)`）を足しても止まった。ホームの .claude の下と作業ディレクトリの .claude の下のどちらも止まり、ホームの別のフォルダは許可の規則で書けた（Claude Code 2.1.345 の `claude -p`。確認日 2026-12-11）。auto では許可の規則を足さずに診断が進んだ（Claude Code 2.1.317。確認日 2026-11-24）。対話のセッションの default・acceptEdits での確認の出方は確かめていない
- 組織の管理の設定で auto を無効にしている環境（設定の `disableAutoMode`）では、`--permission-mode auto` を付けても default で始まる（Claude Code の公式の文書の settings の `disableAutoMode` の項。確認日 2026-12-12）。この環境は、auto が要る診断に使えない
- auto の残余のリスク: (1) 承認の質問を経ない送信路の起動を、Claude Code の権限の確認で人が止める経路が無い（固定文 FT-S3。補うのは送信路の拒否と、承認と実施の事後の照合） (2) Claude Code が道具の呼び出しの多くを人に確かめずに通す。診断区間の中と封印のモードはフックが道具を絞るが、フックが働かないときは絞らない。診断は診断専用の環境で行い、同じセッションでほかの作業をしない
- acceptEdits の `-p` で効いた許可の規則（スキルとパスの名前で絞れる）: `Skill(anaguma:orchestrator-audit)`・プラグインの references の `Read(//c/<プラグインのパス>/**)`（Windows の形。2.3）・`Bash(bash "<プラグインのパス>/references/scripts/entry/bb.sh":*)`。Skill だけを許すと、references の Read（作業ディレクトリの外）と bb.sh の Bash が権限の確認で止められる。3 つを許しても、上の作業フォルダへの Write で止まる
- 最初の命令（session start）は、入口のスキルの起動の部品（`<プラグインのパス>/skills/orchestrator-audit/references/scripts/start/bb-start.sh`。点検は `skills/maintain-references/references/scripts/start/bb-start.sh`）で起動する。session start を事前に許すときは、その綴りの `Bash(bash "<部品のパス>":*)` も要る（この綴りの規則は実機で未確認）
- 対話のセッション（CLI の対話・Desktop の Code の面）では、診断のサブエージェントは背景で動く（Claude Code の Agent の道具に前景を選ぶ欄が無い。`-p` は packet の指定で前景で動く）。スキルは完了の知らせを待ってから次へ進むので、待つ間に別の作業を頼まない（割り込むと手順が乱れ、診断が止まることがある）。背景のサブエージェントの道具の呼び出しにも診断区間のフックが掛かり、診断の後（診断区間を終えた後）の封印のモードでは、サブエージェントの呼び出しを道具によらず止める（`../safety/window.md` の 8 章）。対象が作業ディレクトリの外にあるとき、背景のサブエージェントの対象の読み取りに許可の確認が出るか、権限のモードで決まるかは、版と権限のモードによる（2.4）

### 2.2 設定の推奨

| 場面 | 推奨 |
|---|---|
| 管理者がいる環境 | allowManagedHooksOnly と、管理者の設定で本プラグインを常に有効にすること（ほかのプロジェクトのフックも止まるので、診断専用の環境でだけ使う）、managed-mcp |
| 個人の環境 | 対象を信頼して開く前に、対象の `.claude/`・`.mcp.json`・`.vscode/` を確かめる |
| 書き込み | `blockWritesOutsideWorkingDirectories`（公式文書で 2.1.314 以降）を有効にする。追加の層であり、対象のコードと設定を変えないことの担保には数えない |
| 権限モード | 診断は auto で実行する（2.1）。bypassPermissions を使わない。auto の残余のリスクは 2.1 と固定文 FT-S3（`../fixed-text/fixed-texts.json`）のとおり |
| 人の承認を代行し得るもの | 利用者が導入した mod（tool.check）・PermissionRequest のフック・AskUserQuestion などの入力を書き換えるフック（updatedInput）は、診断中は無効にするか、管理者の設定で絞る |
| 顧客の資産 | 対象のコードと結果が AI サービスで処理されること（固定文 FT-H2）を、承諾書で顧客に確かめる |
| Windows のリンクの評価 | ローカルのリンクから遠隔の場所への評価（SymlinkEvaluation の L2R）を無効にする（対象にネットワークの場所を指すリンクを仕込まれても、たどった時点の名前解決・SMB・NTLM の認証を起こさないため）。確かめ方と変え方は Microsoft の fsutil behavior の文書に従う（管理者の権限が要る。変更は利用者・管理者の判断で、ほかの業務への影響を確かめる）。開始前の記録（tree snapshot）はリンクの文字列でネットワークの綴りを見つけて止めるが、割り当てたネットワークドライブのドライブ文字を指すリンクは見分けられない。junction の先がさらに遠隔を指すシンボリックリンクに続く連鎖（git などのプログラムが junction をフォルダとして開く場合を含む）も、L2R の無効化で遠隔へ進まなくなる |
| Windows の送信 NTLM と SMB | L2R の無効化はリンクの評価だけに効き、プログラムが UNC などのパスを直接開くことには効かない。補いとして、送信 NTLM の制限（グループ ポリシーの「ネットワーク セキュリティ: NTLM を制限する: リモート サーバーへの送信 NTLM トラフィック」）と、外向きの 445 番の遮断を勧める。445 番の遮断は WebClient（WebDAV）への切り替えを塞がないので、WebDAV を使わない環境では WebClient サービスの停止も勧める（送信 NTLM の制限はどちらの経路にも効く。変更は利用者・管理者の判断で、ファイル共有などほかの業務への影響を確かめる） |
| Windows の長いパス | 長いパスを有効にする（管理者の権限で `LongPathsEnabled` を 1 にする）。有効にできないときは、顧客と対象の名前と作業リポジトリの置き場所を短くする。既定のままでは、深い書き込みが 260 文字（MAX_PATH）を超えて終了コード 13 で止まることがある（2.8） |
| Windows でない OS の自動マウント | macOS などで /net の自動マウント（auto_master の /net の行。macOS では既定で有効）を使わない環境では、その行を外して無効にすることを勧める。フックと開始前の記録は /net に届く綴りを止めるが、リンクの連なりや、Claude Code の起動の場所が / か /net の下のときなど、見分けられない綴りがあるため（変更は利用者・管理者の判断） |

### 2.3 Windows の読み取りの規則

- 対象を作業ディレクトリの外に置き、`Read(//c/<パス>/**)` または `Read(C:/<パス>/**)` の形で読み取りを許し、`blockWritesOutsideWorkingDirectories: true` で作業ディレクトリの外への書き込みを止める
- `//C:/` の形（ドライブ文字にコロンを付けた形）は効かないので書かない
- `blockReadsOutsideWorkingDirectories` を有効にしている場合は、起動時の `--settings` で `blockReadsExemptPaths` に対象の綴りをすべて渡す。`--add-dir` で対象を加えると、その対象への書き込みを止める設定が効かなくなる。この場合、対象への書き込みは tree_guard の事後の確認とフックの検査に頼る

### 2.4 実機で確かめたこと

| 項目 | 結果 |
|---|---|
| 版 | Claude Code 2.1.317（Windows 11・Git Bash。確認日 2026-11-22）。macOS は未検証 |
| フックの deny | `claude -p` の、メインとサブエージェント × default・acceptEdits・auto・bypassPermissions の 8 通りで、deny（exit 2）により Bash の呼び出しが止まった。Bash 以外の道具の deny は未確認（公開の前に、メンテナが `release-checks.md` の 1 章の「フックの設定の読み込みと道具ごとの発火と止め」で、封印の見本を置いた一時のホームで道具ごとに確かめる）。JSON の permissionDecision による deny は未確認（このプラグインのフックは exit 2 で止める） |
| ask | 未確認（0.1.0 は ask を使わない） |
| 版の読み取り | `claude --version` は Bash とフックから読めた。最小の PATH では見つからず、そのときは「版不明」と表示する |
| Bash の道具の環境 | `-p` の default で、Bash の道具が起動した子の bash に BASH_ENV・ENV・環境の関数・SHELLOPTS・BASHOPTS・PS4 が無いことを確かめた（Windows・2.1.317・確認日 2026-11-24）。Linux・macOS は未確認 |
| AskUserQuestion の回答の記録 | 確かめた（Windows の対話の CLI と Desktop の Code の面〔Desktop 6.28899.6・同梱の Claude Code 2.1.330〕。確認日 2026-11-30）: PreToolUse の入力に answers は無く、PostToolUse の tool_input.answers は {問の文: 回答}、tool_response は questions と answers を持つ。PreToolUse と PostToolUse の tool_use_id は同じ。auto と bypassPermissions でも質問は利用者に示され、回答を待った。モデルが PreToolUse の入力に先に書いた answers は使われなかった。ほかのフックの updatedInput の answers では、質問が利用者に示されずに、その回答が入った（併用しない。2.2 の「人の承認を代行し得るもの」）。複数選択の形: CLI は label を「, 」でつないだ 1 つの文字列（自由記入も同じ区切りで後ろに付く）、Desktop の Code の面は文字列の配列（自由記入が先頭。tool_response の answers も同じ形）。スクリプトは両方を受ける。版の更新で形や欄が変わったときは、診断区間の中の ask record が ANSWER_NOT_BOUND で止まるか、AskUserQuestion の呼び出しが止まる（止める側に倒れる） |
| Glob の path と pattern の扱い（波括弧の展開・path と pattern のつなぎ方） | 未確認 |
| Read の file_path の trim（先頭の空白・全角空白・BOM・タブを除いてから開くか） | `-p` の default で、モデルが先頭に空白・全角空白・BOM・タブを付けた file_path は、PreToolUse のフックに渡る前に除かれ、区切りを `\` にした絶対パスになり、その形で開いた（Windows・2.1.317・確認日 2026-11-24）。Linux・macOS は未確認 |
| SessionStart の systemMessage の表示（封印を戻せなかった旨が利用者に見えるか） | `-p` では表示されない（text の出力にも stream-json の本文にも出ず、`--include-hook-events` のフックのイベントの中にだけある。Windows・2.1.317・確認日 2026-11-24）。対話の CLI では、会話の記録に hook_system_message として残る（Windows・確認日 2026-11-30）。Desktop の Code の面では、/clear の後の封印の持ち越しの知らせが表示されなかった（同梱の Claude Code 2.1.341・確認日 2026-12-11）。持ち越しは、最初に止められた道具の理由の文（封印の 2 行）で分かる。CLI の対話での持ち越しの知らせの表示は未確認 |
| SessionEnd・SessionStart のフック（封印を移す・戻す） | `-p` で確かめた（Windows・2.1.317・確認日 2026-11-24）: 始めは source=startup。`--resume <id>` と `--continue` は同じ session_id で source=resume。`--resume <id> --fork-session` は新しい session_id で source=fork（入力に元の id は無く、封印の記録が無いので戻らない）。SessionEnd は reason=other で動いた。対話の CLI（Windows・確認日 2026-11-30）: /exit・Ctrl+C の 2 回・Ctrl+D は SessionEnd の reason=prompt_input_exit。--continue と --resume は同じ session_id で source=resume。/clear は SessionEnd の reason=clear の後に、新しい session_id で source=clear。--continue --fork-session は新しい session_id で source=fork。ターミナルのウィンドウを閉じたときは SessionEnd が来なかった。Desktop の Code の面（6.28899.6・同梱の 2.1.330・確認日 2026-11-30）: セッションを画面で終えると SessionEnd の reason=other。アプリを終えたときは SessionEnd が来ず、再起動の後に開くと同じ session_id で source=resume。未確認: SDK の再開の値。SessionStart は、同じ session_id の記録があれば、source によらず（startup・clear も）封印に戻す（新しいセッション・fork・clear は新しい session_id なので戻すものが無い）。SessionEnd が来ない終わり方（ターミナルのウィンドウを閉じる・Desktop のアプリを終える・異常終了）では封印が残る（`incident.md` の 4 章の先頭の命令で外す。使えないときは 4 章の 5） |
| /clear の形（封印の持ち越し） | 確かめた版（Claude Code 2.1.341・確認日 2026-12-11）の振る舞い: Desktop の Code の面の /clear には 2 つの形があった。背景の作業（サブエージェント）が動いている間は、セッションの中の clear（SessionEnd の reason=clear の後に、新しい session_id で source=clear。封印を持ち越す）。動いていないときは、Desktop が新しいセッションを作る形（SessionEnd の reason=other の後に、新しい session_id で source=startup。新しいセッションは前の会話の文脈を持たず、封印は掛からない）。CLI の対話でも、背景のサブエージェントが動いている間の /clear の後のサブエージェントの道具の呼び出しと完了の知らせは、新しいセッションの session_id で来た。cd の後の /clear では、SessionEnd の cwd は移った先、SessionStart の cwd は元のフォルダだった。フックは、入力の transcript_path の `~/.claude/projects/` の下のフォルダの名前でも結び付ける（`../safety/window.md` の 8 章）。Claude Code 2.1.345（確認日 2026-12-11）で、Desktop の Code の面の cd の後の /clear の、前のセッションの SessionEnd・新しいセッションの SessionStart・新しい session_id のサブエージェントの呼び出しの transcript_path が、どれも同じフォルダを指すことを確かめた（サブエージェントの呼び出しの transcript_path は新しいセッションの会話の記録を指した。CLAUDE_PROJECT_DIR は起動したフォルダのままだった）。CLI の -p（stream-json の /clear）でも、cd の後の /clear をこのフォルダの名前で結び、新しいセッションに封印を持ち越して Bash を封印で止めることを確かめた |
| 背景で動くサブエージェント | 対話のセッションの Agent の道具に run_in_background の欄が無く、サブエージェントは常に背景で動く（Desktop の Code の面〔同梱の Claude Code 2.1.317〕と CLI の対話の会話の記録の道具の定義。確認日 2026-12-08）。`-p`（Windows・2.1.335・確認日 2026-12-09）: run_in_background を入れない Agent は背景で動き、道具の結果は起動の知らせ（Async agent launched）で、最終の応答は完了の知らせで全文が届いた。サブエージェントの道具の呼び出しにも PreToolUse・PostToolUse のフックが掛かり、入力に agent_id と agent_type があった。背景のサブエージェントは許可の確認を出せず、作業ディレクトリの外のファイルの Read は許可されなかった（`-p` の前景も作業ディレクトリの外は許可されなかった）。対話のセッションでの完了の知らせの形と長さの上限・許可の確認の出方は未確認 |
| 利用者の「!」（シェルのモード）の命令 | フックを通らない（PreToolUse が来ない。会話の記録には bash-input と bash-stdout が残る。Windows の対話の CLI・確認日 2026-11-30）。フックが見るのはモデルの道具の呼び出しだけ |

- 動的確認の可否は版ではなく能力（診断区間を始める前の canary の記録）で決める。版は表示だけに使う

### 2.5 プラグインでは止められないこと

- 対象の設定・フック・MCP は、プラグインが検査する前にハーネスが読み込む。プラグインはこれを止められない
- 対象の設定の BASH_ENV は、本プラグインのフックに限らず、Bash ツールの起動でも読まれ得る。信頼していないリポジトリを作業ディレクトリにして開くこと自体の危険である
- 対象が同梱した実行ファイル（`.venv` の python など）と、対象の設定による PATH・環境変数の差し替えへの対策は、作業ディレクトリの分離・開始前の検査・記録した python だけを使うことである
- PATH の整え: bb.sh・setup_venv.sh・teardown_venv.sh は、最初の外部の命令の前に、PATH から空・相対の項目と、作業ディレクトリ（PWD）・CLAUDE_PROJECT_DIR の下の項目を除く（作業ディレクトリ〔対象のリポジトリのこともある〕とその下の bin・node_modules/.bin・有効にした venv などに置かれた date・sha256sum・python3 などを動かさない）。下にあるかは綴りで比べる（Windows と macOS は大文字と小文字を区別しない。Git Bash では、その場所に cd した後の綴りも比べる）。根（/・ドライブの根）とホーム（とその上の場所）は除く基準にしない（作業ディレクトリが根やホームのときに PATH の項目を全部除かないため。Windows では利用者ごとの Python がホームの下にあるため）。項目が残らなければ PATH を /dev/null にする（空の PATH は作業ディレクトリを探す）。リンクなどの別の綴りで作業ディレクトリの中を指す項目は除けないことがあるので、対象の中のフォルダを PATH に入れない
- フック（guard.sh・seal.sh）は、外部の命令（date・mv・rm・mkdir・sha256sum など）を、すべて `command -p` で標準の PATH から引く（PATH の中身によらず標準の場所の命令だけが動く。標準の場所に命令が無い環境では止める側に倒れる。ただし、命令が使えた間に終えて移した封印は、命令が使えなくなった後に再開しても戻せず、そのセッションは封印の外になる。`limits.md` の 1 章）。guard.sh は、python を起こす直前にだけ、python の段の子に渡す PATH を上と同じ規則で整え、フックの入力の cwd の下と、診断区間の印の対象の実体パスの下（綴りだけで比べる）の項目も除く。フックは対象の場所へ cd しない（つながらないネットワークのドライブの対象でも、フックが待たない）。そのセッション自身の作業ディレクトリへ cd するのは、guard.sh が python を起こす直前だけ（seal.sh は最初に cd / で離れる）で、診断区間の中で python の段に回る呼び出しはその cd を待つので、作業ディレクトリはローカルのディスクに置く（`../safety/window.md` の 2 章）
- 端末の PATH の先頭に対象の中の bash などがある場合は、スキルが Bash の道具で実行する bb.sh の命令（`bash "<ENTRY>" …`）で、プラグインの確かめより先にそれが使われるため、止められない。対象の中のフォルダを PATH に入れた端末から Claude Code を起動しない（session start の仮想環境と PATH の確かめは 1 章）
- フックの命令（`../../adapters/claude-code.json` の command）は、Claude Code が起こした bash 自身（`$BASH`）を特権モード（`-p`）で起こして入口のスクリプトを動かし、PATH で bash を探さない（上の項はフックには当たらない。入口の bash は、環境の関数・SHELLOPTS・BASHOPTS と、BASH_ENV・ENV が指す起動ファイルを読まない。Claude Code がフックに bash 以外のシェルを使うと、フックは何も止めずに終わり、canary check が診断区間を始めない。外側の bash に効く SHELLOPTS の noexec と BASH_ENV の中の exit は塞げない。`limits.md` の 1 章）。PATH に空・相対の項目（`.` を含む。綴りに `.` か `..` の段がある項目も）か、作業ディレクトリ・CLAUDE_PROJECT_DIR・フックの入力の cwd の下の項目か、仮想環境の中の項目があると、上の項のとおり bb.sh の命令の bash にそこの bash が当たり得るので、canary の段のフックがフックの環境の PATH（ふつうは Bash の道具と同じ項目を持つ）を確かめ、そのような PATH なら記録に印を残し、canary check は診断区間を始めない（静的・設定・依存の診断は続き、検証環境への動的確認は HOOK_NOT_CONFIRMED で行わない。端末の PATH の空・相対の項目と仮想環境の中の項目は session start が止める。1 章）。作業ディレクトリを指す項目を、Claude Code を起動する端末の PATH に置かない。PATH の不備を見つける確かめで、敵対への備えではない
- bb.sh を起動する Bash の道具の環境に BASH_ENV などがあれば、canary check は診断区間を始めない。診断区間を始める前に入り込んだ環境の不備を見つけるためのもので、敵対への備えではない

### 2.6 Claude Desktop（Code の面）

| 項目 | 内容 |
|---|---|
| 使える面 | 0.1.0 で使えるのは、Claude Code の CLI と Claude Desktop の Code の面（Local のセッション）だけ。Cowork（クラウドの形と、手元の仮想マシンの形の両方）とチャットは対象の外で、検出して止める。シェルの道具（Bash・PowerShell の 2 つの名前だけを数える。Cowork の mcp__workspace__bash は数えない）が無い面は、入口のスキルが FT-SF1 だけを出して終える。シェルの道具があっても、クラウドのセッション（CLAUDE_CODE_REMOTE が true）と、入口の値（CLAUDE_CODE_ENTRYPOINT）が cli・sdk-cli・claude-desktop のどれでもない面（値が無いときと、IDE の拡張・Code の面の SSH のセッションなどの確かめていない面を含む）は、session start か canary check が SURFACE_UNSUPPORTED で止める（`../safety/window.md` の 11 章）。Code の面の WSL のセッションは対象の外（プラグインを使えない）。Codex はこの版では対象の外（2.9） |
| Code の面で観測したこと | Windows・Desktop 6.28899.6・同梱の Claude Code 2.1.330（確認日 2026-11-30）: 入口の値は claude-desktop、CLAUDE_CODE_SESSION_ATTENDED は 1。フックは端末の Git Bash で動き、フックの cwd・CLAUDE_PROJECT_DIR・入力の cwd は、セッションで開いたフォルダの根。HOME は USERPROFILE と同じ値（空の HOME は見ていない）。権限のモードの既定は、利用者の設定の既定のモード（観測では auto。auto の扱いは 2.2 の「権限モード」）。Desktop だけの道具 mcp__ccd_turn__update_plan・mcp__ccd_turn__wrap_up をモデルが自分で呼ぶ（フックの環境の入口の値が claude-desktop のときだけ、診断区間の中と封印のモードで通す。ほかの面〔CLI など〕では許可名の外として止める。`../safety/window.md` の 3 章）。アップロードしたプラグインは、同梱の Claude Code 2.1.341 の観測（確認日 2026-12-11）では `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になった（2 つが有効だと canary check が診断区間を始めずに続け、検証環境への動的確認をしないので、片方だけを有効にする） |
| ホーム（Windows） | Windows（Git Bash・Cygwin）では、ホーム側の基点は USERPROFILE の下（`<USERPROFILE>/.claude/.local/plugins/anaguma`）だけを使い、HOME の値は見ない（python の Path.home() と同じ場所。Git Bash は、Windows の親から受け取った空の HOME を作業ディレクトリの下の綴りに変えるため）。USERPROFILE が空かフォルダとして無ければ、ホームを確かめられないとして、bb.sh は止め（終了コード 13）、フックは何もしない（canary check は診断区間を始めない）。フック（入口のスクリプト〔一段目〕・guard.sh・seal.sh・guard.py）と bb.sh は同じ規則。macOS・Linux では、ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・フックの入力の cwd の下にあって同じでないと、フックは判定の部品を起動しない（ホームの上のフォルダ〔/Users・/home など〕で起動すると診断区間が始まらず、診断区間の中の道具の呼び出しも止まるので、ホーム・ホームの下のフォルダ・/ で起動する。Windows には当てない）。Windows でない OS は今のまま（HOME。空なら同じ扱い） |

### 2.7 Claude Code の更新と版

Claude Code の版によって振る舞いが変わる所（/clear の形・フックの入力・道具の欄と回答の形）は、メンテナがリリースの前に確かめる（`release-checks.md`）。利用者は、確かめた版（`release-checks.md` の 4 章の記録と、この文書の 2.4）と比べる。それより新しい版で診断が止まるときは、Issue で知らせる。Claude Desktop にアップロードしたプラグインと CLI で入れたプラグインの 2 つが有効なときは、審査した版の 1 つだけを有効にしてから診断する。

### 2.8 Windows の長いパス

- Windows の既定（長いパスが無効）では、ファイルは 259 文字まで、フォルダは 247 文字までのパスにしか作れない（MAX_PATH の 260 文字は終端を含む）。保存先の深い書き込みがこれを超えると、その命令は終了コード 13 で止まる（止める側に倒れる）
- 保存先の基点: ホーム側は `C:\Users\<利用者名>\.claude\.local\plugins\anaguma`（40 文字 + 利用者名の字数）。作業リポジトリ側（作業ディレクトリのリポジトリが保存先を git の除外にしているとき）は `<リポジトリ>\.claude\.local\plugins\anaguma`（リポジトリのパス + 31 文字）
- いちばん深い書き込みは断片のファイル（`…\evidence\<指摘の ID>\<64 桁>.txt`）で、基点の下に、顧客なし（`\targets\<対象名>\…`）で最大 147 文字、顧客あり（`\customers\<顧客名>\targets\<対象名>\…`）で最大 199 文字を足した長さになる。対象名と顧客名は、名前から作る英小文字と数字の綴り（32 文字まで。日本語だけの名前は短くなる）に「-」と鍵の先頭 8 桁を足した最大 41 文字。指摘の ID は 16〜18 文字。作業フォルダ（`work\<run_id>\…`）と制御面（`control\<session_id>\…`）は、これより浅い
- 報告書と承諾の保存先（`<対象のリポジトリ>\.agent\.local\plugins\anaguma\<対象の名前>\…`。リポジトリでない対象はホームの下）は、診断の記録より浅い。いちばん深い書き込みは HTML の報告書で、対象のリポジトリのパスに、対象の名前が 20 文字なら約 110 文字、64 文字（名前の上限）なら約 200 文字を足した長さになる
- 収まる目安: 顧客なしは基点が 112 文字以下（ホームかリポジトリのパスが 81 文字以下）、顧客ありは 60 文字以下（同じく 29 文字以下）。顧客と対象の名前がどちらも長いとき、ホーム側では利用者名が 20 文字を超えたところで、作業リポジトリ側ではリポジトリのパスが 29 文字を超えたところで上限に届く（作業リポジトリ側のほうが当たりやすい）。フォルダの上限は、顧客ありで基点が 117 文字を超えたときに届く
- 止まったときの表示（封筒の display の 1 行目。数字は例）: 「一時ファイルを作れません: FileNotFoundError（パスが 262 文字で、Windows で長いパスを使えないときの上限（260 文字）に届きます。長いパスを有効にするか、ホーム・作業の場所・顧客と対象の名前を短くしてください）」。初めの語は書き込みの種類で「置き換えられません」「フォルダを作れません」「基点を作れません」「追記のために開けません」「作れません」に変わり、フォルダでは上限が 248 文字と出る。長さのほかの理由の失敗は長さだけを示す（例「一時ファイルを作れません: PermissionError（パスは 85 文字）」）。保存先の書き込みと読み取りのほかの拒否（経路のリンク・無い・フォルダでない・基点の外・対象の配下など）の表示も、種類の文とパスの長さだけを出す（例「経路にリンクがあります（パスは 85 文字）」「書き込みの基点の外です（パスは 60 文字）」）。どの文にもパスそのものは出さないので、どこで止まったかは、保存先の基点（ホーム側と作業リポジトリ側。この節の 2 つ目の項目）の下のリンクと置き場所を確かめる。Windows では、N を Windows の数え方（UTF-16 の単位。絵文字などの補助面の文字は 2 と数える）で数え、上限の判定と表示に同じ数を使う
- 長いパスを有効にする: 管理者の権限で、レジストリの `HKLM\SYSTEM\CurrentControlSet\Control\FileSystem` の `LongPathsEnabled`（DWORD）を 1 にする（グループ ポリシーの「コンピューターの構成 > 管理用テンプレート > システム > ファイル システム > Win32 の長いパスを有効にする」でも同じ。Python の公式のインストーラーの最後の「Disable path length limit」も同じ値にする）。設定の後は、端末と Claude Code を起動し直す（Windows の再起動が要るかは確かめていない。起動し直しても効かないときは、Windows を再起動する）。アプリの側にも長いパスの対応（実行ファイルの manifest の longPathAware）が要り、python.exe は 3.6 から持つ
- LongPathsEnabled を 1 にしても、260 文字を超えるパスを扱えない python があった（2026-12-13、Windows 11・pyenv-win で入れた Python 3.9.8 で観測。同じ機械の 3.14.4 は扱えた。理由は確かめていない）。設定しても終了コード 13 で止まるときは、新しい版の python（推奨は 3.13 以上）を使うか、パスを短くする
- 有効にできないときの短くし方（勧める順）: (1) 顧客の名前と対象のフォルダの名前を短くする（顧客ありは最大 52 文字深くなる。対象の鍵は実体パスから、顧客のフォルダは登録した名前から決まるので、診断の途中で名前を変えると別の対象・別の顧客になる。新しく診断を始めるときに行う） (2) 作業リポジトリ側の保存先を使っているなら、作業リポジトリを浅い場所（例: `C:\src\<名前>`）に置く (3) ホーム側の基点は利用者名で決まり、短くしにくい（利用者名を変えることは勧めない）。上の 2 つで足りないときは、長いパスを有効にする

### 2.9 Codex（この版）

- Codex（CLI・desktop・IDE の拡張）は、この版では対象の外（Codex には 0.2.0 で対応する予定）。入れることはできるが、8 つのスキルは Codex で読み込まれると、本文の冒頭の決まりで、命令を実行せずに固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに出して終える（承諾のない第三者の資産の診断の依頼では、入口の 2 つのスキルは断りの 1 文を出す。`../hosts/codex.md`）
- 予備の守りとして、モデルが開始の命令を実行しても、B01（参照資料の点検は C1）が、作業フォルダもホームの下のものも作る前に SURFACE_UNSUPPORTED（細目 host_codex）で止める（ほかの bb.sh の命令と selftest も、サブコマンドによらず同じく止める）。見分けるのは、bb.sh の環境に CODEX_THREAD_ID と CODEX_TOOL_CALL_ID の両方があり、どちらも空でないこと（クラウドの印と入口の値より先に見るので、ほかの細目にならない。環境変数だけの見分けなので境界ではない。`limits.md` の 12 章）
- この版の Codex のフックは信頼しない（何もしないので、信頼しても守りは増えない。Windows で信頼すると、道具の呼び出しごとにフックの失敗と待ちが出得る。`limits.md` の 12 章）。診断は Claude Code の CLI か、Claude Desktop の Code の面で行う

## 3. 運用

- 実行記録と報告書の保管場所・保持期間・アクセス権を決める（機密として扱う）
- 報告書と承諾の記録は、対象のリポジトリの `.agent/.local/plugins/anaguma/` の下にできる。対象の .gitignore に `/.agent/.local/` の行を入れておく（入っていなければ、診断の終わりに警告が出る。プラグインは .gitignore を変えない）。リポジトリをフォルダごと写す・納品するときは、このフォルダを外す。`git clean -fdx` などで消えるので、残す報告書と承諾の記録は別の場所にも写す
- 診断専用のアカウント（読み取り専用の役割・期限付きのトークン）を使う
- プラグインの導入元と版を固定する。更新は審査してから展開する（版の固定は、マーケットプレイスをリリースのタグ〔`anaguma--v<版>`〕かコミットの完全な SHA に固定する形で、同じマーケットプレイスのほかのプラグインも一緒に固定される。前の版への戻し方は `incident.md` の 9 章）
- 指摘台帳のバックアップは利用者の責任（状態の領域は git の管理外）。作業ツリーを同期するサービスに入る場合は、顧客の機密が同期されることに注意する
- 保存先はリポジトリ優先のため、自社やほかの顧客のデータが同じリポジトリの `.claude/.local/` に並び得る。リポジトリの使い分けに注意する
- 診断の後の作業は新しいセッションで行う（封印。CLI は起動し直し、Claude Desktop は新しい会話）。診断の途中と直後に /clear しない（/clear の後の新しいセッションにも封印が掛かることがある。形と限界は `limits.md` の 3 章）。異常終了で残った封印は `incident.md` の 4 章の先頭の命令（使えないときは 4 章の 5）で、/clear の持ち越しの記録は 4 章の 5 の手順で外す
- 受託開発先の顧客の資産では、承諾書（`consent-template.md`）・承諾者の確認の手順（`consent-checklist.md`）・データの取扱い（保持・返却・削除）・報告書の宛先と取扱注意を整える。顧客の環境の動的確認は行わない

## 4. 所有確認のトークンを置く

- 自分または自社の資産の公開アドレスの検証環境で active な確認を行うには、配信元に well-known のトークンを置く。置き場所と 5 行の中身は bb.sh（scope token）が表示する（`../safety/scope-rules.md` の 7 章）
- トークンは期限 90 日以内で、期限の内は再利用する。個人情報を含めない
- 置けなければ passive な確認だけになる（active は未実施。OWNERSHIP_UNVERIFIED）
- 受託開発先の顧客の環境には置かない（顧客の環境の動的確認は行わない）

## 5. retest の初回の準備

`/anaguma:retest` は、直した後のコードの静的な再検査を準備なしで行う。自分または自社の検証環境（local・staging）への動的確認（GET・HEAD だけ）もするときは、最初の retest で動的環境を登録する（`../safety/env-classes.md` の 4 章）。登録の順と、用意するものは次のとおり。

| 順 | 聞かれること | 用意するもの |
|---|---|---|
| 1 | 宛先の入力（1 メッセージ） | 検証環境の URL（http か https の 1 つ）。任意で、本番のホスト（書いたホストには送らない）・許可するアドレスの範囲（プライベートアドレスの検証環境は CIDR）・版の取り方。検証環境が無いときと、静的の再検査だけでよいときは、登録しないと答える（静的の再検査だけで進む） |
| 2 | 質問（1 回目） | そのホストの OS・Web サーバの設定を自社の担当者が変更できるか（できる / 一部だけ / できない・分からない。最後の答えでは登録せず、動的確認を行わない）と、環境の条件（本番データの複製を含まず、実在の外部連携先に接続せず、本番とデータ・認証情報を共有していないか）。公開アドレスなら所有確認の方法も聞かれる |
| 3 | 質問（2 回目。1 回目で「一部だけ」と答えたときだけ） | 前段の層（マネージド・SaaS・WAF・CDN）の有無と、関与する第三者（運用委託・取引先やグループ会社の環境） |
| 4 | 検証環境の承諾の記録（1 メッセージ） | 承諾者の役割・承諾の根拠の識別子（稟議・チケット・契約書の番号など。自社が単独で管理する検証環境に限り「参照なし（自己申告）」と書ける）。期間は聞かない。氏名は書かず役割で書く |
| 5 | 所有確認のトークン（公開アドレスで「これから配置」と答えたとき） | bb.sh が示す置き場所に 5 行のトークンを置く（4 章） |
| 6 | 計画の承認 | 計画を作ってから 10 分（600 秒）以内に答える。過ぎると、その実行では動的確認を行わず、静的の再検査を続ける |

- 版の取り方は「header 応答ヘッダの名前 正規表現」か「path / で始まる経路 正規表現」で書く（例: `header X-App-Version (.+)`）。最初の組（組が無ければ一致の全体）が版の識別子になる。認証・セッションの値を運ぶヘッダ（Set-Cookie・Authorization など）からは取らない。書かなければ版の確認は申告のみで、動的確認で解消しても確度は「再現済み」にならない
- 版の取り方の正規表現に、Python の版によって読み方の違う書き方（所有の量指定・`(?>…)`・`\z`・`\N{…}`・式の途中の `(?i)` などのフラグ・フラグの x と t・条件の組 `(?(…)…)`・ASCII でない組の名前）は使えない（登録で断り、VERSION_UNVERIFIED。動的確認の送信路もその取り方では版を取らない）。式の先頭の `(?i)` などの全体のフラグ・`(?i:…)`・`(?:…)`・ASCII の名前の組・先読みと後読みは使える
- local（ループバック。自分が端末で起動したプロセスで、転送ではないもの）は、登録の質問を出さない。local の申告は計画の承認で 1 回記録する
- 受託開発先の顧客の環境と本番相当の環境は、動的確認を行わない（静的の再検査で判定する）。SQL 注入とパス・トラバーサルは、検証環境でも動的に確かめず、静的の再検査で判定する
- 質問（AskUserQuestion）の回数は、初回の local 以外で 2 回（3 の質問を出したときは 3 回）。宛先と承諾の入力とトークンの返事は、回数に数えない
