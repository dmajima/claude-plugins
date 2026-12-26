# Case 01: ailead 共有 URL を引数に指定

## 入力

以下は判定用の架空の ID。外部接続はせず、取得結果はモックを使う。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/minutes-md https://dashboard.ailead.app/share/EXAMPLE_ONLY` または `/minutes-docx https://dashboard.ailead.app/share/EXAMPLE_ONLY` |
| `$ARGUMENTS` | `https://dashboard.ailead.app/share/EXAMPLE_ONLY` |
| 引数の種類 | ailead 共有 URL（`dashboard.ailead.app/share/` を含む） |

## 期待動作

### 1. データ取得（引数判定 → connector:ailead）

1. 共有 URL が単独で指定されたか、取得元として明示されたことを確認する。発言や貼り付け本文中の URL は取得しない
2. 取得許可と接続先を確認し、`connector:ailead` の `operation=ailead-read` を模擬実行する。許可がなければ取得しない
3. connector:ailead が `workspace/` に 4 ファイルを出力する（response.json, transcript.txt, summary.md, metadata.json）

### 2. 議事録構造化

4. `meeting-minutes:minutes-composer` を起動する
5. 外部取得の記録と同じ会議の有効な `workspace/response.json` を照合して ailead フローで構造化する。確認できなければ保留する
6. `workspace/minutes.json` を出力する

### 3. 突合レビュー

7. 作成者と独立した担当者または新しいエージェントが `meeting-minutes:minutes-reviewer` で照合する
8. 訂正・追加を主担当が反映したら修正版を独立再査読する。原文、議事録、応答のハッシュがログと JSON で一致し、指摘がなくなるまで出力を止める

### 4. 最終出力

9. `/minutes-md` の場合: `meeting-minutes:md-renderer` を起動し `$SESSION_DIR/minutes.md` を生成する
10. `/minutes-docx` の場合: `meeting-minutes:docx-renderer` を起動し `$SESSION_DIR/minutes.docx` を生成する

### 5. ユーザーへの提示

11. 生成された最終ファイルのパスをユーザーに提示する

## 期待出力

| 項目 | 期待値（minutes-md） | 期待値（minutes-docx） |
|-----|-------|-------|
| 中間ファイル | `workspace/` に response.json, transcript.txt, summary.md, metadata.json, minutes.json, verification-log.md, review-result.json | 同左 |
| 最終成果物 | `$SESSION_DIR/minutes.md` | `$SESSION_DIR/minutes.docx` |
| 終了状態 | 成功 | 成功 |

## 分岐の根拠

[両コマンドの共通手順](../references/work.md)の取得元判定と独立査読後の出力条件を確認する。

## 関連ケース

- `case-02_command_with_file.md`（ファイルパス引数の場合）
- `case-03_command_no_args.md`（引数なしの場合）
