# design-bridge references/scripts/

## 目的

実行可能スクリプトの集約ディレクトリ（extension-toolkit ADR-025 準拠）。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [local-design.mjs](local-design.mjs) | ローカル版の確認・保存・検証 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 撮影環境の構築・確認・撤去の本体（所有の記録、取得の制限、照合） |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | 撮影環境の構築 / 撤去の入口 |
| `setup/requirements.txt` | 撮影環境の依存（版と SHA-256 を固定） |
| `setup/browsers.json` | headless shell の版と照合値（環境ごと） |

スキル固有のスクリプトはここに置かない。

## 撮影環境の構築と撤去

撮影環境は撮影だけに使う。案件ごとに `<案件>/.agent/.local/plugins/design-bridge/capture/` に作り、中に `.venv/`（Python の仮想環境）、`ms-playwright/`（headless shell）、所有印 `owner.json` を置く。状態フォルダ直下の `.venv/` と、`.agent` を `.claude` に読み替えた場所の旧配置は、使わず触らない。

### 前提

- Node.js 22 以上、Git、Bash を使う。作るときは Python 3.12〜3.14（64 bit、free-threaded でないもの、`ensurepip` を含むもの）も要る。
- 対応環境は Windows x64 と Linux x64（Ubuntu 22.04・24.04・26.04、Debian 12・13）。ほかは照合値がないため、取得の前に止まる。
- Linux では Chromium が使う OS のライブラリ（libnss3、libasound2 など）が要る。Debian と Ubuntu では python3-venv も要る。
- Windows で長いパスを有効にしていない場合は、案件のパスを約 75 文字以内にする。
- 案件はローカルのドライブにある Git リポジトリのルートで、`.agent/.local/` が Git の除外対象かつ未追跡であること。`--project-root` と `--python` は絶対パスで指定する。

### 承認と構築

入口は [setup_venv.sh](setup/setup_venv.sh) で、`--project-root <案件> [--python <絶対パス>] [--allow-download <計画の要約値>]` を受け付ける。

1. `--allow-download` を付けずに実行し、版、取得先、取得して消すもの、プロキシ、容量、置き場所、依存定義と照合値の SHA-256、計画の要約値を確かめる。何も作らず、取得もしない。
2. 表示の内容を利用者に示して承認を得る。非対話では構築しない。承認は使い回さず、都度 `progress.md` に記録する。
3. 承認後に `--python <Python の絶対パス> --allow-download <計画の要約値>` を付けて実行する。表示のあとで版、置き場所、プロキシなどが変わると要約値が合わずに止まるので、1 からやり直す。Python は案件の外にある実体を指定する（名前からは探さない）。

- 依存は [依存定義](setup/requirements.txt) の SHA-256 に一致する wheel だけを入れる。pip の設定ファイル（`pip.ini`・`pip.conf`）は読ませない。
- 子プロセスに渡す環境変数は、`PATH` などの基本の変数とプロキシ（`HTTP_PROXY`・`HTTPS_PROXY`・`NO_PROXY`）だけ。取得先や検証を変える変数や、社内の証明書を指定する変数（`SSL_CERT_FILE`・`NODE_EXTRA_CA_CERTS` など）も渡さない。
- headless shell と一緒に取得される ffmpeg（Windows では winldd も）は撮影に使わないので、導入後に消す。
- 導入後に、[照合値](setup/browsers.json) とブラウザを照らし、site-packages が pip・playwright・greenlet だけで、起動時に実行されるファイルがないことを確かめる。一致しなければ止まる。

### 所有と保持

- 所有の根拠は、利用者のホームの `.agent/.local/plugins/design-bridge/capture-environments.json`（台帳）に置く。案件の `owner.json` は台帳の番号を指すだけで、案件を写したり移したりすると一致しない。
- 保持（Preserved）は、台帳と実体（案件と `capture/` の場所、基底の Python、仮想環境、ブラウザと site-packages の要約値、リンクがないこと）がすべて一致し、いまの依存定義と照合値で作ったものだけ。
- 台帳と一致しない環境は、使わず、実行せず、撤去もしない。下の手順で手で消す。
- 作り直しは撤去してから行う。既存の環境への再導入はない。依存定義や照合値が更新された場合も、撤去してから作り直す。

### 撮影の前の確認

撮影の処理は、起動の前に `node setup/check-workspace.mjs verify --project-root <案件>` を実行し、結果の JSON の `ok` が true のときだけ進める。この確認は `capture/` の中のものを実行しない。撮影の Python は `-B` を付けて起動する（`__pycache__` ができると site-packages の要約値が一致しなくなる）。

### 撤去

入口は [teardown_venv.sh](setup/teardown_venv.sh) で、`--project-root <案件> [--apply]` を受け付ける。

- `--apply` がなければ対象を表示するだけ。
- 台帳と一致し、`capture/` の下にリンクやジャンクションがない場合だけ、`capture/` と台帳の項目を消す（Linux の仮想環境が作るリンクは除く）。親の状態フォルダは消さない。
- 使用中のファイルがあると途中で止まる。使っているプログラムを終えて、もう一度実行する。

### 手での後始末

リンクが残って撤去が止まった場合や、台帳と一致しない場合は、次の順に手で消す。

1. 表示されたリンクの指す先を確かめ、リンク先を消さない方法でリンクだけを外す（Windows はフォルダのリンクとジャンクションを `rmdir`、ファイルのリンクを `del`、Linux は `rm`）。
2. `capture/` を消す。
3. 台帳に残る項目は、同じ場所に作り直すと置き換わる。

複数の利用者が使う端末で、ほかの利用者が案件のフォルダに書ける場合は、`capture/` を差し替えられるおそれがある。確認と起動の間の差し替えは防げないので、案件のフォルダに書けるのを自分だけにする。

## 子プロセスの起動

[check-workspace.mjs](setup/check-workspace.mjs) と [local-design.mjs](local-design.mjs) は、git などの子プロセスを `setup/` や `scripts/` のフォルダから起動し、対象のリポジトリは git の `-C` で渡す。Windows で案件内に置かれた実行ファイルが代わりに起動されるのを防ぐためである。
