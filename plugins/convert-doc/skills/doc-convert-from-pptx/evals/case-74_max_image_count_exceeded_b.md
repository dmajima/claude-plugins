# case-74 画像総量・枚数の上限超過時の拒否（DoS 防御）（条件 画像合計サイズ超過）

## 入力

| パターン | PPTX 画像数 | 各画像サイズ | 期待結果 |
|---|---|---|---|
| 42d-B | 100 枚 | 3 MiB / 枚（合計 300 MiB） | `MAX_TOTAL_IMAGE_BYTES = 256 MiB` 超過 → `ValueError` |

## 期待動作

1. `_validate_pptx` を通過
2. `_handle_picture` 内で書込前に上限チェック
4. `_image_total_bytes + len(blob) > MAX_TOTAL_IMAGE_BYTES` が True になった時点で `total image bytes would exceed MAX_TOTAL_IMAGE_BYTES (...)` を raise
5. 終了コード 1

## 期待出力

- 標準エラー `Error: total image bytes would exceed MAX_TOTAL_IMAGE_BYTES (268435456)` / 終了コード 1

## 分岐の根拠

`convert_from_pptx.py:_handle_picture`:
```python
# 判定条件を示す擬似コード（実行しない）
if self._image_total_count >= MAX_IMAGE_COUNT_PER_PPTX:
    raise ValueError(
        f"image count exceeds MAX_IMAGE_COUNT_PER_PPTX ({MAX_IMAGE_COUNT_PER_PPTX})"
    )
if self._image_total_bytes + len(blob) > MAX_TOTAL_IMAGE_BYTES:
    raise ValueError(
        f"total image bytes would exceed MAX_TOTAL_IMAGE_BYTES ({MAX_TOTAL_IMAGE_BYTES})"
    )
```

CWE-400 / CWE-770 対策。ディスク満杯による外部サービス停止を防ぐ。

## 関連ケース

- [case-12_max_image_size_overflow.md](case-12_max_image_size_overflow.md): 1 画像あたりサイズ上限
- [case-22_image_extension_allowlist.md](case-22_image_extension_allowlist.md): 画像拡張子 allowlist
- [case-63 画像総量・枚数の上限超過時の拒否（DoS 防御）（条件 画像数超過）](case-63_max_image_count_exceeded.md)
