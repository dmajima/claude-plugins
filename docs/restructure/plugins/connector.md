# connector の移行の記録（3.2.17 → 4.0.0）

旧構成（main の `plugins/connector`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/connector/core/README.md) にある。

## 1. 動作の差

| 項目 | 旧構成（3.2.17） | 新構成（4.0.0） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex | 加えて Copilot CLI・標準版（Skill 9 件ずつ） | 承認待ちに記載 |
| Skill・コマンド | 9・18 | 同じ。コマンド 18 件の中身は旧構成と同じ（改行コードを除いて一致） | 差なし |
| コマンドの入口 | Claude Code だけ | 同じ。ほかの配布先は、Skill に `operation=<操作 ID>` を渡す（導入手順に書いた） | 差なし（説明を足した） |
| ProjectBoard の Cookie を置く場所（取得回）が未除外のとき | 前の手順（環境の準備）が止まるので、置かれない | 止めない。`run-dir.mjs --create` が標準エラー出力に `ignored: false（…）` を出し、手順の側で「ログイン済みのセッションが入る」ことなど 3 点を、ログインの前に警告する。権限 600 と、終わりに消す動作は同じ | 動作の変更（利用者の決定） |
| 取得回の作成 | Git を見ない（場所とリンクだけ） | Git の中では、作業領域に追跡済みのファイルがあれば `TRACKED_FILES` で止まる。作業先が、いちばん近いリポジトリの `.agent/.local/` の下でないとき（別のリポジトリが入れ子になっている場合を含む）も止まる。標準出力は取得回の名前 1 行のまま。git が要る。Git の外は同じ | 動作の変更（Cookie の置き場の条件を確かめるため） |
| 環境の準備（ailead・ProjectBoard）が未除外のとき | 止まる | `ignored: false` を表示して続ける。ailead は、会議の内容と、共有キーを含む URL を保存することも添えて伝える | 動作の変更（停-02） |
| 保存済みの認証情報（`store.mjs`）が未除外のとき | 止まる | 同じ。例外は広げていない（試験で固定） | 差なし |
| 認証情報のファイルから値を渡す引数 `--private-pipe` | Windows では必ず止まる。Linux では、パイプとソケットに渡す | 引数が無い。値は、本人が環境変数で渡す。`cred_lookup.sh` と `cred_save.sh` は、知らない引数を渡されると、ストアを読まずに、使い方の誤りとして終了コード 2 で止まる（値は出さない）。Linux でこの引数を使っていた人は、環境変数に替える | 動作の変更（利用者の決定） |
| 値を渡す環境変数 | Backlog・TFS・ProjectBoard は、スクリプトが読む名前が手順の各所に分かれている。Slack と Google Drive の連携が無いときは、名前も、トークンを付ける命令も無い | 名前・設定のしかた・届いたかの確かめ方を `credentials-precheck.md` の 4.2 と README にまとめた。Slack は `SLACK_TOKEN`、Google Drive は `GOOGLE_DRIVE_TOKEN` とし、読む命令を `references/mcp-fallback.md` に足した。ストアに項目があっても、変数が無ければ、その名前を伝えて止まる | 手順の明確化（利用者の決定） |
| 値を使ってよいホスト | 手順の上で、ストアの `domains` と対象を照合する。スクリプトは確かめず、どのホスト用の URL も netrc も作る | `APIKEY_HOST`・`TFS_PASS_HOST`・`PB_PASSWORD_HOST` が要る。本人が、値と同じ端末で、その値を使うホストを 1 つ設定する。スクリプト（`scripts/http/value-host.sh`）が、対象のホストと同じか（大文字と小文字だけは区別しない）を、URL・netrc・ログインの本文を作る前に確かめる。違うか、設定が無ければ、何も作らず、何も送らずに止まる。処理を動かす側は、この変数を設定・上書きしない。クラウドの Azure DevOps・Slack・Google Drive は、送り先が決まっているので要らない | 動作の変更（レビュー 3 の 1。main の決定） |
| 接続先を許可する条件 | ストアに登録したホストか、本人が確かめて登録したホスト | 本人が `_HOST` の変数に設定したホストと、代わりの経路の `slack.com`・`www.googleapis.com` を足した | 文面の追加（レビュー 3 の 2） |
| `cred_save.sh` への入力が遅れて届いたとき（Linux） | 「Unavailable」で止まる（標準入力が端末かを `process.stdin` で見ると、待たない読み方に変わるため） | 入力が終わるまで待って保存する | 不具合の修正（旧構成からの不具合） |
| `store.mjs` が起こす git | 名前だけで、置き場のリポジトリを作業ディレクトリにして起こす。Windows では、そこに置かれた `git.exe` が動いた | PATH に絶対パスで書かれた場所から求め、スクリプトの場所で起こす。対象は `-C` で渡す。渡す環境は、共有の部品の `gitEnvironment()` にした | 安全のための変更（旧構成からの不具合） |
| 所有者の違うリポジトリの中のストア（隔離したアカウントで命令を動かす、Windows の Codex など） | 環境変数で信頼（`safe.directory`）を渡されていても、止まる | 渡されていれば使える。渡されていなければ止まる。引き継ぐのは `safe.directory` だけで、除外の一覧を足す設定などは引き継がない。取得回の作成も同じ | 動作の変更（共有の部品に合わせる） |
| ProjectBoard の書き込みで起こす子（`stomp_session.py`） | 名前だけの `bash` を起こす。Windows では、作業ディレクトリの `bash.exe` か、System32 の WSL の `bash.exe` が先に動き、書き込みが失敗した | PATH に絶対パスで書かれた場所から求めて起こす。作業ディレクトリと、Windows のフォルダの中は見ない。見つからなければ、接続する前に終了コード 2 で断る | 不具合の修正と、安全のための変更（旧構成からの不具合） |
| 操作 ID ごとの範囲 | Claude Code のコマンドの文にだけある | 共通の一覧（`references/service-context.md`）に、18 件の「行うこと」と「範囲の外」の表を足した。範囲の外の依頼は行わず、対応する操作 ID を案内して止まる。内容は、コマンドの文から写した | コマンドの無い配布先で、範囲が明確になる |
| 環境の準備・整理の表示 | 英語（`Preview`・`Removed` など） | 日本語（`プレビュー`・`消した` など）。終了コードは同じ | 文面の変更 |
| 作業 ID・ロック・`progress.md` の更新 | 手順の文に従って、モデルが手で行う | 共有スクリプト `work.mjs` が行う。日付はプロジェクトの指定か日本時間、番号は未使用の最小 | 動作の変更（ADR-108） |
| 作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、detached HEAD）での ailead の取得 | 手で作った作業 ID の形のフォルダ（`.agent/.local/work/<作業 ID>/` と `progress.md`）なら、単独でも委譲でも動いた。ほかのフォルダでは、環境の準備が終了コード 1 で止まった（取得のスクリプトだけなら保存できた） | 止まらない。利用者か呼び出し元が指定した、Git の管理下にないフォルダの `workspace/` に保存する。作業 ID と `progress.md` を作らず、引き継ぎと再開ができないことを先に伝える。環境の準備と整理に `--outside-git` を付ける。指定が無く、尋ねられないとき（非対話など）は、OS の一時フォルダの下に作ったその回だけのフォルダに保存し、環境を消して、場所と、共有キーを含む URL の入ったファイルが残ることを伝える | 動作の変更（利用者の決定） |
| 同じ場所での ProjectBoard | 上と同じ形のフォルダなら、スクリプトは動いた | 止まらない。指定されたフォルダの `workspace/` に、環境と取得回を作る。ログイン済みの Cookie は、処理の間だけそこに置き、終わりに消す。共有や同期の対象でないフォルダを頼み、取得回の場所を伝える。残す CSV とレポートは、フォルダの直下に移す。尋ねられないときは、読み取りだけを一時フォルダで行い、取得回と環境を終わりに消す。書き込みは、承認を確かめられないので行わない | 動作の変更（利用者の決定） |
| 同じ場所での、ほかの操作（Backlog・Azure DevOps・GitHub・Slack・Google Drive） | 文面は作業 ID と進捗を前提にするが、スクリプトは使わない | フォルダを尋ねずに行い、結果を会話で返す。書き込みでは、承認の前と、結果が分からないときに、相手の側を読んで、同じものが既に無いかと反映を確かめる。対象と内容の提示、本文の検査、承認は省かない | 手順の明確化（利用者の決定） |
| 作業 ID の無い呼び出し元からの読み取り | 作業 ID と `progress.md` の照合が必須 | 断らない。出力先の指定が無ければ会話で、利用者が指定したフォルダがあればその中のファイルで返す（`taskId` は `null`）。ailead と ProjectBoard は、フォルダの指定が無ければ一時フォルダで続け、ailead は保存した場所を返す | 取り決めの追加（利用者の決定） |
| Node.js 24 以上を使えないとき | 環境の準備と取得回の作成ができない | 行えないのは、ailead の取得と ProjectBoard の操作だけ（未実施と伝える）。認証情報のファイルの照合は飛ばし、環境変数で進む。`local-preflight` は、一覧の表から答える。ほかの操作は行える | 手順の明確化（利用者の決定） |
| ailead の版の記録（`progress.md` の 4 行） | 通常の更新に含める | 共有スクリプトの更新は 1 行しか受けないので、更新の後に主担当が書き足し、`resume` で読み直す。行の形は同じ（meeting-minutes が読むため） | 手順の変更 |
| 動作要件 | Node.js 22 以上、Python 3.9 以上。curl・jq は版の指定なし | Node.js 24、Git 2.26、Bash 4、curl 7.55、jq 1.6、Python 3.11 以上 | 動作要件の変更 |
| Python の依存 | `requests>=2.31.0,<3.0.0` | `requests` 2.34.2 と、その依存 4 件を、版と SHA-256 で固定 | 動作の変更 |
| Python の起動 | `-B` なし | 手順・`run.sh`・`run_via_job.sh` の全てで `-B`。`run_via_job.sh` は、先頭に `-B` を付けて渡されても受ける | 配布物にキャッシュを書かないため |
| `credentials-precheck.md` の 7 節 | 2.1 節の今の内容と合わない「順 1（リポジトリ内ストア）の解決」の説明がある | 「リポジトリの中のストアは、信頼できる作業リポジトリが前提。出所不明のリポジトリを開いた状態で、認証情報の保存・照合を行わない」だけを残した | 文面の訂正 |
| PR などの取得を任せるときの確認（確-01） | 「Git 管理外であることを確認する」 | 「Git が追跡しているファイルが無いことを確認する。除外の設定に入っていないだけなら、止めずに続ける」 | 文面の明確化 |
| 起動の書き方、質問・委譲・スキル起動の道具の名前、Slack・Google Drive の道具の前置き、シェルの選び方 | 本文と資料に 2 ホスト分を並記 | 4 つの `references/host.md`。共通の一覧のスキルの列は `$connector:<名前>` から `connector:<名前>` になった | 文面の変更 |
| `render-check` の本文の「感嘆符」の表記 | 記号をバッククォートで囲んだ形（Claude Code が実行する形） | 「感嘆符」と文字で書く。検査の手順（`references/check-procedures.md`）には、崩さない例が残っている | 文面の変更 |
| 機密の検査の説明にある、URL 埋め込み資格情報の例 | 実際の値に見える形 | `scheme://<user>:<pass>@<host>`。検出する式は同じ | 文面の変更 |
| 取り決めの表 | 今は無い場所（coding の旧いスキルなど 5 行）と、古い操作マーカーの例がある。deep-code-review が頼んでいる 2 つの操作が無い | 無い場所と古い名前を直し、Azure の「PR 一覧取得」と、GitHub の「認証済み利用者の login 取得」を足した。スキルの表と資料もそろえた。`signatures.md` の 4 節は、経緯の表を、呼び出し元が守ることに書き直した | 文面の訂正と追加 |
| README | 2 ホストの説明を 1 つに書く | 配布先ごとの導入手順・制限に分けた。同じ作業ツリーを別のホストで開くと `.agent/.local/` が読まれること、Cookie を短時間置くこと、作業 ID を採れない場所での使い方を足した | 文面の変更 |

ほかのプラグインとの受け渡しの取り決め（`references/delegation-interface.md`・`references/subagent-protocol.md`）は、場所を変えていない。内容を変えたのは、確-01 の 1 文、「両ホスト」を「どのホストでも」にした 3 か所、`subagent-protocol.md` の 3.6 と 5.4 に足した、作業 ID の無い呼び出し元の扱い（利用者の決定）と、上の表の「取り決めの表」の行にあるものだけ。

## 2. 未除外の箇所

| 番号 | 直し方 |
|---|---|
| 停-02（環境の準備と整理） | プラグインの写し 3 本を消し、共有の `scripts/_shared/venv/` を使う。未除外は知らせて続け、追跡済みとリンクは止まる。伝え方は ailead・ProjectBoard の `references/setup.md` に書いた |
| 停-03（`store.mjs`） | 止める条件は変えていない（変えたのは、git の起こし方と、渡された信頼を引き継ぐことだけ）。未除外・追跡済み・リンク・別の索引で止まる。一時ファイルが未除外でも、開く前に止まる |
| 停-04・停-05（その説明） | 未除外の扱いは変えていない。Node.js の版とリンク、値を出さないことと環境変数での渡し方だけを直した |
| 確-01（`subagent-protocol.md`） | 「追跡されていないこと」の確認に書き直した |
| Cookie の取得回 | 1 節のとおり。`run-dir.mjs` は状態を返すだけで、警告は手順（`skills/projectboard/references/setup.md` の「除外の設定に入っていないときの警告」）が行う |

## 3. 保存先の変化

Git の中では無い（CN-01〜CN-11 のまま）。`progress.md` とロックは、共有スクリプトが書く。作業 ID を採れないときは、ailead と ProjectBoard だけが、利用者が指定した、Git の管理下にないフォルダに書く。ailead は `workspace/`（4 ファイル）と、`workspace/.venv` か `workspace/connector/workspace/.venv`（環境）。ProjectBoard は `workspace/.venv`、`workspace/projectboard-XXXXXX/`（処理の間だけ。Cookie を含む）と、フォルダの直下（残す CSV・レポート）。指定が無く、尋ねられないときは、OS の一時フォルダの下に作ったその回だけのフォルダを使う。

## 4. 消したファイルと理由

| ファイル | 理由 |
|---|---|
| `scripts/setup/` の `check-workspace.mjs`・`setup_venv.sh`・`teardown_venv.sh`・`CLAUDE.md` | 共有の `scripts/_shared/venv/` に替えた。使い方は `scripts/CLAUDE.md` の「作業用仮想環境」に書いた |
| `skills/*/evals/demo.sh`（8 本。`local-preflight` には元から無い） | 手順から呼ばれない。ファイルの存在と frontmatter は `validate` が、Bash の構文と `urlkey.py` は新しい試験が確かめる。旧構成のままで動かすと、`azure` の 1 本は既に終了コード 1 になる（本文から消えた道具の名前を探しているため） |
| `skills/github/evals/check-routes.mjs` | 全部を新しい試験へ移した |
| `skills/ailead/scripts/evals/verify_offline.py` | 配布しない試験として `tests/v100/plugins/connector/ailead-scenarios.py` へ移した |

配布されない `evals/` へのリンク 19 か所を消した。

## 5. 旧い試験の行き先

| 旧い試験 | 移した先 | 止めてよいか |
|---|---|---|
| `tests/wave4/connector.mjs` | 「操作の一覧と配布物」「GitHub の経路の判定」。:10 の、deep-code-review の GraphQL の写しとの一致だけは移していない（新構成の deep-code-review に写しが無い） | connector の分は止めてよい |
| `tests/validation/services_fetch.py` | `connector/ailead-unit.py`（22 件の全部。対象の場所の受け取り方だけを変えた） | 止めてよい |
| `verify_offline.py` | `connector/ailead-scenarios.py`（51 の筋書きの全部） | 止めてよい |
| `check-routes.mjs` | 「GitHub の経路の判定」 | 止めてよい |
| `tests/parity/quality.mjs` の connector の分（:37-64、:95-96、:158-215） | 「操作の一覧と配布物」「本人が選んだ認証情報のファイル」 | connector の分は止めてよい |
| `tests/repair/setup.mjs`・`checker.sh`・`portable-scripts.sh` の connector の分 | 「作業用の Python 環境」「Backlog と Azure DevOps の要求の組み立て」「ProjectBoard の通信」 | connector の分は止めてよい |
| `tests/repair/public-fetch.sh` | 移していない。deep-code-review だけの試験で、connector は出てこない | deep-code-review の側で決める |
| `tests/business/services.mjs` の connector の分（github・ailead・projectboard・boardTransport・inlineComment・backlog・store）と、その部品の `services-board.sh`・`services-session.py`・`services-ailead.py`・`services-backlog.sh` | 期待値を、上の各まとまりと `connector/` の `board.sh`・`stomp-guard.py`・`ailead-fake.py` へ移した | connector の分は止めてよい |
| `tests/business/paired/projectboard-safety.mjs`（手動だけ） | 「ProjectBoard の取得回」 | 止めてよい |
| `tests/business/paired/` の評価例の照合（connector は 48 件） | 移していない。旧構成の評価例の本文のハッシュを固定するもので、新構成では評価例を直した | 切替のときに外す |

## 6. 確かめていないこと

手元で確かめていないこと。試験は、CI の Ubuntu と Windows でも、固定した依存を PyPI から入れた環境（Python は 3.12）で動かしている（実機の CLI や Playwright Test の本体が要る数件を除く）。

- 実際のサービスとの通信、ログイン、投稿と反映、認証済みの連携（どれも接続していない）
- 実機のホストと実際のモデルでの起動と、モデルが手順どおりに警告・確認・後始末を行うこと
- 環境変数が、Copilot CLI と標準版のクライアントのシェルまで届くこと。Claude Code 2.1.358 と Codex 0.180.0 の既定の設定では、Windows でも Debian でも届くことを、main が偽の値で実測した（2027-01-02）
- PyPI からの取得と、固定した版での環境の新規作成（試験で使ったのは、用意されていた環境の `requests` 2.34.2）
- 下限の版そのもの。動かしたのは、Bash 5.2.15、jq 1.6 と 1.8.1、git 2.39.5 と 2.41.0。curl は偽物に差し替えた
- meeting-minutes や deep-code-review から、作業 ID なしで頼まれたときの通し（connector の側のスクリプトと手順だけを確かめた）
- 実際のモデルが、作業 ID を採れない場所で手順のとおりに続け、書き込みを重ねないこと
- Copilot CLI と標準版のクライアントでの読み込み（読込器の試験だけ）、デスクトップアプリ、Windows PowerShell 5.1
