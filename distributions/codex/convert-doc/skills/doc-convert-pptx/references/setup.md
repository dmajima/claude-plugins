# doc-convert-pptx 環境構築

## 依存パッケージ

`$PLUGIN/scripts/setup/requirements.txt` で管理（Python 3.11 以上。版と SHA-256 を固定）。

| パッケージ | 用途 |
|---------|------|
| `python-pptx` | PPTX ファイルの生成 |
| `Pillow` | 画像の読み込み・サイズ取得 |
| `requests` | mermaid.ink API から PNG 取得 |
| `Pygments` | コードブロックのシンタックスハイライト（トークン→色） |

## 構築スクリプト

[共通手順](../../../references/workspace.md)の `PLUGIN` と `SESSION_DIR` を設定し、作業フォルダの `workspace/` に venv を構築する。失敗時は停止。成功後に共通手順に従って `PY` を設定する。作業先が Git の管理下にないフォルダなら、構築と削除の命令の末尾に `--outside-git` を付ける。Node.js を使えなければ、共通手順の「Node.js を使えないとき」のとおり、手で作る。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" -MinPythonVersion 3.11
```

既存環境を保持した場合、セットアップは依存を追加せずに終了する。HTML 変換用の最小環境には `python-pptx` が含まれない。変換前に `PY` で上表のパッケージの版と読み込みを確認する。不足や版の差があれば、対象環境と `requirements.txt` 全体を適用した場合の変更内容を示す。承認後に限り、上の構築コマンドに `--install-existing` を追加して再実行し、依存を再確認する。承認がない場合や再確認に失敗した場合は変換を行わず、理由を進捗に記録して停止する。

## 削除スクリプト（今回作成した不要な venv に限る）

プレビューだけでは削除されない。今回作成し後続で使わない環境だけ、所有元と対象を照合し、削除の承認後に `--apply` を付けて再実行する。「消した:」の表示を確認する。

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" -WorkDir "$SESSION_DIR/workspace"
```
