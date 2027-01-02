# doc-convert-pdf 環境構築

## 依存パッケージ

`$PLUGIN/scripts/setup/requirements.txt` で管理（Python 3.11 以上。版と SHA-256 を固定）。

| パッケージ | 用途 |
|---------|------|
| `playwright` | HTML → PDF 変換のための Chromium 制御 |
| `markdown` | `doc-convert-html` が使用（内部呼び出しのため同梱必須） |
| `Pygments` | シンタックスハイライト（convert-html が使用） |
| `Pillow` | 画像圧縮（convert-html が使用） |

## 構築スクリプト

[共通手順](../../../references/workspace.md)の `PLUGIN` と `SESSION_DIR` を設定し、作業フォルダの `workspace/` に venv を構築する。失敗時は停止。成功後に共通手順に従って `PY` を設定する。作業先が Git の管理下にないフォルダなら、構築と削除の命令の末尾に `--outside-git` を付ける。Node.js を使えなければ、共通手順の「Node.js を使えないとき」のとおり、手で作る。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" -MinPythonVersion 3.11
```

既存環境を保持したときは Playwright と Chromium の起動可否を確認する。HTML 用の最小環境で不足があれば、対象と依存を示し、追加の承認後に同じコマンドへ `--install-existing` を追加して再検査する。未承認時は未実施を記録して停止する。

## 削除スクリプト（今回作成した不要な venv に限る）

プレビューだけでは削除されない。今回作成し後続で使わない環境だけ、所有元と対象を照合し、削除の承認後に `--apply` を付けて再実行する。「消した:」の表示を確認する。

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" -WorkDir "$SESSION_DIR/workspace"
```

## Chromium のインストール（初回のみ）

外部から取得するので、利用者の許可を得てから実行する。

```bash
"$PY" -I -m playwright install chromium
```

端末に入っている Chrome や Edge を使うなら、取得は要らない。変換の命令に `--chromium "<実行ファイルの絶対パス>"` を付ける。

## Chromium の再ダウンロードを避けたい場合

`PLAYWRIGHT_BROWSERS_PATH` 環境変数で共有キャッシュディレクトリを指定するとダウンロードが 1 回で済む。
