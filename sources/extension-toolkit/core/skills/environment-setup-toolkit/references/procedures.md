# 仮想環境の操作手順

[環境の配置と保護](python-venv.md) の条件を満たす作業フォルダで行う。記号は次のとおりで、実行のときに、確かめた絶対パスへ置き換える。

| 記号 | 内容 |
|---|---|
| `SETUP` | 対象プラグインの、環境を作るスクリプトの置き場。新構成の正本（`core/`）と配布物では `scripts/setup/`、旧構成では `references/scripts/setup/`。`setup_venv.sh`・`teardown_venv.sh`・`check-workspace.mjs`・`requirements.txt` がある。共有の正本を使うプラグイン（`targets.json` の `shared` に `venv` がある）では、配布物の `scripts/_shared/venv/` で、`requirements.txt` だけが `scripts/setup/` にある |
| `TASK` | 作業フォルダ（`.agent/.local/work/<作業 ID>/`） |
| `WORKSPACE` | `TASK/workspace`。1 つの作業を複数のプラグインで分けるときは `TASK/workspace/<プラグイン名>/workspace` |
| `PY` | 環境の中の Python。Windows は `WORKSPACE/.venv/Scripts/python.exe`、Linux は `WORKSPACE/.venv/bin/python` |

## 1. 引数

| スキルへの指定 | スクリプトへの渡し方 |
|---|---|
| `setup`・`teardown` | `setup_venv.sh`・`teardown_venv.sh` を起こす |
| `check`・`refresh` | スキルが下の操作を組み合わせる。スクリプトには渡さない |
| `--work-dir` | `-WorkDir`。`..` を含む指定は受け付けない |
| `--requirements` | `-RequirementsPath`。省くと、対象に同梱の `requirements.txt` を使う |
| `--min-python-version` | `-MinPythonVersion`。`3.11` や `3.11.2` の形 |
| `--non-interactive` | スキルだけが解釈する。スクリプトには渡さない |

`--outside-git` は、作業 ID を採れない場所で続けるとき（[共有の手順](../../../scripts/_shared/work/guide.md)の 6 節）に、利用者が指定した、Git の管理下にないフォルダ（か、一時フォルダ）の `workspace` と一緒に渡す。リポジトリの中のフォルダ（`.agent/.local/work/no-id-…`）には付けない。止まると決めているプラグインでは使わない。
`--apply`（撤去）と `--install-existing`（今ある環境への導入）は、対象と内容への承認を得てから、その操作だけに足す。
終了コードは、成功が 0、引数の誤りが 2、それ以外の失敗が 1。

## 2. 確かめる（check）

```bash
node "$SETUP/check-workspace.mjs" "$WORKSPACE"
```

正しい場所なら 0 で終わる。`ignored: false` の行が出たら、除外の設定に入っていないだけなので、止めずに次のように進める。作業 ID の無いフォルダ（`no-id-…`）では、尋ねずに続け、未追跡のファイルとして見えることを、終わりに伝える。

1. `TASK/progress.md` に、`.gitignore` についての答えの記録があれば、尋ねずに続ける。
2. 無ければ、`.gitignore` に `/.agent/.local/` の 1 行を足すかを尋ねる。
3. 答えは、[共通の進め方](../../../references/authoring.md) の 2 節の更新の操作に、`--gitignore add` か `--gitignore skip` で渡す。

環境が無ければ「未作成」と伝えて終える。あれば、所有印と、この OS で動くことを確かめてから、版と依存を読む。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"$PY" -I -B -X utf8 --version
"$PY" -I -B -X utf8 -m pip --disable-pip-version-check list --format=json
```

求める最低版、依存の一覧と見比べ、差を示す。要るモジュールを読み込めるかを確かめていなければ、未確認と書く。`check` では、差があっても直さない。

## 3. 作る（setup）

依存の一覧、取得先、取得してよいことを先に確かめる。

```bash
bash "$SETUP/setup_venv.sh" -WorkDir "$WORKSPACE" -MinPythonVersion 3.11
```

| 状態 | 動き |
|---|---|
| 環境が無い | Python の版を確かめて作り、所有印を書き、依存を入れる。最後に Python の絶対パスを出す |
| 環境がある | 残したまま終える。依存は入れず、版も調べない。2 節で確かめてから使う |
| 環境があり、依存の追加を承認された | `--install-existing` を足す。依存の一覧の全体を、その環境に入れる |
| 所有印が無いか、別のプラグインのもの | 失敗する。環境には触れず、自分のプラグイン用の `WORKSPACE` を使う |

Python を起動できない、最低版に届かない場合は 1 で終わる。最低版の指定を外してやり直さない。失敗の後に、作りかけの環境や、一部だけ入った依存が残ることがある。状態を伝え、勝手に消さない。

## 4. 片づける（teardown）

```bash
bash "$SETUP/teardown_venv.sh" -WorkDir "$WORKSPACE"
```

まず、消す対象だけが表示される。ほかの作業やホストが使っていないことを確かめ、その対象を消す承認を得てから、同じ行に `--apply` を足す。所有印が合わなければ失敗し、環境は残る。手で消して検査を避けない。

## 5. 作り直す（refresh）

1. Python、版、依存の一覧、取得してよいことを先に確かめる。古い環境は元に戻せないと伝える。
2. 4 節の表示と承認を経て消し、無くなったことを確かめる。消せなければ、作り直しへ進まない。
3. 3 節で新しく作り、2 節で確かめる。

## 6. 旧構成のプラグイン

`plugins/<名前>/` だけのプラグインも、同じ引数で操作できる。違いは次の 4 つ。

| 違い | 扱い |
|---|---|
| 置き場 | `references/scripts/setup/` |
| 除外の設定に入っていない場合 | 止まる。`.gitignore` に足すかを利用者に確かめ、断られたら、環境を作らずに伝える |
| `--outside-git` | 使えない。作業 ID を採れない場所では、環境を作れないことを伝える |
| 出力の文 | 英語の短い文（`Ready`・`Removed` など） |

どちらの構成でも、出力の文ではなく、終了コードと実際の状態で判断する。

## 7. 記録と報告

変更したら、`TASK/progress.md` に、対象、操作、結果、確かめた依存、残った問題を書く。認証情報、許可、非公開の取得先を含む出力は写さない。
