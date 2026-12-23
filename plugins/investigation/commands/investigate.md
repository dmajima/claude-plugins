---
description: 仕様・原因・影響範囲・技術を、照合済みの根拠と確度付きで調べる
argument-hint: <調べたいこと>
allowed-tools:
  - Skill
---

`investigation:orchestrator-investigation` を起動し、引数をそのまま渡す。過去の調査の続きや、報告書の検証を頼まれているなら `investigation:recheck-findings` を起動する。

## 使い方

```
/investigation:investigate 送料無料になる条件
/investigation:investigate 注文確定で 500 エラーになる原因を特定して
/investigation:investigate Customer.Rank 列を消すと何が壊れるか、全部洗い出して
/investigation:investigate 画像変換ライブラリの A と B はどちらがよいか depth=deep
/investigation:investigate 先週の送料の調査は今も正しいか
```

引数：`$ARGUMENTS`
