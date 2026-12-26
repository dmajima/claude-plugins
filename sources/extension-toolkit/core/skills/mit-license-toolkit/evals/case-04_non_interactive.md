# Case 04: 非対話で、引数の値を使う

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`bar-toolkit` にライセンスを設定して」 |
| 引数 | `--non-interactive --copyright-year 2026 --copyright-holder "Acme Corp" --author "Acme Corp" --no-save` |
| 既存状態 | 新構成。`plugin.json` に別の作者名がある。変更の内容への承認が、依頼に書かれている。`license-info.json` には別の会社の登録がある |

## 期待動作

### Phase 1: 引数だけで決める

- 保存済みの情報を読まない。引数の値を使う
- 作者名は既にあるので変えない

### Phase 2: 承認と一致するときだけ書く

- プレビューの内容が、依頼に書かれた承認と同じなら適用する。違えば、予定を示して止まる

## 期待出力

| 項目 | 期待値 |
|---|---|
| 質問 | 0 回 |
| `LICENSE` | `Copyright (c) 2026 Acme Corp` |
| 変わらないもの | `license-info.json`、作者名 |
| 終了状態 | 成功 |

## 分岐の根拠

`--non-interactive` があり、要る値がそろっている。`--no-save` がある。

## 関連ケース

- [case-05](case-05_missing_holder.md)（著作権者が無い場合）
- [case-06](case-06_missing_license_entry.md)（`--license-id` が見つからない場合）
