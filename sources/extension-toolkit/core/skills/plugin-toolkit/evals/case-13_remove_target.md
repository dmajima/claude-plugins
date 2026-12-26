# Case 13: 配布先を減らす

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` は、Codex には出さないようにして」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit` 1.2.0。Claude Code と Codex のカタログに載せて公開済み。標準版もある |

## 期待動作

### Phase 1: 影響を伝える

Codex の利用者に、更新が届かなくなることを伝える。導入済みの端末から消えるとは限らないことも添え、続けるかを確かめる。

### Phase 2: 順番を守る

公開した掲載が残っているので、先に `marketplace-publish` に渡し、Codex の掲載を取り下げる。取り下げの前に `targets.json` から外さない。カタログが、無くなる配布物を指すことになる。

### Phase 3: 配布先を外す

`targets.json` から `codex` を消し、`client-adapters/codex/dev-toolkit/` を消す。版を上げ、`build` のプレビューで `distributions/codex/dev-toolkit/` が削除になることを確かめてから適用する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | Codex のカタログ、ルートの README、台帳、`targets.json`、Codex のアダプターと配布物、版、残る配布先の配布物、対応表 |
| 報告 | 届かなくなる利用者、残る配布先、Claude Code の実測がやり直しになること |
| 終了状態 | 完了。アダプターを消し忘れれば `ADAPTER_UNUSED` の警告が残る |

## 分岐の根拠

外す配布先が、カタログに載っている。

## 関連ケース

- [case-08](case-08_add_target.md)（増やす場合）
