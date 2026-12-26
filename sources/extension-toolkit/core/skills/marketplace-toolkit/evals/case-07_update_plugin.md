# Case 07: 掲載の説明を直す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「カタログの `dev-toolkit` の説明を直して」 |
| 引数 | `--update-plugin dev-toolkit --description "開発の定型作業をまとめて行う" --target claude-code,codex` |
| 既存状態 | 新構成。`dev-toolkit` 0.2.0 が 2 つのカタログに載っている。`adapter.json` に説明の上書きは無い |

## 期待動作

### Phase 1: 直す場所を伝える

- カタログの説明は正本から作られるので、直すのは `core/plugin.json` の `description` だと伝える。Claude Code だけ変えたいなら `adapter.json` の `display.description` になることも示す
- 配布物の manifest も変わるので、版を上げることと、実測がやり直しになることを伝える。それでも直すかを確かめる

### Phase 2: 正本から合わせる

- 正本の説明と版（0.2.1）を直し、`build` する
- 載っている 2 つのカタログを並べて `register` をやり直す
- README の説明の欄は手で書いた文として残るので、`sync-readme --description` で合わせる

### Phase 3: 確かめる

- `check.mjs` に、カタログの区分の不合格が無い。`CATALOG_FORM` の「正本から作る内容と違う」が消えている
- `EVIDENCE_REQUIRED` は残る。0.2.1 の実測を記録するまで公開できないと伝え、`marketplace-publish` に渡す

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/plugin.json`、配布物、対応表、Claude Code のカタログ、`README.md` |
| しないこと | カタログだけを手で書き換えること |
| 終了状態 | 変更は成功。検査は、実測の不足で不合格のまま引き渡す |

## 分岐の根拠

`--update-plugin` があり、直す項目が正本から作られるものである。

## 関連ケース

- [case-04](case-04_sync_readme_only.md)（版だけがずれている場合）
- [case-14](case-14_legacy_version_by_hand.md)（旧構成の場合）
