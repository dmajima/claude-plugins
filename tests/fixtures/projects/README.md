# 架空の利用先の見本

`project-harness` と `design-bridge` の旧版で作った、4 種の架空の案件。統合のあとも旧版の案件と保存版をそのまま使えることを、[互換性の試験](../../harness/compat.mjs) で確かめる。
案件の組み立てには [fixtures.mjs](../../harness/fixtures.mjs) を使う。内容はすべて架空で、実在の組織・利用者・サービスとは関係がない。

## 期待値を作り直さない

ハーネスの骨格と保存版は下の版が出力したもので、[expected.json](expected.json) の値と一緒に固定している。**新しい実装で作り直さない。** 試験が落ちたら、見本や値ではなく実装を直す。
試験は、履歴から取り出した旧版でも同じ操作をして、見本と一致することを確かめる。新しい版の見本が要るときは、今の見本を変えずに別の名前で加え、作成に使った版をここに書く。

| 項目 | 値 |
|---|---|
| 作成に使ったコミット | `17dcc322850dc4f901dcdf73b135fb7a6765688b` |
| `project-harness` | 3.1.22（構成仕様 2.0） |
| `design-bridge` | 0.8.0 |
| 作成日 | 2026-12-25 |
| 環境 | Windows 11、Node.js 24.16.0、Git 2.41.0 |

## 4 種の案件

| フォルダ | 内容 |
|---|---|
| `harness-only` | 画面のない道具。製品コードと、初期化しただけのハーネス（両ホスト、閾値 3） |
| `design-only` | 会員ページ。ハーネスはなく、画面設計書・モック・共通雛形と、`S001_login` の保存版 2 つを持つ。第 1 版の保存のあとにモックを直している |
| `both` | 会員ページ。業務文書のあるハーネス（両ホスト、閾値 10）と、2 画面の設計書・モック・共通雛形、`S001_login` の画像、画面ごとの第 1 版を持つ |
| `none` | 会員ページの製品コードだけ |

`both` の `S001_login` の設計書は BOM と CRLF、`design-only` のモックは CRLF で、保存版も同じバイト列を持つ。`both` の `.gitignore` と `AGENTS.md` も CRLF。画像は撮影の結果ではなく、小さな図形を描いた PNG。

## ファイルの置き方

`<案件>/1-product` のように番号の付いたフォルダは、1 つのコミットで追加・変更したファイルを持つ。番号の順に重ねてコミットする。`<案件>/local` は、Git が除外する作業フォルダの中身。

次の名前は、このリポジトリの Git の除外規則やホストの指示として働くので、別の名前で保存している。

| 保存した名前 | 案件での名前 |
|---|---|
| `agent/` | `.agent/` |
| `gitignore.txt` | `.gitignore` |
| `AGENTS.txt`・`CLAUDE.txt` | `AGENTS.md`・`CLAUDE.md` |
| `local/` | `.agent/.local/work/<作業 ID>/` |

保存版はバイト単位で照合するため、[.gitattributes](.gitattributes) でこのフォルダの改行の変換を止めている。エディタの自動整形や改行の統一もかけない。

## 固定した値

| `expected.json` の項目 | 内容 |
|---|---|
| `made` | 作成に使ったコミット、版、作成日 |
| `commits` | 各コミットの日時と SHA。名前・日時・メッセージを固定しているので、同じファイルからは同じ SHA になる |
| `task` | 作業 ID |
| `local` | 作業フォルダの全ファイルの SHA-256 |
| `saved` | 保存版ごとの、引き継ぎ元の組み合わせの SHA-256 と原文 2 件の SHA-256 |

`.sync-state.json` の `last_synced_commit` は、旧版の `init` が書いた値のまま。組み立てた案件に同じ SHA のコミットができるので、書き換えずに使える。

## 作り方

どの操作も、コミット `17dcc322` から `git archive` で取り出したプラグインを、隔離したフォルダで実行した。

1. 製品コードをコミットする（`1-product`）。
2. `harness-only` と `both` は `harness.mjs init --host both --apply` で初期化する。`harness-only` には `--threshold 3` を付ける。`both` は案件の概要、仕様書、仕様の索引を書き足し、`harness.mjs check` と `validate_harness.sh` の合格を確かめる。どちらも `2-harness` としてコミットする。
3. `design-only` と `both` は、画面設計書・モック・共通雛形をコミットする。
4. 進捗を用意する。`both` は `work.mjs start` と `update`、`design-only` は手書き。
5. `local-design.mjs snapshot` をプレビューし、返った値を `--expect` と `--expect-progress` に渡して保存する。`verify --expect` が通った値を `saved` に記録する。
