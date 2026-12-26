# Case 18: 取り込み済みのプラグインの、README の版が古いと言われる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`report-kit` は 3.0.0 なのに、README が 2.4.0 のままなので直して」 |
| 引数 | `--sync-readme --target claude-code,codex` |
| 既存状態 | `report-kit` は取り込み済み。正本 `sources/report-kit/` は 3.0.0、`plugins/report-kit/` は 2.4.0。カタログの参照先は `./plugins/report-kit` で、README の行は 2.4.0 |

## 期待動作

### Phase 1: 合っていると伝える

- 導入のコマンドで届くのは旧構成の 2.4.0 なので、行の版は正しいと伝える
- `sync-readme` をプレビューし、行が変わらないことを示す。3.0.0 に手で書き換えない

### Phase 2: いつ変わるかを示す

- 3.0.0 になるのは切替（`switch`）のときで、担当は `restructure-toolkit` だと伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | なし |
| 報告 | 今の版が正しい理由と、変わる時期 |
| 終了状態 | 変更なしで終了 |

## 分岐の根拠

台帳の状態が「取り込み済み」で、カタログが旧構成を参照している。

## 関連ケース

- [case-04](case-04_sync_readme_only.md)（新構成が届いている場合）
- [case-12](case-12_imported_source_kept.md)（参照先を直すよう頼まれる場合）
