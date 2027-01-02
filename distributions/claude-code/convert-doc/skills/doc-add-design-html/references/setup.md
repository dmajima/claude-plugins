# doc-add-design-html 環境構築

## 依存パッケージ

`$PLUGIN/scripts/setup/requirements.txt`（プラグイン共通）で管理（Python 3.11 以上。版と SHA-256 を固定）。
サンプル変換で `convert.py`（convert-html）を実行するため、convert-html と同じ依存を使う。

| パッケージ | 用途 |
|---------|------|
| `markdown` | Markdown → HTML 変換（サンプル変換） |
| `Pygments` | シンタックスハイライト CSS 生成 |
| `Pillow` | 画像処理 |
| `requests` | mermaid.ink アクセス（サンプルに mermaid を含む場合） |

検証スクリプト（`validate_css.py` / `validate_html.py`）自体は標準ライブラリのみで動作する。

## 構築スクリプト

[共通手順](../../../references/workspace.md)の `PLUGIN` と `SESSION_DIR` を設定し、作業フォルダの `workspace/` に venv を構築する。失敗時は停止。成功後に共通手順に従って `PY` を設定する。作業先が Git の管理下にないフォルダなら、構築と削除の命令の末尾に `--outside-git` を付ける。Node.js を使えなければ、共通手順の「Node.js を使えないとき」のとおり、手で作る。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" -MinPythonVersion 3.11
```

## 削除スクリプト（今回作成した不要な venv に限る）

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" -WorkDir "$SESSION_DIR/workspace"
```
