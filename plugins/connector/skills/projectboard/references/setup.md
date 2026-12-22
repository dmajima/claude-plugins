# 環境構築（projectboard スキル）

projectboard スキルの実行前提と venv 構築・削除手順。

## 前提ツール

| ツール | 用途 | 必須 |
|------|------|------|
| bash (Git Bash) | references/scripts/ 配下のシェルスクリプト実行 | 必須 |
| Node.js 22 以上 | 作業先の検査、取得回の作成と後始末 | 必須 |
| curl | ProjectBoard API 呼び出し | 必須 |
| jq | JSON 整形・リクエストボディ構築 | 必須 |
| python 3.9+ | urlKey 変換・CSV 整形・スケジュール解析・**WebSocket+STOMP 接続**（書き込み時） | 必須 |

## 依存パッケージ

**projectboard 自体の外部 PyPI 依存はゼロ**（標準ライブラリのみで完結 — ADR-2）。
venv はプラグイン共通（ADR-024）のため、`plugins/connector/references/scripts/setup/requirements.txt`
（全スキルの依存を統合。ailead 用の `requests` を含む）でまとめて構築する。

> **書き込み時の WebSocket 接続**: `references/scripts/write/stomp_session.py` が Python 標準ライブラリ
> （socket / ssl）のみで SockJS+STOMP の WebSocket 接続を実装している（外部 WebSocket ライブラリ不要）。
> 書き込み API は connectionId が「生きた接続」であることを要求するため、書き込みは必ず
> stomp_session.py 経由で実行する（[api-write.md](api-write.md) セクション 1.2）。

## venv 構築

[実行条件と作業先](../../../references/service-context.md)に従い、対象プロジェクト、明示したタスク ID と `progress.md`、スキルとプラグインの配置を先に確認する。以下の変数はこの確認で解決した絶対パスを使う。

```bash
# WORK_DIR はセッション作業領域（.agent/.local/work/{session}/workspace）
bash "${PACKAGE_DIR}/references/scripts/setup/setup_venv.sh" "$WORK_DIR"
```

venv は `$WORK_DIR/.venv` に作成される。Python スクリプトは venv の python を明示指定して実行する:

```bash
# Windows
"$WORK_DIR/.venv/Scripts/python.exe" "${SKILL_DIR}/references/scripts/resolve/urlkey.py" <urlKey>
# Unix
"$WORK_DIR/.venv/bin/python" "${SKILL_DIR}/references/scripts/resolve/urlkey.py" <urlKey>
```

> **PowerShell ツール経由で起動する場合（例外運用）**: Windows + PowerShell ツールでは Python 子プロセスがハングする既知事象があるため、直接 `&` 起動せずプラグイン共通の Start-Job ラッパーを使用する（グローバルルール `python-subprocess-hang-windows.md`）。通常の Bash ツール経由では上記の直接実行でよい。
>
> ```bash
> bash "${PACKAGE_DIR}/references/scripts/run_via_job.sh" \
>   "$WORK_DIR/.venv/Scripts/python.exe" "${SKILL_DIR}/references/scripts/resolve/urlkey.py" <urlKey>
> ```

## 取得回の作成

ログインの前に検査済みの `$WORK_DIR` 直下へ専用ディレクトリを新設する。作成に失敗したら停止する。再試行・並行実行時も既存の取得回を使い回さない。

本人だけが読み書きできる権限で、検査した作業先に取得回を作成する。

```bash
bash "${SKILL_DIR}/references/scripts/cleanup/cleanup_sensitive.sh" --create "$WORK_DIR"
```

終了値 0 のときだけ出力された取得回名を `PB_RUN` とし、`PB_DIR` を `$WORK_DIR/$PB_RUN` に設定する。

この操作の終了まで取得回の名前 `$PB_RUN` と専用ディレクトリ `$PB_DIR` を保持する。Cookie・取得結果・送信ボディ・一時 CSV は `$PB_DIR` 内だけに置く。venv は引き続き `$WORK_DIR/.venv` を使う。

## venv 削除

次の呼出しはプレビュー専用。この操作で作成し後続工程が使わない venv に限り、所有者と対象を照合し削除承認後に `--apply` を付けて再実行する。`Removed` を確認する。

```bash
bash "${PACKAGE_DIR}/references/scripts/setup/teardown_venv.sh" "$WORK_DIR"
```

## 機密ファイルの後始末（必須）

成功・失敗・中止のいずれでも今回の取得回を指定する。成果物として残す CSV とレポートは先にセッションフォルダ直下の未使用の名前へ移動する。

```bash
bash "${SKILL_DIR}/references/scripts/cleanup/cleanup_sensitive.sh" "$WORK_DIR" "$PB_RUN"
```

[取得回の検査処理](scripts/cleanup/run-dir.mjs) が所有印と実パスを確認し、今回の Cookie、取得・送信・解析の定型 JSON と一時 CSV だけを削除する。共有領域のファイルや手動採取した HAR は対象外。取得回の不明・失敗時は残存の可能性を報告し、一括削除で代用しない。
