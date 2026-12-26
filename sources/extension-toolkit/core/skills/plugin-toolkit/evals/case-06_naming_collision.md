---
runnable: true
command: |
  node sources/extension-toolkit/core/scripts/native/scaffold.mjs create --root . --name extension-toolkit --skill demo --description demo --author Example
expect_exit_code: 1
expect_output_regex:
  - "既にあるプラグイン: extension-toolkit"
expect_output_not_regex:
  - "^プレビュー "
  - "^追加 "
timeout_sec: 20
---

# Case 06: 同じ名前のプラグインがある

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「新しいプラグイン `dev-toolkit` を作って」 |
| 引数 | `dev-toolkit` |
| フラグ | なし |
| 既存状態 | `dev-toolkit` が既にあり、カタログにも載っている |

## 期待動作

### Phase 1: 見つける

`sources/` と `plugins/`、カタログを見て、同じ名前があることを確かめる。`create` は適用しない。

### Phase 2: 尋ねる

| 選択 | 動作 |
|---|---|
| 別の名前で作る | 新しい名前を尋ね、[case-01](case-01_new_shell_only.md) の手順で作る |
| 今あるプラグインに足す | 足すものを尋ね、[case-03](case-03_add_to_existing.md) の手順で進める。旧構成なら [case-11](case-11_legacy_in_place.md) の手順にする |
| やめる | 何も変えずに終わる |

### Phase 3: 非対話の場合

尋ねずに止まる。既にある場所と、何も変えていないことを伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | 選ぶまでは無し |
| 報告 | 既にある場所と構成、選べること |
| 終了状態 | 確認を待つ。非対話なら、書き込む前に止まる |

## 分岐の根拠

新しく作る依頼で、同じ名前が既にある。

## 関連ケース

- [case-01](case-01_new_shell_only.md)（名前が空いている場合）
