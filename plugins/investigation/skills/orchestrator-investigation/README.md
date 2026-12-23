# orchestrator-investigation（調査の受付と進行）

仕様、原因、影響範囲、技術の比較の依頼を受け、重さに見合う手間で答えるスキルです。

## このドキュメントについて

人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 導入手順

`investigation` プラグインに同梱されています。[プラグインの README](../../README.md) に従って導入してください。

## 利用方法

調べたいリポジトリで次のどれかを使います。

- Claude Code: `/investigation:investigate 送料無料になる条件`、または `/investigation:orchestrator-investigation 送料無料になる条件`
- Codex: `$investigation:orchestrator-investigation 送料無料になる条件`
- どちらでも: 「送料無料になる条件を調べて」

| 依頼 | 進み方 | 受け取るもの |
|---|---|---|
| 「セッションのタイムアウトは何分？」 | 即答 | 会話での答えと場所 |
| 「注文確定で 500 エラーになる原因を特定して」 | 標準。症状が足りなければ最初に 1 回だけ聞く | 途中の見立て、結論と確度、`report.md` |
| 「この列を消すと何が壊れるか全部洗い出して」 | 標準。検索のヒットを全件記録して仕分ける | 分類した一覧と、見られていない範囲 |
| 「A と B のどちらがよい？」 | 即答。公式の資料を数ページ見る | 会話での答えと出典 |
| 「採用を決めたいので、A と B をしっかり比べて」 | 標準。判断基準を先に確かめる | 比較表、推奨、推奨が変わる条件 |

## 動作要件

標準と徹底には、Node.js 22 以上が要ります。記録は `.agent/.local/` に書き、このフォルダは中身を Git の対象から外します。Node.js がなければ、引用の照合と確度なしで、会話で答えます。

## カスタマイズ

- 型ごとの手順は [types/](../../references/types/CLAUDE.md)、情報源ごとの探し方は [sources/](../../references/sources/CLAUDE.md) にあります。チームの事情（よく使う設定の置き場所、画面の仕組み）を足すなら、対象のリポジトリの `AGENTS.md` や `CLAUDE.md` に書くほうが、ほかの作業でも役立ちます
- [評価ケース](evals/README.md) に、期待する振る舞いをまとめています

## ファイル構成

```text
orchestrator-investigation/
├── SKILL.md
├── README.md
└── evals/        # 期待する振る舞いと、台帳スクリプトの実演
```
