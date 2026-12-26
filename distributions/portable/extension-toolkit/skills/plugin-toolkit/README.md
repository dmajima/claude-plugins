# plugin-toolkit

Claude Code・Codex・GitHub Copilot CLI・標準版に配るプラグインの、外形・公開する範囲・ホストごとの設定・版を作り、直すスキル。手元のスキルやコマンドを、プラグインへ移すときにも使う。

## このドキュメントについて

人向けの説明。AI エージェントは、実行のときにこの README を参照せず、[スキルの手順](SKILL.md) に従う。

## 使い方

Claude Code では `/extension-toolkit:plugin-toolkit`、Codex では `$extension-toolkit:plugin-toolkit`、Copilot CLI では `/plugin-toolkit` で指定できる。導入の手順は [プラグインの README](../../README.md) にある。

| したいこと | 依頼の例 |
|---|---|
| 新しく作る | 「新しいプラグイン `dev-toolkit` を作って」 |
| 今あるプラグインに足す | 「`dev-toolkit` にスキル `linter` を追加」「配布先に Copilot CLI を足して」 |
| 手元の資産を移す | 「このプロジェクトのスキル `code-formatter` を `dev-toolkit` に移管して」 |

スキルやフックの中身は、それぞれの担当のスキル（`skill-toolkit`・`hook-toolkit` など）が引き継いで書く。

## 知っておくこと

- 書く操作は、まずプレビューを示す。適用を頼むまで、ファイルは変わらない。
- 新しいプラグインの配布先は、指定が無ければ Claude Code・Codex と標準版になる。
- 手元の資産は写すだけで、元のファイルは残る。
- 公開する範囲が広がる変更は、台帳に「承認待ち」として残る。承認は、利用者本人のマージで成り立つ。
- 旧構成（`plugins/<名前>/`）のプラグインを新構成へ移すのは `restructure-toolkit` の担当。

## 資料

| ファイル | 内容 |
|---|---|
| [references/procedures.md](references/procedures.md) | 作る手順、足す手順、配布先の増減、版 |
| [references/scope-and-adapters.md](references/scope-and-adapters.md) | 公開する範囲の分類と、ホストごとの設定 |
| [references/migration-rules.md](references/migration-rules.md) | 手元の資産を移すときの規則 |

## 動作要件

Node.js 24 以上と Git。
