# case-27 スキーマバージョン非対応（version=99）

## 入力

Claude Code 側の合成設定を使う。Codex 側では [公式 CLI の対象判定](../../../../../../client-adapters/codex/maintenance/host.md) に従い、他ホストの実データを読まない。

| 項目 | 値 |
|-----|---|
| 起動経路 | `/update-all` |
| `installed_plugins.json` | `{ "version": 99, "plugins": [...] }` |
| 他状態 | A-Sec までは正常通過 |

## 期待動作

対象の導入記録を検査し、範囲を確定できない情報を更新候補から外す。

## 期待出力

A-3 の見送り理由として未対応のスキーマ版を示す。ユーザー範囲には拡大しない。

## 分岐の根拠

[Claude Code の更新手順](../../../../../../client-adapters/claude-code/maintenance/host.md) の対象候補を検査する。

## 関連ケース

- `case-12_a3_project_path_mismatch.md`（A-3 正常系での projectPath 判定）
- ADR-PU-009: installed_plugins.json をスコープ判定 SSOT として採用
- phase-flow.md A-3-1 / A-3-2 詳細仕様
- [case-15 行数 4000 行超](case-15_a3_installed_plugins_oversize.md)
