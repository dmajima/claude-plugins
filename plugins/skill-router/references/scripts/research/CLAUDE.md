# 手動検証用スクリプト

## 目的

Claude Code のイベントと両ホストの処理時間を隔離したプロファイルで確認する。通常のフック・コマンド・テストには登録しない。合成した入力と一時的なデータ領域だけを使う。

## ファイル一覧

| ファイル | 説明 |
|---------|------|
| `s1_session_id.py` | `UserPromptSubmit` の stdin JSON が `session_id` を提供するかを確認する |
| `s2_hook_concat.py` | 複数のフックが返す `additionalContext` を Claude Code がどう結合するかを観察する（`--role` で送信側・観測側を切り替える） |
| `s3_plugin_data_var.py` | 実行環境で `${CLAUDE_PLUGIN_DATA}` が提供されるかを調べる |
| `s4_session_start_clear.py` | `SessionStart` の matcher `clear` が `/clear` で実際に発火するかを検証する |
| `s5_python_startup_latency.py` | Python の cold / warm 起動時間と skill-router モジュールの import レイテンシを計測する |

## 利用ルール

- 実行方法は各スクリプトの docstring 冒頭に記載されている。手動実行を前提とし、フック登録して常用しない
- 作業 ID の `workspace/.venv` で `PY` に `Scripts/python.exe` または `bin/python` の絶対パスを設定する。Bash 内で `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8` をエクスポートし、`"$PY" -I -B -X utf8` に対象ファイルの絶対パスを続ける。
- s1、s2、s4 のログは作業領域に新規作成した空のテスト用フォルダを使う。`SKILL_ROUTER_RESEARCH_DIR` にその絶対パスを設定する。未指定ならログは作成しない。
- ルーティングの実装は [routing](../routing/) と [スキル定義](../../../skills/skill-router/SKILL.md) を参照する。本フォルダを本番処理から import しない。
- 新たな調査を追加した場合は本ファイルのファイル一覧に追記する

## 関連フォルダ

| フォルダ | 関係 |
|---------|------|
| `../hooks/` | s1 / s2 / s3 / s4 の調査対象となったフック実行環境の実装 |
| `../routing/` | s5 が計測対象とする import コストの発生元 |
