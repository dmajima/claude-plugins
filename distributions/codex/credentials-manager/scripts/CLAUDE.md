# credentials-manager/scripts の案内

## 目的

非機密の操作計画と認証情報の通知を扱う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [local_vault.py](local_vault.py) | ホスト別の操作計画と利用者本人の操作 |
| [rules/install-rule-template.mjs](rules/install-rule-template.mjs) | Claude Code の規則のひな形の配置。利用者が置く先を指定して頼んだときだけ動かす |
| [hooks/start-notice.mjs](hooks/start-notice.mjs) | セッションの開始時の注意。ほかの部品が欠けていることも知らせるので、単独で動く |
| [hooks/prompt-check.mjs](hooks/prompt-check.mjs) | 利用者の入力に含まれる秘密値への注意喚起 |
| [hooks/tool-check.mjs](hooks/tool-check.mjs) | 道具を使う直前の、認証情報を扱い得る操作への注意喚起 |
| [hooks/secrets.mjs](hooks/secrets.mjs) | 秘密値の形の定義（入力と道具の両方の検出で使う） |
| [hooks/files.mjs](hooks/files.mjs) | 認証情報のファイルを指すパス・語・パターンの判定 |
| [hooks/result.mjs](hooks/result.mjs) | 入力と道具の検出の、理由コードの一覧、知らせる語句、結果の形 |
| [setup/requirements.txt](setup/requirements.txt) | 本人の操作に要る依存の一覧 |
| [_shared/venv/setup_venv.sh](_shared/venv/setup_venv.sh) / [_shared/venv/teardown_venv.sh](_shared/venv/teardown_venv.sh) | 作業単位の仮想環境の準備と整理 |
| [_shared/work/work.mjs](_shared/work/work.mjs) | 作業 ID の採番・再開・進捗の更新（[手順](_shared/work/guide.md)） |

`_shared/` は、複数のプラグインで共有するスクリプトの写しで、生成した配布物の中だけにある。`hooks/` の処理は、フックの入口から呼ばれる。検出する範囲は [detection.md](../references/detection.md) にある。

## 利用ルール

本人操作の値をツール、進捗、出力に渡さない。テストには合成入力だけを用いる。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。

## 作業用仮想環境

[作業フォルダの検査](_shared/venv/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace` とする。

- [準備](_shared/venv/setup_venv.sh) は `-WorkDir <workspace>` を使う。プレビューだけなら `--no-packages` を付ける。既存の環境は維持し、依存の導入や再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](_shared/venv/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
- 追跡済みのファイルか、経路のリンクがあれば止まる。Git の除外の設定に入っていないだけなら、`ignored: false` と表示して続ける。
- 作業 ID を採れない場所では、リポジトリの中なら、[リポジトリの中のフォルダ](_shared/work/guide.md#リポジトリの中のフォルダを使うとき)の `workspace` をそのまま渡す。Git の外なら、利用者が指定したフォルダの `workspace` を渡し、準備にも整理にも `--outside-git` を付ける。
