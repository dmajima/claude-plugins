# meeting-minutes/scripts の案内

## 目的

議事録の生成と文書出力の処理をまとめる。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [minutes/local_minutes.py](minutes/local_minutes.py) | ローカル資料の議事録作成 |
| [output/run_docx_via_job.sh](output/run_docx_via_job.sh) | ジョブを使う文書出力 |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| [setup/requirements.txt](setup/requirements.txt) | 仮想環境の依存パッケージ |
| [setup/setup_venv.sh](setup/setup_venv.sh) | 作業単位の仮想環境の準備 |
| [setup/teardown_venv.sh](setup/teardown_venv.sh) | 所有と承認を確認した仮想環境の整理 |

## 利用ルール

元の会議資料を保存し、同じ作業 ID に出力する。個人情報を引き継ぎ記録に書かない。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。`-WorkDir` は[入力元と作業記録](../references/work.md#仮想環境の選択)を確認して選ぶ。

- 外部取得後の [Markdown](../skills/md-renderer/references/setup.md) と [Word](../skills/docx-renderer/references/setup.md) は、同じ作業の `workspace/meeting-minutes/workspace` を指定する。`PY` は `workspace/meeting-minutes/workspace/.venv` の Python に設定する。取得担当の環境には触れない。
- ローカル資料だけの単独作業では `workspace` を使う。ローカル Markdown は [local-minutes](../references/local-minutes.md) を使い、追加依存の導入は行わない。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- 再開時も[整理](setup/teardown_venv.sh)時も同じ `-WorkDir` を指定する。整理は対象のプレビューを先に行う。今回作成した不要な環境について、所有印を照合し削除の承認を得た場合だけ `--apply` を追加する。既存環境や後続作業で使う環境は保持する。
