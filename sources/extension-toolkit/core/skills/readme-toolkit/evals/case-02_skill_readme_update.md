# Case 02: スキルの README を直す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`code-formatter` スキルの説明書を更新して」 |
| 引数 | `--skill code-formatter` |
| 既存状態 | 新構成の `dev-toolkit` のスキル。SKILL.md は対象の拡張子が増えたが、README は古いまま。README に `evals/` へのリンクがある |

## 期待動作

### Phase 1: 見比べる

- SKILL.md の責務・前提・止まる場合と、README の記述の違いを挙げる

### Phase 2: 直す

- 違っている箇所だけを直し、正しい文章は残す
- `evals/` へのリンクは、配布物で切れるので消す
- 導入手順は書かず、プラグインの README へのリンクにする

### Phase 3: 確かめる

- `validate` に `REFERENCE_BROKEN` が無い

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/skills/code-formatter/README.md`、版、配布物 |
| 変わらないもの | SKILL.md |
| 終了状態 | 成功 |

## 分岐の根拠

`--skill` があり、README が既にある。

## 関連ケース

- [case-01](case-01_plugin_readme_new.md)（プラグインの場合）
