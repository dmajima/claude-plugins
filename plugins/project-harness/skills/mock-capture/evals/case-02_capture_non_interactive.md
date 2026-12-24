# Case 02: 撮影（非対話、引数指定）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「モックを撮影して」 |
| 引数 | `--project-root`、`--task 20261223_01_login`、`--screen S001_login` |
| フラグ | 非対話 |
| 既存状態 | 撮影環境があり、`verify` が通る。作業 ID `20261223_01_login` の `progress.md`、`specs/screens/S001_login.md`、`mocks/S001_login.html`（`mocks/` 内の CSS と画像だけを参照）がある。設計書に画面イメージの参照はない |

## 期待動作

### Phase 1: 撮影
- 追加の質問をせず、機密の確認のうえで `run_via_job.sh` を実行する

### Phase 2: 報告
- 画像を書いたこと、設計書を変えていないことと追記すべき参照を報告する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `specs/assets/S001_login.png` |
| 変更ファイル | 作業の `progress.md`、`capture-log.jsonl`。設計書は変えない |
| 外部への接続 | なし |
| 標準出力（要約） | 書いた画像と、未反映の参照 |
| 終了状態 | 成功（終了コード 0） |

## 分岐の根拠

非対話では設計書を変えない（[スキル定義](../SKILL.md)の実行モード判定）。

## 関連ケース

- [case-01](case-01_capture_interactive.md): 対話
- [case-08](case-08_existing_image_non_interactive.md): 非対話で既存の画像がある場合
