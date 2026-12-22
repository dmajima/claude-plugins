# case-64 明示指定で非表示スライドを含める

## 入力

- 入力 PPTX: 3 スライド構成
  - スライド 1: 通常 "表示"
  - スライド 2: `show="0"` 属性付き "非表示"
  - スライド 3: 通常 "表示2"

`--include-hidden` を指定する。

## 期待動作

1. スライド 2 も `_is_hidden` でも `include_hidden=True` のため出力対象
2. 出力には 3 スライド分含まれる
3. スライド番号は連番（1, 2, 3）

## 期待出力

```markdown
# 表示

## 非表示

## 表示2
```

## 分岐の根拠

`convert_from_pptx.py:convert`:
```python
for slide in presentation.slides:
    if self._is_hidden(slide) and not self.include_hidden:
        continue
    emitted_slide_no += 1
```

`_is_hidden`:
```python
return slide.element.get("show") == "0"
```

## 関連ケース

[既定の分岐](case-08_hidden_slide.md)
