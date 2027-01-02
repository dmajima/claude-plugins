# Markdown 出力手順

ローカルの VTT・SRT・TXT から Markdown を作成・再開する場合は[共通の突合手順](../../../references/local-minutes.md)に従う。以下の個別処理は、[作業 ID を採れないとき](../../../references/work.md#作業-id-を採れないとき)を除いて、共通経路の代替には使わない。

## 前提

- `minutes-composer` が `workspace/minutes.json` を出力済みであること
- 外部入力では[独立査読後の出力条件](../../../references/work.md#独立査読後の出力条件)を満たし、[環境構築](setup.md)に従って `PY` を同じ作業の `workspace/meeting-minutes/workspace/.venv` の Python に設定したこと

## 手順

### 1. Markdown 生成

```bash
"$PY" -B \
  "$SKILL_DIR/scripts/output/generate_md.py" \
  --input "$SESSION_DIR/workspace/minutes.json" \
  --output "$SESSION_DIR/minutes.md"
```
## トラブルシューティング

| 問題 | 対処 |
|------|------|
| `minutes.json` が見つからない | `workspace/minutes.json` の存在を確認。minutes-composer が完了しているか確認 |
| 日本語が文字化けする | `generate_md.py` 先頭の `sys.stdout.reconfigure` を確認 |
| 出力内容が空 | `minutes.json` の内容を確認（`agendas` 配列が空でないか） |
