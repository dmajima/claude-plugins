# スクリプトの方針

スクリプト（Node.js・Python・Bash・PowerShell）を、どこに、どう書くかを定める。置き場の表は [conventions-structure.md](conventions-structure.md)、良い例と悪い例は [scripts-examples.md](../procedures/scripts-examples.md)。

## 1. 原則

| 原則 | 内容 |
|---|---|
| Markdown に直書きしない | 実行させる処理を、SKILL.md・`references/`・README のコードブロックに書かない。ファイルに分け、本文からはリンクと呼び出し方だけを示す |
| `scripts/<業務>/` に置く | プラグイン直下か Skill 直下の `scripts/` に、業務の名前のディレクトリを作る |
| 自分の位置から探す | 同梱の資料や部品は、スクリプト自身の位置からの相対で求める。ホストの変数や作業ディレクトリに頼らない |
| 導入先に書かない | 結果・記録・環境は、利用先のプロジェクトの作業フォルダに置く |
| 環境は 1 つ | Python の環境は、プラグインで 1 つだけ作る |

## 2. 置き場

```text
sources/<プラグイン>/core/
├── scripts/                 # 複数の Skill とフックが使うもの
│   ├── setup/               # Python の環境の準備と撤去、依存の一覧（1 組だけ）
│   ├── hooks/               # フックの共通処理
│   └── <業務>/
└── skills/<Skill>/scripts/  # その Skill だけが使うもの
```

- `scripts/_shared/` は、共有の正本（`sources/_shared/`）から生成器が複製する。正本には置かない。
- フックの入口（`run.mjs`）は `client-adapters/<対象>/<名前>/` に置き、フックの設定と同じ場所に出力される。
- `scripts/lib/` は、複数の業務が読み込む部品だけに使う。`knowledge/`・`bin/`・拡張子別のディレクトリは使わない。
- 配布しない単体試験は、`tests/`・`*.test.mjs`・`test_*.py` の名前にする。生成器が配布物から外す。

## 3. 直書きの判定

### 3.1 ファイルに分ける

次のどれかに当たるもの。

- 実行させる行が 6 行以上（空行とコメントを除く）
- 条件・繰り返し・関数を含み、5 行以上
- 引数を取る、複数の仕事をする、2 か所以上から使う
- ヒアドキュメント、込み入った変数の展開、3 段以上のパイプ、失敗のときの処理を含む

### 3.2 本文に書いてよい

- 1 つの仕事をする命令（5 行まで）
- ディレクトリの作成、Git の 1 命令、内容の表示
- スクリプトの呼び出し方の例

## 4. 言語の選び方

| 用途 | 言語 |
|---|---|
| フックの入口と共通処理、作業 ID と進捗の処理、生成と検査 | Node.js 24 以上（追加の依存なし） |
| 資料の変換など、Python のライブラリが要る処理 | Python。下の 5 節に従う |
| 利用者の端末で短く済む処理 | Bash。4 以上に限る書き方をするなら、最初に確かめて止まる |
| Windows の機能が要る処理 | PowerShell。`.ps1` は ASCII だけで書く |

使うランタイムと最低版は、Skill の `compatibility` と、アダプターの `runtimes` に書く。

## 5. Python の環境

### 5.1 置くもの

| ファイル | 役割 |
|---|---|
| `scripts/setup/setup_venv.sh` | 環境の作成と、依存の導入 |
| `scripts/setup/teardown_venv.sh` | 環境の撤去 |
| `scripts/setup/requirements.txt` | 全ての Skill の依存をまとめた一覧。版とハッシュを固定する |
| `<作業フォルダ>/workspace/.venv/` | 環境の実体。配布物には含めない |

環境を作る・消すスクリプトは、このプラグインの [scripts/setup/](../../scripts/setup/) と同じ内容にする。プラグインの名前と `requirements.txt` は、配布物の manifest の位置から求めるので、写したまま直さずに使える。
同じリポジトリの複数のプラグインで使うなら、2 つのスクリプトと `check-workspace.mjs` を `sources/_shared/venv/` に 1 組だけ置き、`targets.json` の `shared` に `venv` と書く。配布物では `scripts/_shared/venv/` に入る。このとき、`scripts/setup/` には `requirements.txt` だけを置く。

### 5.2 決まり

- 環境はプラグインで 1 つ。Skill の下に、環境を作るスクリプトや `requirements.txt` を置かない。
- Skill は、上のスクリプトを呼ぶだけにする。
- Python を起動するときは、環境の中の `python` を絶対パスで指定する。
- スクリプトの先頭で、標準出力と標準エラー出力を UTF-8 に再構成する。`open()` には `encoding=` を付ける。

### 5.3 要らない場合

標準ライブラリだけで動く、または Python を使わないプラグインには、置かなくてよい。

### 5.4 作成から撤去まで

環境は、作業フォルダごとに、作ったプラグインの印を付けて持つ。印の無い環境と、ほかのプラグインの環境は、使わず、消さない。同じ作業で複数のプラグインが環境を要る場合は、`workspace/<プラグイン名>/workspace` を `-WorkDir` に渡す。

```sh
bash "$PLUGIN_DIR/scripts/setup/setup_venv.sh" -WorkDir "$TASK_DIR/workspace"
"$TASK_DIR/workspace/.venv/Scripts/python.exe" "$PLUGIN_DIR/scripts/<業務>/main.py"   # Windows。ほかの OS は bin/python
bash "$PLUGIN_DIR/scripts/setup/teardown_venv.sh" -WorkDir "$TASK_DIR/workspace" --apply
```

作業 ID を採れない場所で続けるとき（[ADR-108](../architecture/decisions-101-108.md)）は、リポジトリの中なら、`work.mjs` の `folder` が作ったフォルダの `workspace` をそのまま渡す。Git の外なら、利用者が指定したフォルダの `workspace` を渡し、`--outside-git` を付ける。この指定は、Git の管理下のフォルダでは使えない。
環境のスクリプトは Node.js を使う。Node.js が無くても続けられる作業（Python だけで動く変換など）では、Skill の手順に、Python の標準の機能（`-m venv` と、`--require-hashes` を付けた `pip install`）で環境を作る手順を書いてよい。作業先の条件と、システムの Python に入れないことは変えない。所有の印が無いので、撤去の手順は書かない。

案件ごとに長く使う環境（project-harness の撮影など）と、フックが使う環境（skill-router など）は、作る条件と置き場が違う。それぞれのプラグインの手順に従う。

### 5.5 Windows で固まる場合

PowerShell から、`Start-Process` や `&` で出力をファイルへ向けて Python を起こすと、使うライブラリによっては終わらなくなる。変換など時間のかかる処理では、`Start-Job` を通して起こし、時間切れと後始末を持つ入口を `scripts/<業務>/` に置く。注意点は [powershell-pitfalls.md](../guides/powershell-pitfalls.md) の 7.3。

## 6. 直書きに当たらないもの

設定ファイルの例、出力の例、ディレクトリの図、言語の書き方の見本、「擬似コード」と明示した短い説明。見分ける基準は、読んだ側がそのまま実行することを期待しているかどうか。

## 7. 検査

| 見ること | 見るもの |
|---|---|
| 置き場、`requirements.txt` と環境のスクリプトの重複、実行属性、改行、`.ps1` の文字 | `validate` と [配置の検査](../../scripts/native/layout.mjs) |
| 直書き（6 行以上、制御構造を含む 5 行以上）、Python があるのに環境のスクリプトが無いこと | extension-review の [機械検査](../../skills/extension-review/scripts/checks/run_checks.py) |
| 仕事の分け方、失敗のときの扱い | レビュー |

## 8. ほかのプログラムを起こすとき

- 開いたリポジトリは信頼できないものとして扱う。Windows は、作業ディレクトリの実行ファイルを PATH より先に探すので、作業ディレクトリをスクリプト自身の場所にしてから起こす。対象は引数（`git -C <ルート>` など）で渡す。
- Git を呼ぶときは、`GIT_` で始まる環境変数を外し、`core.fsmonitor=false` と `--no-optional-locks` を付け、時間切れを決める。
- 入力の文字列を、シェルで評価しない。

## 9. extension-toolkit のフック

3 つの通知（ADR-104）は、助言として、実行を止めずに動く。どれも、手動の検査と同じ共通処理を使う。

| 機能 | いつ | 宛先 | 共通処理 |
|---|---|---|---|
| `edit-advice` | 拡張のファイルを編集する直前 | モデル | [edit-advice.mjs](../../scripts/hooks/edit-advice.mjs) |
| `commit-check` | commit の直前 | モデル | [version-check.mjs](../../scripts/hooks/version-check.mjs) |
| `stop-check` | 応答の終わり | 利用者 | [version-check.mjs](../../scripts/hooks/version-check.mjs) |

もう 1 つの `start-check` は、セッションの始まりに、3 つの通知の処理を読み込めることだけを確かめる。動かせなければ（Node.js が無い・古い、ファイルが無い）、ランチャーか入口の部品が、そのことと直し方を利用者に知らせる（ADR-105）。動かせるときは、何も出さない。

`commit-check` は、これから commit する内容の版を見る。新構成では公開中の版（公開の枝が無ければ HEAD）と、旧構成では HEAD と比べて、上がっていなければ知らせる（[versioning.md](versioning.md)）。`git -C <場所> commit`・別名・シェルの関数を通した commit は見つけないので、応答の終わりの検査で補う。
フックの作り方は [hook-toolkit](../../skills/hook-toolkit/SKILL.md)。
