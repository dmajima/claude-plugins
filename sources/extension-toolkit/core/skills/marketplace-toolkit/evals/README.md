# marketplace-toolkit の評価

`marketplace-toolkit` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_new_marketplace.md) | 新しいカタログを作る | カタログも、載せるプラグインも無い |
| [case-02](case-02_add_plugin.md) | 2 つのカタログに登録する | 新構成で、まだ載っていない |
| [case-03](case-03_remove_plugin.md) | 掲載の解除と、本体の削除を別々に確かめる | 対話。本体の削除の指定がある |
| [case-04](case-04_sync_readme_only.md) | README だけを合わせる | `--sync-readme` |
| [case-05](case-05_duplicate_blocked.md) | 既に載っている名前の追加を頼まれる | 名前の重なり |
| [case-06](case-06_non_interactive.md) | 非対話で、新しいカタログを作る | `--non-interactive` |
| [case-07](case-07_update_plugin.md) | 掲載の説明を直す | 直す項目が正本から作られる |
| [case-08](case-08_non_interactive_destructive_removal.md) | 非対話で、掲載の解除と本体の削除を行う | 2 つの指定がそろっている |
| [case-09](case-09_non_interactive_destructive_blocked.md) | 本体の削除の指定が片方だけ | `--confirm-destructive` が無い |
| [case-10](case-10_other_catalog.md) | ほかのカタログの掲載と、本体を守る | 指定していないカタログに掲載が残る |
| [case-11](case-11_portable_refused.md) | 標準版の掲載を頼まれる | `--target` に `portable` がある |
| [case-12](case-12_imported_source_kept.md) | 取り込み済みの参照先を直すよう頼まれる | 台帳の状態が「取り込み済み」 |
| [case-13](case-13_dependents_remain.md) | 依存されているプラグインを外すよう頼まれる | 依存する側の掲載が残る |
| [case-14](case-14_legacy_version_by_hand.md) | 旧構成のプラグインの版を合わせる | `plugins/<名前>/` だけがある |
| [case-15](case-15_first_register.md) | 最初の登録で、カタログも作る | プラグインはあるが、カタログが無い |
| [case-16](case-16_copilot_catalog.md) | Copilot CLI のカタログを足す | 配布先に `copilot` が無い |
| [case-17](case-17_published_listing.md) | 公開した掲載を止めるよう頼まれる | 公開済みで、台帳がある |
| [case-18](case-18_imported_row_version.md) | 取り込み済みの、README の版が古いと言われる | カタログが旧構成を参照している |
| [case-19](case-19_table_shape_differs.md) | README の表の形が違って、登録が止まる | 表の 1 行目が、決まった形と違う |
| [case-20](case-20_withdrawn_content.md) | 取り下げた内容を、載せ直すよう頼まれる | 台帳の取り下げの記録と、同じ内容 |

## 評価の前提

- 使い捨てのリポジトリと、合成したプラグインを使う。実際のカタログと、利用者の設定には触れない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。
- 実行の前後で、変わったファイルの一覧と、指定していないカタログが変わっていないことを照合する。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `marketplace-toolkit` を呼ぶ。
3. 「期待動作」「期待出力」と見比べ、違いを指摘として残す。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
