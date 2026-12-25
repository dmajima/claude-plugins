# Case 05: 非対話モード

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "plugin-toolkit dev-toolkit を非対話で外形作成" |
| 引数 | `dev-toolkit --host both --skill inspect --description "開発支援" --include-types "commands,skills" --author dmajima` |
| フラグ | `--non-interactive` |
| 既存状態 | 未存在。作者・著作権者・年と適用対象は確認済み。生成案と必要な承認は同じ作業で取得済み |

## 期待動作

### Phase 1: モード判定

`--non-interactive` フラグありのため対話せず引数値で確定。

### Phase 2: 外形生成

case-01 と同じ手順を非対話で実行。不足パラメータはデフォルト値を使用:

| パラメータ | デフォルト |
|----------|----------|
| keywords | `[]` |
| author | `dmajima`（引数指定済み） |

### Phase 3: 検証 + 引き渡し

承認対象と生成案が一致するときだけ適用する。未承認時はプレビューまでで保留する。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | case-01 と同じ |
| 標準出力（要約） | 完了報告のみ |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは `--non-interactive` フラグ である。

## 関連ケース

- [case-06 命名衝突検出](case-06_naming_collision.md)
