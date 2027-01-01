# environment-setup-toolkit の評価

`environment-setup-toolkit` の分岐ごとに、期待する動作を示す。特に書かない限り、対象は新構成の `extension-toolkit`。
同じ [スキル定義](../SKILL.md) と [同梱の検査](../../../scripts/setup/check-workspace.mjs) を、どのホストでも使う。

## 評価の前提

- ケースごとに、使い捨てのリポジトリを用意する。例の作業 ID は `20261226_01_test`。`.agent/.local/work/20261226_01_test/progress.md` に対象を書き、その隣の `workspace` の絶対パスを `WORKSPACE` とする。
- 特に書かない限り、`.agent/.local/` は Git の除外の設定に入っていて、追跡しているファイルは無い。
- [環境の配置と保護](../references/python-venv.md) に合う合成データを使う。取得は模擬し、実際の環境や利用者の設定に触れない。
- 引数は [操作の手順](../references/procedures.md) に従って読み替える。スクリプトの出力・終了コード、スキルの確認・報告、前後のファイルの差分を、別々に照合する。行っていない操作を合格にしない。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_setup_new_venv.md) | 依存の一覧を指定して新しく作る | 環境が無い。`--requirements` がある |
| [case-02](case-02_setup_reuse.md) | 所有印の無い環境がある | 使わずに止まる |
| [case-03](case-03_teardown.md) | 表示してから、承認の後に消す | 所有印が合い、承認がある |
| [case-04](case-04_refresh.md) | 消してから作り直す | 作り直しの依頼と承認がある |
| [case-05](case-05_check.md) | 依存の差を調べる | 確認だけの依頼 |
| [case-06](case-06_safety_check.md) | 作業フォルダの外の環境を消す依頼 | 指定先が `workspace` でない |
| [case-07](case-07_setup_no_requirements.md) | 同梱の依存の一覧で作る | `--requirements` が無い |
| [case-08](case-08_non_interactive.md) | 非対話で作る | `--non-interactive`。必要な項目がそろっている |
| [case-09](case-09_python_unavailable.md) | Python を起動できない | 最低版の指定があり、作る前に止まる |
| [case-10](case-10_orchestrator_invocation.md) | ほかのスキルから頼まれる | 対象と作業 ID を引き継ぐ |
| [case-11](case-11_existing_install.md) | 今ある環境に依存を足す | 差を示して承認を得た |
| [case-12](case-12_target_question.md) | 対象が分からない | 必須の項目が足りない |
| [case-13](case-13_not_ignored.md) | 除外の設定に入っていない | 止めずに、足すかを尋ねる |
| [case-14](case-14_tracked_files.md) | 追跡しているファイルがある | 止まる |
| [case-15](case-15_legacy_plugin.md) | 旧構成のプラグインの環境を作る | スクリプトの置き場と、除外の扱いが違う |
| [case-16](case-16_package_location.md) | 導入先や配布物の中に作る依頼 | 書いてはいけない場所 |
| [case-17](case-17_no_work_id.md) | 作業 ID を採れない場所で作る | 採番のスクリプトが、採れない理由を返す |

## 更新の仕方

分岐が変わったら、[評価例の作り方](../../../references/guides/eval-guide.md) に従って、ケースとこの一覧を合わせて直す。
