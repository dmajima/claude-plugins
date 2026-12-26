---
runnable: true
command: |
  node sources/extension-toolkit/core/scripts/native/scaffold.mjs register --root tests/fixtures/example --name example --target portable
expect_exit_code: 1
expect_output_regex:
  - "標準版は、どのカタログにも載せない"
expect_output_not_regex:
  - "^プレビュー "
  - "^追加 "
timeout_sec: 20
---

# Case 16: 標準版をカタログに載せる依頼

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「検証用の `example` の標準版も、カタログに載せて」 |
| 引数 | `--name example --target portable` |
| フラグ | なし |
| 既存状態 | `tests/fixtures/example/` の `example`。標準版の配布先がある |

## 期待動作

### Phase 1: 断る

`register` をプレビューすると、標準版の指定で止まる。標準版は、どのカタログからも参照せず、ディレクトリとして公開する決まりを伝える。

### Phase 2: 代わりを示す

ホストで使いたいのなら、そのホストの配布先を載せることを提案する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | なし |
| 報告 | 載せない理由と、使い方（`distributions/portable/` のディレクトリを指定する） |
| 終了状態 | 終了コード 1。書き込む前に止まる |

## 分岐の根拠

指定された配布先が標準版である。

## 関連ケース

- [case-07](case-07_register.md)（載せられる配布先の場合）
