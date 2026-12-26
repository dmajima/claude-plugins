# Case 01: 保存済みの情報が 1 件ある

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「保存してある情報で、`dev-toolkit` に LICENSE を付けて」 |
| 引数 | なし |
| 既存状態 | 新構成。`core/LICENSE` が無く、`core/plugin.json` に `license` が無い。`license-info.json` に、個人用（2026、合成の氏名）の 1 件だけがある |

## 期待動作

### Phase 1: 使う内容を示す

- 保存済みの情報を読み、1 件なので選ばせずに、名前・年・著作権者を示す

### Phase 2: 予定を示して、承認を得る

- [apply_license.py](../scripts/license/apply_license.py) のプレビューで、`LICENSE` と `plugin.json` が変わることを示す
- 1 件に決まっていても、書くことへの承認は省かない

### Phase 3: 適用して照合する

- プレビューの `digest` を付けて適用する。版を上げて `build` し、正本と全ての配布物を照合する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/LICENSE`、`core/plugin.json`、配布物、対応表 |
| 質問 | 適用の承認の 1 回 |
| 報告 | 入った年と著作権者、照合の結果、README の節の有無 |
| 終了状態 | 成功 |

## 分岐の根拠

保存済みの情報を使うと指定され、登録が 1 件だけである。

## 関連ケース

- [case-02](case-02_select_among_multiple.md)（2 件以上の場合）
- [case-13](case-13_legacy_manifests.md)（旧構成の場合）
