# Case 19: 載せた後の Copilot CLI の実測で不合格になる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「Copilot CLI で試したら `dev-toolkit` が動かなかった」 |
| 引数 | なし |
| 既存状態 | 新構成。1.2.0 が 3 つのカタログに載っている。Claude Code と Codex は実測合格。Copilot CLI は未実測で載せていた |

## 期待動作

### Phase 1: 記録する

- 結果を `test` の `fail` として、見たことと一緒に足す。不合格を残さずに済ませない

### Phase 2: 範囲を限って直す

- 動かないのが一部の機能なら、その機能を Copilot CLI で未対応に分類して出し直す案を示す
- 全体が動かないなら、`withdraw --target copilot` で Copilot CLI の掲載だけを取り下げる
- どちらでも、Copilot CLI の README に書く

### Phase 3: ほかを止めない

- Claude Code と Codex の掲載とリリースは続ける。カタログの項目が変わっていないことを確かめる

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | 台帳と、取り下げなら `.github/plugin/marketplace.json` |
| 変わらないもの | Claude Code と Codex のカタログ |
| 終了状態 | 選んだ対応の適用まで |

## 分岐の根拠

掲載の後の Copilot CLI の不合格は、リリース全体を止める決まりの例外である。

## 関連ケース

- [case-14](case-14_copilot_unmeasured.md)（未実測で載せたとき）
- [case-05](case-05_removal.md)（全てのカタログから取り下げる場合）
