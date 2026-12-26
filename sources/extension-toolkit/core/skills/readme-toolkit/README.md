# readme-toolkit

プラグインとスキルの README を、今の内容に合わせて書く・直すスキル。配布先ごとに違う導入手順や制限を、書き分けて管理する。

## このドキュメントについて

人向けの説明。AI エージェントは、実行のときにこの README を参照せず、[スキルの手順](SKILL.md) に従う。

## 使い方

Claude Code では `/extension-toolkit:readme-toolkit`、Codex では `$extension-toolkit:readme-toolkit`、Copilot CLI では `/readme-toolkit` で指定できる。導入の手順は [プラグインの README](../../README.md) にある。

| 依頼の例 | 行うこと |
|---|---|
| 「`dev-toolkit` の README を書いて」 | 共通の本文と、配布先ごとの導入手順・制限を書き、生成した結果を読んで確かめる |
| 「`code-formatter` スキルの説明書を更新して」 | SKILL.md と見比べ、古い記述を直す |
| 「Codex の再承認のことも書いて」 | Codex に届く README だけに加える |
| 「README から変更履歴を消して」 | 経緯の記述を示し、確かめてから消す |

## 1 つの README が、どこから作られるか

新構成のプラグインでは、配布先ごとの README が 3 つのものから組み立てられる。

| 部分 | 元 |
|---|---|
| 概要、使い方、知っておくこと | `sources/<名前>/core/README.md` |
| 導入手順、通知、制限 | `client-adapters/<対象>/<名前>/readme.md` |
| 動作要件、使えない機能 | `adapter.json` と `targets.json` の値から自動で作られる |

できあがった `distributions/<対象>/<名前>/README.md` を直しても、次の生成で消える。直すのは元の側になる。

## 知っておくこと

- 動作を確認したホストの版は、配布される README には書かない。台帳に残した試験の結果が、リポジトリのルートの README に出る。
- ルートの README の一覧は `marketplace-toolkit` の担当になる。
- 旧構成（`plugins/<名前>/`）のプラグインでは、`plugins/<名前>/README.md` の 1 つを直す。

## 動作要件

生成と検査に Node.js 24 以上と Git。

## 関連するスキル

| スキル | 関係 |
|---|---|
| `plugin-toolkit` | 動作要件の元になる値と、公開する範囲を決める |
| `skill-toolkit` | SKILL.md を書く |
| `marketplace-toolkit` | ルートの README の一覧 |
| `extension-review` | README と実際の内容の食い違いを見る |
