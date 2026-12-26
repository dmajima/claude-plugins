# skill-toolkit の評価例

作る・直す・絞る・単独で使う、の各場面と、止まる場合の、期待する動きを示す。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_new_skill_interactive.md) | 新しいスキルを、対話で作る | 名前だけの指定 |
| [case-02](case-02_new_skill_non_interactive.md) | 新しいスキルを、非対話で作る | `--non-interactive` |
| [case-03](case-03_existing_skill_update.md) | 今あるスキルに機能を足す | 同じ名前のスキルがある |
| [case-04](case-04_with_python_setup.md) | Python を使うスキル | 同梱のスクリプトが Python を使う |
| [case-05](case-05_external_dependency.md) | 外部のスキルを参考にする場合 | 参考にするスキルの指定 |
| [case-06](case-06_no_branching.md) | 分岐の無い単純なスキル | `--no-branching` |
| [case-07](case-07_error_naming_collision.md) | 名前が重なる、入れるプラグインが無い | 作る前の確認で止まる |
| [case-08](case-08_size_overflow_split.md) | 足すと 200 行を超える場合 | 行数の見込み |
| [case-09](case-09_handoff_demo_approval.md) | 引き渡しの前の実演と承認 | 動作の変わる変更 |
| [case-10](case-10_restricted_skill.md) | 利用者に直接起動させないスキル | 制限の指定 |
| [case-11](case-11_host_expansion.md) | ホストが置換する書き方の本文 | 本文の安全の検査 |
| [case-12](case-12_standalone_skill.md) | Claude Code だけで使う単独のスキル | プラグインに入れない |
| [case-13](case-13_legacy_plugin_skill.md) | 旧構成のプラグインのスキルを直す | `plugins/` だけがある |
| [case-14](case-14_selected_targets.md) | 一部の配布先だけに出すスキル | 公開する配布先の指定 |
| [case-15](case-15_listed_skill_fix.md) | カタログに載せているスキルの、小さな修正 | 新しい内容の実測が無い |
| [case-16](case-16_host_words.md) | 特定のホストの語が残った本文 | `HOST_SPECIFIC` |

全部で 16 件。

## 評価の前提

- 隔離した見本のリポジトリと、合成したスキルを使う。利用者の設定は、読まない・変えない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。

## 確かめ方

各ケースの「入力」の状態を作って依頼し、「期待動作」「期待出力」と比べる。ファイルの差分、報告、終了状態を別々に見る。

`runnable: true` を書いた case-07 は、`run_evals.py` で動かせる。リポジトリのルートを `--scope-root` に渡す。検証用の `example` に、既にある名前のスキルを足そうとして止まることを確かめる。ファイルは変えない。Node.js 24 以上が要る。

分岐を足したら、[評価例の書き方](../../../references/guides/eval-guide.md) に沿って、続きの番号でケースを足し、この一覧も直す。
