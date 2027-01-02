# session-usage

セッションのトークン使用量を、モデル別の内訳と期間を付けて確認できます。Claude Code と Codex のセッションの記録を集計します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install session-usage@dmajima-claude-plugins
```

導入の後、`/session-usage:session-usage` と入力すると、今のセッションの使用量を表示します。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install session-usage@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/session-usage:session-usage [セッション ID]` | 今のセッションか、指定したセッションの使用量。表示の後に、コピー・再集計を選べる |

スキルは `/session-usage:usage-report` と `/session-usage:local-usage` でも起動できます。

## 使い方

| 頼むこと | 使うスキル |
|---|---|
| 「<セッション ID> のトークン数を集計して」 | `usage-report` |
| 「作業フォルダの usage.csv を集計して」 | `local-usage` |

`usage-report` は、本人が指定したセッションだけを手元で集計します。結果を表示した後、コピー、再集計、終了を選べます。使っているホストが Claude Code か Codex なら、「このセッションの使用量を見せて」とも頼めます。セッションが決まらないときは、対象を尋ねます。

`local-usage` は、識別子を含まない数値の表を合計します。セッションどうしの合算は、期間とセッションが重ならない数値にだけ使えます。表の形は [匿名の数値表](references/local-usage.md) にあります。

## 知っておくこと

- 読むのは、指定したセッションの記録だけです。会話の内容、道具の入力、ほかのセッションは表示しません。外部への送信もしません。
- 請求額や残りの枠は推定しません。
- 結果を別の担当やホストへ渡すときは、匿名の数値だけを、対象リポジトリの `.agent/.local/work/<作業 ID>/inputs/` に置きます。作業 ID を採れない場所では、会話で示すか、指定されたフォルダに置きます。同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。使用量の集計と、作業 ID・進捗に使う。確かめ方: `node --version` |
| Git | 2.26 以上。集計の結果を作業フォルダで引き渡すときだけ使う。確かめ方: `git --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
