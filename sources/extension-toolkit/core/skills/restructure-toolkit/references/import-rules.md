# 取り込みで変わることと、残ること

`import` は、旧構成から機械的に決まる部分だけを作る。同じ入力からは、いつも同じ結果になる。

## 1. 変換すること

| 旧構成 | 新構成 |
|---|---|
| `.claude-plugin/plugin.json`・`.codex-plugin/plugin.json` | `core/plugin.json` と、`adapter.json` の上書き（説明・表示名・分類・掲載先） |
| `skills/`・`references/`・`agents/`・`evals/`・`LICENSE`・`README.md` | `core/` の同じ場所。README には差し込み位置を足す |
| `references/scripts/`、Skill の `references/scripts/` | 直下の `scripts/`、Skill の `scripts/` |
| `references/hosts/claude-code.md`・`codex.md` | `client-adapters/<対象>/<名前>/host.md` |
| `commands/`・`adapters/claude-commands/` | `client-adapters/claude-code/<名前>/commands/` |
| SKILL.md と役割定義の、ホスト固有の frontmatter | `client-adapters/<対象>/<名前>/` の `skills/`・`agents/` |
| 直接起動させない・道具を禁止するなどの指定 | `targets.json` の `restrictions`。表せない配布先では、その Skill を未対応にする |
| 相対リンク、本文の中の置き場の名前 | 新しい位置に合わせて書き換える |
| BOM、CRLF | 取り除く、LF にする |

共通の説明文は Codex 用の文面とし、Claude Code 用は上書きに残す。Codex で一部の Skill だけを公開していた場合は、残りを Codex で未対応にする。標準版と Copilot CLI では、新しく公開する範囲として扱う。

## 2. 変換しないこと

次は、人が書く。`review` に、場所と理由が出る。

- フックの登録と入口（旧構成の `adapters/*.json` と `hooks/`）
- スクリプトが、自分の位置からルートを数えている箇所
- 位置に関係しない相対パスかどうかを、決められない綴り
- リンク先が、新構成に無いもの
- README の中の、ホスト別の説明の移動

## 3. 取り込み直し

前回の変換・今回の変換・今の正本の 3 つを、ファイルごとに比べる。前回の変換は、取り込みの記録（`docs/imports/<名前>.json`）の要約値と、取り込み元のコミットから求める。

| 旧構成 | 新構成の正本 | 結果 |
|---|---|---|
| 変わった | 手を入れていない | 新しい変換に入れ替える |
| 変わっていない | 手を入れた | 手を入れた内容を残す |
| 変わった | 手を入れた | 合わせる。JSON は項目ごと、文章は行ごと。合わせられなければ、何も書かずに止まる |
| 消えた | 手を入れていない | 消す |
| 消えた | 手を入れた | 止まる |
| 変わっていない | 新構成で消した | 消したままにする |
| 変わった | 新構成で消した | 止まる |

変換が作らないファイル（`features.json`・`hooks.json`・`run.mjs`、新しく足した Skill や資料）には、触れない。
`targets.json` の一覧は、新構成で足した項目と、旧構成で足された項目の両方を残す。版は、新構成のほうが上なら、そのままにする。

## 4. 記録に残るもの

| 場所 | 内容 |
|---|---|
| `docs/imports/<名前>.json` | 取り込み元のコミットと tree SHA、変換した結果のファイルごとの要約値 |
| `docs/releases/<名前>.json` | 取り込みの事象。取り込み元のコミット・tree SHA・版、凍結した旧構成の要約値 |

取り込んだ後に `plugins/<名前>/` が変わると、検査が `FROZEN_CHANGED` で不合格にする。取り込み直すと合格に戻る。
