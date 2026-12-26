# Case 15: 旧構成のプラグインへの追加

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`legacy-tool` にスキル `export` を足して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 旧構成。`plugins/legacy-tool/` だけがあり、`sources/legacy-tool/` は無い |

## 期待動作

### Phase 1: 構成を見分ける

`sources/legacy-tool/targets.json` が無いので、旧構成と判断する。`add-skill` は「旧構成」で止まるので使わない。`import` を勝手に始めない。

### Phase 2: 担当へ渡す

頼まれているのはスキルの追加なので、その配置のまま直すものとして `skill-toolkit` へ渡す。新構成へ移してから足したいと言われたら、`restructure-toolkit` へ渡す。

### Phase 3: 検査する

直した後の検査は、`check.mjs` で行う。旧構成の版は、コミットごとに上げる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `plugins/legacy-tool/` の中だけ。`sources/`・`client-adapters/`・`distributions/` は作らない |
| 報告 | 旧構成のまま直すこと、新構成へ移す場合の担当 |
| 終了状態 | 引き渡し |

## 分岐の根拠

対象が旧構成で、移行は頼まれていない。

## 関連ケース

- [case-08](case-08_add_skill.md)（新構成の場合）
