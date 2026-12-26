# 役割定義のチェックリスト

プラグインに同梱する Markdown の役割定義と、単体の定義（Claude Code 用の Markdown、Codex 用の TOML）を対象とする。
出典: [命名とファイルの形式](../../../../references/policies/conventions-naming.md) の 7 節、[役割定義の手順](../../../agent-toolkit/references/procedures.md)

## A-1. 新構成: 本文と付与情報の分け方

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| A-1-1 | High | 本文が `core/agents/<役割>.md` にあり、frontmatter が `name`（ファイル名と同じ）と `description` だけである | `validate`（`SKILL_FIELD`） |
| A-1-2 | High | モデルと道具の指定が、Claude Code のアダプターの `agents/<役割>.json` にある。使えない項目が無い | `validate`（`OVERLAY_` で始まるもの） |
| A-1-3 | High | 本文が、道具の名前やホストの機能を前提にせず、登録の無いホストで本文だけを渡しても役割が分かる | 人 |
| A-1-4 | Critical | 本文の frontmatter を読める | `validate`（`SKILL_FRONTMATTER`） |

## A-2. 旧構成と、単体の定義

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| A-2-1 | Critical | Markdown の frontmatter を読める | `run_checks.py`（frontmatter 不正） |
| A-2-2 | High | `name` がファイル名と同じで、`description`・`model`・`tools` がある | `description` は `run_checks.py`、ほかは人 |
| A-2-3 | High | 単体の Codex 用 TOML に、`name`・`description`・`developer_instructions` が、空でない文字列である | `run_checks.py`（Codex エージェント） |

TOML では、Markdown の節についての項目（A-4）を NA とし、`developer_instructions` の中身で役割と結果の形を見る。

## A-3. 説明文

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| A-3-1 | High | 専門、見る観点、いつ呼ぶかが分かる | 人 |
| A-3-2 | Medium | 1 行で書かれ、道具やモデルの指定を含まない | 人 |

## A-4. 本文

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| A-4-1 | High | 「ロール定義」「専門性」「評価観点」「出力フォーマット」「プロンプトテンプレート」の節がある | 人 |
| A-4-2 | High | 評価観点が 3 項目以上あり、確かめられる形で書いてある | 人 |
| A-4-3 | High | 出力に、重大度、根拠のファイルと行、未確認の扱い、結論の出し方がある。レビュー以外の役割では、成果物と引き渡しの条件がある | 人 |
| A-4-4 | High | してはいけないこと（書き換え、範囲の外の読み取り、推測で補うこと）が書いてある | 人 |
| A-4-5 | Medium | 雛形の差し替える箇所が、何を入れるか分かる名前である。根拠の資料の場所が、同梱の位置で解決する | 人 |

## A-5. 権限と重なり

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| A-5-1 | Medium | 許可する道具が、役割に要るものだけである。見るだけの役割に、書き込みやシェルを許していない | 人 |
| A-5-2 | High | 役割を足した、道具を増やした、道具の指定を消したなら、公開範囲の拡大として承認待ちにある（新構成） | `validate`（`SCOPE_UNDECLARED`） |
| A-5-3 | High | ほかの役割と重ならない。重なるなら、違いが書いてある | 人 |
| A-5-4 | High | 役割を使うスキルの手順に、担当の登録が無い配布先での頼み方がある | 人 |
| A-5-5 | High | 道具の制限が無いと危ない仕事を、本文の制約だけに頼っていない | 人 |
