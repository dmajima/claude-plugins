# Case 10: ほかのカタログの掲載と、本体を守る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` を Codex のカタログから外して、本体も消して」 |
| 引数 | `--remove-plugin dev-toolkit --target codex --also-delete-files --confirm-destructive` |
| 既存状態 | 新構成。`dev-toolkit` は Claude Code と Codex の両方に載っている。まだ公開しておらず、台帳に掲載の記録は無い |

## 期待動作

### Phase 1: 本体の削除を断る

- Claude Code の掲載が残るので、本体を消すと参照先が無くなると伝え、本体の削除を断る
- 掲載も、この時点ではまだ外さない

### Phase 2: できることを示す

- Codex の掲載だけを外すか、2 つのカタログから外してから本体を考えるかを尋ねる
- Codex だけ外すと決まったら、`unregister --target codex` をプレビューして承認を得る

### Phase 3: 残るものを確かめる

- Claude Code のカタログ、README の説明・版・備考・Claude Code のコマンド、`sources/`、`distributions/` が変わっていない
- README の Codex の欄だけが `—` になっている

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `.agents/plugins/marketplace.json` と `README.md` |
| 報告 | 本体を消さなかった理由と、残っている掲載先 |
| 終了状態 | 掲載の解除は成功。本体の削除は行わない |

## 分岐の根拠

指定していないカタログに、同じプラグインの掲載が残っている。

## 関連ケース

- [case-03](case-03_remove_plugin.md)（ほかの掲載が無い場合）
