# case-08 既定で非表示スライドを除外する

## 入力

- 入力 PPTX: 3 スライド構成
  - スライド 1: 通常 "表示"
  - スライド 2: `show="0"` 属性付き "非表示"
  - スライド 3: 通常 "表示2"

## 期待動作

1. スライド 2 は `_is_hidden(slide) == True` で除外
2. 出力には 2 スライドのみ含まれる
3. 出力スライド番号は連番（スライド 1 → H1、スライド 3 → `## 表示2`）

## 期待出力

```markdown
# 表示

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

[case-64 明示指定で非表示スライドを含める](case-64_include_hidden.md)
なし
