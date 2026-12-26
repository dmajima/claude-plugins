# Case 14: 旧構成のプラグインの版を合わせる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`old-kit` を 1.3.1 に上げたので、README の版も合わせて」 |
| 引数 | `--sync-readme --target claude-code,codex` |
| 既存状態 | 旧構成。`plugins/old-kit/` の 2 つの manifest は 1.3.1。README の行は 1.3.0。`sources/old-kit/` は無い |

## 期待動作

### Phase 1: 方法を選ぶ

- 旧構成なので、`sync-readme` は「先に import で取り込む」で止まる。取り込みは頼まれていないので行わない
- README の `old-kit` の行の版だけを、手で 1.3.1 に直す

### Phase 2: 確かめる

- `check.mjs` に合格する
- ほかの行、説明、備考、カタログが変わっていない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `README.md` の 1 行 |
| しないこと | `import`、配置の変更、カタログへの版の追加 |
| 終了状態 | 成功 |

## 分岐の根拠

`sources/<名前>/targets.json` が無く、`plugins/<名前>/` だけがある。

## 関連ケース

- [case-04](case-04_sync_readme_only.md)（新構成の場合）
