# フックの契約（scripts）

診断区間と封印を守る 4 つのフックの、登録・起動・処理の分担と、変えるときに守ること。scripts の原則と索引は [CLAUDE.md](CLAUDE.md)、制御面の記録の形を変えるときの規則は [records-compat.md](records-compat.md)、診断区間と封印の規則は [../references/safety/window.md](../references/safety/window.md) にある。

## 1. 登録と起動

```mermaid
flowchart LR
  host["Claude Code"] -->|"登録の行（hooks/hooks.json）"| launch["共有のランチャー<br>_shared/launch/launch.sh"]
  launch -->|"目印が無い"| pass["何もせずに通す"]
  launch -->|"目印がある"| entry["入口<br>hooks/run.mjs"]
  entry --> guard["hooks/guard.mjs"]
  entry --> seal["hooks/seal.mjs"]
  guard -->|"Node.js の段で決められない判定<br>自己確認と回答の記録"| python["記録した python<br>hooks/guard.py"]
```

| 機能 | イベントと matcher | 秒数 | すること | 目印（制御面からの相対） |
|---|---|---|---|---|
| `window-guard`（守り） | PreToolUse。matcher なし（すべての道具） | 30 | 診断区間の中・封印のあるセッション・/clear の直後の道具の呼び出しを判定し、診断を始める前の自己確認（B02）を止める | `control/*/window.json`・`control/*/seal.json`・`pending/*.json`・`clear-handoff/ended/*.json` |
| `answer-record` | PostToolUse。AskUserQuestion | 30 | 診断区間の中の質問への回答を記録する | `control/*/window.json` |
| `session-end` | SessionEnd | 10 | 封印を sealed-ended へ移すか、/clear の持ち越しの記録を書く | `control/*/seal.json`・`control/*/window.json` |
| `session-start` | SessionStart | 10 | 封印を戻し、/clear の前のセッションの封印を持ち越し、古い記録を片づけ、残った封印を知らせる | `sealed-ended/*.json`・`control/*/seal.json`・`control/*/window.json`・`clear-handoff/ended/*.json` |

- 登録の行は、特権モードの bash（`/bin/bash -p`）でランチャーを起こし、種類・入口・機能の名前・イベントだけを渡す。PATH で bash を探さず、環境の関数・SHELLOPTS・BASHOPTS と、BASH_ENV・ENV が指すファイルを読まない
- 目印は、入口の隣の一覧（`../hooks/launch.txt`）にある。登録の行には書かない（道具の呼び出しを止めると、Claude Code が登録の行をモデルに渡すため）。ランチャーは、そのフックの目印の有無だけを見る。1 つも無ければ、Node.js を起こさずに通す（診断していないふだんの作業）。片づけで記録が無くなれば、フックは動かなくなる
- 一覧が無いか途中で切れていれば、ランチャーは、目印が無いものとして、いつも入口を起こす（守る側に倒す）
- 外側のシェルに効く環境（SHELLOPTS の noexec など）は、登録の行より前に効くので、プラグインの中からは塞げない（[../references/ops/limits.md](../references/ops/limits.md) の 1 章）

## 2. ファイルの分担

| ファイル | 持つもの |
|---|---|
| `../hooks/run.mjs` | ホストの入力を共通処理の入力に直し、結果をホストの形で返す。環境変数はここで読み、形を確かめる。機能ごとの上限の時間もここに置く |
| `hooks/guard.mjs` | 守りと回答の記録の判定の順。止めの文 |
| `hooks/seal.mjs` | 終わりと始まりの封印の扱い、/clear の持ち越し、利用者への知らせ |
| `hooks/lexical.mjs` | 入力の先頭の綴りの読み方と、許可名（`../references/safety/window-allowlist.json`）との照合 |
| `hooks/places.mjs` | 場所の綴りの比べ、python に渡す PATH、PATH の印 |
| `hooks/records.mjs` | 制御面の記録の場所・読み書き・片づけ。プラグインの名前 |
| `hooks/python.mjs` | 記録した python の確かめと、guard.py の起動と締め切り |
| `hooks/result.mjs` | 共通処理の結果の形 |
| `hooks/guard.py` | 診断区間の中の判定の全部、自己確認の記録、回答の記録。core を使う |
| `hooks/seal.sh` | 利用者が Claude Code の外の端末で打つ `release`（残った封印を、確かめてから外す）。フックからは起こさない |

本番のファイルには、ホームや判定を差し替える手段を置かない。試験は `hooks/tests/` の台（`drive.mjs`・`call.mjs`・`home.mjs`）が、読み込むときに部品を包んで替える（`swap.mjs`）。

## 3. 失敗したときの扱い

守りは終了コード 2 で止め、ほかの 3 つは必ず 0 で終える。どちらも、理由を標準エラー出力に残す。守りの入口は、判定して通すときに 90 で終え、ランチャーが 0 に直す。判定せずに 0 で終わった入口（空のファイルなど）は、ランチャーが止める。

| 起きたこと | `window-guard` | ほかの 3 つ |
|---|---|---|
| ホームを決められない（OS のアカウントの情報が無い） | 記録の有無を確かめられないので、記録が無くても止める（`HOME_UNKNOWN`） | 何もしない |
| 記録を読めない（目印の場所・自分のセッションのフォルダ・/clear の持ち越しの置き場所） | 止める（`MARKER_UNREADABLE`・`CHECK_FAILED`） | 何もしない。/clear の持ち越しの置き場所だけを読めなければ、/clear で始まったセッションを封印する |
| Node.js が無いか古い・部品が無いか空・上限の時間を過ぎた | 止める（理由の符号と、決まった直し方だけ） | 何もしない。始まりは、入口を起こせないことと Node.js が古いことを、利用者に知らせる |
| 入力を JSON として読めない・道具の名前が無い・イベントが違う | 止める（`INPUT_INVALID`） | 回答は記録しない。終わりは封印を残し、始まりは綴りで取れた session_id の封印を戻す |
| session_id を使えない | 止める | 回答は記録しない。終わりは、理由が /clear か読めないとき、「分からない」の持ち越しの記録を書く。始まりは何もしない |
| 記録した python を確かめられない・guard.py が無いか空か途中で切れているか失敗した・締め切りを過ぎた | 診断区間の中は止め、停止ファイルの場所を添える。自己確認は記録せずに通す（診断は始まらない） | 回答は記録しない |
| 診断区間の印が読めないか期限が切れた | 封印があれば封印のモード、無ければ診断区間の外 | 回答は記録しない |

## 4. 判定で守ること

- **止める側に倒す。** 迷う入力（鍵の重なり、`\u` で書いた鍵、先頭の 4,096 バイトに収まらない入力など）では、命令とパスの欄を Node.js の段だけで通さない。綴りで読んだ session_id と道具の名前が、JSON として読んだ値と違えば使わない
- Node.js の段だけで通すのは、許可名の高速許可の道具・進捗の道具・診断区間を終える命令（B32）・封印した実行を終える命令（B31）・封印のモードの検査つきの質問だけ。ほかは guard.py が決める
- guard.py と同じ入力で、guard.py が止めるものを Node.js の段が通さない（`tests/test_hooks_parity.py`・`tests/test_hooks_paths.py` が突き合わせる）
- サブエージェントの呼び出し（`agent_id` の鍵の綴りがある入力）は、封印のモードと /clear の直後では、道具によらず止める
- このプラグインが書く止めの文に、許可する命令の形と封印の外し方を書かない。モデルに届くので、端末の場所も書かない（停止ファイルの場所は、ホームからの綴りで示す）。Claude Code は、その文の前に登録の行を付けてモデルに渡すので、プラグインの場所は届く（[../references/ops/limits.md](../references/ops/limits.md) の 1 章）。guard.py の標準エラー出力は、決まった頭の行だけを返す（python 自身の失敗の表示は、端末の場所を含む）

## 5. 環境と外部の命令

| 項目 | 規則 |
|---|---|
| ホーム | フックは OS のアカウントの情報から求め、HOME と USERPROFILE を見ない。bb.sh と `seal.sh release` は環境変数から求める。違う場所を指すと、フックが B01 の記録を見つけず、守りも封印も働かない。そこで B01（audit・retest）は、何も作る前に 2 つが同じ場所かを確かめ（`entry/node_version.mjs`。実体で比べるので、リンクの綴りの違いは同じ場所とみなす）、違うか確かめられなければ止める |
| プラグインの場所 | CLAUDE_PLUGIN_ROOT は、動いている入口の場所と同じときだけ、命令の綴りとの照合に使う |
| 起こす外部の命令 | 記録した python（絶対パス）と、Windows で PATH の印を確かめる cygpath だけ。引数の配列で起こし、シェルを通さない |
| PATH | ランチャーが、空・相対の項目と、作業ディレクトリ・プロジェクト・それを含むリポジトリの下の項目を除いてから node を探す（利用者のホームそのものは、除く基準にしない）。python に渡す PATH からは、入力の cwd の下（実体で比べる）と診断の対象の下（綴りだけで比べる）も除く |
| PATH の印 | bb.sh を起こすモデルの命令の bash は、ふつうは同じ PATH で探される。除く前の PATH に、空・相対の項目、`.` か `..` の段のある項目、作業ディレクトリかプロジェクトの下の項目、仮想環境の中の項目があるか、入力の cwd を使えなければ、自己確認の記録に R を残す（B03 が診断区間を始めない）。ランチャーはフックを起こした場所を渡さないので、ランチャーが除いた項目のうち、入力の cwd とプロジェクトの範囲で説明できないものも、その場所の下にあるとみなして数える。PATH の不備を見つける確かめで、敵対する bash は見つけられない |
| 診断の対象の場所 | 開かない。つながらないネットワークの場所で待ち、打ち切られて封印が掛からない形にしない |
| 作業ディレクトリ | ランチャーは自分の置き場所へ、python は `hooks/` へ移す。開いたリポジトリの中で起こさない |
| python に渡す環境 | 証明書・動的リンク・git・プロキシ・シェルの起動ファイルの変数を消す（bb.sh と同じ集合）。HOME・USERPROFILE・CLAUDE_PLUGIN_ROOT は、確かめた値にする |
| `seal.sh release` | 外部の命令は、すべて `command -p`（標準の PATH）で引く。最初に `cd /` で作業ディレクトリを離れ、ほかへは移らない |

## 6. 時間

- 上限（`../hooks/run.mjs` の limitMs）は登録の秒数より短くする。python の段は、その 3 秒前までしか待たない（長くても 19 秒）。過ぎたら python を止め、時間切れの行を `hook.jsonl` に残す
- 終わりのフックは、ホストが全体を約 1.5 秒で打ち切る。封印の移しと /clear の持ち越しの記録を最初に行い、どこで止まっても封印が control か sealed-ended のどちらか一方に残る順にする
- 始まりのフックも、再開した印・封印を戻す・持ち越しを、片づけと知らせより前に行う
- 所要時間は `hooks/tests/measure_hooks.py` で測る

## 7. 変えるときに直すものと、通す試験

| 変えるもの | 一緒に直すもの | 通す試験 |
|---|---|---|
| 登録・目印・秒数 | `../hooks/hooks.json`・`../hooks/launch.txt`、`checks/surface_lint.py`、この文書の 1 章 | `tests/test_hooks_allowlist.py`・`hooks/tests/test_hooks.sh` |
| 判定・許可名 | `hooks/lexical.mjs`・`hooks/guard.mjs` と `hooks/guard.py` の両方、`../references/safety/window-allowlist.json` | `tests/test_hooks_*.py`・`hooks/tests/test_hooks.sh` |
| 止めの文・知らせ | guard.mjs・seal.mjs と guard.py の同じ文、`../references/safety/window.md` | `tests/test_hooks_allowlist.py`・`tests/test_hooks_seal.py` |
| 記録の場所・書式 | [records-compat.md](records-compat.md) の規則に従い、records.mjs・seal.mjs・seal.sh・guard.py・`core/window.py`・`entry/bb.sh` を同じ変更で直す | `tests/test_hooks_records.py`・`tests/test_hooks_seal.py`・`tests/test_core_window.py` |
| PATH・環境・ホーム | places.mjs・python.mjs、bb.sh の開始前の確かめ（`entry/node_version.mjs`） | `tests/test_entry_bbsh_surface.py` の Prerequisites・`tests/test_hooks_seal.py` の ClearSafePath・`tests/test_l2_hook_path.py`・`hooks/tests/test_hooks.sh` の C・H・M1 の節 |
| ファイルの追加・削除 | [CLAUDE.md](CLAUDE.md) の索引 | `tests/test_lint_reference_index.py`・`tests/test_l2_hook_death.py` |

自己試験（`entry/bb.sh selftest`）で全部が回る。
