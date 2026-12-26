# marketplace-toolkit

Claude Code・Codex・GitHub Copilot CLI の 3 つのカタログにプラグインを載せる・合わせ直す・外すスキル。ルートの README の一覧も一緒にそろえる。

## このドキュメントについて

人向けの説明。AI エージェントは、実行のときにこの README を参照せず、[スキルの手順](SKILL.md) に従う。

## 使い方

Claude Code では `/extension-toolkit:marketplace-toolkit`、Codex では `$extension-toolkit:marketplace-toolkit`、Copilot CLI では `/marketplace-toolkit` で指定できる。導入の手順は [プラグインの README](../../README.md) にある。

| 依頼の例 | 行うこと |
|---|---|
| 「新しいマーケットプレイス `acme-plugins` を作って」 | 空のカタログと、ルートの README を作る |
| 「`dev-toolkit` を Claude Code と Codex のカタログに登録して」 | 2 つのカタログに項目を足し、README の一覧に 1 行加える |
| 「`dev-toolkit` を Codex からだけ外して」 | Codex のカタログだけを変え、Claude Code の掲載と本体は残す |
| 「マーケットプレイスの README を最新化して」 | 一覧の版と、対応する版の表を合わせる |

## 知っておくこと

- 書く操作は、まずプレビューを示す。変えるのは手元のファイルだけで、公開（push・PR・マージ）はしない。
- どのカタログを変えるかは、毎回の依頼で決める。動かしているホストのカタログを勝手に選ばない。
- 標準版は、どのカタログにも載らない。`distributions/portable/<名前>` を直接指定して使う。
- 旧構成（`plugins/<名前>/`）のプラグインは、参照先が `./plugins/<名前>` のままで正しい。新しい配布物へ向け直すのは `restructure-toolkit` の仕事になる。
- 掲載を外しても、プラグインの本体は残る。本体の削除は、別に頼み、もう一度確認に答える必要がある。

## 動作要件

Node.js 24 以上と Git。

## 関連するスキル

| スキル | 関係 |
|---|---|
| `plugin-toolkit` | 載せるプラグインを作る、説明や版を直す |
| `marketplace-publish` | 公開の判定、公開した掲載の取り下げと差し替え |
| `restructure-toolkit` | 旧構成から新しい配布物への切替 |
| `readme-toolkit` | プラグインとスキルの README |
