# convert-doc references/

エージェントが convert-doc の変換・デザイン追加作業を行う際に従う原則とナビゲーション。

## 目的と範囲

このディレクトリは convert-doc プラグイン横断の共通資料（作業先と再開の決め方・デザイン配置規約・ホスト別の補足）を集約する。

## 原則

1. **SSOT 優先**: デザインの配置・探索・命名の正典は `design-locations.md`。各スキルの references はこれを参照し、重複記述しない
2. **スクリプトは `scripts/` に集約**: 実行可能ファイルは、プラグイン直下の `scripts/{業務単位}/` にのみ配置する。スキル直下に `scripts/` を作らない
3. **venv は作業フォルダ単位**: 共有の `scripts/_shared/venv/` で `workspace/.venv` に構築する。依存の一覧は `scripts/setup/` に 1 組だけ持つ
4. **採番と進捗は共有の手順に従う**: `scripts/_shared/work/guide.md`。作業フォルダとロックを手で作らない
5. **デフォルトデザインの SSOT**: HTML/PDF は `assets/css/template.css`、PPTX は `convert_pptx.py` の `Theme` dataclass フィールドデフォルト（テーマファイルとして二重管理しない）
6. **README.md 参照禁止**: `README.md` は人間向け資料であり、エージェント動作で参照してはならない
7. **パスポータビリティ**: `workspace.md` に従い、各 `SKILL.md` の位置を基準にプラグインを解決する。端末固有のパスを埋め込まない
8. **ホストの違いは `host.md` だけに書く**: 起動の書き方と道具の名前は、共通の本文に書かない

## ナビゲーション

| タスク | 最初に読む | 次に読む |
|-------|----------|---------|
| 作業先を決める・再開する・作業 ID を採れない場所で続ける | [`workspace.md`](workspace.md) | [`../scripts/_shared/work/guide.md`](../scripts/_shared/work/guide.md) |
| 起動の書き方と、ホストで違うことを知る | [`host.md`](host.md) | — |
| デザインの配置先・探索順序を知る | [`design-locations.md`](design-locations.md) | 利用側スキルの選択ルール（[`css-js-selection.md`](../skills/doc-convert-html/references/css-js-selection.md) / [`theme-selection.md`](../skills/doc-convert-pptx/references/theme-selection.md)） |
| HTML デザイン CSS を検証する | [`css-contract.md`](../skills/doc-add-design-html/references/css-contract.md) | [`validate_css.py`](../scripts/add-design-html/validate_css.py) |
| PPTX テーマを検証する | [`theme-schema.md`](../skills/doc-add-design-pptx/references/theme-schema.md) | [`validate_theme.py`](../scripts/add-design-pptx/validate_theme.py) |
| venv を構築・削除する | 各スキルの `references/setup.md` | [`../scripts/CLAUDE.md`](../scripts/CLAUDE.md) |
