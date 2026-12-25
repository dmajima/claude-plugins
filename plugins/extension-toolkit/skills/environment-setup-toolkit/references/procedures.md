# 仮想環境の操作手順

## 1. 呼び出し先と引数

Claude Code では `/extension-toolkit:environment-setup-toolkit`、Codex では `$extension-toolkit:environment-setup-toolkit` に動作と引数を続ける。他スキルからの委譲時も対象プラグイン、作業 ID、依存要件を伝える。`TARGET` は対象プラグインのルート、`TASK` は作業先の `.agent/.local/work/{yyyyMMdd_nn_summary}`、`WORK` は `TASK/workspace` または専用の `TASK/workspace/<plugin>/workspace`。すべて絶対パスに確定する。ユーザー入力の `..` は解決前に拒否する。

| スキルへの指定 | 対象への受け渡し |
|---|---|
| `setup` / `teardown` | 同名の動作に対応する `setup_venv.sh` / `teardown_venv.sh` を起動する。 |
| `check` / `refresh` | スキルが下記の操作を組み合わせる。スクリプトにこの動作名は渡さない。 |
| `--work-dir` | 全動作の対象。Bash の入口には `-WorkDir` で渡す。 |
| `--requirements` | 依存定義の絶対パス。構築時は `-RequirementsPath` に変換する。省略時は対象の `references/scripts/setup/requirements.txt` を使用する。確認時は比較対象にする。 |
| `--min-python-version` | 構築時は `-MinPythonVersion` に変換する。値は `3.11` や `3.11.2` のような数値 2〜3 要素。確認時は比較対象にする。 |
| `--non-interactive` | スキル内で解釈する。スクリプトには渡さない。必要な情報や承認がなければ保留する。 |

Bash 側は `--work-dir`、`--requirements-path`、`--min-python-version` と旧位置引数も受け付ける。スキルの `--requirements` は直接渡せない。構文不正は終了値 2、検証またはコマンド失敗は原則 1。`--apply` と `--install-existing` は対象・変更内容への明示承認を確認してから、それぞれ該当の操作だけに追加する。

[配置・保護条件](python-venv.md) を確認する。依存定義はプラグインごとに一つ。実行入口、`check-workspace.mjs`、必要な依存定義の不足時は対象の配布元で修正を案内する。別のプラグイン名が埋め込まれた検査処理を流用しない。

`project-harness` の撮影環境には、この文書の `check` / `setup` / `teardown` / `refresh` を適用しない。同プラグインの撮影環境の手順（プラグイン内の `references/capture-environment.md`）に従う。入口は引数も承認の手順も異なる。

## 2. check と既存環境の確認

作業先を検査する。引数は `WORK` 一つで、環境の作成や変更は行わない。

```bash
node "$TARGET/references/scripts/setup/check-workspace.mjs" "$WORK"
```

- 検査失敗時は停止する。成功しても `.venv` がなければ「未作成」として終了する。
- 既存環境がある場合は作成元、実体と互換性を確認する。使用可能な [対象環境の Python](python-venv.md) の絶対パスを `PY` とする。検査に成功しただけでは、その Python の信頼性や依存充足は判断できない。
- 次の結果と指定の最小版、依存定義、対象の既存のインポート試験を照合する。確認できない条件は未確認として残す。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"$PY" -I -B -X utf8 --version
"$PY" -I -B -X utf8 -m pip --disable-pip-version-check list --format=json
```

## 3. setup

新規構築の前に対象の依存定義、導入先、必要な取得先と実行許可を確認する。次は同梱の依存を使い、Python 3.11 以上を要求する例。

```bash
bash "$TARGET/references/scripts/setup/setup_venv.sh" -WorkDir "$WORK" -MinPythonVersion 3.11
```

別の依存定義を指定された場合は `-RequirementsPath "$REQ"` を追加する。最小版の指定がない場合はその引数を省く。Bash の入口が UTF-8 の環境変数を設定し、同梱の Node.js スクリプトに委譲する。

| 状態 | 動作と判定 |
|---|---|
| 既存、通常の起動 | `Preserved existing environment` を表示して終了する。依存ファイルの読み込み、Python の版確認、インストール、所有印の追加を行わない。手順 2 で確認する。 |
| 既存、変更承認あり | 不足や版の差を示し、承認された場合に限り `--install-existing` を付ける。既存の Python で指定の最小版を検証し、依存定義全体を pip に渡す。所有印は追加しない。 |
| 新規 | 依存定義が通常ファイルか確認し、[Python の選択と版の検証](python-venv.md) を行う。`.venv` 作成後に再検証して所有印を書き、仮想環境の Python で `pip install -r` を実行する。 |

成功時は `Ready` と Python のパスを確認し、手順 2 で検証する。失敗時は作成途中のディレクトリや一部導入済みの依存が残り得る。状態を報告し、勝手に消去・再試行しない。

## 4. teardown

まず対象を表示する。

```bash
bash "$TARGET/references/scripts/setup/teardown_venv.sh" -WorkDir "$WORK"
```

- `Absent` なら既に不在。`Preview only, --apply required` は表示のみで、所有印の一致を保証しない。
- 他の作業やホストが使っていないことと [所有印](python-venv.md) を照合する。表示した対象を撤去する明示承認がある場合だけ、同じコマンドに `--apply` を追加する。
- `Removed` と実際の不在を確認する。失敗時は理由と残存状態を記録し、手動削除で検証を迂回しない。

## 5. refresh と引き継ぎ

再作成に必要な Python、版、依存定義、取得許可を先に確認する。既存環境がある場合は手順 4 のプレビューと再構築の承認を経る。撤去に失敗した場合、承認がない場合、対象が途中で変わった場合は停止する。撤去後は手順 3 で新規作成する。元から不在なら新規作成の依頼範囲を確認する。再作成に失敗しても旧環境は自動復元されない。

変更した場合は 専用環境の場合も作業 ID 直下の `TASK/progress.md` に対象、動作、実行結果、確認した依存、残った問題を記す。認証情報、実行許可、非公開の取得先を含むログは転記しない。[完了チェックリスト](../../../references/checklists/completion-checklist.md) に従い、実施と未実施を区別して報告する。
