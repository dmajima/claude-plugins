# スキルのチェックリスト

`SKILL.md` を持つディレクトリを対象とする。スクリプトは [scripts-policy](scripts-policy.md)、README は [readme-doc](readme-doc.md) も見る。

## S-1. 置き場

出典: [構造規約](../../../../references/policies/conventions-structure.md) の 4 節

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-1-1 | High | 直下に `SKILL.md` と `README.md` があり、決まったもののほかが無い | `validate`（`LAYOUT_` で始まるもの）、旧構成は `layout.mjs` |
| S-1-2 | High | 分岐があるのに `evals/` を省いていない | 人 |

## S-2. SKILL.md

出典: 同じ資料の 4.1、[AI 誤認回避ライティング規約](../../../../references/policies/ai-readability.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-2-1 | High | 200 行まで | `validate`（`SKILL_LINES`）・`run_checks.py` |
| S-2-2 | High | `name` がディレクトリ名と同じで、書式に合う | `validate`（`SKILL_NAME`）、旧構成は `check.mjs` |
| S-2-3 | Critical | frontmatter を読める | `validate`（`SKILL_FRONTMATTER`）・`run_checks.py` |
| S-2-4 | High | 必須の節がそろっている | `run_checks.py`（必須セクション） |
| S-2-5 | Medium | 節の順番が決まりどおりで、本文は「何を決め、何をして、どこで止まるか」に絞り、細かい手順を資料に分けている | 人 |
| S-2-6 | High | 同梱スクリプトを使うなら、`compatibility` に実際のランタイムと最低版がある | 有無は `validate`（`SKILL_RUNTIME` の警告）、実際と合うかは人 |

## S-3. 説明文

出典: [description 設計ガイド](../../../../references/guides/description-guide.md) の 3 節。`description-trigger-reviewer` が単独で見る。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-3-1 | High | 何をするか、何を作る・直すかが 1 文で分かる | 人 |
| S-3-2 | High | 利用者が言いそうな言葉が 3 つ以上あり、`Use when` の句がある | 人 |
| S-3-3 | High | `SKIP when` の句に、渡す先のスキルの名前がある | 人 |
| S-3-4 | High | 同じプラグインの、ほかのスキルと見分けられる | 人 |
| S-3-5 | High | 特定のホストの名前や道具を前提にしていない。1 つのホストだけの成果物を扱うなら、そのことが分かる | 人 |
| S-3-6 | High | 上限を超えていない。新構成は 1024 文字、旧構成は 300 文字（例外の注記があれば 700 文字） | `validate`（`SKILL_DESCRIPTION`）、旧構成は `run_checks.py` |
| S-3-7 | Medium | 目安の 150〜300 文字に収まる | 超過は `run_checks.py`、不足は人 |
| S-3-8 | Medium | 1 行で書かれ、飾りの言葉、決定の番号、内部だけの用語が無い | 人 |

## S-4. 手順の中身

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-4-1 | High | 入力、順番、判断の基準、成果物、終わりの条件が書いてあり、そのとおりに進められる | 人 |
| S-4-2 | High | 足りない項目、名前の重なり、範囲の外、権限の不足で、どう止まるかが決まっている | 人 |
| S-4-3 | High | 頼まれていない登録・公開・送信・削除を、手順に含めていない | 人 |
| S-4-4 | High | 書いてあるコマンドの引数・出力・終了コードが、実物と合う | 人。代表の 1 つを動かす |
| S-4-5 | High | 作業 ID と進捗を、共有のスクリプトに任せ、独自の採番や書式を作っていない | 人 |

## S-5. 資料

出典: [共通の規約](../../../../references/policies/conventions-general.md) の 8 節と 9 節

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-5-1 | Medium | 1 つの資料に 1 つの種別だけを書き、300 行を超えたら分けている | 人 |
| S-5-2 | Low | 要る資料が、SKILL.md から 1 段で届く | `validate`（`REFERENCE_DEPTH`） |
| S-5-3 | High | 「参照」のリンクが解決し、`README.md` と、配布されない `evals/` を指していない | `validate`（`REFERENCE_BROKEN`）と人 |
| S-5-4 | Medium | 写して使う雛形が、`references/template/` か `assets/` にある | 人 |

## S-7. 新構成: 配布先ごとの差

出典: [ADR-102](../../../../references/architecture/decisions-101-108.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-7-1 | High | frontmatter が標準の項目だけで、ホスト固有の項目がアダプターにある | `validate`（`SKILL_FIELD`・`SKILL_LICENSE`・`SKILL_COMPATIBILITY`・`SKILL_METADATA`、`OVERLAY_` で始まるもの） |
| S-7-2 | Critical | 本文に、Claude Code が置換・実行する形が無い | `validate`（`HOST_EXPANSION`） |
| S-7-3 | High | 制限を宣言し、表せない配布先には出していない | `validate`（`RESTRICTION_` で始まるもの） |
| S-7-4 | High | 委譲・質問・コマンドの機能が無い配布先でも、手順が進むか、未実施の扱いが書いてある | 人 |
| S-7-5 | High | 許可する道具（`allowed-tools`）が、要るものだけである | 人 |

## S-8. 旧構成

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-8-1 | High | スクリプトが、スキルの `references/scripts/` にある | `run_checks.py`（直下 scripts の旧配置） |
| S-8-2 | High | スキルの下に、環境を作るスクリプトと依存の一覧を置いていない | `run_checks.py`（スキル固有の仮想環境管理・個別スキルの依存定義） |
| S-8-3 | High | スキルの `agents/` を、重複を理由に消していない | 差分を人が見る |
| S-8-4 | High | Codex にも出すスキルの本文に、ホストの前提が無い | `check.mjs`（`LEGACY_PACKAGE`） |

## S-9. 評価例

出典: [評価例の作り方](../../../../references/guides/eval-guide.md)。`evals-coverage-reviewer` が見る。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| S-9-1 | High | 「実行モード判定」と「実行フロー」の分岐に、対応する例がある。対話と非対話の両方がある | 人 |
| S-9-2 | High | 止まる場合（必須の項目が足りない、名前の重なり、範囲の外、確認が無い）の例がある | 人 |
| S-9-3 | High | しないこと（頼まれていない公開、生成物の手直し、未確認を合格にすること）の例がある | 人 |
| S-9-4 | High | 各例に、入力・期待動作・期待出力・分岐の根拠・関連ケースがある | 人 |
| S-9-5 | High | 期待が、設計と決まりから決めてあり、確かめられる形で書いてある | 人 |
| S-9-6 | High | ファイル名が `case-<2 桁>_<snake_case>.md` で、1 つに 1 つの例だけがある。一覧の番号・内容・件数が、ファイルと一致する | 人 |
| S-9-7 | High | 旧構成を扱う例の前提に「旧構成」と書いてある | 人 |
| S-9-8 | High | `runnable: true` の例が、書き込みの無い命令だけを動かす | `run_evals.py` の結果と人 |
