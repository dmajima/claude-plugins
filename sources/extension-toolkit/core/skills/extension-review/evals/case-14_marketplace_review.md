# Case 14: カタログのレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「このリポジトリのマーケットプレイスをレビュー」 |
| 引数 | リポジトリのルート。ディレクトリ名は、カタログの名前と違う |
| フラグ | なし |
| 既存状態 | 3 つのカタログとルートの README がある。旧構成が 2 つ、取り込み済みが 1 つ、切替済みが 1 つ載っている。取り込み済みのプラグインの Codex の項目だけが、新しい配布物を指している |

## 期待動作

### Phase 1: 対象をそろえる

`.claude-plugin/marketplace.json`・`.agents/plugins/marketplace.json`・`.github/plugin/marketplace.json` と、ルートの README、載っているプラグインの台帳を対象にする。`common`・`marketplace`・`process` のチェックリストを使う。

ディレクトリ名とカタログの名前が違うことは、指摘しない。

### Phase 2: 機械検査

`check.mjs` で、参照先・書式・一覧・対応する版の表を確かめる。`run_checks.py` には、リポジトリのルートを渡す。

### Phase 3: 担当を決めて頼む

`marketplace-fit-reviewer`（まとめ役）・`plugin-structure-reviewer`・`architect` の 3 人に、個別に頼む。

### Phase 4: まとめる

取り込み済みのプラグインは、切り替えるまで旧構成を指すのが正しい。参照先の誤り（`CATALOG_SOURCE`）を Critical とする。

カタログの指摘を直すスキルは `marketplace-toolkit`、切り替えの操作は `marketplace-publish` と案内する。カタログは書き換えない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 3 人 |
| 指摘 | Critical 1 件（M-4-1） |
| 総合判定 | `REJECT` |
| 変わるファイル | なし |
| 終了状態 | 完了 |

## 分岐の根拠

対象がカタログである。カタログが 1 つか 2 つしか無いリポジトリでは、無いカタログの項目を NA とする。

## 関連ケース

- [case-34](case-34_scope_undeclared.md)（公開範囲の拡大が書かれていない場合）
