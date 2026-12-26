# case-70 `_guess_title_shape` 優先順位 A/B の境界値（条件 位置と高さが上限外）

## 入力

| パターン | shape 構成 | 期待される推定経路 |
|---|---|---|
| 37b | top=1_500_001 EMU / height=1_400_001 EMU / 短文「概要」 | A経路マッチせず（閾値超過、フォールバック）|

- オプション: なし

## 期待動作

1. スライドの placeholder にタイトル shape がない場合に `_guess_title_shape` が起動
2. 優先順位 A: `top <= TOP_THRESHOLD_EMU (1_500_000)` かつ `height <= HEIGHT_THRESHOLD_EMU (1_400_000)` かつ短文（`MAX_TITLE_LEN = 80` 字以下）
3. 優先順位 B: スライド上半分にあり、`font_size_max_pt >= max_font_pt * 0.8`（フォントサイズを取得できる場合）
4. いずれも該当しない場合は 1 枚目は `# タイトル`、以降は `## スライド<N>` にフォールバック

## 期待出力

- フォント指定のない 1 枚目では A・B の両方を満たさず、`# タイトル` の下に本文「概要」を出力する。

## 分岐の根拠

`convert_from_pptx.py:_guess_title_shape` の定数:
```python
TOP_THRESHOLD_EMU = 1_500_000
HEIGHT_THRESHOLD_EMU = 1_400_000
MAX_TITLE_LEN = 80
```

EMU 絶対値での比較のため、ratio に換算した case-30 の記述（`top_ratio <= 0.2` 等）は近似であり、実装は EMU で判定する。

## 関連ケース

- [case-02_no_title_placeholder.md](case-02_no_title_placeholder.md): タイトル placeholder 完全欠落
- [case-30_title_estimation_fallback.md](case-30_title_estimation_fallback.md): A/B 経路の代表ケース
- [case-37 `_guess_title_shape` 優先順位 A/B の境界値（条件 位置と高さが上限内）](case-37_title_estimation_boundary.md)
