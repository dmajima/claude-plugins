# 互換表

ホストごとの事実と、実測の結果。資料だけで分かったことと、実機で確かめたことを分ける。

## 1. 対象

| ホスト | 認識する規格（Agent Plugins）の版（資料） | 最低対応版 | 根拠（資料） | 実測した版 |
|---|---|---|---|---|
| Claude Code | なし。公式の資料に規格への言及が無いので、独自の形式で配る | 2.1.295 | フックの `onFailure` を指定できる最初の版 | 2.1.358 |
| Codex | v1.0.0 だけ（固定したコミットの実装）。v1.1.0 を宣言したパッケージは読まない | 0.175.0 | 標準形式のフックを読む最初の版。それより前は、警告なしに 0 件になる | 0.180.0 |
| GitHub Copilot CLI | v1.0.0 と v1.1.0。v1.0.0 は 1.0.74 から | 1.0.129 | 未知の項目を持つ Skill を読み飛ばさなくなった版 | なし（未実測） |

固定した規格のコミットと取得日は [standards.md](standards.md) にある。

最低対応版は機能上の下限で、その版での試験はしていない。間の版は未確認。macOS は対象外（未実測）。Claude Code の Windows は、Git Bash があることを条件にする。

## 2. ランチャーの起こし方（実測。2027-01-02）

パスに空白と日本語を含む場所に、候補のカタログから導入して確かめた。モデルは模擬。2026-12-26 に初めて確かめ、起こす行とランチャーを直した後に、もう一度行った。

| ホスト | OS（sh の実体） | 起こし方 | 結果 |
|---|---|---|---|
| Claude Code 2.1.358 | Windows 11（Git Bash） | `/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" …`、`shell: bash` | 起動した |
| Claude Code 2.1.358 | Debian 12（dash） | 同じ | 起動した。`shell: bash` と書いても、`/bin/sh -c` から起こされる |
| Claude Code 2.1.358 | Fedora 43（bash） | 同じ | 起動した |
| Codex 0.180.0 | Windows 11 | `commandWindows`: `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "${PLUGIN_ROOT}/scripts/_shared/launch/launch.ps1" …` | 起動した |
| Codex 0.180.0 | Debian 12（dash） | `command`: `/bin/bash -p "${PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" …` | 起動した |
| Codex 0.180.0 | Fedora 43（bash） | 同じ | 起動した |
| Claude Code | Windows 11（Git Bash なし） | — | 未実施。対象外の環境。試験の端末では、環境変数で隠しても Git Bash が見つかり、再現できない。外すには、利用者の環境を変えることになる |
| Copilot CLI | Windows・Linux | `bash` と `powershell` の欄に分ける | 未実施（フェーズ 1 では実測しない） |

固定した決まり（引数、目印、終了コード、理由コード）は [contracts.md](contracts.md) の 5 章。変えると、フックを持つ全てのプラグインの版が上がる。

### 2.1 確かめた防護（ランチャー単体。Windows と Linux）

`tests/v100/launch/` が自動で確かめる。

- PATH の、相対の項目・作業ディレクトリ・プロジェクト・その Git のルートの配下・UNC にある偽の `node`・`bash`・`powershell` を起こさない。短い名前（8.3 形式）、大小文字の違い、リンク、仮のドライブ文字（`subst`）、Git Bash の別名（`/tmp` など）を通しても同じ。
- `NODE_OPTIONS`、`HOME`・`USERPROFILE`、`OSTYPE` の上書きが効かない。
- 目印が 1 つも無ければ、`node` が無くても 0 で終える。守りは、`node` が無い・作業ディレクトリかホームを求められない・目印を読めない・入口が失敗した・入口か部品のファイルが空か途中で切れている、のどれでも 2 で終える。
- 利用者のホームに入れた `node` は、ホームを開いたときも、ホームが Git のリポジトリのときも使う。ホームの下の、開いたリポジトリの中のものは使わない。
- 守りのほかのフックを起こせないときは、`SessionStart` でだけ、利用者に知らせる文を標準出力に書く。
- 入口は、答えた後に固まらない。V8 の翻訳のスレッドと、`process.exit()` の後片付けが、互いを待つことがある（2027-01-02 に、Debian 12 と Node.js 24.24.0 の全試験の中で見つけた）。関数をたくさん温め、大きなメモリを持ってから答える 54 通りの条件で測ると、前のランチャーの形では、Debian 12 で 2,160 回中 125 回、Windows 11 で 810 回中 33 回が終わらなかった（多い条件では 7 割）。裏のスレッドを使わせない今の形では、どちらも 0 回。ふつうの大きさの入力では、前の形でも 8 万回で 0 回だった。

### 2.2 守りの停止（実測。2027-01-02）

守りを持つ合成の検体（`tests/v100/hosts/guard.mjs`）を導入して確かめた。どのホストでも、`onFailure` は `block`。

結果は、Claude Code 2.1.358 と Codex 0.180.0 の両方で同じだった。

| 場面 | Windows 11 | Debian 12・Fedora 43 |
|---|---|---|
| 通すと判定した | 道具が動く | 同じ |
| 止めると判定した | 止まる。理由がモデルに届く | 同じ |
| 判定できずに止めた | 止まる。プラグインの名前・理由コード・直し方が、モデルに届く。ホストが付ける登録の行にも、記録の置き場所は無い | 同じ |
| 判定の途中の失敗、1 での終了、決まりに無い結果 | 止まる | 同じ |
| 時間内に判定できない（同期の処理で止まった場合） | 止まる（`TIME_LIMIT`） | 同じ |
| 入口のファイルが空（更新の途中で切れた配布物） | 止まる（`ENTRY_FAILED 0`） | 同じ |
| `node` が無い | 止まる（`NODE_MISSING`） | 同じ |
| 守る対象が無く、`node` も無い | 道具が動く | 同じ |
| 守る対象があり、`node` が無い | 未実施。利用者のホームに目印を置くので、使い捨ての環境だけで動かす | 止まる（`NODE_MISSING`） |
| anaguma の配布物で、診断の封印があるセッションの道具の呼び出し（`tests/v100/hosts/anaguma.mjs`） | 未実施。同じ理由 | Debian 12 で止まり、理由がモデルに届く。ほかのセッションは止まらない。Fedora は未実施 |

守りを持つプラグインでの実測は、そのプラグインを切り替える前に行う。

### 2.3 塞げない限界

| 場合 | 起きること |
|---|---|
| 開いたリポジトリの設定が、フックの環境変数を上書きできるホストで、外側のシェルやインタープリターが読む変数（`BASH_ENV`・`LD_PRELOAD`・`COR_PROFILER`・`SHELLOPTS` など）を書き換えられた | 起動の行に届く前に終わり、フックが動かない。変数によっては、そこに書かれた命令が動く。プラグインの側からは防げない。知らないリポジトリを開くときの信頼の確認は、ホストの機能に頼る |
| Codex のフックが、未承認・無効・再承認待ち | 資料では、フックが動かず、`onFailure` も効かない。実機では確かめていない（4 章） |
| グループポリシーで、PowerShell の実行の方針が決められている | `-ExecutionPolicy Bypass` が効かず、Codex（Windows）のフックが起動できないことがある。助言は通り、守りは止まる |
| Git Bash の無い Windows の Claude Code（対象外） | 起動の行が PowerShell に渡り、`/bin/bash` が、今のドライブの `\bin\bash.exe` として探され得る。その場所に書ける利用者がいる端末では、偽物が動き得る |
| 利用者のホームそのものを開いたか、ホームが Git のリポジトリのときに、その下の、別のリポジトリでないフォルダを開いた | PATH にある、ホームの下の `node` を使う（ホームに入れた Node.js を使えるようにするため）。そこに置かれたものが偽物でも動く。書けるのは、利用者のアカウントで動くプログラムだけ |
| 登録（`hooks.json`）か、ランチャーのファイル（`launch.sh`・`launch.ps1`）が空になった（ディスクの障害など） | 何も起こされないまま通り、守りも外れる。入口から先のファイルなら、守りは止まる |
| ネットワークドライブの文字か、Linux の bind mount が、開いたリポジトリの下位を指していて、PATH がそこを通る | 範囲の中だと見分けられない。別名を作れるのは、利用者か管理者だけ |
| 仮のドライブ文字（`subst`）の先が、端末の文字コードで書けない字を含む（Windows の Codex。英語の Windows での日本語など） | 先を読めない。作業ディレクトリがそこなら、判定できないものとして扱う（守りは止まり、ほかは動かない）。プロジェクトの場所だけがそこなら、範囲に入れられない。別名を作れるのは、利用者だけ |
| 別のリポジトリの中に置いたリポジトリ（`.git` がディレクトリ）を開いた | 外側のリポジトリは、範囲に入れない。外側の内容は、開いたリポジトリの側からは変えられない |
| 作業ディレクトリが、ネットワークの場所にある（Windows の Codex） | 判定できないものとして扱う。守りは止まり、ほかは動かない |
| 開いた場所の `.git` か Git の設定の `include` が、ネットワークの場所を指している | フックの入口が呼ぶ `git` が、その相手に触る。Windows では、認証の情報が渡り得る |

守りを前提にする操作の前には、守りが動いていることを自己確認する。

## 3. 通知の到達（V100-07。実測。2027-01-02）

| 機能 | 宛先と経路 | Claude Code（Windows・Debian・Fedora） | Codex（Windows・Debian・Fedora） |
|---|---|---|---|
| `edit-advice` | モデル。`additionalContext` | 届いた | 届いた |
| `commit-check` | モデル。`additionalContext` | 届いた | 届いた |
| `stop-check` | 利用者。`systemMessage` | 届いた。画面に `Stop says: …` と出る | 届いた。画面に `↳ Hook · …` と出る |

- 試したのは、extension-toolkit 3.0.0 の、台帳に書いた tree SHA の配布物。それぞれの組で 9 場面を動かし、全て合格した。新旧の両方の構成、索引と作業中の内容の差、対象でないファイル、Git 管理外のパス、`node` の無い環境（実行を止めない）を含む。
- `node` の無い端末では、会話は止まらず、モデルには何も渡らない。動いていないことと直し方が、セッションの始まりに 1 回、利用者の画面に出る。extension-toolkit（`tests/v100/hosts/notifications.mjs`。応答の終わりには出ないことも見た）と、credentials-manager・project-harness・skill-router（`tests/v100/hosts/plugin-hooks.mjs`）で確かめた（2027-01-02。Windows と Debian）。
- 模擬のモデルが受け取った要求と、対話の画面で確かめた。実際のモデルが読んで動くことは、未実施（利用者の認証が要る。[test-plan.md](test-plan.md) の 5 章）。
- Claude Code の PreToolUse の `additionalContext` は、道具の結果の隣に入る。モデルが読むのは、編集や commit の後になる。
- `codex exec` の出力（`--json` を含む）には、`systemMessage` の本文が出ない。画面のある対話でだけ見える。

## 4. フックの承認（Codex 0.180.0。実測）

導入の直後は、一覧に `untrusted` と出る。`/hooks` での承認に当たる記録（定義の要約値）を書くと `trusted` になり、動く。承認していないまま会話を始めたときに、動かないことと、画面に何か出るかは、まだ確かめていない（V100-08 の (c)。フェーズ 3）。
配布物の内容が変わったときに再承認が要るか（資料では要る）は、フェーズ 3 の更新試験（V100-11）で確かめる。

## 5. 制限の表し方（資料）

| 制限 | Claude Code | Copilot CLI | Codex | 標準版 |
|---|---|---|---|---|
| 直接起動させない | `user-invocable: false` | `user-invocable: false` | 項目なし | 項目なし |
| モデルに起動させない | `disable-model-invocation: true` | `disable-model-invocation: true` | 項目なし | 項目なし |
| 道具を禁止する | `disallowed-tools` | 項目なし | 項目なし | 項目なし |

## 6. MCP

| ホスト | 通信版 2026-07-28 への対応 | 状態 |
|---|---|---|
| Claude Code・Codex・Copilot CLI | 未確認 | 未実施。フェーズ 3 で `example` を使って確かめる。古い世代にしか対応しないと分かったら、そのホストの MCP を未対応に分類し直す |

参照用の読込器と模擬のクライアントでの結果は、`tests/v100/reader/`・`tests/v100/mcp/` にある。

## 7. 資料と実装が食い違う点

| 点 | 資料 | 実装・実測 | この設計での扱い |
|---|---|---|---|
| Codex のフックの既定の置き場 | 既定で `hooks/hooks.json` を探す | 固定したコミットの実装では、標準形式で暗黙の探索をしない | `extensions["com.openai"].hooks` で明示する |
| Claude Code の `shell: bash`（Linux） | bash で起こすと読める | `/bin/sh -c` から起こされた（Debian で実測） | どちらでも動く形（絶対パスの `/bin/bash -p`）で書く |
| Git Bash の `OSTYPE` | `msys` を前提にした処理が多い | Git for Windows 2.41 では `msys`、2.56.1（GitHub Actions の Windows）では `cygwin`（2026-12-27） | どちらでも同じに扱う。環境変数で上書きできるので、ランチャーは `BASH_VERSINFO` を見る |
| Codex の旧形式のコマンド | 導入のときに Skill へ変換する | extension-toolkit 2.5.2 では、0.180.0 の一覧に現れなかった | コマンドに頼らず、同じ入口を Skill で用意する |
| Copilot CLI の通知の経路 | 資料と変更履歴が食い違う | 未実測 | 登録を配布物に含めない |

## 8. 起動に要るもの

| 用途 | 最低版 | 確かめ方 |
|---|---|---|
| フックの入口、作業 ID を採番する Skill、生成と検査 | Node.js 24 | `node --version` |
| 比較の基準、対象の確認 | Git 2.26 | `git --version` |
| Python を使う処理 | プラグインごと。extension-toolkit は 3.11 | `python --version` |
