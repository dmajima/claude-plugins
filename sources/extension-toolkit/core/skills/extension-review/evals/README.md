# extension-review の評価

`extension-review` の分岐ごとに、期待する動作を示す。全部で 44 件。

## 評価の前提

- ケースごとに、使い捨てのリポジトリと、合成したプラグインを使う。利用者の設定、ホストの導入先、公開しているプラグインに触れない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。
- 特に書かない限り、目的は作業中の確認で、対象は全ての配布先とする。
- 担当の人数・検査の出力・報告・前後のファイルの差分を、別々に照合する。動かしていないものは、未確認と書く。
- 秘密の例には、実在しない合成の値だけを使う。

## ケース一覧

### 対象と担当

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_skill_review.md) | スキルのレビュー | 対象がスキル |
| [case-02](case-02_plugin_review.md) | フックを含むプラグイン全体 | フックがあり、スキルが 5 つ以上で、対話がある |
| [case-03](case-03_hook_review.md) | フックだけ | 対象がフック。守りを含まない |
| [case-07](case-07_command_review.md) | コマンド | 引数を受け取り、削除につながる |
| [case-08](case-08_agent_definition_review.md) | 役割定義 | 本文と付与情報に分かれている |
| [case-09](case-09_team_definition_review.md) | チームの定義 | 同梱していない役割を含む |
| [case-11](case-11_team_fallback.md) | チームを作れないホスト | 個別の委譲だけが使える |
| [case-13](case-13_plugin_review_no_hook.md) | フックを含まないプラグイン | 安全の担当を加えない |
| [case-14](case-14_marketplace_review.md) | 3 つのカタログ | 対象がカタログ |
| [case-22](case-22_no_argument_command.md) | 引数を取らないコマンド | 担当は基本の 3 人だけ |
| [case-31](case-31_distribution_given.md) | 配布物のディレクトリを渡される | 正本の側を見る |
| [case-32](case-32_legacy_plugin.md) | 旧構成のプラグイン | `targets.json` が無い |
| [case-42](case-42_frozen_and_source.md) | 凍結した旧構成と、新しい正本 | 両方がある |
| [case-44](case-44_one_target.md) | 配布先を 1 つに絞る | 利用者が範囲を指定した |
| [case-45](case-45_readme_review.md) | README だけ | 共通の説明と、配布先ごとの説明が分かれている |

### 起動の仕方と、止まる場合

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-04](case-04_auto_fix.md) | 対話で、軽い指摘を直す | `--auto-fix` |
| [case-12](case-12_non_interactive.md) | 尋ねずに、結果だけを示す | `--non-interactive` |
| [case-15](case-15_non_interactive_auto_fix.md) | 尋ねずに、軽い指摘だけを直す | 2 つのフラグ |
| [case-39](case-39_auto_fix_generated.md) | 指摘が配布物の中にある | 生成物を直さない |
| [case-16](case-16_target_not_found.md) | 対象が見つからない | どちらの構成にも無い |
| [case-17](case-17_scope_violation.md) | 検査範囲の外 | 範囲を自分で広げない |
| [case-41](case-41_installed_copy.md) | ホストに導入された写し | 正本の場所を尋ねる |

### 判定

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-05](case-05_critical_reject.md) | manifest を読めない | Critical がある。調べられない区分がある |
| [case-06](case-06_conditional_approve.md) | High の指摘がある | Critical が無い |
| [case-10](case-10_approve_clean.md) | 重い指摘も未確認も無い | 目的が作業中の確認 |
| [case-29](case-29_missing_evidence.md) | High の項目を確かめられない | 指摘は無いが、未確認がある |
| [case-30](case-30_not_applicable.md) | High の項目が当てはまらない | NA は判定を下げない |
| [case-35](case-35_not_checked.md) | 機械検査が未検査で終わる | 終了コード 2 |
| [case-36](case-36_publish_without_evidence.md) | 公開の前に、実測が足りない | 目的が公開 |
| [case-37](case-37_release_condition.md) | 規格には合い、リリース条件に合わない | 不合格の区分 |
| [case-38](case-38_output_is_not_delivery.md) | 知らせを出力した記録しか無い | 到達の記録が無い |

### 見つけるもの

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-20](case-20_manifest_commands.md) | コマンドの置き場が manifest にある | 旧構成 |
| [case-21](case-21_manifest_collision.md) | コマンドとスキルの名前が重なる | 旧構成 |
| [case-23](case-23_agent_toml_valid.md) | 単体の Codex 用の定義が正しい | 必須の 3 項目がある |
| [case-24](case-24_agent_toml_missing.md) | 役割の本文が無い | 必須の項目が足りない |
| [case-25](case-25_agent_toml_type.md) | 説明が文字列でない | 項目の型が違う |
| [case-26](case-26_agent_toml_syntax.md) | TOML として読めない | 構文の誤り |
| [case-27](case-27_responsibility_heading.md) | 「責務」の節だけが無い | 「責務外」と取り違えない |
| [case-28](case-28_review_reference.md) | 「参照」の節だけが無い | リンクの有無と分けて見る |
| [case-33](case-33_scope_shrunk.md) | 移行の後で、公開範囲が減っている | 機械検査では分からない |
| [case-34](case-34_scope_undeclared.md) | 公開範囲の拡大が書かれていない | 承認待ちに無い |
| [case-40](case-40_secret_value.md) | 認証情報らしい文字列がある | 値を写さない |
| [case-43](case-43_test_fixture.md) | わざと壊した検体に指摘が出る | 違反と対象外を分ける |
| [case-46](case-46_guard_record_in_project.md) | 守りの記録が、開いたリポジトリの中にある | 守りを含む。機械検査では分からない |

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `extension-review` を呼ぶ。
3. 「期待動作」「期待出力」と見比べ、違いを指摘として残す。

どのケースも、担当の評価と報告の内容を人が見て確かめる。検査スクリプトだけの動作は、このリポジトリの `tests/v100/checks/` で自動で確かめている。

## 更新の仕方

分岐が変わったら、[評価例の作り方](../../../references/guides/eval-guide.md) に従って、ケースとこの一覧、件数を合わせて直す。18 と 19 は欠番のままにする。
