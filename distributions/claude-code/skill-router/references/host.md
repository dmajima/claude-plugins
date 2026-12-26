# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で決まることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| 対象ホスト（`HOST`） | `claude` |
| スキルを呼ぶ | `/skill-router:skill-router <操作名> [引数]`、`/skill-router:suggest-skill` |
| 操作の別名 | コマンド `/skill-router:router-status`・`router-rebuild`・`router-toggle`・`router-embedding-cache`。同じ手順を通る |
| 質問機能 | AskUserQuestion |

## 自動推薦のフック

導入すると動く。承認は要らない。Node.js 24 以上が見つからないと、何も知らせずに通す。

| 機能 | いつ | すること | 打ち切り |
|---|---|---|---|
| `build-index` | セッションの開始（`startup`・`resume`・`clear`） | 使わなくなった環境の撤去、要るときの構築、索引の作り直し | 360 秒 |
| `recommend` | 入力の送信（`UserPromptSubmit`） | 合うスキルがあれば、`[skill-router:recommend]` で始まる文をモデルに知らせる | 30 秒 |

どちらも失敗しても止めない。同じことを手動で行うには、`router-rebuild` と `suggest-skill` を使う。

## 保存先

| 記号 | 決まる順 |
|---|---|
| `<base>` | 1. `CLAUDE_PLUGIN_DATA`（絶対パスで、書けるとき） 2. 開いたプロジェクトの Git のルートの `.claude/.local/plugins/skill-router/`（途中にリンクがあれば使わない） 3. 設定フォルダの `.local/plugins/skill-router/` |
| `<venv-base>` | 上の 1 と 3 だけ。受け取ったリポジトリに同梱された Python を動かさないための境界なので、2 は使わない |

- 設定フォルダは `CLAUDE_CONFIG_DIR`、無ければホームの `.claude`。ホームは、環境変数ではなく OS のアカウント情報から求める。
- 1 の変数は、フックにだけ渡されることがある。そのときは、操作のスクリプトが見る `<base>` と、フックが使う `<base>` が違う。`router-status` に索引や推薦の記録が見当たらなければ、1 の場所（設定フォルダの `plugins/data/` の下）にあるかを確かめ、違う場所を見ていることを利用者に伝える。
- 停止の印（`disabled`）は、上の 3 つの場所のどれか 1 つにあれば効く。`off` は `<base>` に作り、`on` は 3 つの場所の全てから消す。
- `index-<scope>.json` は、設定フォルダと案件の組ごとに分かれる。

## 推薦の対象

有効なプラグインのスキル。設定フォルダの `settings.json` と、案件の `.claude/settings.json`・`.claude/settings.local.json` の有効・無効、設定フォルダの `plugins/installed_plugins.json` の導入の記録を照らす。別の案件だけに導入したものは出さない。
