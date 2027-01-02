# ホスト別の認証情報管理

## 対象

Windows の資格情報マネージャー、または Linux の Secret Service で、この機能専用の領域だけを使う。領域は、ホストの区分ごとに `codex` 用と `claude` 用の 2 つに分かれ、どちらかを明示する。利用中のホストでの値は [ホスト別の補足](host.md) にある。同じ OS ユーザーの同じ領域・同じ別名は全プロジェクトで同じ項目を指す。案件別に使う場合は別名を分ける。ホスト名は名前の衝突を避けるための区分で、OS のアクセス制御を追加するものではない。

既存の保管先を移行しない。一覧、値の表示・コピー、自動適用、外部通信は行わない。保管先が使えなければ停止する。プロジェクトや作業フォルダに秘密値や保管先データを置かない。

`credentials-manager` は変更手順、`credentials-reader` は有無の確認手順を扱い、どちらも `local-vault` と同じプレビューを使う。利用者が非公開端末で実行するまで OS 保管先を開かない。別の領域の登録や承認は再利用しない。

作業の引き継ぎがある場合は指定された `.agent/.local/work/<ID>/progress.md` の目的と次の作業を確認する。記録は「プレビュー済み」「本人確認待ち」などの工程だけにする。別名、サービス名、URL、値の断片、入力履歴、登録有無は記録しない。再開先では利用するホスト・操作・別名を改めて確認する。再開と記録の更新は [作業 ID と進捗の手順](../scripts/_shared/work/guide.md) に従い、主担当だけが行う。

| 操作 | 条件 | 利用者の端末で確認後に行う処理 |
|---|---|---|
| `status` | 別名を明示 | 有無だけを返す。判定時には OS から値を読み込む |
| `save` | 未登録 | 新規登録。既存の値があれば停止 |
| `update` | 登録済み | 値を更新 |
| `delete` | 登録済み | 指定項目を削除。復元機能はない |

## プレビュー

Python 3.11 以上の環境をタスクの `workspace/.venv` に用意し、`PYTHONUTF8=1` と `PYTHONIOENCODING=utf-8` を設定する。プレビューは標準ライブラリだけで動くので、依存は入れない。`SETUP` は [setup_venv.sh](../scripts/_shared/venv/setup_venv.sh)、`TOOL` は [local_vault.py](../scripts/local_vault.py) の絶対パス、`TASK_DIR` は作業フォルダの絶対パス、`PY` は準備の終わりに表示された Python。別名は英小文字で始まる英小文字・数字・ハイフンの1〜40文字。非機密の短いラベルを使う。

```sh
bash "$SETUP" -WorkDir "$TASK_DIR/workspace" -MinPythonVersion 3.11 --no-packages
"$PY" -I -B "$TOOL" save --host codex --alias example-dev
"$PY" -I -B "$TOOL" status --host claude --alias example-dev
```

2 行目と 3 行目は独立した操作の例。利用中のホストと依頼された操作の組み合わせだけを使う。同じ別名でも `--host claude` が調べるのは `claude` の項目だけ。`preview: true` の場合は引数を検査しただけで、保管先を開いていない。値、URL、ユーザー名、トークンを引数に入れない。進捗には値や入力記録を残さない。

作業 ID を採れないとき（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態）も止めない。[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の 6 節のとおり、記録は会話の中だけに残す。リポジトリの中なら、[リポジトリの中のフォルダ](../scripts/_shared/work/guide.md#リポジトリの中のフォルダを使うとき)を `TASK_DIR` にする（命令はそのまま）。Git の外なら、利用者が指定した、既存のフォルダを使い、1 行目の末尾に `--outside-git` を足す。Node.js 24 以上を使えないときは、環境を用意できない。プレビューを行えないことを伝え、下の「利用者本人の操作」を示す。

環境の準備で `ignored: false` と表示されたら、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の 3 節に従って確かめ、止めずに続ける。作業 ID の無いフォルダでは、確かめずに続け、未追跡のファイルとして見えることを、終わりに伝える。環境に秘密値は入らない。

## 利用者本人の操作

1. 私用の対話端末で、信頼できる仮想環境に [keyring](https://keyring.readthedocs.io/en/latest/) を用意する。依存は [requirements.txt](../scripts/setup/requirements.txt) に、版と SHA-256 を固定してある。上の環境なら、1 行目の `--no-packages` を `--install-existing` に替えて動かすと、PyPI から取得して入る。Node.js を使えない端末では、`python -I -m venv <場所>`（Linux では `python3`）で作り、その中の Python で `-I -m pip install --require-hashes -r <requirements.txt>` を動かす。Linux ではデスクトップの Secret Service が必要。
2. ホスト名、操作と別名を再確認して上のコマンド末尾に `--apply` を追加し、自身で実行する。確認時には表示された操作名・ホスト・別名の組を入力する。値は登録・更新の非表示入力に限り2回入力する。確認欄、チャット、ファイル、環境変数、パイプ入力に値を渡さない。
3. 登録と更新を取り違えた場合や入力の不一致、非表示入力不可、端末以外の入出力、保管先エラーで停止する。変更直前に再照合するが、OS 側の複数操作は一括処理ではない。同じ項目を並行で変更しない。失敗時は `status` で確認し、承認をやり直す。

判定結果は `present`、変更結果は `completed` で確認する。値は返さない。OS 保管先への実操作は環境ごとに本人が確認する。

## 環境の片付け

使い終わった環境は、次の命令で片付ける。`TEARDOWN` は [teardown_venv.sh](../scripts/_shared/venv/teardown_venv.sh) の絶対パス。OS の保管先の項目は消えない。`--outside-git` を付けて用意した環境では、どちらの命令の末尾にも `--outside-git` を足す。

まず、消す対象を示す。

```sh
bash "$TEARDOWN" -WorkDir "$TASK_DIR/workspace"
```

ほかの作業が使っていないことを確かめ、消してよいと利用者が答えてから、消す。尋ねられないとき（非対話など）に自分で作ったものは、プレビューが済んだら、尋ねずに消す。この `--apply` は環境を消す指定で、保管先の操作の `--apply` とは別のもの。

```sh
bash "$TEARDOWN" -WorkDir "$TASK_DIR/workspace" --apply
```
