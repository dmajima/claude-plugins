# mock-capture

画面モックを端末の中だけで PNG にし、画面設計書の画面イメージとして書きます。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。撮影には、案件ごとの撮影環境が要ります。作るときは、取得する内容を表示して承認を求めます。

## 動作要件

- Windows x64 か Linux x64（Ubuntu 22.04・24.04・26.04、Debian 12・13）
- Node.js 22 以上、Git、Bash
- 撮影環境（作るときだけ Python 3.12〜3.14（64 bit）と、PyPI と Playwright の配布元に届くネットワーク）

## 利用方法

Claude Code では `/project-harness:mock-capture`、Codex では `$project-harness:mock-capture` に、Git の作業ツリー、作業 ID、画面 ID を指定します。

### トリガーフレーズ例

- 「S001_login のモックを画像で確認したい」
- 「設計書の画面イメージを更新して」
- 「モックを撮影して」
- 「撮影環境を削除して」（対象を表示し、承認を得てから削除します）

### 入力から出力までの流れ

1. 画面と作業を確かめ、モックに共有できない内容がないかを確かめます。
2. 撮影環境を確認します。なければ、取得先と容量などを示して、承認を得てから作ります。
3. `mocks/<画面ID>.html` を外部と通信せずに描画し、`specs/assets/<画面ID>.png` を書きます。
4. 内容の違う画像がすでにあれば、新旧の SHA-256 を示して確認します。
5. ハーネスに登録した画面なら、どのモックから撮ったかを記録します。確認待ちと失敗の画面は記録しません。
6. 書いた画像、失敗、止めた要求の件数を報告します。

## 動作例

入力: 「S001_login のモックを画像で確認したい。作業は 20261223_01_login」

出力: `specs/assets/S001_login.png` と、作業フォルダの `capture-log.jsonl` の 1 行

## できないこと

- URL や Web サイトの撮影、撮影用のブラウザでほかのサイトを開くこと
- 画像やモックを外部の設計サービスなどに送ること
- モックの作成と修正（`bridge-mock` を使います）

## カスタマイズ・拡張

| 変更したいこと | 変更箇所 |
|---|---|
| 撮影の大きさ | `--width`、`--height`、`--no-full-page` |
| 描画の制限や上限 | `references/scripts/capture/capture.py`（変更には回帰試験が要ります） |
| 撮影環境の版 | `references/scripts/setup/` の依存定義と照合値（正本は[撮影環境の構築と撤去](../../references/capture-environment.md)） |

`capture.py`、`launch.mjs`、`run_via_job.sh`、依存定義、照合値、リポジトリの撮影の回帰試験（`tests/extra/capture_network.py`）のどれかを変えたら、回帰試験を Windows と Linux でやり直し、結果を `tests/extra/capture-regression.json` に記録します。CI は `tests/extra/capture-record.mjs` でこの記録を照合します。

## ファイル構成

```text
skills/mock-capture/
├── SKILL.md                      # スキル定義（両ホスト共通）
├── README.md                     # 本ファイル（人間向け）
├── references/
│   ├── setup.md                  # 撮影環境の準備と撤去
│   ├── procedures.md             # 撮影の手順
│   └── scripts/capture/
│       ├── run_via_job.sh        # 撮影の入口（時間制限つき）
│       ├── launch.mjs            # 撮影環境の確認と Python の起動
│       └── capture.py            # 描画と画像の書き込み
└── evals/
    ├── README.md
    └── case-*.md                 # 動作分岐の期待挙動
```
