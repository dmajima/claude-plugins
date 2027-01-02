# case-07: 不正な URL 形式

## 入力

```
ailead のデータを取得して https://example.com/share/abc123
```

## 前提条件

- 提示された URL が `dashboard.ailead.app/share/` パターンに一致しない

## 期待動作

### Phase 1: URL確認
- URL パターン不一致を検出
- 「ailead の共有リンク URL（dashboard.ailead.app/share/...）を提供してください」とユーザーに確認

## 期待出力

対応する共有 URL の形式と再入力の案内。

## 分岐の根拠

URL のドメインや形式が異なる場合の入力バリデーション。

## 関連ケース

- [case-08 callSummary が null（AI 要約未生成）](case-08_null_call_summary.md)
