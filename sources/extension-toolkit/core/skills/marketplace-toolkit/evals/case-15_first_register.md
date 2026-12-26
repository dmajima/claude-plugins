# Case 15: 最初の登録で、カタログも作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「作ったプラグインを Claude Code と Codex で使えるように登録して」 |
| 引数 | `--add-plugin dev-toolkit --target claude-code,codex` |
| 既存状態 | 新構成。`create --marketplace acme` で作った `dev-toolkit` がある。カタログは 1 つも無い |

## 期待動作

### Phase 1: 止まった理由を読む

- `register` が「カタログが無い」で止まる。別のリポジトリと取り違えていないかと、新しく作ってよいかを確かめる

### Phase 2: カタログと一緒に登録する

- `--marketplace acme` を付けてプレビューし、作られるカタログの ID が `adapter.json` の `catalog.id`（`acme-claude-plugins`・`acme-codex-plugins`）になることを示す
- 適用し、`check.mjs` に、カタログの区分の不合格が無いことを確かめる。実測の記録がまだ無ければ `EVIDENCE_REQUIRED` が残るので、公開の前に要ることとして伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 2 つのカタログ |
| README | ホスト別の表と、対応する版の表が足される |
| 報告 | カタログの ID と所有者の名前（作者名になる）、README の残りの節がまだ無いこと |
| 終了状態 | 成功 |

## 分岐の根拠

載せるプラグインはあるが、カタログのファイルが無い。

## 関連ケース

- [case-01](case-01_new_marketplace.md)（プラグインも無い場合）
