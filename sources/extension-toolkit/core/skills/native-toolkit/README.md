# native-toolkit

一組の正本から、Claude Code・Codex・GitHub Copilot CLI・標準版の配布物を作り、カタログと合わせて検査するスキル。

## このドキュメントについて

人向けの説明。AI エージェントは、実行のときにこの README を参照せず、[スキルの手順](SKILL.md) に従う。

## 使い方

Claude Code では `/extension-toolkit:native-toolkit`、Codex では `$extension-toolkit:native-toolkit`、Copilot CLI では `/native-toolkit` で指定できる。導入の手順は [プラグインの README](../../README.md) にある。

依頼の例:

- 「作者 Example、名前 sample で、両対応のプラグインを作成して。まずプレビューを見せて」
- 「sample の正本を直したので、配布物を作り直して」
- 「今のリポジトリの掲載内容を確認して」

コマンドの無いホストでは、`extension <種別> <名前>` の形の依頼もここで受け、担当のスキルへ渡す。

## 知っておくこと

- 書く操作は、まずプレビューを示す。適用を頼むまで、ファイルは変わらない。
- 作成、カタログへの登録、外部への公開は、それぞれ別に頼む。
- 直すのは正本（`sources/` と `client-adapters/`）だけ。`distributions/` は生成物なので、手で直すと検査で不合格になる。
- 比較の基準のコミットが取れないと、版と公開範囲は「未検査」になる。
- 確かめるのは、ファイルの形までである。導入と起動は、使うホストで別に確かめる。

## 動作要件

Node.js 24 以上と Git。
