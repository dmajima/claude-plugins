# テスト実績からのローカル報告

## 対象

対象リポジトリの `.agent/project.md` と `.agent/references/README.md` があれば先に読む。`.agent/.local/work/<ID>/progress.md` から目的、指定作業、ブランチ、基準コミット、成果物を確認する。作業先が特定できない場合や基準が合わない場合には停止する。確認には [作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の `resume` を使う。作業 ID を採れないとき（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境）は、報告書だけでも、記録をせずに続けない。[同じタスクを使う](execution-context.md#同じタスクを使う)の 5 のとおり、理由と、続けるために要ることを伝えて止まる。Git の除外の設定に入っていないだけなら、利用者に確かめて続ける。追跡済みの作業ファイルか、経路のリンクがあれば停止する。

同じ作業フォルダの `inputs/<slug>/` にある既存の `test-cases.yaml`、`test-results.yaml` と `evidence/` のみを扱う。`<slug>` は小文字英数字とハイフンで構成する。旧配置の自動探索・データ移送は行わない。

- 入力はスキーマ版 1。ケース定義と実績の `meta.target` を一致させる。テストの実施結果、完了済みの実行記録、各ケースの最新結果を使う。
- ケースの `destructive` は省略時だけ `false` と扱う。指定する場合は YAML の真偽値を使う。文字列、数値、`null` は受け付けない。
- 事前に担当者が個人情報と機密のマスキングを確認した UTF-8 のテキスト証跡（txt、log、md、json、csv）に限る。自動検出できる秘密は一部だけで、内容の正しさは自動判定できない。未確認、画像、録画、バイナリは個別の監査に回し、除外して生成を続けない。
- [既存の実績検証・候補抽出](../skills/orchestrator-test/scripts/results/results_manager.py) と [Markdown 生成](../skills/test-report/scripts/report/generate_markdown.py)、[集計](../skills/test-report/scripts/report/report_model.py) を同梱する。実績不足、実行中、検証警告、欠落や未マスクの検出、リンクや範囲外の参照で停止する。

## 実行

[共通の確認手順](../skills/test-setup/references/setup-procedures.md) 第5章で同じ作業 ID の環境を照合する。所有確認済みの `WORKSPACE/.venv/` に Python 3.11 以上と、[依存の一覧](../scripts/setup/requirements.txt) の PyYAML を用意する。`PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8` を指定し、Windows の PowerShell では Start-Job 内で実行する。`PY` にこの環境の Python、`REPORT` に [ローカル報告スクリプト](../scripts/report/local_report.py) の絶対パスを設定する。`ROOT` は対象リポジトリの絶対パス。以下は Bash の例。

```sh
"$PY" -B "$REPORT" --root "$ROOT" --task "$ID" --target "$SLUG"
```

入力が一つだけなら `--target` は省略できる。標準出力は JSON 形式で `preview`、`report`、`verdict`、`total`、`retest`、`review` を返す。保存を依頼されたときだけ同じ引数に `--apply` を追加し、タスク直下の `test-report_<slug>_<yyyyMMdd>.md` を新規作成する。既存の報告書には上書きしない。

## 引き継ぎ

集計は最新結果を採用し、廃止済みのケースを除外する。次の候補には失敗、前提未成立、実行手段なし、未実行を含める。未承認、改訂済み、破壊的操作の候補は別欄に表示し、実行しない。最新結果が合格でも実績の `case_revision` と現行の `revision` が異なる場合は要確認とする。入力 YAML と証跡は変更しない。

親の記録担当が確認した報告書名、判定、未確認事項、次の作業を、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の `update` で同じ `progress.md` に追記する。報告書は `--artifact` で示す。分担の決まりは [実行環境と再開条件](execution-context.md) に従う。報告のスクリプト自体は進捗を更新しない。再開時は既存の報告書と入力を確認して、次のテストの明示依頼を待つ。
