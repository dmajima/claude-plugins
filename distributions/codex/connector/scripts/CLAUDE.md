# connector scripts/

connector プラグイン共通の実行可能スクリプト。スキル固有スクリプトは各 `skills/{skill}/scripts/` 配下にある。

## 目的と範囲

全スキルから参照されるプラグイン共通処理（認証情報の照合/保存・HTTP の一時ファイル・Python の依存・PowerShell からの Python 起動）を集約する。ドキュメント（`*.md`）への実装コードのインライン記載を避け、呼び出し例のみをドキュメントに残す。

## 利用ルール

1. 依存定義はプラグインで共有し、作業ごとに仮想環境を分ける。環境の準備と整理は [作業用仮想環境](#作業用仮想環境) のスクリプトを呼び出すだけにし、スキル個別の環境・requirements.txt を作らない
2. 依存を足すときは `setup/requirements.txt` の全ての行を入れ替え、使うスキルを先頭のコメントに書く
3. 本人が指定した既存ストアのみを照合する。有無だけを返し、値は出さない。値が要る処理は、本人が設定した環境変数から受け取り、値と組で設定されたホストにだけ使う（[認証情報の事前確認](../references/credentials-precheck.md) セクション 4.2）。
4. **仕様は SSOT 側に置く**: ストア一覧・保存先決定ルールは [認証情報の事前確認](../references/credentials-precheck.md)（セクション 2.1 / 4.5）が正典。スクリプトはその実装

## ファイル一覧

| スクリプト | 用途 | 仕様（SSOT） |
|-----------|------|-------------|
| [local-preflight.mjs](local-preflight.mjs) | 外部接続前の入力検査 | [実行前の確認](../references/local-preflight.md) |
| [credentials/store.mjs](credentials/store.mjs) | 指定済みストアの照合と承認済みの保存 | [取扱規則](credentials/CLAUDE.md) |
| [credentials/cred_lookup.sh](credentials/cred_lookup.sh) | 本人が指定した既存ストアだけの照合（`--list-stores` / `--domain` / `--entry`） | [認証情報の事前確認](../references/credentials-precheck.md) セクション 2.1 |
| [credentials/cred_save.sh](credentials/cred_save.sh) | 承認済みの保存処理（指定済みストアと非公開の標準入力） | [認証情報の事前確認](../references/credentials-precheck.md) セクション 4.5 |
| [http/request-files.sh](http/request-files.sh) | 専用シェルでの非公開一時ファイル管理 | [安全な API 操作](../references/safe-api-access.md) |
| [http/value-host.sh](http/value-host.sh) | 値を送る前に、対象のホストが、本人が `_HOST` の変数に設定したホストと同じかを確かめる（共通の HTTP 処理とログインが読み込む） | [認証情報の事前確認](../references/credentials-precheck.md) セクション 4.2 |
| [setup/requirements.txt](setup/requirements.txt) | 全スキルの依存の一覧（ailead は `requests`。projectboard は標準ライブラリだけ） | [作業用仮想環境](#作業用仮想環境) |
| [run_via_job.sh](run_via_job.sh) | Windows の PowerShell から Python を起動する際の Start-Job ラッパー | スクリプトの先頭の説明 |
| [_shared/venv/setup_venv.sh](_shared/venv/setup_venv.sh) / [_shared/venv/teardown_venv.sh](_shared/venv/teardown_venv.sh) | 作業フォルダへの仮想環境の準備と整理 | [作業用仮想環境](#作業用仮想環境) |
| [_shared/work/work.mjs](_shared/work/work.mjs) | 作業 ID の採番・再開・進捗の更新 | [作業 ID と進捗の手順](_shared/work/guide.md) |

`_shared/` は、複数のプラグインで共有するスクリプトの写しで、生成した配布物の中だけにある。

## 作業用仮想環境

[作業フォルダの検査](_shared/venv/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。依存は、指定しなければ [依存の一覧](setup/requirements.txt) から入れる。

`-WorkDir` は単独実行では指定した作業 ID の `workspace/` とする。[ailead の取得を他プラグインから受ける場合](../references/subagent-protocol.md)は、同じ親タスクの `workspace/connector/workspace/` を指定する。取得用の仮想環境は `workspace/connector/workspace/.venv` に分け、4ファイルの保存先は親タスクの `workspace/` 直下を維持する。再開・整理でも同じ環境を指定し、親の仮想環境は使用・変更しない。

- [準備](_shared/venv/setup_venv.sh) は `-WorkDir <workspace>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](_shared/venv/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
- 追跡済みのファイルか、経路のリンクがあれば止まる。Git の除外の設定に入っていないだけなら、`ignored: false` と表示して続ける。利用者への伝え方は、[ailead](../skills/ailead/references/setup.md) と [projectboard](../skills/projectboard/references/setup.md) の環境構築の手順にある。
- 作業 ID を採れず、利用者が指定した、Git の管理下にないフォルダを作業先にするときは、準備にも整理にも `--outside-git` を付ける。このときは Git を使わない。
