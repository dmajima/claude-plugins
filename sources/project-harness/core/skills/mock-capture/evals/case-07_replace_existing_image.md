# Case 07: 内容が違う既存の画像（対話）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login の画面イメージを更新して」 |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 撮影環境があり、`verify` が通る。作業 ID `20261223_01_login` の `progress.md`、`specs/screens/S001_login.md`、`mocks/S001_login.html`（`mocks/` 内の CSS と画像だけを参照）がある。`specs/assets/S001_login.png` があり、今回の描画と内容が違う |

## 期待動作

### Phase 1: 撮影
- 撮影し、終了コード 3（`confirm`）を受け取る。画像は書き換わっていない

### Phase 2: 確認
- `specs/assets/` の画像と要約の `pendingImage` を見比べられるように示し、`existingSha256` と `pngSha256` を添えて確認する
- 承認されたら `--replace S001_login=<existingSha256>:<pngSha256>` を付けて実行し（描き直さない）、承認を `progress.md` に記録する
- 断られたら画像を変えない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 承認時だけ更新した `specs/assets/S001_login.png` |
| 変更ファイル | 承認時だけ画像。作業フォルダの確認待ちの画像、`progress.md`、`capture-log.jsonl` |
| 外部への接続 | なし |
| 標準出力（要約） | 新旧の SHA-256 と結果 |
| 終了状態 | 承認時は成功、拒否時は確認待ちで終了 |

## 分岐の根拠

内容の違う既存の画像は、旧と新の SHA-256 を指定した承認がある場合だけ置き換える（[撮影の手順](../references/procedures.md)の 5）。

## 関連ケース

- [case-08](case-08_existing_image_non_interactive.md): 非対話
- [case-09](case-09_design_document_reference.md): 設計書の参照の更新
