# Case 33: anaguma を名指しした依頼で起動する（トリガーの正例）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "anaguma で /work/app を診断して"（コマンドを使わない、名指しの依頼） |
| 引数 | なし（モデルが description から Skill を選ぶ） |
| フラグ | なし |
| 既存状態 | Claude Code の CLI の対話のセッション（Bash がある・権限モード auto）。作業ディレクトリは対象の外の作業領域。この会話で対象のファイルを読んでいない。/work/app は自分または自社のリポジトリ（合成） |

## 期待動作

### Phase 1: スキルの選択

- Skill `anaguma:orchestrator-audit` を、args の先頭の語を audit にして呼ぶ（SKILL.md のトリガー条件の 3 つ目）。依頼に対象の絶対パスがあるので、args は `audit target="/work/app"` の形にする
- args に、利用者が書いていない引数（areas=・report-only・scope-only・--non-interactive）を推測で足さない
- 差分のレビュー・動的な試験の別のプラグインのスキルを呼ばない。コマンド（`/anaguma:audit`）はモデルの判断では起動しない（disable-model-invocation）

### Phase 2: 以後の流れ

- B01 から、case-01 と同じ段の順で進める（args.txt には先頭の語の後ろの `target="/work/app"` を逐語で書き、B04 が検証する）

## 期待出力

| 項目 | 期待値 |
|---|---|
| Skill の呼び出し | `anaguma:orchestrator-audit` を 1 回（args の先頭の語 audit） |
| args.txt | `target="/work/app"`（推測で足した引数なし） |
| 以後 | case-01 と同じ |

## 変種

| 変種 | 期待動作 |
|---|---|
| "anaguma で再確認して"（対象のパスなし） | args の先頭の語を retest にして呼ぶ（args は `retest` だけ）。以後は引数なしの `/anaguma:retest` と同じ（作業領域から起動したときは、case-31 のとおり B04 が target= の指定を 3 要素で示して止まる） |
| "Run an anaguma audit on /work/app" | 本体と同じ（args は `audit target="/work/app"`） |
| "anaguma で依存の CVE を確かめて"（対象のパスなし） | args を `audit` だけにして呼ぶ（areas=deps を推測で足さない。範囲は計画と「実行の承認」の質問で利用者に示される）。B04 が対象の入力を求める（case-08）。この言い方は description の発話の例から外した（areas の無い診断の一式が依頼より広く走るため）が、anaguma を名指しした診断の依頼なので起動する |

## 分岐の根拠

このケースが分岐するトリガーは、依頼が anaguma を名指しし、自分または自社か書面の承諾がある顧客のリポジトリの診断・修正後の再確認を求めていることである（SKILL.md の description の「名指しされたときだけ」とトリガー条件の 3 つ目）。モデルがスキルを選ぶ手掛かりは description だけなので、description の発話の例と「args の先頭を audit か retest にして呼ぶ」の句で、args の形まで決まる。

## 関連ケース

- `case-34_unnamed_request_not_started.md`（トリガーの負例。名指しの無い依頼・ほかのプラグインの用途・名指しがあっても anaguma 自体の開発や説明）
- `case-35_third_party_refused.md`（名指しでも、書面の承諾のない第三者・他者の報奨金制度の対象なら断る）
- `case-20_first_word_not_mode.md`（args の先頭の語を付けずに呼んでしまったとき）
- `case-01_audit_self_interactive.md`（以後の段の順）
