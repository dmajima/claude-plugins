# example

変更対象のプラグインを検査し、不足しているファイルと版の誤りを報告する、検証用のプラグイン。

## このドキュメントについて

人向けの利用ガイド。AI エージェントは、実行のときにこの README を参照しない。

## 導入手順

```text
/plugin marketplace add <このカタログの場所>
/plugin install example@example-claude-plugins
```

`/example:check <対象のディレクトリ>` でも検査を呼べる。

## 使い方

`inspect` に、検査するプラグインのディレクトリを伝えて依頼する。例:「配布前にこのプラグインを検査して」。

同じ検査を、MCP サーバー `local-inspector` の `inspect_tree` からも呼べる。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。フック、MCP サーバー、検査のスクリプトに使う。無いと、フックは調べずに通す。確かめ方: `node --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
