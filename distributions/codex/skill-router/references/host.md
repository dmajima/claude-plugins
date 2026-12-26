# ホスト別の補足（Codex）

共通の手順のうち、Codex で決まることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| 対象ホスト（`HOST`） | `codex` |
| スキルを呼ぶ | `$skill-router:skill-router <操作名> [引数]`、`$skill-router:suggest-skill` |
| 操作の別名 | 無い。上の書き方で、操作名を渡す |
| 質問機能 | あればそれを使い、無ければ会話で尋ねる |

## 自動推薦のフック

導入・更新の後に、利用者が `/hooks` で内容を確かめて承認するまで動かない。その間は、手動の操作で代える。Node.js 24 以上が見つからないと、何も知らせずに通す。

| 機能 | いつ | すること | 打ち切り |
|---|---|---|---|
| `build-index` | セッションの開始（全ての始まり方） | 使わなくなった環境の撤去、要るときの構築、索引の作り直し | 360 秒 |
| `recommend` | 入力の送信（`UserPromptSubmit`） | 合うスキルがあれば、`[skill-router:recommend]` で始まる文をモデルに知らせる | 30 秒 |

どちらも失敗しても止めない。同じことを手動で行うには、`router-rebuild` と `suggest-skill` を使う。

## 保存先

`<base>` と `<venv-base>` は、どちらも `CODEX_HOME`（無ければホームの `.codex`）の `.local/plugins/skill-router/`。ホームは、環境変数ではなく OS のアカウント情報から求める。開いたリポジトリの中と、Codex がプラグインに割り当てるデータ領域（`PLUGIN_DATA`）は使わない。停止の印（`disabled`）も、この場所だけを見る。

## 推薦の対象

`config.toml` の `plugins` で有効にしたプラグインのスキル。`plugins/cache/<市場>/<名前>/<版>` に入っている版が 1 つだけのときに限り、複数の版があって決められないものは出さない。`skills.config` で無効にしたスキルも出さない。

パッケージは、標準（Agent Plugins v1.0.0）の `plugin.json` を持つ形と、`.codex-plugin/plugin.json` を持つ形の両方を読む。前者は `skills/` の全部、後者は `skills` で選ばれたものが対象になる。独自の配置や、一時的なセッションの設定は対象外。
