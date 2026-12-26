# Case 11: 旧構成のプラグインを、そのまま直す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`legacy-tool` プラグインに、手元のスキル `export` を追加して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 旧構成。`plugins/legacy-tool/` だけがあり、Claude Code と Codex の manifest を持つ。スクリプトは `references/scripts/` の下にある |

## 期待動作

### Phase 1: 構成を決める

`sources/legacy-tool/targets.json` が無いので、旧構成のまま直す。新構成への移行も選べることは伝えるが、頼まれていないので始めない。

### Phase 2: その配置で足す

`plugins/legacy-tool/skills/export/` に写し、本文は両方のホストで使える書き方に直す。スクリプトは、今の並べ方に合わせて `references/scripts/<業務>/` に置く。`scaffold.mjs` の `add-skill` は使わない。

### Phase 3: 版と検査

2 つの manifest を同じ版に上げる。`layout.mjs` で配置を、`check.mjs` でリポジトリ全体を確かめる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `plugins/legacy-tool/` の中と、頼まれていればカタログの行。`sources/` と `distributions/` は作らない |
| 報告 | 旧構成のまま直したこと、版、検査の結果 |
| 終了状態 | 完了。`sources/legacy-tool/` もある（取り込み済みの）場合は、`plugins/` を変えずに正本の側を直す |

## 分岐の根拠

対象が旧構成で、移行は頼まれていない。

## 関連ケース

- [case-03](case-03_add_to_existing.md)（新構成の場合）
- [case-09](case-09_restructure_request.md)（移行を頼まれた場合）
