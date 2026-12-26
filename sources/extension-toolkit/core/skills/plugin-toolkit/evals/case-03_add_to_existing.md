# Case 03: 今あるプラグインに、手元のスキルを移す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` プラグインに、手元のスキル `linter` を追加」 |
| 引数 | `dev-toolkit --add skill:linter` |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit` が掲載されている。配布先は Claude Code・Codex と標準版。`linter` はプロジェクトの設定にあり、プラグインには無い |

## 期待動作

### Phase 1: 名前と範囲を確かめる

`sources/dev-toolkit/targets.json` から、配布先と、同じ名前のスキルやコマンドが無いことを確かめる。公開するスキルが増えることを示し、承認を得る。

### Phase 2: 登録して写す

`add-skill` で登録と骨組みを作り、骨組みを写した内容で置き換える。書き換えと配布先の決め方は [case-02](case-02_shell_with_migration.md) の Phase 3 から 5 と同じにする。

### Phase 3: 周りを合わせる

`core/README.md` に説明を足し、版を上げて生成する。増えた範囲を台帳の承認待ちに書く。

### Phase 4: 引き渡し

カタログの版の同期は `marketplace-toolkit`、公開の判定は `marketplace-publish` の担当と伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/linter/`、`targets.json`、必要ならアダプター、README、版、配布物、対応表、台帳 |
| 報告 | 増えたスキルと配布先、検査の結果、残っている作業 |
| 終了状態 | 完了。移す元は変わらない |

## 分岐の根拠

指定された名前のプラグインが既にある。

## 関連ケース

- [case-11](case-11_legacy_in_place.md)（プラグインが旧構成の場合）
