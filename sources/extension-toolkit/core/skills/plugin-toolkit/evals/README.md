# plugin-toolkit の評価例

作る・足す・移す・配布先と版を決める、の各場面で、期待する動きを示す。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_new_shell_only.md) | 新しいプラグインの作成 | 同じ名前も、移す元も無い |
| [case-02](case-02_shell_with_migration.md) | 新しいプラグインに、手元のスキルを移す | 移す元があり、入れ物が無い |
| [case-03](case-03_add_to_existing.md) | 今あるプラグインに、手元のスキルを移す | 入れ物が既にある |
| [case-04](case-04_hook_extraction.md) | 設定ファイルのフックをプラグインに切り出す | 移す元がフック |
| [case-05](case-05_non_interactive.md) | 非対話での作成 | `--non-interactive` |
| [case-06](case-06_naming_collision.md) | 同じ名前のプラグインがある | 名前の重なり |
| [case-07](case-07_target_classification.md) | 制限の付いたスキルの、配布先の分類 | 制限を表せない配布先がある |
| [case-08](case-08_add_target.md) | 配布先を増やす | 新しい配布先 |
| [case-09](case-09_restructure_request.md) | 旧構成を新構成へ移す依頼 | 担当が違う |
| [case-10](case-10_version_decision.md) | 版を上げるかどうか | 配布物が変わるか |
| [case-11](case-11_legacy_in_place.md) | 旧構成のプラグインを、そのまま直す | `plugins/` だけがある |
| [case-12](case-12_name_in_ledger.md) | 前にあったプラグインの名前で作る | 台帳だけが残っている |
| [case-13](case-13_remove_target.md) | 配布先を減らす | 外す配布先が掲載されている |

全部で 13 件。

## 評価の前提

- 隔離した見本のリポジトリと、合成したスキル・設定ファイルを使う。利用者の設定は、読まない・変えない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。
- 移すケースでは、移す元の要約値を前後で比べる。

## 確かめ方

各ケースの「入力」の状態を作って依頼し、「期待動作」「期待出力」と比べる。ファイルの差分、報告、終了状態を別々に見る。分岐を足したら、続きの番号でケースを足し、この一覧も直す。

`runnable: true` を書いた case-05 と case-06 は、`run_evals.py` で動かせる。リポジトリのルートを `--scope-root` に渡す。case-05 は `create` のプレビューの内容を、case-06 は、このリポジトリに既にあるプラグインの名前で止まることを確かめる。どちらもファイルを変えない。Node.js 24 以上が要る。
