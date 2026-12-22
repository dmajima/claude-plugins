# design-bridge references/scripts/

## 目的

実行可能スクリプトの集約ディレクトリ（extension-toolkit ADR-025 準拠）。業務単位ごとにサブフォルダを切る。

## ファイル一覧

| パス | 役割 |
|------|------|
| [local-design.mjs](local-design.mjs) | ローカル版の確認・保存・検証 |
| [hooks/mark_patch.sh](hooks/mark_patch.sh) | Codex の編集後に未反映の対象を確認 |
| [hooks/codex_stop.sh](hooks/codex_stop.sh) | Codex の終了時にホストを明示して共通の未反映検査を呼び出す |
| `hooks/mark_design_dirty.sh` | PostToolUse フック。設計書・モックの変更を種別付きで `pending.tsv` へ追記する |
| `hooks/block_unsynced_design.sh` | Stop フック。未反映を確認すると Claude Code には終了コード 2 と標準エラー、Codex には終了コード 0 と標準出力の `decision: "block"` と `reason` を返す |
| [hooks/pending_status.sh](hooks/pending_status.sh) | 未反映の種別、表示できるパス、非表示件数と通知状態を読み取り専用で確認する |
| `hooks/clear_pending.sh` | 送信前後で同じ `--host` とスナップショットを照合し、`--path` で部分解除、`--all` で全件解除。バンドルの破棄は全件解除時だけ許可 |
| `hooks/lib/design_bridge_common.sh` | パス正規化・プロジェクトルート検出・監視対象判定・上限値取得の共通関数 |
| `hooks/tests/test_hooks.sh` | フックの回帰テスト |
| [setup/check-workspace.mjs](setup/check-workspace.mjs) | 作業先・既存環境・所有印の検証 |
| `setup/setup_venv.sh` / `setup/teardown_venv.sh` | スクリーンショット用 venv の構築 / 削除 |
| `setup/requirements.txt` | 全スキル分の依存をマージ（バージョン固定） |

スキル固有のスクリプトはここに置かない。`capture.py` は `bridge-push` 専用のため `../../skills/bridge-push/references/scripts/screenshot/` にある。

## 利用ルール

1. **フックは許可されたホストの対象イベントで起動する**。手動で呼ぶのは回帰テスト、読み取り専用の `pending_status.sh` と `clear_pending.sh` だけ
2. **記録と解除は必ずスクリプト経由**。`pending.tsv` を Edit/Write で直接編集しない。部分解除の誤りと、`block-count` / `dismissed` の整合崩れを防ぐ
3. **フェイルセーフとフェイルオープン**: ライブラリの関数は判定不能なら「対象外」を返し、フック本体は例外時に exit 0 で素通りする。ただしブロックするかどうかの判断が揺らぐ状況（カウンタを更新できない等）では必ず通過側へ倒す。ここを逆にすると恒久ロックになる
4. **リポジトリ設定から挙動を変える値を読まない**: `blockLimit` はユーザースコープ設定または既定値のみ。`.agent/design-bridge.json` と旧案件の `.claude/design-bridge.json` からは `watch` のみ読む
5. **通知には検証済みの値だけを使う**。両ホストとも `db_is_displayable_rel` と機密値の検査を通したパスだけを表示する。表示できない分は件数で伝える。
6. 両ホストのフックを活用するには Bash と `jq` を用意する。利用できない場合は変更と未反映分を手動で照合する。
7. **エンコーディング**: jq の出力は `tr -d '\r'` を通す（Windows 版は CRLF を返す）
8. **変更後は必ずテスト**: `bash hooks/tests/test_hooks.sh` が全件 PASS することを確認する

## Python スクリプトの起動

[capture.py](../../skills/bridge-push/references/scripts/screenshot/capture.py) は用意した仮想環境の Python を明示して起動する。`--project-root <project>` の場合は共通設定に対応する `.agent/.local/plugins/design-bridge/.venv` を使う。旧設定だけがある既存案件では同じ旧配置を保持する。`-WorkDir` との併用はしない。

## 作業用仮想環境

[実行範囲の検査](setup/check-workspace.mjs) に Node.js と Git、シェルの実行に Bash を使う。`-WorkDir` は指定された作業 ID の `workspace`、`-RequirementsPath` は [依存定義](setup/requirements.txt) のパスとする。

- [準備](setup/setup_venv.sh) は `-WorkDir <workspace> -RequirementsPath <file>` を使う。既存の環境は維持し、依存の再導入を明示した場合だけ `--install-existing` を指定する。
- [整理](setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認する。削除には所有印と `--apply` の両方が必要。
- [実行範囲の検査](setup/check-workspace.mjs) と [local-design.mjs](local-design.mjs) は、git・python・pip などの子プロセスを `setup/` や `scripts/` のフォルダから起動し、対象のリポジトリは git の `-C` で渡す。Windows で案件内に置かれた実行ファイルが代わりに起動されるのを防ぐため。案件の `.python-version` などによる Python の版の選択は効かないので、版は `-MinPythonVersion` で確かめる。依存定義の中の相対パスも、起動元のフォルダが基準になる。
