# design-bridge references/scripts/

## 目的

実行可能スクリプトの集約ディレクトリ（extension-toolkit ADR-025 準拠）。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [local-design.mjs](local-design.mjs) | ローカル版の確認・保存・検証 |
| [git-boundary.mjs](git-boundary.mjs) | リポジトリ情報（`.git`・Git ディレクトリ）の検査と、案件の Git の設定を読ませない git への確認（local-design と撮影環境の確認が使う） |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 撮影環境の構築・確認・撤去の本体（所有の記録、取得の制限、照合） |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | 撮影環境の構築 / 撤去の入口 |
| `setup/requirements.txt` | 撮影環境の依存（版と SHA-256 を固定） |
| `setup/browsers.json` | headless shell の版と照合値（環境ごと） |

スキル固有のスクリプトはここに置かない。撮影の実行（`run_via_job.sh`・`launch.mjs`・`capture.py`）は mock-capture の `references/scripts/capture/` にある。

## 撮影環境の構築と撤去

撮影環境は撮影だけに使う。案件ごとに `<案件>/.agent/.local/plugins/design-bridge/capture/` に作り、中に `.venv/`（Python の仮想環境）、`ms-playwright/`（headless shell）、所有印 `owner.json` を置く。状態フォルダ直下の `.venv/` と、`.agent` を `.claude` に読み替えた場所の旧配置は、使わず触らない。

### 前提

- Node.js 22 以上、Git、Bash を使う。作るときは Python 3.12〜3.14（64 bit、free-threaded でないもの、`ensurepip` を含むもの）も要る。
- 対応環境は Windows x64 と Linux x64（Ubuntu 22.04・24.04・26.04、Debian 12・13）。ほかは照合値がないため、取得の前に止まる。
- Linux では Chromium が使う OS のライブラリ（libnss3、libasound2 など）が要る。Debian と Ubuntu では python3-venv も要る。
- Windows で長いパスを有効にしていない場合は、案件のパスを約 75 文字以内にする。
- 案件はローカルのドライブにある Git リポジトリのルートで、`.agent/.local/` が Git の除外対象かつ未追跡であること。`--project-root` と `--python` は絶対パスで指定する。
- worktree、サブモジュール、別の場所の Git ディレクトリを使う案件（`.git` がファイル）も使える。`.agent/.local/` の除外と追跡は、[案件の Git の設定を読ませない git](#git-を実行する前の検査)に確かめ、当てはまれば止まる。
- `HOME` と `USERPROFILE` は、アカウントのホームと同じであること。違えば止まる。

### 承認と構築

入口は [setup_venv.sh](setup/setup_venv.sh) で、`--project-root <案件> [--python <絶対パス>] [--allow-download <計画の要約値>]` を受け付ける。

1. `--allow-download` を付けずに実行し、版、取得先、取得して消すもの、プロキシ、容量、置き場所、依存定義と照合値の SHA-256、計画の要約値を確かめる。何も作らず、取得もしない。
2. 表示の内容を利用者に示して承認を得る。非対話では構築しない。承認は使い回さず、都度 `progress.md` に記録する。
3. 承認後に `--python <Python の絶対パス> --allow-download <計画の要約値>` を付けて実行する。表示のあとで版、置き場所、プロキシなどが変わると要約値が合わずに止まるので、1 からやり直す。Python は案件の外にある実体を指定する（名前からは探さない）。

- 依存は [依存定義](setup/requirements.txt) の SHA-256 に一致する wheel だけを入れる。pip の設定ファイル（`pip.ini`・`pip.conf`）は読ませない。
- 子プロセスに渡す環境変数は、`PATH` などの基本の変数とプロキシ（`HTTP_PROXY`・`HTTPS_PROXY`・`NO_PROXY`）だけ。取得先や検証を変える変数や、社内の証明書を指定する変数（`SSL_CERT_FILE`・`NODE_EXTRA_CA_CERTS` など）も渡さない。
- headless shell と一緒に取得される ffmpeg（Windows では winldd も）は撮影に使わないので、導入後に消す。
- 撮影は API だけを使うので、導入後に Python 側のコマンドラインの入口（`playwright/__main__.py` と、仮想環境の `Scripts`・`bin` の起動スクリプト）を消す。API が起動するドライバ（`driver/package/cli.js`）は撮影に要るので残る。
- 導入後に、[照合値](setup/browsers.json) とブラウザを照らし、site-packages が pip・playwright・greenlet だけで、起動時に実行されるファイルがないことを確かめる。一致しなければ止まる。Linux では、グループと他者が書けないように `capture/` の権限を絞ってから要約値を記録する。

### 所有と保持

- 所有の根拠は、アカウントのホーム（OS のユーザー情報から得る）の `.agent/.local/plugins/design-bridge/capture-environments.json`（台帳）に置く。案件の `owner.json` は台帳の番号を指すだけで、案件を写したり移したりすると一致しない。
- 保持（Preserved）は、台帳と実体（案件と `capture/` の場所、基底の Python、仮想環境、ブラウザと site-packages の要約値、リンクがないこと、各ファイルの link 数が 1 であること、Linux では所有者と権限）がすべて一致し、いまの依存定義と照合値で作ったものだけ。
- 台帳と一致しない環境は、使わず、実行せず、撤去もしない。下の手順で手で消す。
- 作り直しは撤去してから行う。既存の環境への再導入はない。依存定義や照合値が更新された場合も、撤去してから作り直す。

### 撮影の前の確認

撮影の入口（mock-capture の `run_via_job.sh` と `launch.mjs`）は、起動の前に `node setup/check-workspace.mjs verify --project-root <案件>` を実行し、結果の JSON の `ok` が true のときだけ Python を起動する。この確認は `capture/` の中のものを実行しない。撮影の Python は `-I -S -B -X utf8` を付けて起動する（`-B` がないと `__pycache__` ができて site-packages の要約値が一致しなくなる）。

Windows の headless shell はエラーを記録すると隣の `chrome-headless-shell-win64/debug.log` に書き、起動の引数では止められないため、Windows に限ってこのファイルだけをブラウザの要約値から除く。除くのは通常のファイルで link 数 1、16 MiB 以下の場合だけで、ほかの場所の `debug.log` と Linux では数える。16 MiB を超えると照合も撤去もブラウザの不一致で止まるので、下の「手での後始末」で消す。

### 撤去

入口は [teardown_venv.sh](setup/teardown_venv.sh) で、`--project-root <案件> [--apply]` を受け付ける。

- `--apply` がなければ対象を表示するだけ。
- 台帳と一致し、`capture/` の下にリンクやジャンクションがない場合だけ、`capture/` と台帳の項目を消す（Linux の仮想環境が作るリンクは除く）。親の状態フォルダは消さない。
- 消す直前に経路を再確認し、`capture/` を同じフォルダの一意な名前（`capture.removing-…`）に移す。移した先がリンクでもファイルでもない実のフォルダで、場所がずれていないことを確かめてから消す。途中で止まった場合は元の名前に戻す。案件に書ける者が撤去の途中で下の階層を差し替える場合は防げない。
- 使用中のファイルがあると途中で止まる。使っているプログラムを終えて、もう一度実行する。

### 手での後始末

リンクが残って撤去が止まった場合や、台帳と一致しない場合は、次の順に手で消す。

1. 表示されたリンクの指す先を確かめ、リンク先を消さない方法でリンクだけを外す（Windows はフォルダのリンクとジャンクションを `rmdir`、ファイルのリンクを `del`、Linux は `rm`）。
2. `capture/` を消す。
3. 撤去の途中で処理が打ち切られた場合は、残った `capture.removing-…` も同じ方法で消す。
4. 台帳に残る項目は、同じ場所に作り直すと置き換わる。

複数の利用者が使う端末で、ほかの利用者が案件のフォルダに書ける場合は、`capture/` を差し替えられるおそれがある。確認と起動の間の差し替えは防げないので、案件のフォルダに書けるのを自分だけにする。

## git を実行する前の検査

案件の中身は第三者が書いたものでありうる。Git の設定はプログラム、ほかの設定ファイル、別の端末の場所を指定でき（Windows では別の端末の場所を読むと資格情報が送られうる）、sparse index は git にオブジェクトを読ませる（alternates の場所や partial clone の取得元まで辿る）。そこで [git-boundary.mjs](git-boundary.mjs) は、案件の Git の設定とオブジェクトを git に読ませずに、`.agent/.local/` が除外対象かつ未追跡であることを確かめる。[local-design.mjs](local-design.mjs) と [check-workspace.mjs](setup/check-workspace.mjs) はこの同じ関数を使う。ホストがすでに案件で git を起動している場合があり、これはプラグイン自身の git の実行に対する境界である。

### 確認の手順

1. `.git`（フォルダ、または `gitdir:` を書いたファイル）と `commondir` から、Git ディレクトリと共通の Git ディレクトリを調べる。
2. 問い合わせのたびに、一時フォルダに最小の Git ディレクトリを作る（`HEAD`、空の `objects` と `refs`、固定の `config`、案件の `info/exclude` の写し）。終わったら消す（消せなくても結果は変えない）。
3. その Git ディレクトリを `--git-dir`、案件のルートを `--work-tree`、案件の `index` を `GIT_INDEX_FILE` に渡し、次の 2 つだけを実行する。どちらにも `core.excludesFile=/dev/null` を付け、継承した `GIT_*` の環境変数は渡さず、時間は 30 秒までとする。
   - `ls-files -z -- ':(icase).agent'`。出力に `.agent`、`.agent/.local`（ファイル、リンク、サブモジュール）か `.agent/.local/` で始まるパスがあれば追跡ありとする。大文字と小文字は区別しない。出力が上限（256 MiB）を超えた場合も追跡ありとする。
   - `check-ignore --no-index -- .agent/.local/`。`core.ignorecase` を true と false にして 2 回実行し、両方で除外されていることを求める（案件の設定はどちらにもできるため）。

この git が読むのは、案件の `index`（split index の共有部分を含む）、`info/exclude` の写し、作業ツリーの `.gitignore` と、利用者自身の Git の設定（端末全体の設定を含む）である。案件の Git の設定（`config`、`config.worktree`、include 先）とオブジェクト（`objects`、alternates）は読まない。`core.excludesFile` は案件と利用者のどちらの設定でも使わず、利用者の既定の除外ファイルも読まない（案件の設定で利用者の除外ファイルを差し替えると、利用者の git では除外されなくなるため）。`.agent/.local/` は `.gitignore` か `.git/info/exclude` に書く。利用者の設定の `includeIf` は案件の場所では一致しない（git には一時フォルダの Git ディレクトリを渡すため）。

### 拒否する案件

- `.git`、それが指す Git ディレクトリ、`commondir` が指すフォルダがリンクかジャンクション。`.git` のファイルと `commondir` が 1 行でない、または 4096 バイトを超える
- `.git`・`commondir` の指す先が、案件の中のリンクかジャンクションを経由する（git は `link/..` もリンクの先で解決する）
- 別の端末の場所（共有フォルダやデバイスのパス）を指す `.git` のファイルや `commondir` の値。`/net/`・`/Network/` の下（macOS などは参照するだけでそのホストに接続する）も、そこに触れる前に拒否する（案件自体がその下にある場合の同じホストを除く）。Windows では、ドライブのないパスと、末尾が `.` か空白の名前、ドライブ以外の `:`、予約名（`CON`、`PRN`、`AUX`、`NUL`、`CONIN$`、`CONOUT$`、`COM0`〜`COM9`、`LPT0`〜`LPT9`、上付き数字を含む。拡張子付きも）
- `.git` が Git ディレクトリでない（`HEAD`・`objects`・`refs` がそろっていない）
- `index`、`sharedindex`、`info`、`info/exclude` がリンクである
- `config` がファイルでない（リンクを含む）か 1 MiB を超える。`info/exclude` が 1 MiB、`index` と `sharedindex` が 256 MiB を超える
- `config` の `objectformat` の値が `sha1` でない（SHA-256 のリポジトリ）。git は形式の違う index を読み違えうるため、プラグインがこの値だけを調べる（設定としては使わない）
- `.agent/.local/` が除外されていないか、`.agent`・`.agent/.local` かその下が追跡されている
- git が `error:` や `fatal:` を出した（sparse index の案件を含む。git は読めない部分を落として終了コード 0 で終わることがある）、30 秒以内に答えない

案件の設定にほかの設定ファイルや別の端末の場所があっても、git が読まないので拒否しない。

### 受け入れる残り

第三者が用意した `.git` では、この判定が利用者の git と食い違いうる。たとえば `index` が 8.3 形式の短い名前（`AGENT~1/.local/x`）で追跡している場合や、案件の設定が `core.worktree` を書き換えている場合である。この確認が守るのは、プラグイン自身の git が案件の設定を読まないことと、プラグインが書き込む場所に限る。利用者の全体の除外ファイルは使わない。また、すでに接続されたネットワークドライブやマウント先（`/net/`・`/Network/` 以外）は区別できない。

## 子プロセスの起動

[check-workspace.mjs](setup/check-workspace.mjs) と [git-boundary.mjs](git-boundary.mjs) は、Python や git などの子プロセスを `setup/` や `scripts/` のフォルダから起動する。git には対象の案件を `-C` で渡す（パスの指定が案件を基準になる）。撮影の `launch.mjs` も、確認と Python を自分のフォルダから起動する。Windows で案件内に置かれた実行ファイルが代わりに起動されるのを防ぐためである。
