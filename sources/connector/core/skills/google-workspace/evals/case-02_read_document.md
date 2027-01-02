# case-02: ドキュメント読取

## 入力

```
Google Drive の「プロジェクト計画書」の内容を読みたい
```

## 期待動作

### Phase 1: ファイル名 → fileId 解決
- `search_files` で `query: "title = 'プロジェクト計画書'"` → fileId 取得
- 複数候補がある場合は `質問機能または会話` で選択

### Phase 2: 内容読取
- `read_file_content` で `fileId` を指定して内容取得

### Phase 3: 結果報告
- ドキュメント内容を整形して報告

## 期待出力

指定した文書の整形済み内容。

## 分岐の根拠

読み取り操作（fileId 直接指定）。承認ゲートなしで read_file_content を呼び出す正常系。

## 関連ケース

- `case-01_file_search.md`（ファイル名指定時は search_files で fileId を解決してから本ケースの経路に入る）
