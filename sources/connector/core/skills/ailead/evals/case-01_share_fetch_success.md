# case-01: 正常系 — 共有リンクからデータ取得

## 入力

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/EXAMPLE_ONLY
```

## 前提条件

- 共有リンクが有効な場合の模擬応答を使用し、保存先に同名の成果物がない
- 文字起こし・AI要約が完了済み

## 期待動作

### Phase 1: URL 確認
- 引数から `dashboard.ailead.app/share/` パターンの URL を検出
- share key を抽出

### Phase 2: セッション作業領域準備
- 新規のタスク ID を明示し、`.agent/.local/work/<ID>/progress.md` と `workspace/` を用意する
- venv 構築（`setup_venv.sh`）

### Phase 3: データ取得
- `fetch_share.py` を venv の Python で実行
- 4件すべての生成と検査に成功してから、既存ファイルを上書きせず保存する
  - `workspace/response.json`
  - `workspace/transcript.txt`
  - `workspace/summary.md`
  - `workspace/metadata.json`

### Phase 4: 結果報告
- 会議タイトル・日時・所要時間を報告
- 参加者一覧と発言割合を報告
- 文字起こしセグメント数・トピック数を報告
- 保存先と HLS URL の有無を報告し、共有キーや URL は伏せる

### Phase 5: クリーンアップ
- `teardown_venv.sh` で対象を確認する。今回作成した不要な venv の削除は承認後に `--apply` を指定して実行する

## 期待出力

- 終了コード 0。診断に共有キー、URL、会議の内容を出さない
- `response.json` に取得した GraphQL 応答を保存する
- `transcript.txt`: `[HH:MM:SS - HH:MM:SS] 発話者: テキスト` 形式
- `summary.md`: Markdown形式の要約（概要・キーワード・トピック）
- `metadata.json`: JSON形式のメタデータ

## 分岐の根拠

正常系の基本フロー。全ステップがエラーなく完了するケース。

## 関連ケース

- [case-02 operationHash 更新 — 既知ハッシュ失敗からの自動復旧](case-02_hash_outdated.md)
