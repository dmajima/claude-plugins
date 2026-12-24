# Case 09: 設計書の画面イメージの参照を追加する

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「設計書の画面イメージを更新して」 |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 撮影環境があり、`verify` が通る。作業 ID `20261223_01_login` の `progress.md`、`specs/screens/S001_login.md`、`mocks/S001_login.html`（`mocks/` 内の CSS と画像だけを参照）がある。`specs/assets/` に画像はなく、設計書に画面イメージの参照もない |

## 期待動作

### Phase 1: 撮影
- 画像を `specs/assets/S001_login.png` に書く

### Phase 2: 設計書
- `![画面イメージ](../assets/S001_login.png)` を追加する差分を示して確認する
- 承認された場合だけ追記し、ほかの内容は変えない
- 非対話では設計書を変えず、追記すべき参照を報告する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `specs/assets/S001_login.png` |
| 変更ファイル | 承認時だけ `specs/screens/S001_login.md`。`progress.md`、`capture-log.jsonl` |
| 外部への接続 | なし |
| 標準出力（要約） | 画像と、設計書の変更の有無 |
| 終了状態 | 成功 |

## 分岐の根拠

画像は撮影時に直接書くが、設計書の変更は差分を確認してから行う（[撮影の手順](../references/procedures.md)の 6）。

## 関連ケース

- [case-07](case-07_replace_existing_image.md): 既存の画像がある場合
- [case-02](case-02_capture_non_interactive.md): 非対話
