# Case 50: ラッパー経由で convert_from_pptx.py のオプションが転送される

## 入力

- 入力 PPTX: 任意の有効な PPTX
- 出力 MD: `<セッション>/output.md`
- 起動: `bash run_via_job.sh <input> <output> -PythonExe <py> --no-mermaid --include-notes`

## 期待動作

1. ラッパーは位置パラメータ `InputPath` / `OutputPath` と名前付き `-PythonExe` を解釈
2. Bash の配列 `extra_args` に `--no-mermaid` と `--include-notes` が格納される。
3. `convert_from_pptx.py` に入力・出力を位置引数として渡す。
4. 追加引数を配列から個別の引数として渡す。
5. Python 側で `argparse` が `--no-mermaid` `--include-notes` を解釈し、それぞれ `args.no_mermaid = True` `args.include_notes = True`
6. **`--no-mermaid` が反映**: 図形+コネクタや SmartArt が Mermaid 化されず、テキストフォールバック
7. **`--include-notes` が反映**: PPTX にスピーカーノートがあれば `> [!NOTE]` ブロックとして出力
8. 終了コード: 0

## 期待出力

- 標準出力: `Wrote: <出力MD>` / `Images dir: <basename>_images`
- 出力 MD:
  - ```` ```mermaid ```` ブロックは存在しない（`--no-mermaid` 効果）
  - スピーカーノートあり PPTX なら `> [!NOTE]` ブロックを含む（`--include-notes` 効果）

## 分岐の根拠

`run_via_job.sh` は引数区切りの `--` を消費し、後続のオプションをそのまま転送する。

## 確認パターン

| 入力 | 期待 |
|---|---|
| `... --no-mermaid` | MD に `\`\`\`mermaid` ブロックが 0 件 |
| `... --include-notes` | MD に `> [!NOTE]` ブロックが含まれる（PPTX にノートがあれば） |
| `... --include-hidden` | 非表示スライドも MD に出る |
| `... --max-image-size 1048576` | 1 MiB を超える画像はメタ情報のみ |
| `... -- --no-mermaid` | 先頭の `--` は除去され、`--no-mermaid` が Python に渡る |
| `... --images-dir custom_imgs` | 画像出力先が `custom_imgs/` |

## 関連ケース

- [case-48_wrapper_timeout_exit124.md](case-48_wrapper_timeout_exit124.md): ラッパー固有のタイムアウト
- [case-49_wrapper_no_python_exe_exit2.md](case-49_wrapper_no_python_exe_exit2.md): ラッパー固有の引数エラー
- [case-14_no_mermaid_flag.md](case-14_no_mermaid_flag.md): `--no-mermaid` 単独の動作
- [case-07_speaker_notes.md](case-07_speaker_notes.md): `--include-notes` 単独の動作
