# Case 11: 環境起因の失敗時は配置に進まない

## 入力

- オフライン環境での初回起動（依存パッケージのインストールが失敗）

## 期待動作

- venv 構築（pip install）の失敗を検出し、前提（初回はインターネット接続あり）を
  満たしていないことを原因として報告する。テーマ生成・配置に進まない

## 期待出力

- 失敗状態のまま配置されたテーマが存在しない
- 失敗原因（依存の導入）の明確な報告

## 分岐の根拠

`SKILL.md`「前提」:
> 初回起動時はインターネット接続あり（python-pptx 等のパッケージインストール用）

`SKILL.md`「重要な制約」:
> テーマ JSON は必ず `validate_theme.py` の PASS と**サンプル変換の成功**を確認してから配置する

## 関連ケース

- [case-03_schema_error_retry.md](case-03_schema_error_retry.md): スキーマレベルの FAIL
- [case-09_layout_overflow_warning.md](case-09_layout_overflow_warning.md): 変換は成功するが警告が出る場合
