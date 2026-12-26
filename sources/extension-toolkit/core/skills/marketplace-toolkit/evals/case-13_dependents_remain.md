# Case 13: 依存されているプラグインを外すよう頼まれる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`shared-runtime` をカタログから外して」 |
| 引数 | `--remove-plugin shared-runtime --target claude-code,codex` |
| 既存状態 | 新構成。`dev-toolkit` が `targets.json` で `shared-runtime` に依存し、2 つのカタログに載っている |

## 期待動作

### Phase 1: 止まる

- `unregister` が「依存するプラグインが掲載されている: dev-toolkit」で止まる。Codex の側も書かれていないことを確かめる

### Phase 2: 選べる道を示す

- `dev-toolkit` を先に外す
- `dev-toolkit` の依存を見直し、不可欠でないなら `targets.json` から外して作り直す
- `shared-runtime` を残す

`--target codex` だけに変えて進めない。Codex では道具が止めないが、`dev-toolkit` の README に、入れられないプラグインの案内が残るためである。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | なし |
| 報告 | 依存しているプラグインの名前と、選べる道 |
| 終了状態 | 停止 |

## 分岐の根拠

掲載が残るプラグインが、外す対象に依存している。

## 関連ケース

- [case-10](case-10_other_catalog.md)（依存が無く、ほかの掲載が残る場合）
