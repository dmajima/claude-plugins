# 変換手順

ローカルの VTT・SRT・TXT から Markdown を作成・再開する場合は[共通の突合手順](../../../references/local-minutes.md)に従う。以下の個別処理は、[作業 ID を採れないとき](../../../references/work.md#作業-id-を採れないとき)を除いて、共通経路の代替には使わない。

## 前提

- [`setup.md`](setup.md) の手順で、venv が構築済みか、`PY` を決めてあること
- 入力ファイルがセッション作業領域の `inputs/` に配置されていること

## 手順

### 1. 入力の配置

ユーザーが直接テキストを貼り付けた場合:
- セッション作業領域の `inputs/transcript_raw.txt` に保存する

ファイルパスが指定された場合:
- 対象の `inputs/` に提供されたファイルをそのまま使う。外の資料は許可された範囲で元の拡張子を保ったコピーを置き、例の `transcript_raw.txt` を実際の名前に置き換える

### 2. Python スクリプトで変換

```bash
"$PY" -B \
  "$SKILL_DIR/scripts/convert/convert_transcript.py" \
  --input "$SESSION_DIR/inputs/transcript_raw.txt" \
  --output "$SESSION_DIR/workspace" \
  --title "会議タイトル"
```
### 3. 出力確認

以下が生成される:

| ファイル | 配置先 | 内容 |
|---------|-------|------|
| `transcript.txt` | `workspace/` | 標準形式の文字起こし |
| `metadata.json` | `workspace/` | 会議メタデータ |

### 4. メタデータの補完

Python スクリプトで自動推定できないフィールドがある場合、
対話 UI または会話でユーザーに確認する。

- 会議タイトル（ファイル名から推定できない場合）
- 会議日時（タイムスタンプがない場合）
- 参加者の所属（発話者名のみ判明している場合）

### 5. 下流スキルへの引き渡し

変換完了後、`minutes-composer` に引き渡す。
`workspace/transcript.txt` と `workspace/metadata.json` が connector:ailead と同一形式であるため、
`minutes-composer` はデータソースを意識せずに処理できる。
