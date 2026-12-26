# suggest-skill

指定したローカルカタログを検索し、用途に合うスキルを提案します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

Claude Code では `/skill-router:suggest-skill`、Codex では `$skill-router:suggest-skill` で同じ [スキル](SKILL.md) を指定できます。

[両ホストの導入手順](../../README.md) と [手動推薦の手順](../../references/suggestion.md) を確認します。

対象カタログの場所と「議事録 Markdown」のような用途語を指定します。結果は候補名と一致した語数です。実行やインストールは行いません。
