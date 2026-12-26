# Case 03: フックのレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` のフックをレビュー」 |
| 引数 | `dev-toolkit` のフック |
| フラグ | なし |
| 既存状態 | 新構成。助言 1 つを Claude Code と Codex に出し、Copilot CLI と標準版では未対応にしている。利用者の画面には何も出さない |

## 期待動作

### Phase 1: 見るものを集める

`core/features.json`（種類・宛先・標識）、アダプターの `hooks.json`（イベントと matcher）と `run.mjs`（入口）、`core/scripts/` の共通処理、`targets.json` の分類、台帳の試験の結果を対象にする。`common`・`hook`・`process` のチェックリストを使う。

### Phase 2: 機械検査

イベントの名前、登録の形、起動の行は `validate` の結果を使う。`run_checks.py` は、新構成のフックの数を数えるだけで、形を見ない。

### Phase 3: `hook-security-team` に頼む

| 担当 | 観点 |
|---|---|
| `security-engineer`（リード） | 入力と起動の安全、種類と失敗したときの扱い |
| `implementation-engineer` | 通知の文面、登録と対象 |
| `infrastructure-engineer` | 操作への影響、実測の記録 |

どの役割も同梱していない。ホストに登録が無ければ、チームの定義にある「見る項目」を新しい担当に渡す。

### Phase 4: 当てはまらない項目を分ける

守りを含まないので、守りの項目（H-3）は NA とし、理由を書く。設定ファイルのフック（H-8）と旧構成（H-9）の節は使わない。

### Phase 5: 指摘の扱い

安全の指摘は、`--auto-fix` があっても直さない。直し方を示し、利用者に確かめる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 3 人 |
| 報告 | 脅威と対策を重大度の順に。Claude Code と Codex の実測を分けて書く |
| 変わるファイル | なし |
| 終了状態 | 完了 |

## 分岐の根拠

対象がフックで、守りを含まない。

## 関連ケース

- [case-02](case-02_plugin_review.md)（プラグイン全体）
- [case-38](case-38_output_is_not_delivery.md)（到達の記録が無い場合）
- [case-46](case-46_guard_record_in_project.md)（守りを含む場合）
