# test の引数とモード

`orchestrator-test` に渡す引数を定める。どのホストでも同じ。起動の書き方は [ホスト別の補足](host.md)、前提は [実行環境と再開条件](execution-context.md) を参照する。`PACKAGE_DIR` は本書がある references の親。

## 引数の解釈（オーケストレータへの引き渡し内容）

コマンドの入口があるホストの入力の補完には、主対象（対象説明）の 1 要素だけが出る。詳細な引数（`spec=` / `levels=` / `design-only` / `run-only` / `report-only` / `--non-interactive`）は本表のとおりオーケストレータが解釈する。対話時は不足分を質問機能または会話で確認し、明示指定もできる。

| 引数 | 意味 |
|------|------|
| `対象説明`（`key=value` 形式以外の平文） | テスト対象の説明（機能名・アプリ名・対象 URL 等の自由文）。target-slug 解決と test-design フェーズの入力になる。省略時は対話で確認する |
| `spec=<パス>` | テスト対象の仕様書パス（カンマ区切りで複数指定可）。test-design フェーズの入力になる |
| `levels=<レベルCSV>` | 対象テストレベルの限定。level 値は `${PACKAGE_DIR}/references/test-levels.md` の enum（`unit` / `functional` / `integration-internal` / `integration-external` / `system` / `uat` / `performance` / `security`）をカンマ区切りで指定する |
| `design-only` | 部分モード: 設計→設計レビューまでで完了する（run へ進まない） |
| `run-only` | 部分モード: 実行フェーズのみ。**`levels=` の指定が必須**（承認済みケースを指定レベルで絞り込んで実行する）。未指定時は対話=質問機能または会話で確認、非対話=エラー中断 |
| `report-only` | 部分モード: 実績 YAML から報告書のみ再生成する（run なし） |
| `--non-interactive` | 非対話モードで実行する |
| 上記以外 | 解釈せずそのままオーケストレータに引き渡す |

## 動作モード判定

| 入力 | モード | 動作 |
|------|-------|------|
| `--non-interactive` を含む | 非対話 | 質問せずに `${PACKAGE_DIR}/references/execution-policy.md` の非対話既定値表で進行する（報告形式 = Markdown、人間承認ゲート = 実行許可がなければ停止、target-slug 複数時 = エラー中断 等） |
| 含まない | 対話 | target-slug 選択・人間承認ゲート・報告形式選択などをオーケストレータが質問機能または会話で確認しながら進行する |
