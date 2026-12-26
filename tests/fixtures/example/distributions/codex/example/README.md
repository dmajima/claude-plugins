# example

変更対象のプラグインを検査し、不足しているファイルと版の誤りを報告する、検証用のプラグイン。

## このドキュメントについて

人向けの利用ガイド。AI エージェントは、実行のときにこの README を参照しない。

## 導入手順

```sh
codex plugin marketplace add <このカタログの場所>
codex plugin add example@example-codex-plugins
```

導入の後、CLI は `/hooks`、desktop は **Settings > Hooks** で、同梱のフックを確かめて承認する。版を上げるたびに、もう一度承認が要る。承認するまで、フックは動かない。

## 使い方

`inspect` に、検査するプラグインのディレクトリを伝えて依頼する。例:「配布前にこのプラグインを検査して」。

同じ検査を、MCP サーバー `local-inspector` の `inspect_tree` からも呼べる。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Codex 版 |
| ホスト | Codex（CLI、desktop（手動導入）） 0.175.0 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。フック、MCP サーバー、検査のスクリプトに使う。無いと、フックは調べずに通す。確かめ方: `node --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
