# case-04: URL なし — 対話モード

## 入力

```
ailead のデータを取得して
```

## 前提条件

- ailead 共有 URL が引数に含まれていない

## 期待動作

### Phase 1: URL確認
- 引数に `dashboard.ailead.app/share/` パターンの URL がない
- `質問機能または会話` でユーザーに URL を確認する

```
質問機能または会話({
  question: "ailead の共有リンク URL を入力してください",
  header: "ailead URL",
  options: [
    { label: "URL を入力する", description: "dashboard.ailead.app/share/... 形式の URL" }
  ]
})
```

### Phase 2以降
- ユーザーが URL を提供した場合: 正常系と同様のフローを実行
- ユーザーが中止した場合: 処理を中断

## 期待出力

共有 URL の確認依頼。対象未定の間は取得なし。

## 分岐の根拠

URL なしでスキルが起動された場合の対話的 URL 取得フロー。

## 関連ケース

- [case-05 文字起こし未完了](case-05_empty_transcript.md)
