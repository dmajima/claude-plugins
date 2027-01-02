# 撮影環境の構築と撤去

撮影環境は撮影だけに使う。案件ごとに `<案件>/.agent/.local/plugins/design-bridge/capture/` に作り、中に `.venv/`（Python の仮想環境）、`ms-playwright/`（headless shell）、所有印 `owner.json` を置く。状態フォルダ直下の `.venv/` と、`.agent` を `.claude` に読み替えた場所の旧配置は、使わず触らない。

## 前提

- Node.js 24 以上、Git、Bash を使う。作るときは Python 3.12〜3.14（64 bit、free-threaded でないもの、`ensurepip` を含むもの）も要る。
- 対応環境は Windows x64 と Linux x64（Ubuntu 22.04・24.04・26.04、Debian 12・13）。ほかは照合値がないため、取得の前に止まる。
- Linux では Chromium が使う OS のライブラリ（libnss3、libasound2 など）が要る。Debian と Ubuntu では python3-venv も要る。
- Windows で長いパスを有効にしていない場合は、案件のパスを約 75 文字以内にする。
- 案件はローカルのドライブにある Git リポジトリのルートで、`.agent/.local/` が追跡されていないこと。`--project-root` と `--python` は絶対パスで指定する。
- worktree、サブモジュール、別の場所の Git ディレクトリを使う案件（`.git` がファイル）も使える。`.agent/.local/` の追跡と除外は、[案件の Git の設定を読ませない git](git-check.md)に確かめ、追跡されていれば止まる。除外されていないだけなら止まらず、構築のプレビューと確認の結果（`ignored: false`）で知らせる。撮影環境は約 500 MB あるので、`.gitignore` に 1 行を足すかを、構築の前に[確かめる](project.md#除外の設定に入っていないとき)。断られても続ける。
- `HOME` と `USERPROFILE` は、アカウントのホームと同じであること。違えば止まる。

## 承認と構築

入口は [setup_venv.sh](../scripts/setup/setup_venv.sh) で、`--project-root <案件> [--python <絶対パス>] [--allow-download <計画の要約値>]` を受け付ける。

1. `--allow-download` を付けずに実行し、版、取得先、取得して消すもの、プロキシ、容量、置き場所、依存定義と照合値の SHA-256、計画の要約値を確かめる。何も作らず、取得もしない。
2. 表示の内容を利用者に示して承認を得る。非対話では構築しない。承認は使い回さず、都度 `progress.md` に記録する（作業 ID が無ければ、会話の中で保つ）。
3. 承認後に `--python <Python の絶対パス> --allow-download <計画の要約値>` を付けて実行する。表示のあとで版、置き場所、プロキシなどが変わると要約値が合わずに止まるので、1 からやり直す。Python は案件の外にある実体を指定する（名前からは探さない）。

- 依存は [依存定義](../scripts/setup/requirements.txt) の SHA-256 に一致する wheel だけを入れる。pip の設定ファイル（`pip.ini`・`pip.conf`）は読ませない。
- 子プロセスに渡す環境変数は、`PATH` などの基本の変数とプロキシ（`HTTP_PROXY`・`HTTPS_PROXY`・`NO_PROXY`）だけ。取得先や検証を変える変数や、社内の証明書を指定する変数（`SSL_CERT_FILE`・`NODE_EXTRA_CA_CERTS` など）も渡さない。
- headless shell と一緒に取得される ffmpeg（Windows では winldd も）は撮影に使わないので、導入後に消す。
- 撮影は API だけを使うので、導入後に Python 側のコマンドラインの入口（`playwright/__main__.py` と、仮想環境の `Scripts`・`bin` の起動スクリプト）を消す。API が起動するドライバ（`driver/package/cli.js`）は撮影に要るので残る。
- 導入後に、[照合値](../scripts/setup/browsers.json) とブラウザを照らし、site-packages が pip・playwright・greenlet だけで、起動時に実行されるファイルがないことを確かめる。一致しなければ止まる。Linux では、グループと他者が書けないように `capture/` の権限を絞ってから要約値を記録する。

## 所有と保持

- 所有の根拠は、アカウントのホーム（OS のユーザー情報から得る）の `.agent/.local/plugins/design-bridge/capture-environments.json`（台帳）に置く。案件の `owner.json` は台帳の番号を指すだけで、案件を写したり移したりすると一致しない。
- 保持（Preserved）は、台帳と実体（案件と `capture/` の場所、基底の Python、仮想環境、ブラウザと site-packages の要約値、リンクがないこと、各ファイルの link 数が 1 であること、Linux では所有者と権限）がすべて一致し、いまの依存定義と照合値で作ったものだけ。
- 台帳と一致しない環境は、使わず、実行せず、撤去もしない。下の手順で手で消す。
- 作り直しは撤去してから行う。既存の環境への再導入はない。依存定義や照合値が更新された場合も、撤去してから作り直す。

## 撮影の前の確認

撮影の入口（mock-capture の `run_via_job.sh` と `launch.mjs`）は、起動の前に `node scripts/setup/check-workspace.mjs verify --project-root <案件>` を実行し、結果の JSON の `ok` が true のときだけ Python を起動する。この確認は `capture/` の中のものを実行しない。撮影の Python は `-I -S -B -X utf8` を付けて起動する（`-B` がないと `__pycache__` ができて site-packages の要約値が一致しなくなる）。

Windows の headless shell はエラーを記録すると隣の `chrome-headless-shell-win64/debug.log` に書き、起動の引数では止められないため、Windows に限ってこのファイルだけをブラウザの要約値から除く。除くのは通常のファイルで link 数 1、16 MiB 以下の場合だけで、ほかの場所の `debug.log` と Linux では数える。16 MiB を超えると照合も撤去もブラウザの不一致で止まるので、下の「手での後始末」で消す。

## 撤去

入口は [teardown_venv.sh](../scripts/setup/teardown_venv.sh) で、`--project-root <案件> [--apply]` を受け付ける。

- `--apply` がなければ対象を表示するだけ。
- 台帳と一致し、`capture/` の下にリンクやジャンクションがない場合だけ、`capture/` と台帳の項目を消す（Linux の仮想環境が作るリンクは除く）。親の状態フォルダは消さない。
- 消す直前に経路を再確認し、`capture/` を同じフォルダの一意な名前（`capture.removing-…`）に移す。移した先がリンクでもファイルでもない実のフォルダで、場所がずれていないことを確かめてから消す。途中で止まった場合は元の名前に戻す。案件に書ける者が撤去の途中で下の階層を差し替える場合は防げない。
- 使用中のファイルがあると途中で止まる。使っているプログラムを終えて、もう一度実行する。

## 手での後始末

リンクが残って撤去が止まった場合や、台帳と一致しない場合は、次の順に手で消す。

1. 表示されたリンクの指す先を確かめ、リンク先を消さない方法でリンクだけを外す（Windows はフォルダのリンクとジャンクションを `rmdir`、ファイルのリンクを `del`、Linux は `rm`）。
2. `capture/` を消す。
3. 撤去の途中で処理が打ち切られた場合は、残った `capture.removing-…` も同じ方法で消す。
4. 台帳に残る項目は、同じ場所に作り直すと置き換わる。

複数の利用者が使う端末で、ほかの利用者が案件のフォルダに書ける場合は、`capture/` を差し替えられるおそれがある。確認と起動の間の差し替えは防げないので、案件のフォルダに書けるのを自分だけにする。
