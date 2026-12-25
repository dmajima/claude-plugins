---
name: environment-setup-toolkit
description: "対象プラグインの Python 仮想環境と依存を確認し、作業先 workspace の .venv を作成・保守する。「仮想環境を構築」「依存を確認」「venvを片付けて」で使う。Use when preparing or inspecting a plugin virtual environment. SKIP when creating plugins (plugin-toolkit) or reviewing them (extension-review)."
---

# Environment Setup Toolkit

Claude Code では `/extension-toolkit:environment-setup-toolkit`、Codex では `$extension-toolkit:environment-setup-toolkit` で起動する。[両ホストの作成・実行手順](../../references/authoring.md) に従い、対象と作業 ID を確定する。

## 責務

対象プラグインに同梱された `references/scripts/setup/` のスクリプトで、作業用の仮想環境を構築・保守する。依存はプラグイン単位で管理し、同じ作業 ID の環境と進捗を両ホストで引き継ぐ（ADR-024）。

## 責務外

スキル本体の作成は `skill-toolkit`、プラグインの作成や配布物の追加は `plugin-toolkit` に委譲する。ホストへのプラグイン導入、永続設定の変更、公開は行わない。

## トリガー条件

「Python 環境を作って」「依存を確認」「venv を作り直して」「この作業の環境を片付けて」など。依存を使うスキルからの依頼でも同じ手順に従う。

## 前提

- `TARGET` はユーザーが選んだ対象プラグインのルート。インストール先と作業先を区別する。
- `TASK` は作業先の `.agent/.local/work/{yyyyMMdd_nn_summary}` の絶対パス。`WORK` は `TASK/workspace` または分担するプラグイン専用の `TASK/workspace/<plugin>/workspace`。どちらも `TASK/progress.md` で対象と作業 ID を照合する。再開時に他ホストの実行許可を引き継がない。
- Bash、Node.js 22 以上、Git 管理下では Git を使用する。新規構築には対象が要求する Python と venv が必要。既存環境を使う前に OS、実行ファイル、版、依存を確認する。

## 実行モード判定

対話時は不足する対象、作業先、変更内容を質問機能または会話で確定する。`--non-interactive` か、必要事項が指定済みの場合はその範囲で進める。非対話でも承認を推定しない。必要な情報や許可が欠ける操作は保留し、不足事項を報告する。

## 実行フロー

1. [引数と操作手順](references/procedures.md) で対象・動作を確定する。スキルの `--work-dir` を `-WorkDir`、`--requirements` を `-RequirementsPath`、`--min-python-version` を `-MinPythonVersion` に変換する。`--non-interactive` はスキルだけが解釈する。
2. [配置と保護条件](references/python-venv.md) と同梱スクリプトを確認する。指定した動作だけを行う。

| 動作 | 手順 |
|---|---|
| `check` | 作業先を検証し、存在・版・依存差分を読み取る。作成、更新、削除は行わない。 |
| `setup` | `setup_venv.sh` を実行する。新規は依存指定を省略すると対象に同梱の `requirements.txt` を使用する。既存環境は保持する。所有印がない場合や作成元が異なる場合は停止し、Python を実行しない。同じ所有者で差分と変更先を示して承認を得た場合だけ `--install-existing` を追加する。 |
| `teardown` | `teardown_venv.sh` で対象をプレビューする。作成元と所有印を照合し、表示した対象の撤去に明示承認がある場合だけ `--apply` で再実行する。 |
| `refresh` | 再構築の前提を確認し、撤去と再作成の承認を得る。既存環境の撤去が成功し、不在を確認してから新規構築する。 |

3. 対象の実パス、スクリプトの結果、実際に確認した依存、未確認事項を分けて伝える。新規構築では `Ready` に続く Python の実パス（Windows は `.venv/Scripts/python.exe`、その他は `.venv/bin/python`）を依頼元へ返す。Python を起動できない場合は同梱入口の失敗理由と終了値 `1` を報告し、最小版を緩和しない。変更時は同じ作業の `progress.md` に反映する。[完了チェックリスト](../../references/checklists/completion-checklist.md) に沿い、実行した操作だけを検証済みとする。

## 重要な制約

- [共通の生成・検査手順](../../references/native.md) に従い、同梱の手順や依存定義が不足する場合は停止して追加を案内する。別プラグインのスクリプトに置き換えない。
- システム Python へのパッケージ導入、配布物内での環境作成、所有印の後付け、作業完了時の自動撤去は禁止する。
- `project-harness` の撮影環境（`mock-capture` が使う）は本スキルの対象外。構築・確認・撤去は同プラグインの撮影環境の手順（入口は `--project-root <案件>`）に任せる。本スキルの `--work-dir` で作らず、撤去対象にも含めない。
- 調査やデモのためにユーザーの既存環境を変更しない。副作用を伴う評価には隔離した作業先を使う。

## 参照

| 用途 | ファイル |
|-----|---------|
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| ポータブルパス | [`../../references/policies/path-portability.md`](../../references/policies/path-portability.md) |
| 検証ルール | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（節 1） |
| 完了チェックリスト | [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) |
| 詳細手順 | [`references/procedures.md`](references/procedures.md) |
| Python venv 仕様 | [`references/python-venv.md`](references/python-venv.md) |
| 動作例 | [`evals/`](evals/) |
