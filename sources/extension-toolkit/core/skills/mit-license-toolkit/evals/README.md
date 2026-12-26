# mit-license-toolkit の評価

`mit-license-toolkit` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_apply_single_entry.md) | 保存済みの情報が 1 件ある | 使うと指定され、登録が 1 件 |
| [case-02](case-02_select_among_multiple.md) | 保存済みの情報が 2 件ある | 登録が 2 件以上で、id の指定が無い |
| [case-03](case-03_collect_when_absent.md) | 保存が無く、値を集めて保存する | 保存が無く、保存を頼まれている |
| [case-04](case-04_non_interactive.md) | 非対話で、引数の値を使う | `--non-interactive`。値がそろっている |
| [case-05](case-05_missing_holder.md) | 非対話で、著作権者が無い | 必須の値が足りない |
| [case-06](case-06_missing_license_entry.md) | 指定した登録が無い | `--license-id` に一致する登録が 0 件 |
| [case-07](case-07_duplicate_id.md) | 指定した id の登録が 2 件ある | `--license-id` に一致する登録が 2 件 |
| [case-08](case-08_manifest_changed.md) | 承認の後に、対象が変わる | `digest` が合わない |
| [case-09](case-09_third_party_material.md) | 第三者の資料を含める | 作者が、プラグインの著作権者と違う |
| [case-10](case-10_generated_or_frozen.md) | 生成物か、凍結した旧構成を指定される | `distributions/` の下か、取り込み済みの `plugins/` |
| [case-11](case-11_non_mit_requested.md) | MIT 以外で配りたいと頼まれる | 頼まれたライセンスが MIT でない |
| [case-12](case-12_verify_only.md) | 照合だけを頼まれ、食い違いが見つかる | 適用を頼まれていない |
| [case-13](case-13_legacy_manifests.md) | 旧構成のプラグインに付ける | `plugins/<名前>/` だけがある |

## 評価の前提

- 使い捨てのリポジトリと、合成した氏名・会社名を使う。利用者の実際の `license-info.json` を読まない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。
- 同梱スクリプトの単体の試験は、リポジトリの `tests/v100/license/` にある。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `mit-license-toolkit` を呼ぶ。
3. 「期待動作」「期待出力」と見比べる。保存の回数と、適用の回数を別々に数える。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
