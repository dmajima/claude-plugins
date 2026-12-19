# case-01: チャンネル検索

## 入力

```
Slack で engineering に関するチャンネルを検索して
```

## 期待動作

### Phase 1: 操作判定
- 操作種別: 読み取り（チャンネル検索）

### Phase 2: MCP ツール呼び出し
- `slack_search_channels` を `query: "engineering"` で呼び出し

### Phase 3: 結果報告
- チャンネル名・ID・トピック・説明・アーカイブ状態を一覧表示

## 期待出力

チャンネル名・ID・トピック・説明・アーカイブ状態の一覧。

## 分岐の根拠

最も基本的な読み取り操作。ID 解決が不要なケース。

## 関連ケース

- [case-02 メッセージ検索](case-02_message_search.md)
