# environment-setup-toolkit の評価

Claude Code では `/extension-toolkit:environment-setup-toolkit`、Codex では `$extension-toolkit:environment-setup-toolkit` に、各ケースの動作・引数とフラグを続ける。対象は `extension-toolkit`。両ホストで同じ [スキル定義](../SKILL.md) と [同梱の検査処理](../../../references/scripts/setup/check-workspace.mjs) を使う。

## 評価の前提

- 各ケースごとに隔離した作業先を用意する。例の作業 ID は `20260430_01_test`。`.agent/.local/work/20260430_01_test/progress.md` に対象を明記し、その隣の `workspace` の絶対パスを `WORK` とする。
- [配置と保護条件](../references/python-venv.md) を満たす合成データを使う。外部取得は模擬し、実環境やユーザー設定に触れない。撤去や更新がある場合はテスト用の対象と承認範囲を確認する。
- 入力欄の引数を [操作手順](../references/procedures.md) に従って変換する。スクリプトの出力・終了値、スキルによる確認・報告、実行前後のファイル差分を別々に照合する。未実施の操作を合格扱いしない。

## ケース一覧

| ケース | 操作 | 主な分岐根拠 |
|---|---|---|
| [case-01](case-01_setup_new_venv.md) | setup で新規構築 | 新規作成で依存定義の明示指定がある。 |
| [case-02](case-02_setup_reuse.md) | setup で既存環境を保持 | 既存環境があり、変更の明示承認がない。 |
| [case-03](case-03_teardown.md) | teardown のプレビューと承認後の撤去 | 既存環境の作成元と対象が一致し、撤去が個別に承認された。 |
| [case-04](case-04_refresh.md) | refresh で再構築 | 再作成の明示依頼があり、旧環境の撤去に必要な条件と新規構築の条件がそろっている。 |
| [case-05](case-05_check.md) | check で依存差分を確認 | 状態確認だけを依頼され、環境の変更は依頼されていない。 |
| [case-06](case-06_safety_check.md) | 作業範囲外の撤去を拒否 | 作業ディレクトリの末尾が `workspace` と一致しない。 |
| [case-07](case-07_setup_no_requirements.md) | 依存指定を省略して同梱の定義を使用 | 新規構築で `--requirements` を省略したため、対象の同梱定義が選ばれる。 |
| [case-08](case-08_non_interactive.md) | 非対話での引数変換 | スキルの非対話指定があり、新規作成に必要な条件を満たす。 |
| [case-09](case-09_python_unavailable.md) | Python を起動できない場合 | 最小版を指定した新規構築で、対応する起動コマンドを使用できない。最小版を省いた場合は作成先ディレクトリが残り得る。 |
| [case-10](case-10_orchestrator_invocation.md) | 他スキルからの環境構築の委譲 | 他スキルからの委譲でも対象に同梱の実行入口を使い、同一の作業先を維持する。 |
| [case-11_existing_install.md](case-11_existing_install.md) | 既存環境に依存を追加 | 環境を再作成せず不足分を導入し、必要なモジュールの読込みを再確認する。 |
| [case-12_target_question.md](case-12_target_question.md) | 構築先の確認 | 構築に必要な対象と作業先が未指定。 |

## 更新方法

[評価作成ガイド](../../../references/guides/eval-guide.md) に従い、分岐が変わったら該当ケースと一覧を合わせて更新する。
