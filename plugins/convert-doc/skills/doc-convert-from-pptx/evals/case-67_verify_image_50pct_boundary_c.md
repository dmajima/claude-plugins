# case-67 `verify_md.py` 画像カバレッジ 50% 境界値（条件 75パーセント）

## 入力

| パターン | PPTX 画像数 | MD 画像数 | 期待判定 |
|---|---|---|---|
| 34c | 4 | 3 | PASS（75%）|

- MD の画像は実際に保存された別々の画像を相対パスで参照する。同一パスの重複や壊れた参照は有効な画像数に加えない。
- オプション: `--report <セッション>/coverage_report.json --threshold 0.85`

## 期待動作

1. `verify` で `pptx_image_total = 4`、`md_image_total` をそれぞれカウント
2. 判定式 `pptx_image_total and md_image_total < pptx_image_total * 0.5` を評価
5. `3 < 2.0` は False → PASS

## 期待出力

- `passed: true`、終了コード 0

## 分岐の根拠

`verify_md.py:verify`:
```python
if pptx_image_total and md_image_total < pptx_image_total * 0.5:
    failures.append(f"images: pptx={pptx_image_total} md={md_image_total} (less than 50%)")
```

50% ちょうどは PASS（`<` 比較のため）。閾値変更時の回帰検出用境界ケース。

## 関連ケース

- [case-25_verify_pass.md](case-25_verify_pass.md): 通常 PASS
- [case-58_verify_fail.md](case-58_verify_fail.md): テキストカバレッジ FAIL
- [case-04_image_extraction.md](case-04_image_extraction.md): 画像抽出の正常系
- [case-34 `verify_md.py` 画像カバレッジ 50% 境界値（条件 50パーセント）](case-34_verify_image_50pct_boundary.md)
