# 環境構築（projectboard スキル）

projectboard スキルの実行前提と、作業用の Python 環境・取得回の作成と削除の手順。

## 前提ツール

| ツール | 用途 | 必須 |
|------|------|------|
| Bash 4 以上（Windows では Git Bash） | scripts/ 配下のシェルスクリプト実行 | 必須 |
| Node.js 24 以上 | 作業先の検査、取得回の作成と後始末 | 必須 |
| Git 2.26 以上 | 作業先が Git に入らないことの確認 | 作業先がリポジトリの中なら必須 |
| curl 7.55 以上 | ProjectBoard API 呼び出し | 必須 |
| jq 1.6 以上 | JSON 整形・リクエストボディ構築 | 必須 |
| Python 3.11 以上 | urlKey 変換・CSV 整形・スケジュール解析・**WebSocket+STOMP 接続**（書き込み時） | 必須 |

## 依存パッケージ

**projectboard 自体の外部 PyPI 依存はゼロ**（標準ライブラリのみで完結 — ADR-2）。
venv はプラグイン共通のため、[依存の一覧](../../../scripts/setup/requirements.txt)
（ailead 用の `requests` を含む）でまとめて構築する。

> **書き込み時の WebSocket 接続**: `scripts/write/stomp_session.py` が Python 標準ライブラリ
> （socket / ssl）のみで SockJS+STOMP の WebSocket 接続を実装している（外部 WebSocket ライブラリ不要）。
> 書き込み API は connectionId が「生きた接続」であることを要求するため、書き込みは必ず
> stomp_session.py 経由で実行する（[api-write.md](api-write.md) セクション 1.2）。

## venv 構築

[実行条件と作業先](../../../references/service-context.md)に従い、対象プロジェクト、明示したタスク ID と `progress.md`、スキルとプラグインの配置を先に確認する。以下の変数はこの確認で解決した絶対パスを使う。作業 ID を採れないときは、[その節](#作業-id-を採れないとき)の違いを当てる。

```bash
# WORK_DIR はセッション作業領域（.agent/.local/work/<ID>/workspace）
bash "${PACKAGE_DIR}/scripts/_shared/venv/setup_venv.sh" -WorkDir "$WORK_DIR" -MinPythonVersion 3.11
```

venv は `$WORK_DIR/.venv` に作成される。`ignored: false` と表示されたら、[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md) の 3 節に従って確かめ、止めずに続ける。
Python スクリプトは venv の python を明示指定し、配布物の中に `__pycache__` を作らないよう `-B` を付けて実行する:

```bash
# Windows
"$WORK_DIR/.venv/Scripts/python.exe" -B "${SKILL_DIR}/scripts/resolve/urlkey.py" <urlKey>
# Unix
"$WORK_DIR/.venv/bin/python" -B "${SKILL_DIR}/scripts/resolve/urlkey.py" <urlKey>
```

> **Windows の PowerShell から起動する場合**: Python の子プロセスが終わらなくなることがあるため、直接 `&` で起動せず、プラグイン共通の [Start-Job ラッパー](../../../scripts/run_via_job.sh) を使用する。Bash からは上記の直接実行でよい。
>
> ```bash
> bash "${PACKAGE_DIR}/scripts/run_via_job.sh" \
>   "$WORK_DIR/.venv/Scripts/python.exe" "${SKILL_DIR}/scripts/resolve/urlkey.py" <urlKey>
> ```

## 取得回の作成

ログインの前に検査済みの `$WORK_DIR` 直下へ専用ディレクトリを新設する。作成に失敗したら停止する。再試行・並行実行時も既存の取得回を使い回さない。

本人だけが読み書きできる権限で、検査した作業先に取得回を作成する。

```bash
bash "${SKILL_DIR}/scripts/cleanup/cleanup_sensitive.sh" --create "$WORK_DIR"
```

終了値 0 のときだけ、標準出力の取得回名を `PB_RUN` とし、`PB_DIR` を `$WORK_DIR/$PB_RUN` に設定する。

この操作の終了まで取得回の名前 `$PB_RUN` と専用ディレクトリ `$PB_DIR` を保持する。Cookie・取得結果・送信ボディ・一時 CSV は `$PB_DIR` 内だけに置く。venv は引き続き `$WORK_DIR/.venv` を使う。

### 除外の設定に入っていないときの警告

取得回には、処理の間だけ、ログイン済みのセッション（`cookies.txt`）が平文で入る。作成のときに標準エラー出力へ `ignored: false` と出たら、止めずに、ログインの前に次の 3 点を利用者に警告してから続ける。答えは待たない。

- 作業フォルダ（`.agent/.local/`）が Git の除外の設定に入っていないこと
- 処理の間、ログイン済みのセッションが入ったファイルをそこに置き、終わりに消すこと
- 後始末が終わるまで、`git add` などで取り込まないこと。`.gitignore` に `/.agent/.local/` を足すと、取り込まれなくなること

委譲されているときは、同じことを、成功時に返すマニフェストの `summary` に短く添える。

作業領域に追跡済みのファイルがあると、`TRACKED_FILES` の理由コードを出して止まる。経路にリンクがあるとき、作業先が対象プロジェクトの `.agent/.local/` の下でないときも、作業先の確認を促す文を出して止まる。どの場合も取得回は作られない。中身を読まずに利用者へ伝え、ログインへ進まない。

## 作業 ID を採れないとき

[実行条件](../../../references/service-context.md#作業-id-を採れないとき)のとおり、採番せずに続ける。次のほかは、ほかの節の手順と変わらない。

1. 作業先は、[実行条件の「作業先のフォルダ」](../../../references/service-context.md#作業先のフォルダ)で決める。リポジトリの中で、指定が無ければ、尋ねずに[リポジトリの中のフォルダ](../../../scripts/_shared/work/guide.md#リポジトリの中のフォルダを使うとき)を作る。Git の外で尋ねるときは、処理の間だけ、ログイン済みのセッション（`cookies.txt`）を平文で置き、終わりに消すことを伝え、共有や同期の対象でない、本人だけが読み書きできるフォルダを頼む。書き込みは、承認を確かめられなければ、どの作業先でも行わない。
2. 作業先がリポジトリの外のときだけ、環境の準備と整理のコマンドの末尾に `--outside-git` を付ける。`workspace/` は、環境の準備が作る。作ったフォルダの環境は、承認を尋ねずに、終わりに消す。
3. 取得回は、同じコマンドで `$WORK_DIR` の直下に作る。作ったら、その場所を伝える。会話が途切れて後始末できなかったときに、本人が消せるようにするため。リポジトリの中では、[除外の設定に入っていないときの警告](#除外の設定に入っていないときの警告)も同じに行う。リポジトリの外では要らない。
4. 残す CSV とレポートは、後始末の前に、作業先のフォルダの直下の未使用の名前へ移す。後始末は、成功・失敗・中止のどれでも省かない。

Node.js 24 以上を使えないときは、取得回を作ることも消すこともできない。ログインへ進まずに、操作を行えないことを伝える。取得回を手で作って代えない。

## venv 削除

次の呼出しはプレビュー専用。この操作で作成し後続工程が使わない venv に限り、所有者と対象を照合し削除承認後に `--apply` を付けて再実行する。`消した` の表示を確認する。

```bash
bash "${PACKAGE_DIR}/scripts/_shared/venv/teardown_venv.sh" -WorkDir "$WORK_DIR"
```

## 機密ファイルの後始末（必須）

成功・失敗・中止のいずれでも今回の取得回を指定する。成果物として残す CSV とレポートは先にセッションフォルダ直下の未使用の名前へ移動する。

```bash
bash "${SKILL_DIR}/scripts/cleanup/cleanup_sensitive.sh" "$WORK_DIR" "$PB_RUN"
```

[取得回の検査処理](../scripts/cleanup/run-dir.mjs) が所有印と実パスを確認し、今回の Cookie、取得・送信・解析の定型 JSON と一時 CSV だけを削除する。共有領域のファイルや手動採取した HAR は対象外。取得回の不明・失敗時は残存の可能性を報告し、一括削除で代用しない。
