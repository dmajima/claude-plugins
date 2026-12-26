# Case 60: 出力先がシンボリックリンクなら `--force` 有無を問わず拒否

## 入力

- 入力 PPTX: 任意の有効な PPTX
- 出力 MD: `<セッション>/output.md`（このパスが既に **シンボリックリンク** として配置されている、例えば `/etc/cron.d/payload` 等の攻撃対象を指す）
- オプション: `--force`（有効でも拒否される）

## 期待動作

1. 入力 PPTX が存在することを確認
2. `__init__` 内でパス解決前に `_reject_output_link` を呼ぶ
3. 出力パスの `is_symlink()` が True のため、`--force` の値に関わらず `ValueError` を raise
4. メッセージ: `Refusing to write through symlink: <絶対パス>`
5. python-pptx での読み込み前に停止（fail-closed）
6. 終了コード: 1

## 期待出力

- 標準エラー: `Error: Refusing to write through symlink: <セッション>/output.md`
- 終了コード: 1
- 攻撃対象ファイルは上書きされない

## 分岐の根拠

`convert_from_pptx.py:_reject_output_link` はパス解決前と `_check_safe_output` 内で呼び出す:
```python
# 判定条件を示す擬似コード（実行しない）
_reject_output_link(path)
if path.exists() and not force:
    raise ValueError(f"Output already exists (use --force to overwrite): {path}")
```

シンボリックリンクは `--force` より優先される（CWE-59 / CWE-367 TOCTOU 対策）。
共有環境や CI 上で攻撃者がシンボリックリンクを差し込んで任意ファイル上書きを狙う攻撃を防御する。

## 関連ケース

- [case-41_force_overwrite.md](case-41_force_overwrite.md): 通常の `--force` 上書き
- [case-10_path_traversal_images_dir.md](case-10_path_traversal_images_dir.md): images-dir のパストラバーサル拒否
