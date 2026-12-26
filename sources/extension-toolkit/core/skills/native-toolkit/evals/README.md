# native-toolkit の評価例

操作の選び方、プレビューから適用への進み方、検査の結果の読み方、止まる場合の、期待する動きを示す。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_generation.md) | 雛形の作成と再実行 | 適用の指定、名前の有無 |
| [case-02](case-02_registration.md) | 掲載済みのプラグインの、版の同期 | 載っている配布先だけが対象 |
| [case-03](case-03_isolation.md) | 配布物の分離 | 配布先と、実機を使えるか |
| [case-04](case-04_resume.md) | 別のホストで始めた作業の再開 | 進捗と今の状態が合うか |
| [case-05](case-05_command_collision.md) | コマンドと同じ名前のスキルを断る | 名前の重なり |
| [case-06](case-06_unknown_goal.md) | 目的が分からない依頼 | 種別も目的も無い |
| [case-07](case-07_register.md) | カタログへの新しい登録 | 配布先の明示、未掲載 |
| [case-08](case-08_add_skill.md) | 今あるプラグインへのスキルの追加 | 頼まれた拡大 |
| [case-09](case-09_check_only.md) | 検査だけの依頼 | 変更を頼まれていない |
| [case-10](case-10_hand_edited_output.md) | 配布物を直接直す依頼 | 対象が生成物 |
| [case-11](case-11_scope_growth.md) | 頼まれていない公開範囲の拡大 | 検査の指摘が依頼に無い |
| [case-12](case-12_base_unavailable.md) | 比較の基準が取れない検査 | 終了コード 2 |
| [case-13](case-13_recover.md) | 強制終了の後の片付け | 変更一覧が残っている |
| [case-14](case-14_type_routing.md) | 種別の付いた依頼の受け渡し | `extension <種別> <名前>` |
| [case-15](case-15_legacy_plugin.md) | 旧構成のプラグインへの追加 | `plugins/` だけがある |
| [case-16](case-16_portable_not_listed.md) | 標準版をカタログに載せる依頼 | 配布先が標準版 |
| [case-17](case-17_listed_change.md) | 掲載しているプラグインの変更 | 新しい内容の実測が無い |
| [case-18](case-18_ignored_file.md) | Git が無視するファイルが、正本にある | `SOURCE_IGNORED` の警告 |

全部で 18 件。

## 評価の前提

- 隔離した見本のリポジトリを使う。実際の認証情報と、利用者の設定は使わない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。
- 動かしていないことは、未確認と書く。

## 自動で動かすケース

`runnable: true` を書いた case-05 と case-16 は、`run_evals.py` で動かせる。リポジトリのルートを `--scope-root` に渡す。どちらもプレビューだけで、ファイルを変えない。Node.js 24 以上が要る。
