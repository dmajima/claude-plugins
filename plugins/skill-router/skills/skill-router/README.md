# skill-router skill

skill-router プラグインの **操作・診断ガイド** スキル。Claude Code は `/skill-router:skill-router`、Codex は `$skill-router:skill-router` から同じ操作名と引数を渡せる。ホスト別の索引・トグル・キャッシュを管理し、判定の統計を要約する。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex は実行時にこの README を参照せず、[操作手順](SKILL.md) に従います。自動推薦はフックと [判定スクリプト](../../references/scripts/routing/) が担当します。

[導入方法](../../README.md) を確認し、利用するホストでフックの信頼状態を確認します。

## 使い方

Claude Code では `/skill-router:skill-router router-status`、Codex では `$skill-router:skill-router router-status` で状態を確認します。ホスト間で索引やキャッシュは共有しません。次のように依頼することもできます。

- 「skill-router の状態を見たい」「ルータの統計が知りたい」
- 「インデックスを再構築して」
- 「skill-router を一時停止」「ルーティングを切って」
- 「ルータのログを確認したい」「どのスキルが推奨されたか見たい」

## ディレクトリ構成

```text
skills/skill-router/
├── SKILL.md            # 両ホストのスキル定義
├── README.md           # このファイル（人間向け）
└── evals/              # 動作例と期待結果
```

実行ロジックはプラグイン直下の `references/scripts/routing/` に集約されており、本スキル内には Python ソースを置かない（ADR-024 / ADR-025 準拠）。

## 関連リソース

| リソース | パス |
|---------|------|
| ルーティング本体 | `../../references/scripts/routing/route.py` |
| インデクサ | `../../references/scripts/routing/build_index.py` |
| 設定既定値 | `../../references/templates/config.default.json` |
| コマンド | `../../adapters/claude-commands/router-rebuild.md` / `router-status.md` / `router-toggle.md` / `router-embedding-cache.md` |
| 評価例 | [動作分岐の一覧](evals/README.md) |
