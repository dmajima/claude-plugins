# skill-toolkit

スキルの一式（SKILL.md・README・資料・スクリプト・評価例）を作り、直すスキル。プラグインに入れる共通のスキルと、Claude Code だけで使う単独のスキルを扱う。

## このドキュメントについて

人向けの説明。AI エージェントは、実行のときにこの README を参照せず、[スキルの手順](SKILL.md) に従う。

## 使い方

Claude Code では `/extension-toolkit:skill-toolkit`、Codex では `$extension-toolkit:skill-toolkit`、Copilot CLI では `/skill-toolkit` で指定できる。導入の手順は [プラグインの README](../../README.md) にある。

| したいこと | 依頼の例 |
|---|---|
| 新しく作る | 「`dev-toolkit` に、新しいスキル `code-formatter` を作って」 |
| 直す | 「`code-formatter` スキルに、確かめるだけのモードを追加」 |
| 出し先や起動を絞る | 「`collect` は、利用者が直接呼べないスキルにして」 |
| 単独で使う | 「このプロジェクトだけで使うスキルが欲しい。プラグインには入れない」 |

名前、目的、起動の合図になる言い回しを一緒に伝えると、質問が減る。

## 知っておくこと

- プラグインに入れるスキルの本文は、全ての配布先で同じになる。ホストで違うことは、補足とアダプターに分ける。
- 利用者に直接起動させない、道具を禁止する、などの制限を表せない配布先には、そのスキルを出さない。
- 書く操作は、まずプレビューを示す。完了の前には、実演して承認を求める。
- 評価例は正本にだけ置き、配布物には入らない。
- 外部のスキルを参考にするよう頼めるが、無くても同梱の雛形で作る。

## 資料

| ファイル | 内容 |
|---|---|
| [references/procedures.md](references/procedures.md) | 作る手順、直す手順 |
| [references/frontmatter-and-scope.md](references/frontmatter-and-scope.md) | ホスト固有の項目、制限、公開する配布先 |
| [references/standalone.md](references/standalone.md) | Claude Code だけで使う単独のスキル |
| [references/external-dependencies.md](references/external-dependencies.md) | 外部のスキルを参考にする条件 |

## 動作要件

プラグインに入れるスキルを作るときは、Node.js 24 以上と Git。単独のスキルを作るだけなら要らない。
