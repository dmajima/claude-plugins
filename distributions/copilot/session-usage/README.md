# session-usage

セッションのトークン使用量を、モデル別の内訳と期間を付けて確認できます。Claude Code と Codex のセッションの記録を集計します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install session-usage@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/usage-report` か `/local-usage` を選びます。

### 制限

- 集計できるのは、Claude Code と Codex のセッションの記録だけです。Copilot CLI のセッションは集計できないので、`/usage-report` には、記録のホストとセッション ID を指定します。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。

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
| 配布先 | Copilot CLI 版 |
| ホスト | GitHub Copilot CLI（CLI） 1.0.129 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。使用量の集計と、作業 ID・進捗に使う。確かめ方: `node --version` |
| Git | 2.26 以上。集計の結果を作業フォルダで引き渡すときだけ使う。確かめ方: `git --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
