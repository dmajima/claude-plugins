# Case 04: README だけを合わせる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「マーケットプレイスの README を最新化して」 |
| 引数 | `--sync-readme --target claude-code,codex` |
| 既存状態 | 新構成の `dev-toolkit` が 2 つのカタログに載っている。版を 0.2.0 に上げて `build` し、その内容の実測合格も台帳にあるが、README の行は 0.1.0 のまま。備考に使い方へのリンクが手で書いてある |

## 期待動作

### Phase 1: 対象を決める

- `check.mjs` の `CATALOG_README` と `CATALOG_SUPPORT` から、ずれているプラグインを挙げる

### Phase 2: 合わせる

- ずれているプラグインごとに `sync-readme` をプレビューし、変わるのが `README.md` だけであることを示してから適用する
- 説明は変えない。変える依頼が無いので `--description` を付けない

### Phase 3: 確かめる

- 行の版が 0.2.0 になり、説明と備考が元のままである
- 新しい表が末尾に足されていない
- `check.mjs` に合格する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `README.md` だけ |
| 報告 | 変わった行と、検査の結果 |
| 終了状態 | 成功 |

## 分岐の根拠

`--sync-readme` があり、カタログへの登録や説明の変更は頼まれていない。

## 関連ケース

- [case-07](case-07_update_plugin.md)（説明を変える場合）
- [case-14](case-14_legacy_version_by_hand.md)（旧構成の場合）
