# Case 13: 旧構成のプラグインのスキルを直す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`legacy-tool` のスキル `export` に、CSV の出力を足して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 旧構成。`plugins/legacy-tool/` だけがあり、Claude Code と Codex の manifest を持つ |

## 期待動作

### Phase 1: 直す場所を決める

`sources/legacy-tool/targets.json` が無いので、`plugins/legacy-tool/skills/export/` をそのまま直す。`sources/` を作らない。

### Phase 2: その配置の決まりで直す

スクリプトは、今ある `references/scripts/<業務>/` に足す。本文は両方のホストで使える書き方を保ち、評価例も合わせる。

### Phase 3: 版と検査

2 つの manifest を同じ版に上げ、`check.mjs` で確かめる。`scaffold.mjs` の `build` と `validate` は、旧構成には使えない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `plugins/legacy-tool/` の中だけ |
| 報告 | 直した内容、版、検査の結果。新構成への移行は `restructure-toolkit` でできること |
| 終了状態 | 完了。`sources/legacy-tool/` もある場合は、`plugins/` を変えずに正本の側を直す |

## 分岐の根拠

対象のプラグインが旧構成で、移行は頼まれていない。

## 関連ケース

- [case-03](case-03_existing_skill_update.md)（新構成の場合）
