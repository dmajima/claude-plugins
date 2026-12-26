---
description: 仕様・原因・影響範囲・技術の調査と、過去の調査の再検証を行う
argument-hint: "[調べたいこと] [depth=quick|standard|deep] [--non-interactive]"
disable-model-invocation: true
allowed-tools:
  - Skill
---

引数の内容で起動するスキルを 1 つだけ選び、引数をそのまま渡す。

| 引数 | 起動するスキル |
|---|---|
| 過去の調査の続きと追加の問い、過去の調査・報告書・回答文が正しいかの確認、過去の作業 ID だけ（例: `20260102_01_free-shipping`） | `investigation:recheck-findings` |
| それ以外。引数がない場合も含む | `investigation:orchestrator-investigation` |

## 使い方

```
/investigation:investigate 送料無料になる条件
/investigation:investigate 注文確定で 500 エラーになる原因を特定して
/investigation:investigate Customer.Rank 列を消すと何が壊れるか、全部洗い出して
/investigation:investigate 画像変換ライブラリの A と B はどちらがよいか depth=deep
/investigation:investigate 先週の送料の調査は今も正しいか
/investigation:investigate https://github.com/owner/name で、セッションの期限がどこで決まるか
```

深さは `depth=quick`、`standard`、`deep` で指定できる。質問をせずに進めるときは `--non-interactive` を付ける。

引数：`$ARGUMENTS`
