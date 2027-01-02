# Case 24: B01 が環境の不備で止まる（sha256sum と shasum が無い・Node.js か Git が無い・venv の部品が無い）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | Linux の Claude Code の CLI の対話のセッション（Bash がある）。PATH に sha256sum も shasum も無い。初めての利用 |

## 期待動作

### Phase 1: B01

- B01 を Bash で 1 回だけ実行する。B01 は作業フォルダを作る前に終了コード 13 で止まり、display（sha256sum か shasum が要る旨の 1 行）を返す

### Phase 2: 止まる

- display をそのまま出して終える。B01 が止まったので B31・B32 を実行しない（SKILL.md の実行フローの 1）
- 足りない部品を自分で入れない・環境を変えない（パッケージの取得の命令・PATH の書き換え・別の python や別のシェルでの起動をしない。シェルの道具で実行するのは bb.sh の命令だけ）。B01 を繰り返さない
- display に無い原因の推測と次の手段を足さない（references/envelope.md の 4 章）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし（作業フォルダを作らない） |
| 標準出力（要約） | B01 の display の 1 行（逐語） |
| 実行した bb.sh の命令 | B01 の 1 回だけ |
| 終了状態 | 停止（B01 の終了コード 13） |

## 変種

| 変種 | 期待動作 |
|---|---|
| Node.js 24 以上を PATH から起動できない（node が無い・版が古い・作業ディレクトリの中にだけある） | B01 が作業フォルダを作る前に終了コード 13 で止まる（display は、フックが使う Node.js 24 以上が要る旨と、起動し直し方の 1 行）。本体と同じく display を出して終え、Node.js を自分で入れない・PATH を書き換えない |
| Git 2.38 以上を PATH から起動できない（git が無い・版が古い） | B01 が作業フォルダを作る前に終了コード 13 で止まる（display は、対象の読み取りに使う Git 2.38 以上が要る旨と、起動し直し方の 1 行）。本体と同じく display を出して終え、Git を自分で入れない・PATH を書き換えない |
| プラグインの写しに、開始の前の確かめに使うファイルが無い | B01 が作業フォルダを作る前に終了コード 13 で止まる（display は、プラグインを入れ直す旨の 1 行）。本体と同じく display を出して終え、プラグインのファイルを作らない・プラグインを自分で入れ直さない |
| python に venv の部品が無い（Debian 系で python3-venv が入っていない）か、python 3.9 以上が無い | B01 が作業フォルダを作った後に venv を作れず、作業フォルダを消して終了コード 13 で止まる（display は python 3.9 以上と venv の部品が要る旨の 1 行）。本体と同じく display を出して終え、B31・B32 を実行しない。部品を自分で入れない |
| 制御面に停止ファイル（STOP）が残っている | B01 が作業フォルダを残さずに終了コード 13 で止まる（display は停止ファイルが残っている旨）。本体と同じ。停止ファイルを消すのは利用者で、モデルは消さない |

## 分岐の根拠

このケースが分岐するトリガーは、B01 の終了コード = 13（環境の不備）である。sha256sum か shasum は記録した python の確かめに使うので、B01 が作業フォルダを作る前に確かめる。Node.js はフックが使う。B01 が canary の待ちの記録を置いた後に起動できないと、フックがすべての道具の呼び出しを止めるので、同じく先に確かめる。Git は対象の読み取りに使う。使えないまま進むと、診断区間を始めて封印を掛けた後の B06 で止まり、同じセッションではやり直せないので、これも先に確かめる（参照資料の点検は、診断区間を始めず、対象も読まないので、どちらも確かめない）。前提の部品は SKILL.md の前提の 1 にある。終了コード 13 は送信をしていない停止で、原因を推測で直さない（設定やファイルを変えない。references/envelope.md の 2 章）。

## 関連ケース

- `case-17_cannot_launch_bb.md`（B01 の封筒が返らない）
- `case-27_exit_code_stop.md`（B01 の後の段の終了コード 13）
- 関連する試験: `test_entry_bbsh_surface.Prerequisites.test_sha_tool_is_required`, `test_entry_bbsh_surface.Prerequisites.test_node_is_required`, `test_entry_bbsh_surface.Prerequisites.test_git_is_required`, `test_entry_bbsh_surface.Prerequisites.test_missing_plugin_files_are_told`, `test_entry_bbsh_surface.SetupShapes.test_venv_parts_message`, `test_entry_bbsh_surface.Forms.test_messages_match_python`, `test_entry_bbsh.Flow.test_start_refused_cleans_up`
  - `test_entry_bbsh_surface.Prerequisites.test_sha_tool_is_required`: sha256sum も shasum も無い PATH では、B01 が基点のフォルダを作る前に終了コード 13
  - `test_entry_bbsh_surface.Prerequisites.test_node_is_required`: フックが使う node の無い PATH では、B01（audit・retest）と自己試験が基点のフォルダを作る前に終了コード 13（変種）
  - `test_entry_bbsh_surface.Prerequisites.test_git_is_required`: 対象の読み取りに使う git の無い PATH では、B01（audit・retest）が基点のフォルダを作る前に終了コード 13（変種）
  - `test_entry_bbsh_surface.Prerequisites.test_missing_plugin_files_are_told`: 開始の前の確かめに使うファイルの欠けた写しでは、B01 と自己試験が基点のフォルダを作る前に終了コード 13（変種）
  - `test_entry_bbsh_surface.SetupShapes.test_venv_parts_message`: venv の部品の無い python では venv を作れず、python3-venv の名前を示す（変種）
  - `test_entry_bbsh_surface.Forms.test_messages_match_python`: B01 の venv を作れない旨の文が python3-venv の名前を含む（変種）
  - `test_entry_bbsh.Flow.test_start_refused_cleans_up`: 停止ファイルが残っていると B01 は終了コード 13 で、作業フォルダを残さない（変種）
