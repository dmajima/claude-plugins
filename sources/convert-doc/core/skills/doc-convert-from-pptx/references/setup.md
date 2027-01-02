# doc-convert-from-pptx 環境構築

## 依存パッケージ

`$PLUGIN/scripts/setup/requirements.txt` で管理（Python 3.11 以上。版と SHA-256 を固定）。

| パッケージ | 用途 |
|---------|------|
| `python-pptx` | PPTX ファイルのパース・要素抽出 |
| `lxml` | SmartArt の `diagramData` XML を解析（XXE 対策として `XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)` を使用） |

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
## オフライン要件

本スキルは外部 API へのアクセスを行わない。インターネット接続がない環境でも変換可能。
